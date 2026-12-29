"""Offline integer, packet, discovery and public-execution boundary checks."""
from base64 import b64encode
from pathlib import Path
from struct import pack, pack_into
import unittest
from unittest.mock import patch

from solders.pubkey import Pubkey

from tools.tax_bot import __main__ as cli
from tools.tax_bot.local import system_account
from tools.tax_bot.planner import (FEE, PK, R, VOLUME, Policy, discover, packet, plan,
                                   process, quote, recover, temporary)


def row(buf, owner=None):
    return dict(space=len(buf), owner=owner or R['TOKEN2022'], executable=False,
                data=[b64encode(buf).decode(), 'base64'], lamports=900_000)


def token(fee, ordinary=0, extra=b''):
    buf = bytearray(166)
    buf[:32] = bytes(PK(R['MINT']))
    pack_into('<Q', buf, 64, ordinary)
    buf[108], buf[165] = 1, 2
    return row(buf + extra + pack('<HHQ', 2, 8, fee))


def model(vault_fee=4_281_633_943_557, booked=3, mint_fee=0):
    """Planner inputs only. No executable image or assertion of a public bank."""
    mint = bytearray((Path(__file__).parents[1]/'production_volume/fixtures/mint-e1216.bin').read_bytes())
    pack_into('<Q', mint, 234, mint_fee)
    inv = b'HTFPINV1\x01\0\xfe\0' + pack('<Q', booked)
    vol = b'HTFPVOL2\x02\0\xfc' + VOLUME + bytes(16) + pack('<Q', 1) + bytes(22)
    cfg, pool = bytearray(236), bytearray(637)
    for at, amount in zip((12, 20, 28, 108), (2500, 120000, 40000, 2500)):
        pack_into('<Q', cfg, at, amount)
    pool[390] = 1
    for at, amount in zip((341, 349, 357, 365, 397, 405),
                          (30, 42371637105, 10, 14123879035, 250, 353096975877)):
        pack_into('<Q', pool, at, amount)
    return {R['POOL']: row(pool, R['AMM']), R['AMM_CONFIG']: row(cfg, R['AMM']),
            R['INVENTORY']: row(inv, R['PROGRAM']), R['VOLUME']: row(vol, R['PROGRAM']),
            R['RESERVE_STORAGE']: row(bytes(9)+pack('<Q', 650240), R['PROGRAM']),
            R['RESERVE']: system_account(100645841),
            R['MINT']: row(mint), R['CUSTODY']: token(0, booked),
            R['VAULT_HTFP']: token(vault_fee, 3499270830304461763),
            R['VAULT_WSOL']: row(bytes(64)+pack('<Q', 400083933), R['LEGACY_TOKEN']),
            R['CLOCK']: row(pack('<5Q', 0, 0, 1245, 0, 1)), R['RENT']: row(pack('<QdB', 2575, 1., 50))}


class OperatorTests(unittest.TestCase):
    def setUp(self):
        self.payer = str(Pubkey.new_unique())

    def test_december_integer_fixture(self):
        result = plan(model(), self.payer)
        self.assertEqual(result['decision'], 'defer')
        self.assertEqual(result['market']['x'], 3499270420711969746)
        self.assertEqual(result['market']['y'], 400083643)
        lot = result['lot']
        self.assertEqual([lot[k] for k in ('quantity', 'burn', 'gross_sale', 'credit')],
                         [4281633943560, 1605612728835, 2676021214725, 280])
        self.assertEqual(result['operator_expense'], 10000)
        self.assertEqual(result['refundable_advance'], 754475)
        self.assertEqual(result['gross_required'], 764475)
        self.assertEqual(plan(model(), self.payer, Policy(280, False))['decision'], 'process')
        self.assertEqual(plan(model(), self.payer, Policy(281, False))['decision'], 'defer')

    def test_mint_only_and_unbooked(self):
        rows = model(0, 0, 10**16)
        rows[R['CUSTODY']] = token(7, 42)
        result = plan(rows, self.payer)
        self.assertEqual(result['batch'], [])
        self.assertEqual(result['inventory']['unbooked'], 42)
        self.assertEqual(result['recover'], 10**16+7)
        self.assertEqual(result['lot']['quantity'], 10**16)

    def test_reject_unsupported_sources_and_exclude_custody(self):
        a, b = [str(Pubkey.new_unique()) for _ in range(2)]
        rows = {R['CUSTODY']: token(900), R['MINT']: token(200),
                a: token(8, extra=pack('<HH', 7, 0)), b: token(7, extra=pack('<HH', 17, 0))}
        allowed, excluded = discover(rows)
        self.assertEqual(allowed, {a: 8})
        self.assertIn(b, excluded)
        for keys in [[a,a], [R['CUSTODY']], [R['RESERVE']]]:
            with self.assertRaises(ValueError):
                recover(keys)

    def test_packet_budget_and_priority(self):
        rows = model(0)
        keys = [str(Pubkey.new_unique()) for _ in range(40)]
        rows.update({k:token((i+1)*10**12) for i,k in enumerate(keys)})
        result = plan(rows, self.payer)
        chosen = result['batch']
        self.assertEqual(chosen, keys[::-1][:24])
        self.assertLessEqual(result['packet_bytes'][0], 1232)
        self.assertGreater(len(bytes(packet(self.payer, [recover(keys[:25])]))), 1232)
        self.assertEqual(plan(rows, self.payer, Policy(batch=3))['batch'], keys[::-1][:3])
        self.assertEqual(len(recover(keys[:32]).accounts), 38)
        with self.assertRaises(ValueError):
            recover(keys[:33])
        with self.assertRaises(ValueError):
            Policy(batch=33)

    def test_single_packet_when_recovery_adds_too_little(self):
        result = plan(model(10**12, 10**16), self.payer)
        self.assertEqual(result['decision'], 'process')
        self.assertEqual(result['operator_expense'], FEE)
        self.assertEqual(result['recover'], 0)
        self.assertEqual(result['lot']['quantity'], 10**16)

    def test_no_positive_output(self):
        for amount in (0, 1, 7, 8, 100):
            result = plan(model(0, amount), self.payer, Policy(cover_fees=False))
            self.assertEqual(result['reason'], 'no positive settlement')

    def test_d48_rounding(self):
        for x in (499, 500, 999, 1000, 100_000_199, 10**18):
            lot = quote(10**18, x, 10**8)
            self.assertLessEqual(lot['gross_sale'], x//100)
            self.assertGreater(lot['gross_sale']+5, x//100)
            self.assertEqual(lot['quantity'], lot['burn']+lot['gross_sale'])
            self.assertEqual(lot['tax'], (lot['gross_sale']*8+99)//100)

    def test_prefunding_is_separate(self):
        rows = model()
        rows[temporary(1)] = system_account(730000)
        result = plan(rows, self.payer)
        self.assertEqual(result['refundable_advance'], 24475)
        self.assertEqual(result['lot']['credit'], 280)

    def test_process_nonce_and_atomic_tail(self):
        instructions = process(self.payer, 75, 800)
        self.assertEqual([bytes(i.data) for i in instructions],
                         [b'HTFP\x01\x03'+pack('<Q', 800), b'HTFP\x01\x05'+pack('<Q', 76)])
        self.assertEqual(str(instructions[0].accounts[7].pubkey), temporary(75))
        self.assertEqual(len(packet(self.payer, instructions).message.instructions), 3)

    def test_missing_market(self):
        rows = model()
        del rows[R['POOL']]
        self.assertEqual(plan(rows, self.payer)['reason'], 'pool absent')

    def test_live_discovery_read_only_and_deduplicated(self):
        k = str(Pubkey.new_unique())
        def rpc(method, args):
            if method == 'getGenesisHash':
                return cli.check.GENESIS
            self.assertEqual(method, 'getProgramAccounts')
            self.assertEqual(args[0], R['TOKEN2022'])
            self.assertEqual(args[1]['filters'][0]['memcmp']['bytes'], R['MINT'])
            return {'context': {'slot': 888888888}, 'value': [{'pubkey': k, 'account': token(9)}]*2}
        with patch.object(cli.check, 'rpc', rpc), patch.object(cli.current, 'capture') as capture:
            cli.live([k, k])
            capture.assert_called_once_with(888888888, {k})

    def test_index_failure_is_explicit(self):
        with patch.object(cli.check, 'rpc', side_effect=[cli.check.GENESIS, ValueError('index unavailable')]), \
             patch.object(cli.current, 'capture'):
            _, scope = cli.live([])
            self.assertIn('warning', scope)


if __name__ == '__main__':
    unittest.main()
