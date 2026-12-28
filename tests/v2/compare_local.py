"""PR1 and candidate on the same captured 2,500/500 test market. No signatures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "production_volume"))
from test_local_process import load_fixture

BASE = "cb4af1cd9983872691a74c4eb11e03ce6967ac9f8c044a55b1fed730968f56bc"
LOCAL = "6c88a158033c4acbafba8e29d7c7f244a6927d517e3f2c26a3d644594c878fa3"


def run(root, elf, expected):
    assert sha256(elf.read_bytes()).hexdigest() == expected
    quantity = 8_000_000_000_008
    with TemporaryDirectory() as work:
        fixture, retained = load_fixture(root, Path(work), elf)
        cases = []
        for flags in range(4):
            f = fixture()
            f.set_inventory(quantity + 23)
            config = bytearray(f.raw("amm_config"))
            if flags & 1:
                config[36:44] = bytes([255]) * 8
            if flags & 2:
                config[9] = 1
            f.change_data("amm_config", bytes(config))
            if expected == BASE and flags:
                f.refusal([quantity], 7025)
                continue
            market = f.reserves()
            q = retained.quote(quantity // 8 * 5, 1, market["x1"], market["x0"])
            metrics = f.success([q], [quantity])
            assert f.raw("amm_config") == bytes(config)
            cases.append(dict(flags=flags, **metrics, deltas=dict(
                burn=quantity // 8 * 3, gross=q["gross"], withholding=q["htfp_withheld_in"],
                spendable=q["pool_input"], lamports=q["curve_out"], protocol=q["protocol"],
                fund=q["fund"], creator=q["creator"], remaining=retained.amount(f.raw("inventory"), 12))))
        return cases


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("fixture-root", "baseline", "candidate"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    base = run(args.fixture_root.resolve(), args.baseline.resolve(), BASE)
    result = run(args.fixture_root.resolve(), args.candidate.resolve(), LOCAL)
    assert all(r["deltas"] == base[0]["deltas"] for r in result)
    print(json.dumps(dict(baseline=base, historical_config_refusals=3, candidate=result), indent=2))
