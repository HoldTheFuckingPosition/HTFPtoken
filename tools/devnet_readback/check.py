"""Read-only E1216 pre-upgrade comparison. A changed snapshot requires review."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import urllib.request

from solders.hash import Hash
from solders.message import Message
from solders.pubkey import Pubkey

HERE = Path(__file__).resolve().parent
PROFILE = HERE.parents[1] / 'programs/htfp-devnet-processor/profiles/isolated-devnet-v2-2500-2500.rs'
GENESIS = 'EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG'
DEVNET = 'https://api.devnet.solana.com'
CATALOG = 'https://api-v3.raydium.io/main/cpmm-config'
FINAL = {'commitment': 'finalized'}
LOADER = Pubkey.from_string('BPFLoaderUpgradeab1e11111111111111111111111')
FEATURES = {
    'enableSbpfV3': '5cC3foj77CWun58pC51ebHFUWavHWKarWyR5UUik7dnC',
    'resizeProgramData': 'EhisBfVtGvEA8bVCVN5VMaYEaX6iTfoUrmcDi8LY7Kxy',
    'disableSbpfV0V1V2Deployment': 'B8JJXCy5amZyWG9r7EnUYLwzXSXTxG7GZ1qZ1qggo83g',
}
# Historical public deployment, distribution and fee-payer roles. No key files.
WALLETS = {
    'deployment-payer': '13XK1QBzZGXfVZ26CEseVVzGcV5LtfFt2q4eMVWAMDpc',
    'participant-one': '2XAtxmef4i5PpLQnQU3YwXuGyBCMqXZMkqiahQNte46k',
    'participant-two': '639CLMpqiz3FS64xChfc5denTieVEASGZttGSyyY7DBC',
    'team': 'BJ6mQPnK3HzbCXMxvrxRYXcwbAqiT9inajuKueb8jwVZ',
    'marketing': 'G9b71xFskjmo9ETsJ339icYhDvsNQXwz8R1zHBpxiXfN',
    'source': '4WKQg3Sm8bvHS8DBmxoiMMi4Fev4mJU6ZLwGSTg6jDna',
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def addresses():
    text = PROFILE.read_bytes()
    require(sha(text) == '62fd3474093bf2796a393f256711ca5395d221875525a70efb682ca709656c99',
            'wrong Devnet V2 release binding')
    keys = {name: Pubkey.from_bytes(bytes(map(int, raw.split(',')))) for name, raw in
            re.findall(r'const (\w+):Pubkey=Pubkey::new_from_array\(\[([\d, ]+)\]', text.decode())}
    keys.update({name: Pubkey.from_string(value) for name, value in {
        **WALLETS, 'ATA': 'ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL',
        'CLOCK': 'SysvarC1ock11111111111111111111111111111111',
        'RENT': 'SysvarRent111111111111111111111111111111111',
        'OLD_BUFFER': 'Csq243DbqJEkbvXRk9Da1Wytrzqzzkf1Hpk9N9g3V9CU',
    }.items()})

    def add(name, program, *seeds):
        address = Pubkey.find_program_address([bytes(seed) for seed in seeds], program)[0]
        require(keys.setdefault(name, address) == address, name)

    mint, wsol, amm, h = [keys[k] for k in ('MINT', 'WSOL_MINT', 'AMM', 'PROGRAM')]
    for name in ('PROGRAM', 'TOKEN2022', 'LEGACY_TOKEN', 'AMM'):
        add(name + '_DATA', LOADER, keys[name])
    add('RESERVE', h, b'sol-vault')
    add('RESERVE_STORAGE', h, b'htfp-reserve-storage', mint)
    add('VOLUME', h, b'htfp-volume', mint)
    add('TAX_AUTHORITY', h, b'htfp-tax-authority', mint)
    for name, seed in [('CONFIG', b'htfp-config'), ('INVENTORY', b'htfp-inventory'),
                       ('CUSTODY', b'htfp-tax-custody'), ('SETTLE_AUTHORITY', b'htfp-settle-auth')]:
        add(name, h, seed, mint)
    add('AMM_AUTHORITY', amm, b'vault_and_lp_mint_auth_seed')
    add('AMM_CONFIG', amm, b'amm_config', bytes(2))
    add('CREATOR_SHARE', amm, b'creator_fee_share', keys['INITIALIZER'], keys['AMM_CONFIG'])
    add('POOL', amm, b'pool', keys['AMM_CONFIG'], wsol, mint)
    add('OBSERVATION', amm, b'observation', keys['POOL'])
    add('LP_MINT', amm, b'pool_lp_mint', keys['POOL'])
    add('VAULT_HTFP', amm, b'pool_vault', keys['POOL'], mint)
    add('VAULT_WSOL', amm, b'pool_vault', keys['POOL'], wsol)
    for owner in ('participant-one', 'participant-two', 'marketing', 'team'):
        add(owner + '-ata', keys['ATA'], keys[owner], keys['TOKEN2022'], mint)
    for kind in ('WSOL', 'LP'):
        add(kind + '_ATA', keys['ATA'], keys['INITIALIZER'], keys['LEGACY_TOKEN'], keys[kind + '_MINT'])
    return {name: str(address) for name, address in keys.items()}


def rpc(method, params):
    request = urllib.request.Request(DEVNET, json.dumps(dict(
        jsonrpc='2.0', id=1, method=method, params=params)).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=30) as reply:
        obj = json.load(reply)
    require('result' in obj and 'error' not in obj and obj['id'] == 1, method)
    return obj['result']


def capture(keys, candidate):
    genesis = rpc('getGenesisHash', [])
    require(genesis == GENESIS, 'cluster')
    order = sorted(set(keys.values()) | set(FEATURES.values()) |
                   {candidate['buffer'], *temporary_accounts(keys)})
    response = rpc('getMultipleAccounts', [order, dict(FINAL, encoding='base64', minContextSlot=525613925)])
    return dict(genesis=genesis, contextSlot=response['context']['slot'], roles=keys, candidate=candidate,
                accounts=dict(zip(order, response['value'], strict=True)))


def proposal(elf):
    require(elf[:4] == b'\x7fELF' and struct.unpack_from('<I', elf, 48)[0] == 3, 'expected SBPFv3')
    # Catch swapped build products. Only an independently reproduced digest qualifies a release.
    preimage = bytes(map(int, re.search(
        r'PROCESSING_PREIMAGE:\[u8;1282\]=\[([\d, ]+)\]', PROFILE.read_text())[1].split(',')))
    require(preimage in elf and hashlib.sha256(preimage).digest() in elf, 'wrong market or commitment')
    digest = sha(elf)
    require(len(elf) == 224272 and digest == 'db1c1038f538340d399d2c713fdc122ceb341dc52aa88a72a69502199ccd7657',
            'unreviewed Devnet V2 executable')
    seed = 'htfp-v2-' + digest[:20]
    address = Pubkey.create_with_seed(Pubkey.from_string(WALLETS['source']), seed, LOADER)
    return dict(sha256=digest, length=len(elf), seed=seed, buffer=str(address))


def temporary_accounts(keys):
    mint, program = (Pubkey.from_string(keys[k]) for k in ('MINT', 'PROGRAM'))
    return [str(Pubkey.find_program_address(
        [b'htfp-tmp-wsol', bytes(mint), struct.pack('<Q', seq)], program)[0]) for seq in (0, 1)]


def quotes(keys, sizes):
    recent = rpc('getLatestBlockhash', [FINAL])
    blockhash = Hash.from_string(recent['value']['blockhash'])
    signers = [Pubkey.from_string(keys[r]) for r in ('source', 'deployment-payer', 'participant-one')]
    fees = {}
    for n in (1, 2, 3):
        msg = Message.new_with_compiled_instructions(n, 0, 0, signers[:n], blockhash, [])
        quote = rpc('getFeeForMessage', [base64.b64encode(bytes(msg)).decode(), FINAL])
        require(type(quote['value']) is int, 'expired quote')
        fees[n] = quote
    rent = {size: rpc('getMinimumBalanceForRentExemption', [size, FINAL]) for size in sizes}
    request = urllib.request.Request(CATALOG, headers={'User-Agent': 'HTFPtoken-Devnet-Readback/1.0'})
    with urllib.request.urlopen(request, timeout=15) as reply:
        listing = json.load(reply)
    require(listing['success'] is True, 'Raydium catalog')
    tier = [r for r in listing['data'] if r['index'] == 0]
    return dict(legacyBaseFeeQuotes=fees, minimumBalance=rent, raydiumCatalogIndexZero=tier)


def raw(row):
    require(row['data'][1] == 'base64', 'encoding')
    data = base64.b64decode(row['data'][0], validate=True)
    require(len(data) == row['space'], 'space')
    return data


def fingerprint(key, row, include_balance):
    # Compare every byte, owner, address and executable status at the release boundary.
    balance = struct.pack('<Q', row['lamports']) if include_balance else b''
    return sha(bytes(Pubkey.from_string(key)) + bytes(Pubkey.from_string(row['owner']))
               + struct.pack('<?', row['executable']) + balance + raw(row))


def verify(snapshot, keys):
    require(snapshot['genesis'] == GENESIS, 'cluster')
    rows = {k: snapshot['accounts'][v] for k, v in keys.items()}
    for name, key in snapshot['roles'].items():
        require(keys[name] == key, 'mixed role ' + name)
    baseline = json.loads((HERE / 'e1216.json').read_text())
    changed = []
    for group, expected in baseline.items():
        for name, digest in expected.items():
            row = rows[name]
            if not row or fingerprint(keys[name], row, group == 'full') != digest:
                changed.append(name)
    require(not changed, f'E1216 drift, reconcile before proposal: {changed}')
    for name in ('CREATOR_SHARE', 'OLD_BUFFER', 'TAX_AUTHORITY', 'SETTLE_AUTHORITY'):
        require(rows[name] is None, name)
    require(rows['SYSTEM']['executable'] and
            rows['SYSTEM']['owner'] == 'NativeLoader1111111111111111111111111111111', 'System')
    funds = {}
    for name in [*WALLETS, 'INITIALIZER']:
        row = rows[name]
        if row is None:
            require(name in ('team', 'marketing'), 'missing wallet ' + name)
        else:
            require(row['owner'] == keys['SYSTEM'] and not row['executable'] and not raw(row), name)
        funds[name] = row['lamports'] if row else 0
    for name in ('CLOCK', 'RENT'):
        require(rows[name]['owner'] == 'Sysvar1111111111111111111111111111111111111'
                and not rows[name]['executable'], name)
    slot, _, epoch, _, now = struct.unpack('<QqQQq', raw(rows['CLOCK']))
    require(slot == snapshot['contextSlot'] and slot >= 525613925 and epoch >= 1218
            and now >= 1795765688, 'Clock, activation or opening')
    rate, threshold, _ = struct.unpack('<QdB', raw(rows['RENT']))
    require(threshold == 1 and 0 < 128 * rate <= 650240, 'recheck rent and technical basis')
    activations = {}
    if 'candidate' in snapshot:
        for name, address in FEATURES.items():
            gate = snapshot['accounts'][address]
            require(gate and gate['owner'] == 'Feature111111111111111111111111111111111111'
                    and not gate['executable'], name)
            active, activated_at = struct.unpack('<BQ', raw(gate))
            require(active == 1 and activated_at <= slot, name + ' inactive')
            activations[name] = activated_at
        require(snapshot['accounts'][snapshot['candidate']['buffer']] is None, 'Buffer occupied')
        for key in temporary_accounts(keys):
            require(snapshot['accounts'][key] is None, 'reprice prefunding ' + key)
    image = raw(rows['PROGRAM_DATA'])
    require(image[13:45] == bytes(Pubkey.from_string(keys['deployment-payer'])), 'authority')
    images = {name: sha(raw(rows[name + '_DATA'])[45:])
              for name in ('PROGRAM', 'AMM', 'LEGACY_TOKEN', 'TOKEN2022')}
    return dict(slot=slot, epoch=epoch, unixSeconds=now, wallets=funds, images=images,
                programDataLamports=rows['PROGRAM_DATA']['lamports'], rentPerByte=rate,
                activationSlots=activations, candidate=snapshot.get('candidate'),
                checkedE1216Accounts=sum(map(len, baseline.values())))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--offline', type=Path)
    source.add_argument('--capture', type=Path, help='new file for finalized RPC rows')
    parser.add_argument('--elf', type=Path, help='candidate SBPFv3 ELF for the proposed Buffer')
    args = parser.parse_args()
    keys = addresses()
    if args.capture:
        require(args.elf, '--capture requires --elf')
        data = capture(keys, proposal(args.elf.read_bytes()))
        with args.capture.open('x') as out:
            json.dump(data, out, indent=2)
    else:
        data = json.loads(args.offline.read_text())
        if 'candidate' in data or args.elf:
            require(args.elf and data.get('candidate') == proposal(args.elf.read_bytes()), 'candidate')
    result = verify(data, keys)
    if args.capture:
        n = data['candidate']['length']
        result.update(quotes(keys, sorted({0, 165, 237949, n + 37, n + 45})))
        require(all(amount == (size + 128) * result['rentPerByte']
                    for size, amount in result['minimumBalance'].items()), 'rent changed')
    print(json.dumps(result, indent=2))
