# HTFP Devnet processor

## Processor bindings · 2026-12-29

The default build denies profile admission. Each row selects one genesis
and one market. D48 profiles use BothToken and Volume V2. The table shows launch rates. Each sale prices the current authenticated market.

| Target and Cargo feature | Mint and genesis → activation | CPMM pool and trade/creator ppm |
| --- | --- | --- |
| [Typed release](../../tools/htfp_launch_manifest/README.md#typed-release-build), `release-profile` | Validated signer mint, E → E+2 | Derived pool, 2,500/500 at launch. Checked-in inputs are synthetic only. |
| Isolated Devnet V2, `production-volume-policy` | `CEBdMYWyxAQDA7DsntZbqunriZW2TarGyLL4rnZvYYah` E1216 → E1218 | `9DVKa2Sd8kSrhaVLwzXowgQ5JNAeooxcDrqS8XqV8Zuf` 2,500/2,500 |
| Local D48 fixture only, `local-test-market` | `7kmK5pDzV99ZrJjJhokmdA6VWYAyouNSLqxi5SViMqRp` E1208 → E1210 | `2A4LexAC1cwFbkyhPfpBGgfwPbeW4Ktx9N1h2qsRqko4` 2,500/500 |
| Historical Devnet V1 policy, `devnet-tax-processor` | `7kmK5pDzV99ZrJjJhokmdA6VWYAyouNSLqxi5SViMqRp` E1208 → E1210 | `CHAETgvJoVDMmVY9Urzzhh8CuJxm7Z14QsKdindepPUN` 2,500/2,500 with Volume V1 |

The [isolated Devnet profile](../../docs/HTFP-V2-DEVNET-VALIDATION.md)
uses cluster genesis `EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG`.
Its [initialized state](../../docs/HTFP-V2-DEVNET-E1216-RECEIPTS.md)
must be preserved. The [local fixture](../../tests/production_volume/README.md)
combines retained genesis and external market inputs in an offline runtime.
It has no deployable Mainnet genesis. See the [V2 interface](../../docs/HTFP-V2-INTERFACE.md)
and [Raydium compatibility review](../../docs/HTFP-V2-RAYDIUM.md).

The correction keeps a native SOL credit to the pool's Legacy Token wSOL
vault separate from its recorded token amount. Pool quotes continue to use
the recorded token balance. The processor verifies the exact token movement
and unchanged unrelated native surplus after the swap.

The [Devnet V1 ABI and profile](../../config/devnet-processor/) apply only
to the historical deployment. Processing burns 3/8 of the recovered gross
tax, sells 5/8 gross through the pinned pool, and settles the resulting
native SOL to the fixed reserve. Volume, storage reimbursement and the
transaction fence retain their existing checks.

## Build and host tests

Use [Solana platform-tools v1.54](https://github.com/anza-xyz/platform-tools/releases/tag/v1.54)
on Linux x86-64 with Rust 1.89.0-dev, Cargo 1.89.0 (`d96b80636`) and LLVM
20.1.7. The released Linux archive SHA-256 is
`fcc41631c7f77561bf5412218bf297501dccf0305ea280f338f0ace2aab9f31e`.
From the repository root, set `HTFP_PLATFORM_TOOLS` to the extracted
directory containing `rust/bin` and `llvm/bin`. Prepare the Cargo cache
from the checked-in lockfile first. If dependencies are missing, use the
pinned toolchain to fetch them with
`cargo fetch --locked --manifest-path programs/htfp-devnet-processor/Cargo.toml`.

```sh
platform=${HTFP_PLATFORM_TOOLS:?Set HTFP_PLATFORM_TOOLS to the v1.54 platform-tools directory}
export PATH="$platform/rust/bin:$platform/llvm/bin:$PATH"
export RUSTC="$platform/rust/bin/rustc" RUSTDOC="$platform/rust/bin/rustdoc"
export NO_DNA=1 CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
CARGO_TARGET_DIR="$(mktemp -d)" bash tests/production_volume/test_build_profiles.sh

# Candidate, isolated Devnet V2. Keep the two build directories separate.
export CARGO_TARGET_DIR="$(mktemp -d)"
export HTFP_PRODUCTION_POLICY_PROFILE="$PWD/programs/htfp-devnet-processor/profiles/isolated-devnet-v2-2500-2500.rs"
cargo build --offline --locked --jobs 1 --no-default-features \
  --features production-volume-policy --manifest-path programs/htfp-devnet-processor/Cargo.toml \
  --release --target sbpfv3-solana-solana
llvm-objcopy --strip-all "$CARGO_TARGET_DIR/sbpfv3-solana-solana/release/htfp_devnet_processor.so" \
  "$CARGO_TARGET_DIR/htfp-v2-devnet.so"
wc -c "$CARGO_TARGET_DIR/htfp-v2-devnet.so"
sha256sum "$CARGO_TARGET_DIR/htfp-v2-devnet.so"
```

Use the [V2 qualification report](../../docs/HTFP-V2-QUALIFICATION.md)
to check Devnet loader compatibility and the exact binary digest.
The [typed offline release](../../tools/htfp_launch_manifest/README.md#typed-release-build) uses the same sbpfv3 target as Devnet V2.
The older local 2,500/500 fixture uses the historical `sbpf-solana-solana` target for
comparison with PR #1. Follow the [local D48 commands](../../tests/production_volume/README.md).
Never use its binary on Devnet. Historical V2 checksums and commands belong
to the [original revisions](../../docs/HTFP-SOURCE-HISTORY.md).

## Reproduce the historical Devnet V1 installation

Use the same toolchain environment and a clean source archive of the exact V1 revision.

```sh
v1=$(mktemp -d)
git archive 06889d981984e8e0e219928f3e0ba55e5d89030f | tar -xf - -C "$v1"
cd "$v1"
unset HTFP_PRODUCTION_POLICY_PROFILE
export CARGO_TARGET_DIR="$v1/target"
mkdir -p "$CARGO_TARGET_DIR/artifacts"
cargo build --offline --locked --jobs 1 --no-default-features \
  --features devnet-tax-processor --manifest-path programs/htfp-devnet-processor/Cargo.toml \
  --release --target sbpf-solana-solana
llvm-objcopy --strip-all \
  "$CARGO_TARGET_DIR/sbpf-solana-solana/release/htfp_devnet_processor.so" \
  "$CARGO_TARGET_DIR/artifacts/htfp-devnet-processor.so"
wc -c "$CARGO_TARGET_DIR/artifacts/htfp-devnet-processor.so"
sha256sum "$CARGO_TARGET_DIR/artifacts/htfp-devnet-processor.so"
cargo test --offline --locked --jobs 1 --no-default-features \
  --features devnet-tax-processor --manifest-path programs/htfp-devnet-processor/Cargo.toml \
  --lib --target x86_64-unknown-linux-gnu
cargo test --offline --locked --jobs 1 --no-default-features \
  --manifest-path programs/htfp-devnet-processor/Cargo.toml --lib --target x86_64-unknown-linux-gnu
```

The qualified stripped ELF is **237,888 bytes** with SHA-256
`24a69877a349f365cec15c840b8b924779a0f9ec6621248b4f0aa2db93f3150d`.
The Cargo.lock SHA-256 is
`ccc1b2ee6bcef788786d371a6c3367fcc1cda389a4f14bdd4aeb71c5293de0fb`.
The source and profile were introduced on the public branch in
[`06889d9`](https://github.com/HoldTheFuckingPosition/HTFPtoken/commit/06889d981984e8e0e219928f3e0ba55e5d89030f).
A clean public checkout reproduced the installed ELF byte for byte and
passed seven enabled and two default-feature host checks. The
[finalized receipt](../../evidence/devnet_processor_upgrade/FOLLOWUP_2026-11-19.public.json)
identifies the installed cluster, program and ProgramData.

The [external-wSOL regression](../../tests/devnet_processor_upgrade/README.md)
uses a separately retained, digest-bound LiteSVM fixture. The build and both
host test commands above need only public source, the toolchain and locked
dependencies.
