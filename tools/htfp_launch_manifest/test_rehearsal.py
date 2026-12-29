"""Deterministic policy and signed Token-2022 bank checks without external images."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from . import rehearsal as r


class LocalLaunchTests(unittest.TestCase):
    def setUp(self):
        fixture = json.loads(Path(__file__).with_name("EXAMPLE.json").read_bytes())
        self.program = r.Pubkey.from_string(fixture["identity"]["program_id"])
        self.bank = r.Bank()
        self.k = r.derive(self.program, self.bank.mint)

    def test_derived_bindings_are_mint_scoped(self):
        other = r.derive(self.program, r.Bank().mint)
        self.assertEqual(self.k["reserve"], other["reserve"])
        for role in ("pool", "vault0", "vault1", "htfp-tax-authority", "htfp-volume", "htfp-reserve-storage"):
            self.assertNotEqual(self.k[role], other[role])
        for mint in (r.WSOL, r.Pubkey.default()):
            with self.assertRaisesRegex(ValueError, "token 0"):
                r.derive(self.program, mint)

    def test_sealed_mint_and_withholding_at_the_exact_epoch_boundary(self):
        b = self.bank
        mint = b.issue(self.k["htfp-tax-authority"])
        fields = r.compare_bindings(self.program, b.mint, mint)
        self.assertIn("E1216/E1218", fields["devnet_incompatible"])
        self.assertEqual(fields["fixed_seeds_in_both_profiles"], {
            "MINT": "htfp-devnet1-mint-v1", "GENESIS_HOLDING": "htfp-devnet1-holding-v1",
        })
        self.assertEqual(b.holding, r.ata(b.owner, b.mint, r.TOKEN))
        self.assertEqual(r.fee_schedule(mint), [(4, r.MAX, 0), (6, r.MAX, 800)])
        _, pointer, metadata = r.mint_fields(mint)
        self.assertEqual(pointer, bytes(32) + bytes(b.mint))
        self.assertEqual(metadata, pointer + r.METADATA)
        self.assertEqual(b.calls[-1]["status"], "REFUSED")
        self.assertEqual(r.u64(mint, 36), 10**19)
        bound = r.opening_bound(b, self.k)
        self.assertEqual((bound["maximum_pre_activation_clock_s"], bound["minimum_open_time_s"]),
                         ("194", "195"))
        who = b.associated(r.Keypair().pubkey(), b.mint, r.TOKEN)
        b.clock(191, 125)
        b.send("last zero slot", [b.zero_transfer(who, 100)])
        b.clock(192, 126)
        b.send("missed zero window", [b.zero_transfer(who, 100)], refusal="Custom(32)")
        self.assertEqual((r.u64(b.data(who)), r.u64(b.data(who), -8)), (100, 0))
        pay = r.ix(r.TOKEN, r.pack("<BBQBQ", 26, 1, 100, 7, 8),
                   [b.holding, b.mint, who, b.owner], [b.holding, who], [b.owner])
        b.send("first active slot", [pay])
        self.assertEqual((r.u64(b.data(who)), r.u64(b.data(who), -8)), (192, 8))

    def test_d48_uses_all_liabilities_and_full_gross(self):
        lot = r.d48(51_934, (200, 300, 500))
        self.assertEqual(lot, dict(effective=50934, maximum_gross=509,
                                  largest_q=808, burn=303, gross_sale=505))
        with self.assertRaisesRegex(ValueError, "effective reserve"):
            r.d48(1, (0, 0, 1))

    def test_unknown_market_bytes_fail_before_loading_programs(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "chain-config.bin").write_bytes(bytes(236))
            with self.assertRaisesRegex(ValueError, "unreviewed fixture"):
                r.attach_market(self.bank, self.k, folder)


if __name__ == "__main__":
    unittest.main()
