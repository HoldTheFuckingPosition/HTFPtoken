# Devnet V2 current account reader

Run from the repository root with Python 3.12 and solders 0.29.0. Default
mode reads the public Solana Devnet endpoint at finalized commitment.
The command has no signer, transaction sender or alternative cluster option.

```sh
python3 -B -m tools.devnet_readback.current --position
out=$(mktemp -d)
python3 -B -m tools.devnet_readback.current --capture "$out/bank.json"
python3 -B -m tools.devnet_readback.current --offline "$out/bank.json"
python3 -B -m unittest tools.devnet_readback.test_current -v
```

A preliminary Volume read selects the next temporary PDA. The final read
includes that PDA and all other addresses in **one bank**. A sequence change
requires a new capture. Offline mode checks the bytes supplied by the caller.
It cannot attest to their origin or freshness. Keep raw captures outside Git.

The [reader](current.py) pins the reviewed HTFP deployment slot, size,
SHA-256 and authority. It verifies genesis, the release addresses
and PDA derivations, HTFP program and authority, pinned dependencies, mint
rights and schedule, custody, idle Volume, accounting, authorized pool and
its vaults. An executable change requires provenance review. For historical
captures use the reader at the [prior release](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/1fedf9c198b9b5dba3af06f89fa956dff20152de).
The historical `check.py` pins the earlier E1216 state.

For the established market, verify the AmmConfig owner, type, supported
size, PDA, index and bump. Current trade, creator, protocol and fund rates
are read from that account. Creation settings, recipient rotation,
collection splits and observation timing do not determine swap proceeds.
The [tax operator](../tax_bot/README.md#plan-directly-from-solana-rpc)
uses a narrower read without requiring founder wallets or LP and collection
accounts. Use this full reader for the separate collection and lock checks.

Amounts use raw units (seven decimals for HTFP, lamports for SOL and wSOL).
The effective reserves subtract each side's protocol, fund and creator
liabilities. The [creator quote](https://github.com/raydium-io/raydium-cp-swap/blob/4de13496fb3d80a69265cc9765f497f13a877908/programs/cp-swap/src/states/creator_fee_share.rs)
applies a creator override when present and reports withholding separately.
Creator receipts are independent of HTFP's SOL backing. The [tax planner](../tax_bot/)
can add candidate sources to the same bank. This reader alone covers the
named balances and does not enumerate every holder.

The [Devnet Locker addresses](https://github.com/raydium-io/raydium-sdk-V2/blob/50aba7c43ae9136e1dda3e71281c15f1a6d62555/src/common/programId.ts)
select an optional program image and the LP escrow ATA. An older snapshot
without that ATA reports a null escrow balance. Use `--position` for the
[recorded lock](../../docs/HTFP-V2-QUALIFICATION.md#devnet-lock-and-fee-receipts).
This adds the state PDA, Fee Key mint and owner ATA to the same bank, checks
the Locker image and reconciles remaining and collected LP. Supply and
escrow totals can also reflect other positions. This option requires
post-lock data captured with the flag. It gives no claim quote or release
authorization.
