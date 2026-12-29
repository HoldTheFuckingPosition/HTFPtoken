"""Offline integer, packet, discovery and public-execution boundary checks."""
from base64 import b64encode
from pathlib import Path
from struct import pack, pack_into
import unittest
from unittest.mock import patch

from solders.pubkey import Pubkey

from tools.devnet_readback.test_current import pool_rows
from tools.tax_bot import __main__ as cli
from tools.tax_bot.local import system_account
from tools.tax_bot.planner import (FEE, PK, R, VOLUME, Policy, discover, packet, plan,
                                   process, quote, raw, recover, temporary)

INITIAL = dict(trade=2500, creator=2500, protocol=120000, fund=40000)


def row(buf, owner=None):
    return dict(space=len(buf), owner=owner or R['TOKEN2022'], executable=False,
                data=[b64encode(buf).decode(), 'base64'], lamports=900_000)


def token(fee, ordinary=0, extra=b'', authority='INITIALIZER'):
    buf = bytearray(166)
    buf[:32] = bytes(PK(R['MINT']))
    buf[32:64] = bytes(PK(R[authority]))
    pack_into('<Q', buf, 64, ordinary)
    buf[108], buf[165] = 1, 2
    return row(buf + extra + pack('<HHQ', 2, 8, fee))


def model(vault_fee=4_281_633_943_557, booked=3, mint_fee=0):
    """Planner inputs only. No executable image or assertion of a public bank."""
    mint = bytearray((Path(__file__).parents[1]/'production_volume/fixtures/mint-e1216.bin').read_bytes())
    pack_into('<Q', mint, 234, mint_fee)
    inv = b'HTFPINV1\x01\0\xfe\0' + pack('<Q', booked)
    vol = b'HTFPVOL2\x02\0\xfc' + VOLUME + bytes(16) + pack('<Q', 1) + bytes(22)
    wsol = bytearray(165)
    wsol[:64] = bytes(PK(R['WSOL_MINT'])) + bytes(PK(R['AMM_AUTHORITY']))
    pack_into('<Q', wsol, 64, 400083933)
    wsol[108:110] = bytes([1, 1])
    pack_into('<Q', wsol, 113, 754475)
    return {**{R[k]: v for k, v in pool_rows().items()},
            R['INVENTORY']: row(inv, R['PROGRAM']), R['VOLUME']: row(vol, R['PROGRAM']),
            R['RESERVE_STORAGE']: row(bytes(9)+pack('<Q', 650240), R['PROGRAM']),
            R['RESERVE']: system_account(100645841),
            R['MINT']: row(mint), R['CUSTODY']: token(0, booked),
            R['VAULT_HTFP']: token(vault_fee, 3499270830304461763, authority='AMM_AUTHORITY'),
            R['VAULT_WSOL']: dict(row(wsol, R['LEGACY_TOKEN']), lamports=400083933+754475),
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
            lot = quote(10**18, x, 10**8, INITIAL)
            self.assertLessEqual(lot['gross_sale'], x//100)
            self.assertGreater(lot['gross_sale']+5, x//100)
            self.assertEqual(lot['quantity'], lot['burn']+lot['gross_sale'])
            self.assertEqual(lot['tax'], (lot['gross_sale']*8+99)//100)

    def test_exact_fee_split_and_extremes(self):
        x, y = 3498491094123957794, 400172766
        booked = 81994664742589
        initial = quote(booked, x, y, INITIAL)
        self.assertEqual((initial['credit'], initial['trade'], initial['creator']),
                         (5365, 117867330568, 117867330567))
        other = quote(booked, x, y, dict(INITIAL, trade=1000, creator=4000, fund=0, protocol=1_000_000))
        self.assertEqual(initial['credit'], other['credit'])
        self.assertEqual(other['creator'], (initial['trade']+initial['creator'])*4//5)
        self.assertEqual((other['protocol'], other['fund']), (other['trade'], 0))
        for t, c, credit in [(0, 0, 5392), (0, 5000, 5365), (5000, 0, 5365),
                             (949500, 500, 269), (999499, 500, 0)]:
            lot = quote(booked, x, y, dict(INITIAL, trade=t, creator=c))
            self.assertEqual(lot['credit'], credit)
            self.assertEqual((lot['trade'] == 0, lot['creator'] == 0), (t == 0, c == 0))
        for overrides in [dict(trade=-1), dict(creator=997500), dict(fund=880001), dict(protocol=2**64),
                          dict(trade=1.5)]:
            with self.assertRaises(ValueError):
                quote(booked, x, y, dict(INITIAL, **overrides))

    def test_requote_between_instructions_and_defer_known_refusal(self):
        rows = model()
        policy = Policy(cover_fees=False)
        initial = plan(rows, self.payer, policy)
        cfg = bytearray(raw(rows[R['AMM_CONFIG']]))
        for t, c in [(1000, 4000), (949500, 500), (0, 0), (2500, 2500)]:
            pack_into('<Q', cfg, 12, t)
            pack_into('<Q', cfg, 108, c)
            rows[R['AMM_CONFIG']] = row(cfg, R['AMM'])
            current = plan(rows, self.payer, policy)
            if t+c == 0:
                self.assertEqual(current['decision'], 'defer')
                self.assertIn('zero', current['reason'])
            else:
                self.assertEqual(current['decision'], 'process')
                if t == 1000:
                    self.assertEqual(current['lot']['credit'], initial['lot']['credit'])
                    self.assertNotEqual(current['lot']['creator'], initial['lot']['creator'])
                if t == 949500:
                    self.assertLess(current['lot']['credit'], initial['lot']['credit'])
        self.assertEqual(current, initial)

    def test_no_collection_dependency_and_vault_safety(self):
        rows = model()
        expected = plan(rows, self.payer)
        rows[R['CREATOR_SHARE']] = row(b'bad')
        self.assertEqual(plan(rows, self.payer), expected)
        for role, at in [('VAULT_HTFP', 0), ('VAULT_HTFP', 32), ('VAULT_WSOL', 0), ('VAULT_WSOL', 32)]:
            vault = bytearray(raw(rows[R[role]]))
            vault[at] ^= 1
            with self.assertRaises(ValueError):
                plan({**rows, R[role]: dict(rows[R[role]], data=[b64encode(vault).decode(), 'base64'])},
                     self.payer)
        rows[R['RESERVE']]['lamports'] = 2**64-1
        with self.assertRaisesRegex(ValueError, 'overflow'):
            plan(rows, self.payer)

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
            capture.assert_called_once_with(888888888, {k}, for_tax=True)

    def test_index_failure_is_explicit(self):
        with patch.object(cli.check, 'rpc', side_effect=[cli.check.GENESIS, ValueError('index unavailable')]), \
             patch.object(cli.current, 'capture'):
            _, scope = cli.live([])
            self.assertIn('warning', scope)


if __name__ == '__main__':
    unittest.main()
