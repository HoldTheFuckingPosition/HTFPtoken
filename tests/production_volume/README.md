# Local production volume-policy candidate

D48 fixes the on-chain limit at `F <= floor(X / 100)`. Each `Process` reads
the authenticated official pool, its HTFP vault's spendable amount and all
three fee liabilities. It compares the gross sale `F = 5 × (Q/8)` before
native transfer tax. Q is caller-selected and subject to the existing
positive, multiple-of-eight and booked-inventory checks. The ceiling
measures token volume. Spot-price movement, average execution price and
slippage from a prior quote are distinct measures. The bot can select
smaller lots and its own intervals. Other callers may proceed immediately.

## Build selection and independent captures

Both D48 builds use the `production-volume-policy` implementation. The
`local-test-market` feature selects its local-only 2,500/500 ppm binding.
The isolated Devnet V2 build enables `production-volume-policy` alone for
2,500/2,500 ppm. The [build table](../../programs/htfp-devnet-processor/README.md)
lists the exact targets. The compile-time profile input must match the bundled
market file byte for byte. The legacy `devnet-tax-processor` feature conflicts
with either D48 selection.

From the root with platform-tools v1.54 on PATH, run
`CARGO_TARGET_DIR="$(mktemp -d)" bash tests/production_volume/test_build_profiles.sh`.
It verifies the binding and fixture digests, runs the legacy, V2, metadata,
default and [Testnet](../testnet_profile/README.md) host tests, and requires
the missing, conflicting and crossed profile builds to fail.

The following fixtures contain the decoded data only of two non-executable,
459-byte Token-2022 Devnet mint accounts. The test compares each build with
both captured mints and uses separate synthetic post-burn and withheld amounts
for ongoing-state coverage. Both capture digests are pinned in the script.

* **mint-e1208.bin** comes from the retained legacy launch recovery RPC
  `03555-getMultipleAccounts.response.body` at finalized slot 521,999,407,
  `result.value[3].data[0]`. Request SHA-256
  `36a401c202c94910b267dbfa5475ed5a3fcb05f5c59a70ac1dfbcf41d7542994`,
  response SHA-256
  `0813351a254ce2de302f9462b14c9ae9a7a3f878026352c7adc890f212b9abc0`.
  These bytes also match the original PR #1 metadata test literal.
* **mint-e1216.bin** comes from the isolated [schedule and revoke receipt](../../docs/HTFP-V2-DEVNET-E1216-RECEIPTS.md)
  at slot 525,612,956. The post-accounts observation at slot 525,612,965
  records the isolated mint's `data[0]` in
  `03-schedule-and-revoke-native-economic-authorities/post-accounts.json`,
  SHA-256 `eadca26b198235cb9ae80c7d3aadbf524c3b919394bd70fff35cc08cda20ef53`.

## State and wire compatibility

Process, InitializeProcessing and Finalize retain their tags, account
order and instruction lengths. The Volume PDA seeds and 89-byte layout
remain. Both D48 bindings use `HTFP_TAX_PRD_V02`, schema 2, each with
its own original commitment. Its quota-specific preimage bytes 1096 through 1127 are zero.
The fixture retains both initial-vault fields as binding data.

The account uses `HTFPVOL2` and version 2. Bytes 43 through 58, formerly
credit and last-refill time, are reserved zero bytes. The old version,
nonzero reserved bytes and wrong commitments are refused. The existing
Devnet V2 account stays initialized. No conversion of legacy Devnet state
is provided. Events keep their former lengths and
use zero for the retired quota words. V2 clients must use
the selected profile commitment and treat those positions as reserved.

The sequence, per-call temporary PDA and terminal top-level Finalize
remain active. Two calls may share one Finalize with the initial
call's nonce and distinct sequence-based temporary accounts. Each
call obtains the reserves after earlier operations in the same
transaction. Any failure rolls back the whole transaction. Verify
exact rent, native tax, custody, burn and reserve deltas on the
selected release.

## Reproduce the focused local evidence

Use the locked crate and platform-tools v1.54 from the
[Devnet build guide](../../programs/htfp-devnet-processor/README.md).
Supply the retained November 19 2,500/500 fixture root separately.
The fixture generator verifies its source and binding digests. The
runtime test verifies the existing fixture loader, source state and
CPI images before use. The only new state assumptions are isolated
synthetic inventory and reserve balances that make the exact limits
observable. Runtime transaction signatures are zero bytes, with
signature checks and duplicate-signature history disabled. The
program's replay and settlement checks still execute as native code.

```sh
fixture=${HTFP_RETAINED_CPMM_FIXTURE:?Set the November 19 retained fixture root}
build_dir=$(mktemp -d)
export HTFP_PRODUCTION_POLICY_PROFILE="$build_dir/profile.rs"
export CARGO_TARGET_DIR="$build_dir/target"
python3 -B tests/production_volume/prepare_profile.py \
  --fixture-root "$fixture" --output "$HTFP_PRODUCTION_POLICY_PROFILE"
cargo test --locked --offline --jobs 1 --no-default-features --features local-test-market \
  --manifest-path programs/htfp-devnet-processor/Cargo.toml --lib --target x86_64-unknown-linux-gnu
cargo build --locked --offline --jobs 1 --no-default-features --features local-test-market \
  --manifest-path programs/htfp-devnet-processor/Cargo.toml --release --target sbpf-solana-solana
llvm-objcopy --strip-all "$CARGO_TARGET_DIR/sbpf-solana-solana/release/htfp_devnet_processor.so" \
  "$build_dir/local-production-policy.so"
python3 -B tests/production_volume/test_local_process.py \
  --fixture-root "$fixture" --candidate "$build_dir/local-production-policy.so"
```

The local runtime uses the same pinned Solders 0.26.0 build as the
[previous fixture](../devnet_processor_upgrade/README.md).
