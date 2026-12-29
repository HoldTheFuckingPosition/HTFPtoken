"""No RPC. Exercise the binary build gate separately from the documentary checker."""
from hashlib import sha256
import json
from pathlib import Path
from struct import pack_into, unpack_from
import subprocess
import sys
import tempfile
import unittest

from . import release as r
from tests.test_opening_bound import dossier


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.raw = r.LOCAL.read_bytes()
        self.doc = r.decode(self.raw)

    def rejected(self, doc, reason):
        with self.assertRaisesRegex((ValueError, r.checker.InputError), reason):
            r.generate(json.dumps(doc).encode())

    def test_exact_records_and_reproducibility(self):
        binary, report = r.generate(self.raw)
        self.assertEqual(r.generate(self.raw), (binary, report))
        self.assertEqual(len(binary), 1873)
        self.assertEqual(sha256(binary).hexdigest(),
                         "4be2c705fedd46855defefc9e97ccf7cfe8a219a61bbafbe9ef9bebdc0fa825f")
        genesis, market = binary[:559], binary[559:-32]
        self.assertEqual(sha256(genesis).digest(), market[18:50])
        self.assertEqual(sha256(market).digest(), binary[-32:])
        self.assertEqual(genesis[518:550], sha256(self.raw).digest())
        self.assertEqual(unpack_from("<BQ", genesis, 550), (1, 195))
        self.assertEqual(unpack_from("<QQQ", genesis, 404), (4, 4, 6))
        self.assertEqual(unpack_from("<QQ", market, 1080), (1, 100))
        self.assertEqual(unpack_from("<6Q", market, 1128),
                         (3_500_000_000_000_000_000, 400_000_000, 2500, 500, 120000, 40000))
        self.assertEqual(unpack_from("<H", market, 1184), (500,))
        self.assertEqual(report["roles"]["RESERVE"], r.RESERVE)
        self.assertEqual(report["roles"]["GENESIS_HOLDING"], "CyeJCdxSfBeU7hB29h4czFMBds1Kdyi5eH2ZhMWBBsJ2")

    def test_no_draft_pilot_or_mixed_target(self):
        with self.assertRaisesRegex(ValueError, "exact fields"):
            r.generate(r.LOCAL.with_name("EXAMPLE.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "mixed synthetic"):
            r.generate(self.raw, r.LOCAL_HASH)
        self.doc["mode"] = "PRODUCTION"
        self.rejected(self.doc, "network")
        self.doc.update(r.PRODUCTION)
        self.rejected(self.doc, "AmmConfig identity")
        local = r.decode(self.raw)
        with self.assertRaisesRegex(ValueError, "exact fields"):
            r.verify_production(self.doc, local, [])
        self.doc["evidence"] = {name: "d"*64 for name in r.EVIDENCE.split()}
        for address in (local["founder"], "4WKQg3Sm8bvHS8DBmxoiMMi4Fev4mJU6ZLwGSTg6jDna",
                        "9UPcnddkUWaD3ZB4zG4kkYE8J4iQeDRHxiwwsNCFvysz"):
            with self.assertRaisesRegex(ValueError, "test wallet"):
                r.verify_production(self.doc, local, [r.PK(address)])
        with self.assertRaises(r.checker.InputError):
            r.generate(b'{"mode":"SYNTHETIC_OFFLINE","mode":"PRODUCTION"}')
        with self.assertRaisesRegex(ValueError, "mixed synthetic"):
            r.generate(self.raw + b"\n")

    def test_launch_rate_and_config_authentication(self):
        for offset, fmt, value, reason in (
                (0, "B", 0, "identity"), (8, "B", 0, "identity"), (9, "B", 1, "availability"),
                (10, "H", 1, "identity"), (12, "Q", 2501, "rates"), (108, "Q", 2500, "rates"),
                (20, "Q", 960001, "rates"), (116, "Q", 1000001, "rates")):
            with self.subTest(offset=offset):
                data = bytearray.fromhex(self.doc["config_hex"])
                pack_into("<" + fmt, data, offset, value)
                self.rejected(dict(self.doc, config_hex=data.hex()), reason)
        self.rejected(dict(self.doc, fee_mode="OnlyToken0"), "rates")

    def test_metadata_ledger_and_terminal_profile(self):
        self.rejected(dict(self.doc, reserve=self.doc["founder"]), "D33")
        self.rejected(dict(self.doc, activation_epoch="7"), "schedule")
        self.rejected(dict(self.doc, activation_epoch=6), "type")
        self.rejected(dict(self.doc, team=self.doc["marketing"]), "wallet alias")
        self.rejected(dict(self.doc, mint=r.RESERVE), "invalid signer")
        for key, value in [("uri", ""), ("content_sha256", "9" * 64), ("content_utf8", "{}")]:
            self.rejected(dict(self.doc, metadata={**self.doc["metadata"], key: value}), "metadata")
        funds = self.doc["funding"]
        self.rejected(dict(self.doc, funding=dict(funds, pool_lamports="1")), "80/20")
        funds["participants"][0]["raw"] = "1"
        self.rejected(self.doc, "pro rata")

    def test_cargo_gate_rejects_modified_bytes(self):
        binary, _ = r.generate(self.raw)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checked.bin"
            cmd = [sys.executable, "-B", "-m", "tools.htfp_launch_manifest.release",
                   str(r.LOCAL), "--check", str(path), "--binary-stdout"]
            path.write_bytes(binary)
            self.assertEqual(subprocess.check_output(cmd), binary)
            path.write_bytes(bytes([binary[0] ^ 1]) + binary[1:])
            result = subprocess.run(cmd, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
            self.assertIn(b"binding does not match", result.stderr)

    def test_opening_must_match_the_compiled_tuple(self):
        _, info = r.generate(self.raw)
        schedule = dossier()
        mint = info["roles"]["MINT"]
        schedule["fee_schedule_receipt"]["mint"] = mint
        schedule["mint"]["address"] = mint
        identity = b"".join(bytes(r.PK(info["roles"][k])) for k in ("AMM", "POOL", "MINT"))
        schedule.update(market_identity_sha256=sha256(identity).hexdigest(), genesis_hash=self.doc["genesis"],
                        proposed_open_time_s="195", funding_observation=dict(slot="130", unix_timestamp_s="110"))
        self.assertEqual(r.verify_opening(schedule, info)["first_activation_slot"], "192")
        with self.assertRaisesRegex(ValueError, "OPEN_TIME_OUTSIDE"):
            r.verify_opening(dict(schedule, proposed_open_time_s="194"), info)
        for key, value in (("proposed_open_time_s", "196"), ("market_identity_sha256", "d" * 64),
                           ("funding_observation", None)):
            with self.assertRaisesRegex(ValueError, "differs from release"):
                r.verify_opening({**schedule, key: value}, info)
