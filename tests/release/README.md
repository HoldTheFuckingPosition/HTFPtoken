# Offline production-path integration test

Run [production_bank.py](production_bank.py) from the repository root with
Python 3.12 and solders 0.29.0. Supply the archived Devnet account capture
at slot 538213301 and the [synthetic release build](../../tools/htfp_launch_manifest/README.md).
The capture must contain the reviewed CPMM AmmConfig and program images for
CPMM, Locker, Token-2022, SPL Token and Metaplex. Their digests are checked.
Set `snapshot`, `elf` and `reproduced_sha256` to the input JSON, stripped
release-profile ELF and independently reproduced digest.

```sh
out=$(mktemp -d)
python3 -B -m tools.htfp_launch_manifest.release tools/htfp_launch_manifest/LOCAL_RELEASE.json > "$out/bindings.json"
python3 -B tests/release/production_bank.py --snapshot "$snapshot" \
  --elf "$elf" --sha256 "$reproduced_sha256" --bindings "$out/bindings.json" > "$out/bank.json"
```

The test runs a single LiteSVM instance with signature checks enabled.
It has no RPC transport. All actor keys are publicly reproducible test
fixtures. Never use these identities outside an isolated bank. The program
address and reserve follow D33. The synthetic timing model uses the
[conditional opening calculation](../../tools/htfp_launch_manifest/OPENING.md)
with 32-slot epochs and assumed finality. The VM stages an upgradeable
processor with the disposable founder as authority. A real loader
instruction makes the local program immutable. Token-2022 executes issuance,
scheduling and the terminal authority changes.

The test loads archived Devnet dependencies and changes the creator fee in
memory to exercise the 2500/500 launch. It checks guarded distribution,
net funding, launch refusals, locking before opening, both swap directions
and both fee claims. The same ELF and pool handle changed live rates,
including an unchanged total with different fee liabilities. Deliberate
account substitutions stay inside the VM. Failed instructions must have
the expected originating program, error and rollback. A successful lot
must reconcile all six liabilities, withholding, supply, custody, storage
refund, reserve credit and final idle sequence.

The final 3510-lamport payment models an external deposit. A synthetic
holder redeems while trading is paused. The reported technical balance
uses the VM's rent parameters. The run establishes local behavior only.
Production identities, metadata persistence, external binaries, timing,
final allocation rules and authority changes need independent verification.
