# Testnet host corpus

The Testnet program still uses its original test includes. These inputs expose
only public account fields, metadata, wire bytes and fixed expected outcomes.
These are parser and dispatch tests on the host. They establish no current
chain state or signing authority.

* The retained pre-implementation oracle `HOST_CORPUS.json` has SHA-256
  `7c77c5d8382ab1be963dec7be99cf5631243a8f97daf164f93dc6b98b6471754`.
  H001.bin is its 459-byte literal baseline. The mutations in host_cases.rs
  cover all 56 original cases. Their concatenation in case order must hash
  to `d097aed076d01b6f964ef5a8402fe625bcc1e2b218e947d76614fcc70efe79ee`,
  checked against the original H001–H056 files and adapter hashes.
* profile_cases.rs preserves V001–V013 and D001–D003 from the retained
  local adapter (original file SHA-256
  `d8cff2bc1c09e11f7b092ce59363b4d4e1286a76d02ed05aced9c91da991b95d`).
  Only the import guard and relative path to the oracle's 585-byte PREIMAGE.bin
  changed. V013 checks the independent preimage and digest.

With platform-tools v1.54 and the locked cache, run both modes from the repository root.

```sh
export NO_DNA=1 CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
export CARGO_TARGET_DIR="$(mktemp -d)"
cargo test --locked --offline --jobs 1 --no-default-features --lib \
  --target x86_64-unknown-linux-gnu --manifest-path programs/htfp-testnet/Cargo.toml
cargo test --locked --offline --jobs 1 --no-default-features --lib --features testnet-metadata \
  --target x86_64-unknown-linux-gnu --manifest-path programs/htfp-testnet/Cargo.toml
```
