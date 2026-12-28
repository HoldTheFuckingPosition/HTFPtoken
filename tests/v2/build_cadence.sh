#!/usr/bin/env bash
# Isolated fixture. Reuse the program's unmodified lock and compiler settings.
set -euo pipefail
out=${1:?Fresh absolute fixture output directory}
mkdir -p "$out/src"
cp programs/htfp-devnet-processor/Cargo.{toml,lock} "$out/"
cp tests/v2/cadence.rs "$out/src/lib.rs"
export CARGO_TARGET_DIR="$out/target" NO_DNA=1 CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
cargo build --offline --locked --jobs 1 --no-default-features --manifest-path "$out/Cargo.toml" \
    --release --target sbpf-solana-solana
llvm-objcopy --strip-all "$out/target/sbpf-solana-solana/release/htfp_devnet_processor.so" "$out/cadence-test-only.so"
