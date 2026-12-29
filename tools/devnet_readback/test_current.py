"""Offline tests. Synthetic account bytes exercise the reviewed Devnet layouts."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from tools.devnet_readback import current as c

K = c.check.addresses()
U64 = struct.Struct('<Q')
CREATOR = c.key(K['INITIALIZER'])
VAULTS = {'VAULT_WSOL': dict(spendable=400083933), 'VAULT_HTFP': dict(spendable=3499270830304461763)}


def row(data, owner=None, funds=1):
    return dict(data=[b64encode(data).decode(), 'base64'], space=len(data),
                lamports=funds, owner=owner or K['AMM'], executable=False)


def pool_rows():
    fee_owner = c.key('DRay33UmULQCeawH3dVpJfN3uqLj6Qtq4ymSRx2pAgGK')
    config = (bytes.fromhex('daf42168cbcb2b6ffd010000') + struct.pack('<QQQQ', 2500, 120000, 40000, 9)
              + fee_owner*2 + U64.pack(2500) + bytes(120))
    pool = bytearray(637)
    pool[:8] = bytes.fromhex('f7ede3f5d7c3de46')
    for i, n in enumerate(['AMM_CONFIG', 'INITIALIZER', 'VAULT_WSOL', 'VAULT_HTFP', 'LP_MINT', 'WSOL_MINT',
                           'MINT', 'LEGACY_TOKEN', 'TOKEN2022', 'OBSERVATION']):
        pool[8+i*32:40+i*32] = c.key(K[n])
    pool[328:333] = bytes([255, 0, 9, 9, 7])
    pool[390] = 1
    for at, amount in [(341, 30), (349, 42371637105), (357, 10), (365, 14123879035),
                       (397, 250), (405, 353096975877)]:
        U64.pack_into(pool, at, amount)
    observation = bytes.fromhex('7aaec5358109a584016300') + c.key(K['POOL']) + bytes(4032)
    return dict(AMM_CONFIG=row(config), POOL=row(pool), OBSERVATION=row(observation), CREATOR_SHARE=None)


class CurrentTests(unittest.TestCase):
    def test_read_only_capture(self):
        def fake(method, args):
            if method == 'getGenesisHash':
                return c.check.GENESIS
            self.assertEqual(args[1]['commitment'], 'finalized')
            volume = row(bytes(59) + U64.pack(25) + bytes(22), K['PROGRAM'])
            if method == 'getAccountInfo':
                self.assertEqual(args[0], K['VOLUME'])
                return dict(context=dict(slot=c.MIN_SLOT), value=volume)
            self.assertEqual(method, 'getMultipleAccounts')
            self.assertIn(c.temporary(K, 25), args[0])
            self.assertEqual(len(args[0]), len(set(args[0])))
            return dict(context=dict(slot=c.MIN_SLOT), value=[volume if x == K['VOLUME'] else None for x in args[0]])
        with patch.object(c.check, 'rpc', side_effect=fake):
            extras = [str(c.pda(K['PROGRAM'], bytes([i]))[0]) for i in range(45)]
            snapshot = c.capture(extra_addresses=extras+extras)
            self.assertTrue(set(extras).issubset(snapshot['accounts']))
            tax = c.capture(for_tax=True)['accounts']
            for name in ('INITIALIZER', 'CREATOR_SHARE', 'source', 'LP_ATA', 'WSOL_ATA', 'deployment-payer'):
                self.assertNotIn(K[name], tax)
            self.assertNotIn(c.LOCKER, tax)
            for name in ('AMM', 'AMM_CONFIG', 'GENESIS_HOLDING', 'VAULT_HTFP', 'PROGRAM_DATA'):
                self.assertIn(K[name], tax)
            self.assertIn(c.auxiliary(K)['creatorHTFP'], tax)
            with self.assertRaisesRegex(ValueError, 'too many'):
                c.capture(extra_addresses=[str(c.pda(K['PROGRAM'], bytes([i]))[0]) for i in range(101)])

    def test_wrong_cluster_or_roles(self):
        with patch.object(c.check, 'rpc', return_value='wrong') as rpc:
            with self.assertRaises(ValueError):
                c.capture()
            rpc.assert_called_once_with('getGenesisHash', [])
        with self.assertRaises(ValueError):
            c.verify(dict(genesis=c.check.GENESIS, roles={**K, 'LP_ATA': K['GENESIS_HOLDING']}))

    def test_native_mint_fields(self):
        path = Path(__file__).resolve().parents[2]/'tests/production_volume/fixtures/mint-e1216.bin'
        mint = bytearray(path.read_bytes())
        U64.pack_into(mint, 36, 9998967887745423327)
        U64.pack_into(mint, 234, 91)
        got = c.mint_fields(mint, K)
        self.assertEqual((got['withheld'], got['activationEpoch'], got['bps']), (91, 1218, 800))
        for at in (0, 44, 46, 170, 202, 260, 268, 276, 300, 410):
            bad = mint.copy()
            bad[at] ^= 1
            with self.assertRaises(ValueError):
                c.mint_fields(bad, K)

    def test_creator_math_and_liabilities(self):
        market = c.market(pool_rows(), K, VAULTS, 1)
        self.assertEqual((market['WSOL']['effective'], market['HTFP']['effective']), (400083643, 3499270420711969746))
        self.assertEqual(market['WSOL']['creatorClaim']['net'], 250)
        self.assertEqual(market['HTFP']['creatorClaim'],
                         dict(gross=353096975877, protocol=0, withheld=28247758071, net=324849217806))
        for name, at in [('AMM_CONFIG', 0), ('AMM_CONFIG', 8), ('AMM_CONFIG', 9), ('AMM_CONFIG', 10),
                         ('AMM_CONFIG', 15), ('AMM_CONFIG', 23), ('AMM_CONFIG', 31), ('AMM_CONFIG', 111),
                         ('AMM_CONFIG', 119), ('POOL', 40), ('POOL', 72), ('POOL', 232), ('POOL', 389),
                         ('POOL', 390), ('OBSERVATION', 9), ('OBSERVATION', 11)]:
            rows = pool_rows()
            data = bytearray(c.raw(rows[name]))
            data[at] ^= 255
            rows[name] = row(data)
            with self.assertRaises(ValueError):
                c.market(rows, K, VAULTS, 1)
        for name in ('POOL', 'OBSERVATION', 'AMM_CONFIG'):
            rows = pool_rows()
            rows[name]['owner'] = K['SYSTEM']
            with self.assertRaises(ValueError):
                c.market(rows, K, VAULTS, 1)
        with self.assertRaises(ValueError):
            c.market(pool_rows(), dict(K, AMM_CONFIG=K['POOL']), VAULTS, 1)

    def test_collection_fields_and_history_do_not_price_the_swap(self):
        rows = pool_rows()
        swap = c.market(rows, K, VAULTS, 1, collections=False)
        cfg = bytearray(c.raw(rows['AMM_CONFIG']))
        cfg[9] = 0
        cfg[36:108] = bytes([255])*72
        U64.pack_into(cfg, 116, 50_000)
        cfg[124:] = bytes([199])*112
        rows['AMM_CONFIG'] = row(cfg)
        for role, at in (('POOL', 381), ('OBSERVATION', 43)):
            data = bytearray(c.raw(rows[role]))
            U64.pack_into(data, at, 99)
            rows[role] = row(data)
        self.assertEqual(c.market(rows, K, VAULTS, 1, collections=False), swap)
        self.assertEqual(c.market(rows, K, VAULTS, 1)['creatorProtocolPpm'], 50_000)
        for t, f in [(2600, 100000), (0, 40000), (949500, 30000)]:
            U64.pack_into(cfg, 12, t)
            U64.pack_into(cfg, 28, f)
            rows['AMM_CONFIG'] = row(cfg)
            market = c.market(rows, K, VAULTS, 1)
            self.assertEqual((market['tradePpm'], market['fundPpm']), (t, f))

    def test_artifact_provenance(self):
        image = dict(slot=c.UPGRADE_SLOT, authority=K['deployment-payer'],
                     size=c.PROGRAM_SIZE, sha256=c.PROGRAM_SHA)
        with patch.object(c, 'program_image', return_value=image):
            self.assertEqual(c.trusted_program({}, K), image)
        for field in image:
            with patch.object(c, 'program_image', return_value=dict(image, **{field: None})):
                with self.assertRaisesRegex(ValueError, 'provenance'):
                    c.trusted_program({}, K)

    def test_creator_override(self):
        config = c.key(K['AMM_CONFIG'])
        _, bump = c.pda(K['AMM'], b'creator_fee_share', CREATOR, config)
        share = (sha256(b'account:CreatorFeeShare').digest()[:8] + bytes([bump]) +
                 CREATOR + config + U64.pack(200000) + bytes(64))
        self.assertEqual(c.share_rate(row(share), bytes(236), K), 200000)
        rows = pool_rows()
        swap = c.market(rows, K, VAULTS, 1, collections=False)
        rows['CREATOR_SHARE'] = row(share)
        self.assertEqual(c.market(rows, K, VAULTS, 1, collections=False), swap)
        self.assertEqual(c.market(rows, K, VAULTS, 1)['creatorProtocolPpm'], 200000)
        self.assertEqual(c.creator_quote(99, 200000, 800), dict(gross=99, protocol=19, withheld=7, net=73))
        with self.assertRaises(ValueError):
            c.share_rate(row(share, K['SYSTEM']), bytes(236), K)
        with self.assertRaises(ValueError):
            c.creator_quote(1, 1000001, 800)

    def test_position_requires_the_recorded_fee_key_owner_and_escrow(self):
        keys = c.position_keys(K)
        self.assertEqual(keys['state'], 'DLiZFQuvxbroGpGZUxMRcJxq6s7QcMz9EoToMvxUBSNV')
        self.assertEqual(keys['ata'], 'ALjujGvHqHKWbvYtRQR9BjoGGyX9gwGeUVSmzicirATx')
        remaining = 37416563016139
        state = (sha256(b'account:LockedCpLiquidityState').digest()[:8] +
                 struct.pack('<QQ', remaining, 10851500) + bytes(40) +
                 c.key(K['POOL']) + c.key(keys['mint']) + CREATOR + c.key(K['LP_MINT']) + bytes(64))
        mint = bytes(36) + U64.pack(1) + bytes([0, 1]) + bytes(36)
        ata = c.key(keys['mint']) + CREATOR + U64.pack(1) + bytes(36) + bytes([1]) + bytes(56)
        report = dict(images={'LOCKER': dict(sha256='10ddd2110bd4c635952390703d654af755f0182069282bce421634d47ed97745')},
                      auxiliary=c.auxiliary(K), lp=dict(escrowBalance=remaining))
        accounts = {keys['mint']: row(mint, K['LEGACY_TOKEN']), keys['ata']: row(ata, K['LEGACY_TOKEN']),
                    keys['state']: row(state, c.LOCKER)}
        self.assertEqual(c.verify_position(accounts, report)['remainingLP'], remaining)
        for name, offset in [('state', 64), ('state', 8), ('mint', 0), ('mint', 36), ('ata', 32), ('ata', 64)]:
            data = bytearray(c.raw(accounts[keys[name]]))
            data[offset] ^= 1
            changed = row(data, accounts[keys[name]]['owner'])
            with self.assertRaises(ValueError):
                c.verify_position({**accounts, keys[name]: changed}, report)
        report['lp']['escrowBalance'] -= 1
        with self.assertRaises(ValueError):
            c.verify_position(accounts, report)

    def test_lp_and_native_backing(self):
        token = bytearray(165)
        token[:64] = c.key(K['LP_MINT']) + CREATOR
        token[108] = 1
        self.assertEqual(c.token(row(token, K['LEGACY_TOKEN']), K, 'LP_MINT', K['INITIALIZER'])['spendable'], 0)
        with self.assertRaises(ValueError):
            c.token(row(token, K['LEGACY_TOKEN']), K, 'LP_MINT', c.LOCK_AUTH)
        token[:32] = c.key(K['WSOL_MINT'])
        token[109] = 1
        U64.pack_into(token, 64, 124)
        U64.pack_into(token, 113, 754475)
        result = c.token(row(token, K['LEGACY_TOKEN'], 754600), K, 'WSOL_MINT', K['INITIALIZER'])
        self.assertEqual(result['nativeSurplus'], 1)
        with self.assertRaises(ValueError):
            c.token(row(token, K['LEGACY_TOKEN'], 754598), K, 'WSOL_MINT', K['INITIALIZER'])
