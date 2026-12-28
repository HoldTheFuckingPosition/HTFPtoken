#!/usr/bin/env bash
# From the repository root with the pinned platform-tools v1.54 on PATH.
set -euo pipefail
export NO_DNA=1 CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$(mktemp -d)}"
processor=programs/htfp-devnet-processor
devnet="$PWD/$processor/profiles/isolated-devnet-v2-2500-2500.rs"
fixture="$PWD/tests/production_volume/fixtures/test-market-profile.rs"
sha256sum --check <<'DIGESTS'
8979a612c351539e4ced5d19d156086b7ee2bb38cebcaeb65abb00c977a3c9fd  programs/htfp-devnet-processor/src/devnet_profile.rs
c0a26a148e50f23832949cb71856bdbe7ba1d6ff65129ee3b17eca451e2605dd  programs/htfp-devnet-processor/profiles/legacy-devnet-genesis.rs
62fd3474093bf2796a393f256711ca5395d221875525a70efb682ca709656c99  programs/htfp-devnet-processor/profiles/isolated-devnet-v2-2500-2500.rs
9b02a742992787656ea704993b33f027d0e36215e6aef26e85a179044d2d162e  tests/production_volume/fixtures/test-market-profile.rs
c3f03168f7159c023df93c7ed50641a857ed94fa135f40761ab3909235cc7bbd  tests/production_volume/fixtures/mint-e1208.bin
efb2a36b761b618fd22683f5683e71e001d753f79d1379c46c3b2bebc4eb6b09  tests/production_volume/fixtures/mint-e1216.bin
DIGESTS

run_host() {
    local package=$1
    shift
    cargo test --offline --locked --jobs 1 --no-default-features --lib \
        --target x86_64-unknown-linux-gnu --manifest-path "$package/Cargo.toml" "$@"
}
expect_rejection() {
    local features=$1 message=$2 output
    if output=$(run_host "$processor" --features "$features" 2>&1) ||
       ! grep -Fq "$message" <<<"$output"; then
        printf '%s\n' "$output" >&2
        echo "Missing expected build refusal for $features" >&2
        exit 1
    fi
    echo "Refusal confirmed for $features ($message)"
}

unset HTFP_PRODUCTION_POLICY_PROFILE
run_host programs/htfp-testnet
run_host programs/htfp-testnet --features testnet-metadata
run_host "$processor"
run_host "$processor" --features devnet-metadata
run_host "$processor" --features devnet-tax-processor
expect_rejection production-volume-policy 'HTFP_PRODUCTION_POLICY_PROFILE` not defined'
expect_rejection local-test-market,devnet-tax-processor 'Select either the installed Devnet profile'
export HTFP_PRODUCTION_POLICY_PROFILE="$devnet"
run_host "$processor" --features production-volume-policy
expect_rejection local-test-market 'HTFP market profile mismatch'
export HTFP_PRODUCTION_POLICY_PROFILE="$fixture"
run_host "$processor" --features local-test-market
expect_rejection production-volume-policy 'HTFP market profile mismatch'
