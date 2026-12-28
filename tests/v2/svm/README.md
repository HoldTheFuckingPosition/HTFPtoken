# Isolated Agave replay

This host-only tool executes one unsigned legacy transaction against an in-memory RPC snapshot per input line. It has no RPC client, key handling, signer or send path. The Python [adapter](../agave.py) carries returned changes forward. Keep the host toolchain separate from Anza platform-tools used to compile the on-chain artifacts.

From the repository root, with the locked dependencies already cached and a clean external build directory, run

```sh
export PATH="$HOME/.rustup/toolchains/1.97.1-x86_64-unknown-linux-gnu/bin:$PATH"
export RUSTC="$(command -v rustc)" NO_DNA=1 CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
export CARGO_TARGET_DIR="$(mktemp -d)"
cargo build --offline --locked --jobs 1 --manifest-path tests/v2/svm/Cargo.toml
runner="$CARGO_TARGET_DIR/debug/htfp-svm"
```

* Input is a JSON object with `tx` (base64, all signatures zero) and `accounts` (address to RPC base64 account or null). Include the Clock and Rent accounts. Provide all referenced executable accounts and their ProgramData for upgradeable programs. A program upgraded at the current slot becomes visible in the next slot.
* Output gives `error` (null on success), `cu`, `logs`, `fee` and changed `accounts`. Closed accounts become null. On execution failure the runner returns Agave's rollback accounts. An input or processing failure prefixed `runner:` lacks an execution result.
* Agave 4.2.0 uses a linear fork graph, all features enabled, the Alpenglow migration flag set, and the supplied Clock and Rent. Native System, BPF Loader, upgradeable Loader and Compute Budget entrypoints are registered locally. The SVM enforces CPI privileges, executes the supplied programs and validates loader upgrades. The runner honors compute budget instructions and models 5,000 lamports per signature plus priority fees.
* This fixture assumes a sanitized legacy message under a valid blockhash and skips signature verification. It does not model consensus, stake, blockhash expiry, durable nonces, precompiles, network delivery or the exact live feature activation set. Results are local evidence only.

Agave 4.2's upgradeable loader preserves ProgramData capacity, zeroes trailing bytes and computes rent on the preserved allocation. The [Devnet readback](../../../docs/HTFP-V2-READBACK.md) reports SIMD-0433 active on the newer network. Treat that resize and the corresponding refund as separate from the local loader measurement. Compare the candidate executable itself independently from any padding.
