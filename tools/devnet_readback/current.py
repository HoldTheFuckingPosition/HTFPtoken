"""Read-only, post-upgrade HTFP V2 Devnet release verification."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from solders.pubkey import Pubkey

if __package__:
    from . import check
else:
    import check

MIN_SLOT = 537856219
UPGRADE_SLOT = 538240542
PROGRAM_SIZE = 216752
PROGRAM_SHA = '18a4421b688859c77e2a9407e05f67f545c3bfe91cbd01e12c412f1dba2e95a7'
PPM = 1_000_000
COMMITMENT = '581b50b271ca5aba3febc35c4906d1ba4181b855375c3c35a4f0ec77157c3168'
LOCKER = 'DRay25Usp3YJAi7beckgpGUC7mGJ2cR1AVPxhYfwVCUX'
LOCK_AUTH = '7qWVV8UY2bRJfDLP4s37YzBPKUkVB46DStYJBpYbQzu3'
SYSVAR = 'Sysvar1111111111111111111111111111111111111'
require = check.require
raw = check.raw


def key(address):
    return bytes(Pubkey.from_string(address))


def pda(program, *seeds):
    return Pubkey.find_program_address(list(seeds), Pubkey.from_string(program))


def u64(data, at):
    return struct.unpack_from('<Q', data, at)[0]


def auxiliary(k):
    def ata(owner, program, mint):
        return str(pda(k['ATA'], key(owner), key(program), key(mint))[0])
    return dict(locker=LOCKER, lockerData=str(pda(str(check.LOADER), key(LOCKER))[0]),
                escrow=ata(LOCK_AUTH, k['LEGACY_TOKEN'], k['LP_MINT']),
                creatorHTFP=ata(k['INITIALIZER'], k['TOKEN2022'], k['MINT']))


def temporary(k, sequence):
    return str(pda(k['PROGRAM'], b'htfp-tmp-wsol', key(k['MINT']), struct.pack('<Q', sequence))[0])


def capture(min_slot=MIN_SLOT, extra_addresses=(), *, for_tax=False):
    """Fetch one finalized bank. Use a preliminary Volume read only to derive the next temporary PDA."""
    require(check.rpc('getGenesisHash', []) == check.GENESIS, 'expected Solana Devnet')
    k = check.addresses()
    volume = check.rpc('getAccountInfo', [k['VOLUME'], dict(check.FINAL, encoding='base64',
                                                           minContextSlot=max(MIN_SLOT, min_slot))])
    row = volume['value']
    require(row and row['owner'] == k['PROGRAM'] and row['space'] == 89, 'Volume')
    sequence = u64(raw(row), 59)
    aux = auxiliary(k)
    if for_tax:
        # The founder's token accounts are optional withholding sources. The
        # payer, fee collectors and Locker have no role in the conversion.
        omit = {'source', 'INITIALIZER', 'GENESIS_OWNER', 'deployment-payer', 'CREATOR_SHARE',
                'LP_ATA', 'LP_MINT', 'WSOL_ATA', 'ATA', 'OLD_BUFFER',
                'participant-one', 'participant-two', 'marketing', 'team'}
        keys = {address for role, address in k.items() if role not in omit} | {aux['creatorHTFP']}
    else:
        keys = set(k.values()) | set(aux.values())
    keys.add(temporary(k, sequence))
    keys.update(str(Pubkey.from_string(a)) for a in extra_addresses)
    require(len(keys) <= 100, 'too many accounts for one finalized read')
    order = sorted(keys)
    result = check.rpc('getMultipleAccounts', [order, dict(check.FINAL, encoding='base64',
                                                            minContextSlot=volume['context']['slot'])])
    accounts = dict(zip(order, result['value'], strict=True))
    require(result['context']['slot'] >= max(MIN_SLOT, min_slot, volume['context']['slot']), 'stale bank')
    require(sequence == u64(raw(accounts[k['VOLUME']]), 59), 'Volume advanced, refresh snapshot')
    return dict(genesis=check.GENESIS, contextSlot=result['context']['slot'], accounts=accounts, roles=k)


def read(row, owner, size=None, executable=False):
    require(row and row['owner'] == owner and row['executable'] is executable, 'account owner or executable')
    require(type(row['lamports']) is int and 0 <= row['lamports'] < 2**64, 'lamports')
    data = raw(row)
    require(size is None or len(data) == size, 'account length')
    return data


def program_image(accounts, program, program_data):
    ptr = read(accounts[program], str(check.LOADER), 36, True)
    require(ptr == b'\x02\0\0\0' + key(program_data), 'ProgramData link')
    data = read(accounts[program_data], str(check.LOADER))
    require(len(data) > 45 and data[:4] == b'\x03\0\0\0' and data[12] in (0, 1), 'ProgramData header')
    return dict(slot=u64(data, 4), authority=str(Pubkey.from_bytes(data[13:45])) if data[12] else None,
                size=len(data)-45, sha256=check.sha(data[45:]))


def trusted_program(accounts, k):
    image = program_image(accounts, k['PROGRAM'], k['PROGRAM_DATA'])
    require(image == dict(slot=UPGRADE_SLOT, authority=k['deployment-payer'], size=PROGRAM_SIZE,
                          sha256=PROGRAM_SHA), 'HTFP deployment changed, review provenance')
    return image


def token(row, k, mint, owner):
    token22 = mint == 'MINT'
    data = read(row, k['TOKEN2022' if token22 else 'LEGACY_TOKEN'])
    require(data[:64] == key(k[mint]) + key(owner), 'token mint or owner')
    require(data[72:109] == bytes(36) + b'\x01' and data[121:165] == bytes(44),
            'token state, delegate or close authority')
    native = mint == 'WSOL_MINT'
    require(data[109:113] == struct.pack('<I', native), 'native token flag')
    amount = u64(data, 64)
    if token22:
        require(data[165:-8] in (bytes.fromhex('0202000800'), bytes.fromhex('020700000002000800')),
                'unreviewed token extensions')
    else:
        require(len(data) == 165, 'legacy token size')
    result = dict(spendable=amount, withheld=u64(data, len(data)-8) if token22 else 0)
    if native:
        excess = row['lamports'] - u64(data, 113) - amount
        require(excess >= 0, 'unbacked wSOL')
        result.update(nativeRent=u64(data, 113), nativeSurplus=excess)
    return result


def mint_fields(data, k):
    # Mask only supply and currently withheld amount. The release fingerprint
    # covers both authority options, fee entries, metadata and its pointer.
    require(len(data) == 459 and check.sha(data[:36]+data[44:234]+data[242:]) ==
            '2cf4b89a735852d150519faba9ec7bd9f80bd38db3be366e7cf0e7abcede9f8e', 'mint release fields')
    require(data[202:234] == key(k['TAX_AUTHORITY']) and u64(data, 36) <= 10**19, 'mint rights or supply')
    return dict(supply=u64(data, 36), decimals=data[44], withheld=u64(data, 234),
                activationEpoch=u64(data, 260), cap=u64(data, 268),
                bps=struct.unpack_from('<H', data, 276)[0], withholdingAuthority=k['TAX_AUTHORITY'])


def share_rate(row, cfg, k):
    if row is None:
        return u64(cfg, 116)
    data = read(row, k['AMM'], 145)
    creator, config = key(k['INITIALIZER']), key(k['AMM_CONFIG'])
    addr, bump = pda(k['AMM'], b'creator_fee_share', creator, config)
    require(str(addr) == k['CREATOR_SHARE'] and data[:8] == sha256(b'account:CreatorFeeShare').digest()[:8]
            and data[8:73] == bytes([bump]) + creator + config, 'CreatorFeeShare')
    return u64(data, 73)


def creator_quote(gross, ppm, bps):
    require(0 <= ppm <= 1_000_000, 'creator share')
    protocol = gross * ppm // 1_000_000
    tax = ((gross-protocol)*bps + 9999) // 10_000
    return dict(gross=gross, protocol=protocol, withheld=tax, net=gross-protocol-tax)


def check_rates(trade, creator, protocol, fund):
    require(all(type(v) is int and v >= 0 for v in (trade, creator, protocol, fund))
            and trade + creator < PPM and protocol + fund <= PPM, 'invalid CPMM rates')


def market_tokens(rows, k):
    return {role: token(rows[role], k, mint, k['AMM_AUTHORITY'])
            for role, mint in [('VAULT_HTFP', 'MINT'), ('VAULT_WSOL', 'WSOL_MINT')]}


def market(rows, k, tokens, now, *, collections=True):
    cfg = read(rows['AMM_CONFIG'], k['AMM'], 236)
    index = struct.unpack_from('<H', cfg, 10)[0]
    addr, bump = pda(k['AMM'], b'amm_config', struct.pack('>H', index))
    require(cfg[:8] == sha256(b'account:AmmConfig').digest()[:8] and cfg[8] == bump
            and cfg[9] <= 1 and index == 0 and str(addr) == k['AMM_CONFIG'], 'AmmConfig identity')
    trade_rate, creator_rate, protocol_rate, fund_rate = (u64(cfg, at) for at in (12, 108, 20, 28))
    check_rates(trade_rate, creator_rate, protocol_rate, fund_rate)
    pool = read(rows['POOL'], k['AMM'], 637)
    ordered = ['AMM_CONFIG', 'INITIALIZER', 'VAULT_WSOL', 'VAULT_HTFP', 'LP_MINT', 'WSOL_MINT',
               'MINT', 'LEGACY_TOKEN', 'TOKEN2022', 'OBSERVATION']
    require(pool[:8] == bytes.fromhex('f7ede3f5d7c3de46') and
            pool[8:328] == b''.join(key(k[name]) for name in ordered), 'pool identities')
    require(pool[328] == pda(k['AMM'], b'vault_and_lp_mint_auth_seed')[1] and pool[330:333] == bytes([9, 9, 7])
            and pool[389:391] == bytes([0, 1]), 'pool authority, decimals or BothToken')
    obs = read(rows['OBSERVATION'], k['AMM'], 4075)
    require(obs[:8] == bytes.fromhex('7aaec5358109a584') and obs[8] <= 1
            and struct.unpack_from('<H', obs, 9)[0] < 100
            and obs[11:43] == key(k['POOL']), 'observation')
    result = dict(pool=k['POOL'], amm=k['AMM'], creator=k['INITIALIZER'], tradePpm=trade_rate,
                  creatorPpm=creator_rate, protocolPpm=protocol_rate, fundPpm=fund_rate, creatorMode='BothToken',
                  openTime=u64(pool, 373), swapEnabled=not (pool[329] & 4) and now >= u64(pool, 373),
                  lpUnits=u64(pool, 333))
    if collections:
        ppm = share_rate(rows['CREATOR_SHARE'], cfg, k)
        result.update(creatorSharePda=k['CREATOR_SHARE'], creatorShareOverride=rows['CREATOR_SHARE'] is not None,
                      creatorProtocolPpm=ppm)
    for label, offset, bps in [('WSOL', 0, 0), ('HTFP', 8, 800)]:
        protocol, fund, creator = (u64(pool, at+offset) for at in (341, 357, 397))
        effective = tokens['VAULT_'+label]['spendable'] - protocol - fund - creator
        require(effective > 0, label+' effective reserve')
        result[label] = dict(effective=effective, protocol=protocol, fund=fund, creator=creator)
        if collections:
            result[label]['creatorClaim'] = creator_quote(creator, ppm, bps)
    return result


def verify(snapshot, *, for_tax=False):
    k = check.addresses()
    require(snapshot['genesis'] == check.GENESIS and snapshot['roles'] == k, 'cluster or role mismatch')
    accounts = snapshot['accounts']
    rows = {name: accounts.get(address) if for_tax else accounts[address] for name, address in k.items()}
    have_pool = not for_tax or bool(rows['POOL'])
    for n, digest in json.loads((check.HERE/'e1216.json').read_text())['withoutBalance'].items():
        if (for_tax and n == 'ATA') or (not have_pool and n in ('AMM', 'AMM_DATA')):
            continue
        require(rows[n] and check.fingerprint(k[n], rows[n], False) == digest,
                'review dependency provenance for '+n)
    images = {'PROGRAM': trusted_program(accounts, k)}
    for n in ('TOKEN2022', 'LEGACY_TOKEN', 'AMM'):
        if n != 'AMM' or have_pool:
            images[n] = program_image(accounts, k[n], k[n+'_DATA'])
    read(rows['SYSTEM'], 'NativeLoader1111111111111111111111111111111', executable=True)
    slot, _, epoch, _, now = struct.unpack('<QqQQq', read(rows['CLOCK'], SYSVAR, 40))
    mint = mint_fields(read(rows['MINT'], k['TOKEN2022'], 459), k)
    require(slot == snapshot['contextSlot'] and slot >= max(MIN_SLOT, UPGRADE_SLOT)
            and epoch >= mint['activationEpoch'], 'Clock')
    wallets = {}
    for n in (('RESERVE',) if for_tax else ('source', 'INITIALIZER', 'deployment-payer', 'RESERVE')):
        read(rows[n], k['SYSTEM'], 0)
        wallets[n] = rows[n]['lamports']
    for n in ('TAX_AUTHORITY', 'SETTLE_AUTHORITY'):
        if rows[n]:
            read(rows[n], k['SYSTEM'], 0)

    require(check.sha(read(rows['CONFIG'], k['PROGRAM'], 175)) ==
            '8dfdeed27c0cec9f41ffffb33839c43808e0bdfc66d735dcb8798b85c7ec218d', 'Config')
    record = read(rows['RESERVE_STORAGE'], k['PROGRAM'], 17)
    require(record[:9] == b'HTFPRNT1\xf9', 'reserve record')
    technical = u64(record, 9)
    rate, threshold, _ = struct.unpack('<QdB', read(rows['RENT'], SYSVAR, 17))
    require(rate and threshold == 1 and 650240 <= technical <= wallets['RESERVE'], 'Rent or reserve basis')
    volume = read(rows['VOLUME'], k['PROGRAM'], 89)
    require(volume[:11] == b'HTFPVOL2\x02\0\xfc' and volume[11:43].hex() == COMMITMENT
            and volume[43:59] == bytes(16) and volume[67:] == bytes(22), 'Volume binding or idle frame')
    sequence = u64(volume, 59)
    temp = temporary(k, sequence)
    if accounts[temp]:
        read(accounts[temp], k['SYSTEM'], 0)
    inv = read(rows['INVENTORY'], k['PROGRAM'], 20)
    require(inv[:12] == b'HTFPINV1\x01\0\xfe\0', 'inventory guard')
    booked = u64(inv, 12)
    tokens = market_tokens(rows, k) if have_pool else {}
    tokens['CUSTODY'] = token(rows['CUSTODY'], k, 'MINT', k['TAX_AUTHORITY'])
    custody = tokens['CUSTODY']['spendable']
    require(booked <= custody <= mint['supply'], 'booked inventory exceeds custody or supply')
    pool = market(rows, k, tokens, now, collections=not for_tax) if have_pool else None
    if for_tax:
        return dict(slot=slot, epoch=epoch, images=images, market=pool, mintState=mint)
    tokens['GENESIS_HOLDING'] = token(rows['GENESIS_HOLDING'], k, 'MINT', k['INITIALIZER'])
    tokens['WSOL_ATA'] = token(rows['WSOL_ATA'], k, 'WSOL_MINT', k['INITIALIZER'])
    for n in ('participant-one', 'participant-two', 'marketing', 'team'):
        if rows[n+'-ata']:
            tokens[n+'-ata'] = token(rows[n+'-ata'], k, 'MINT', k[n])
    lp_mint = read(rows['LP_MINT'], k['LEGACY_TOKEN'], 82)
    require(lp_mint[:36] == struct.pack('<I', 1) + key(k['AMM_AUTHORITY']) and
            lp_mint[44:] == bytes([9, 1]) + bytes(36), 'LP mint')
    lp_supply = u64(lp_mint, 36)
    require(lp_supply + 100 <= pool['lpUnits'], 'LP units')
    lp = token(rows['LP_ATA'], k, 'LP_MINT', k['INITIALIZER'])['spendable'] if rows['LP_ATA'] else 0
    aux = auxiliary(k)
    if accounts.get(aux['creatorHTFP']):
        tokens['CREATOR_ATA'] = token(accounts[aux['creatorHTFP']], k, 'MINT', k['INITIALIZER'])
    escrow = accounts.get(aux['escrow'])
    observed = token(escrow, k, 'LP_MINT', LOCK_AUTH)['spendable'] if escrow else 0
    require(lp+observed <= lp_supply, 'LP balances')
    if accounts.get(LOCKER) and accounts.get(aux['lockerData']):
        images['LOCKER'] = program_image(accounts, LOCKER, aux['lockerData'])
    tracked = mint['withheld'] + sum(t['spendable']+t['withheld'] for n,t in tokens.items()
                                     if n not in ('WSOL_ATA', 'VAULT_WSOL'))
    require(tracked <= mint['supply'], 'tracked balances exceed supply')
    return dict(genesis=check.GENESIS, slot=slot, epoch=epoch, program=k['PROGRAM'], images=images,
                publicKeys={n: k[n] for n in ('source', 'INITIALIZER', 'deployment-payer', 'GENESIS_HOLDING',
                                               'WSOL_ATA', 'VAULT_HTFP', 'VAULT_WSOL', 'AMM_CONFIG')},
                mint=k['MINT'], mintState=mint, wallets=wallets, tokens=tokens, market=pool,
                reserve=dict(address=k['RESERVE'], total=wallets['RESERVE'], technical=technical,
                             economic=wallets['RESERVE']-technical, topUp=max(0, 128*rate-technical)),
                volume=dict(commitment=COMMITMENT, idle=True, sequence=sequence, temporary=temp,
                            prefunded=(accounts[temp] or {}).get('lamports', 0)),
                inventory=dict(booked=booked, unbooked=custody-booked),
                lp=dict(mint=k['LP_MINT'], supply=lp_supply, creatorAccount=k['LP_ATA'], creatorBalance=lp,
                        escrowBalance=observed if aux['escrow'] in accounts else None), auxiliary=aux)


def position_keys(k):
    fee_key = 'DLWXe1SqM28ia1X6b3xRQvdi4vRHG9FFEwvKWrQc8n1Y'
    require(str(pda(LOCKER, b'lock_cp_authority_seed')[0]) == LOCK_AUTH, 'Locker authority')
    return dict(mint=fee_key, state=str(pda(LOCKER, b'locked_liquidity', key(fee_key))[0]),
                ata=str(pda(k['ATA'], key(k['INITIALIZER']), key(k['LEGACY_TOKEN']), key(fee_key))[0]))


def verify_position(accounts, report):
    """Check the recorded Devnet position and Fee Key in the same bank as the pool."""
    k = check.addresses()
    keys = position_keys(k)
    require(report['images']['LOCKER']['sha256'] ==
            '10ddd2110bd4c635952390703d654af755f0182069282bce421634d47ed97745', 'Locker image')
    mint = read(accounts[keys['mint']], k['LEGACY_TOKEN'], 82)
    require(mint[:4] == mint[46:50] == bytes(4) and mint[44:46] == bytes([0, 1]) and
            u64(mint, 36) == 1, 'Fee Key rights or supply')
    holding = token(accounts[keys['ata']], dict(k, FEE_KEY=keys['mint']), 'FEE_KEY', k['INITIALIZER'])
    require(holding['spendable'] == 1, 'Fee Key balance')
    state = read(accounts[keys['state']], LOCKER, 256)
    require(state[:8] == sha256(b'account:LockedCpLiquidityState').digest()[:8] and
            state[64:192] == key(k['POOL']) + key(keys['mint']) + key(k['INITIALIZER']) + key(k['LP_MINT']),
            'position binding')
    remaining, claimed = struct.unpack_from('<QQ', state, 8)
    require(remaining > 0 and remaining + claimed == 37416573867639 and
            remaining <= report['lp']['escrowBalance'], 'position accounting')
    return dict(**keys, owner=k['INITIALIZER'], balance=1, escrow=report['auxiliary']['escrow'],
                escrowAuthority=LOCK_AUTH, remainingLP=remaining, claimedLP=claimed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--offline', type=Path, help='verify an existing local capture without RPC')
    source.add_argument('--capture', type=Path, help='save a new verified snapshot outside Git')
    parser.add_argument('--position', action='store_true', help='also verify the recorded Fee Key and lock')
    options = parser.parse_args()
    extra = position_keys(check.addresses()).values() if options.position else ()
    snapshot = json.loads(options.offline.read_text()) if options.offline else capture(extra_addresses=extra)
    report = verify(snapshot)
    if options.position:
        report['position'] = verify_position(snapshot['accounts'], report)
    if options.capture:
        with options.capture.open('x') as out:
            json.dump(snapshot, out, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, struct.error) as error:
        sys.exit(f'Devnet readback failed: {error}')
