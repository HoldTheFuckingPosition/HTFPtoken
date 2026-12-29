# HTFP V2 instruction reference

Reviewed 2026-12-29 against [dispatch and token handlers](../programs/htfp-devnet-processor/src/lib.rs), [processing](../programs/htfp-devnet-processor/src/processing.rs), [mint admission](../programs/htfp-devnet-processor/src/metadata_mint.rs) and [technical reserve](../programs/htfp-devnet-processor/src/reserve_storage.rs). The existing Devnet V2 wire format is unchanged. The typed release extends tag 4 only. Their program, mint, market, fee and commitment bindings differ. [Release history and digests](HTFP-SOURCE-HISTORY.md) · [Swap checks](HTFP-V2-RAYDIUM.md)

The [V1 ABI](../config/devnet-processor/ABI.json), [field definitions](../config/devnet-processor/BINDING_FIELDS.json) and [profile](../config/devnet-processor/PROFILE.json) are historical proposals. In particular their volume accounting and the old Redeem account list are unsuitable for V2. The Testnet pilot has no Process.

## Encoding and account order

The six-byte header is ASCII `HTFP`, version byte `01`, then one tag byte. Lengths below include this header. Integers are unsigned little-endian, keys are 32 raw bytes. Amounts are HTFP base units, SOL values are lamports. No trailing data or extra accounts are accepted.

Accounts are listed from index 0. Unmarked accounts are read-only, `W` means writable and `S` means signer. These are minimum outer privileges. The instructions sysvar must be read-only. Signatures supplied internally by PDA seeds require no client key. Token22, Token, System and CPMM denote their respective executable programs. Record denotes the canonical 17-byte reserve storage account. An external transaction fee payer is still needed even on signerless instructions.

| Tag and instruction | Total bytes and payload | Ordered accounts |
| --- | --- | --- |
| 0 Initialize | 6, empty | Config W, Inventory W, mint, Custody W, tax authority, reserve W, genesis holding, fixed initializer WS, Token22, System, Record W |
| 1 Recover | 8, count N u16 | Config, Inventory W, mint W, Custody W, tax authority, Token22, then N sources W (0–32) |
| 2 Redeem | 56, amount u64, minimum u64, payee key, kind u8, count N u8 | Config, Inventory W, mint W, holder source W, reserve W, payee W, owner (S for kind 0), Token22, System, Record, then N members S |
| 3 Process | 14, booked quantity Q u64 | Config, Inventory W, Volume W, mint W, Custody W, tax authority, reserve W, temporary wSOL W, settlement authority, storage payer WS, Token22, Token, wSOL mint, System, instructions sysvar, CPMM, AmmConfig, CPMM authority, pool W, HTFP vault W, wSOL vault W, observation W |
| 4 InitializeProcessing | 6, empty | Config, Inventory W, Volume W, storage payer WS, System, then the release-only accounts below |
| 5 Finalize | 14, frame nonce u64 | Config, Inventory W, Volume W, instructions sysvar |
| 6 AssertBootstrapEpoch | 6, empty | None |
| 7 TopUp | 22, expected technical basis u64, exact gap u64 | Sponsor WS, reserve W, Record W, System |

Tags 0, 3, 4, 5 and 7 require pairwise distinct accounts. Storage payers and sponsor are zero-data System accounts. Only the fixed initializer can initialize. Tags 0 and 4 are fresh setup, **excluded from an in-place upgrade**. Tag 6 checks only the runtime Clock epoch against the build's bootstrap epoch.

For `release-profile` only, append CPMM, AmmConfig, pool, observation, HTFP vault and wSOL vault to tag 4 as read-only metas. The launch transaction runs the bootstrap guard, zero-fee witness, CPMM InitializeV2 and tag 4 together. The preceding initialization makes the new pool, observation and vaults writable at transaction scope. Tag 4 checks them before opening, with the original 35% HTFP deposit, committed wSOL deposit, no accrued liabilities, initial rates and exact opening timestamp. The Devnet V2 and older fixture profiles retain the five-account form.

Recover accepts distinct unprotected sources, including absent zero-lamport System accounts. It harvests native withheld fees and books the verified custody increase including any existing mint or custody withholding. A zero recovery can succeed. Direct spendable deposits stay outside booked inventory. Recover is excluded during a processing frame.

Redeem binds the encoded payee to account 5. Kind 0 requires the owner signature and N = 0. Kind 1 requires a native 355-byte multisig owned by Token22 or Token, with 1–11 distinct signing members meeting its threshold, subject to Token22 CPI acceptance. A delegate alone cannot authorize. The source must allow the burn through CPI. External payee aliases such as the holder are permitted subject to the same owner, signature and protected-role checks. With supply S before burn and economic reserve V, the payout is `floor(V × amount / S)`, positive and at least the signed minimum. Full redemption leaves only the technical basis. TopUp accepts exactly the positive live zero-data rent shortfall, increases the technical basis by the same amount and leaves V unchanged. Ordinary SOL deposits use System transfers.

Process requires 22 accounts. For positive Q divisible by eight and covered by inventory, the gross sale `5 × (Q / 8)` must fit `floor(effective HTFP reserve / 100)` before native withholding. The remaining `3 × (Q / 8)` burns atomically. The CPMM exact-input CPI carries the positive quote computed from current authenticated rates as its minimum. HTFP independently compares actual proceeds and every liability delta to that execution-bank calculation. D48 limits quantity only. A prior off-chain price has no guarantee.

The first Process binds the last top-level instruction to Finalize with nonce = initial sequence + 1. Subsequent calls reuse the nonce and consume fresh sequences. The temporary PDA uses `htfp-tmp-wsol`, mint and each call's **pre-call** u64 sequence. The settlement PDA closes to the reserve. The reserve refunds only the actual storage advance, restores any temporary prefunding, and retains the proceeds. Finalize clears the active frame. An idle Finalize with the next nonce succeeds without movement or event. Transaction failure rolls back state, while network fees are separate.

## Accounts and events

Under the selected program, use canonical bumps. Reserve uses `sol-vault` alone. Config, Inventory, tax authority, Custody, settlement authority, Volume and Record use the respective seeds `htfp-config`, `htfp-inventory`, `htfp-tax-authority`, `htfp-tax-custody`, `htfp-settle-auth`, `htfp-volume`, `htfp-reserve-storage` followed by the mint. Config is 175 bytes, Inventory 20, Custody 178. The 89-byte Volume stores `HTFPVOL2`, u16 version 2, bump, 32-byte processing commitment, 16 zero bytes, sequence u64, active u8, origin and cleanup u16, nonce u64 and nine zero bytes. Record holds `HTFPRNT1`, bump and technical basis u64.

Each HTFP binary event is a single `sol_log_data` slice. Its ten-byte prefix is ASCII `HTFPEVT1`, version byte `01`, and the instruction tag. Fields below follow the prefix in order. Keys and commitments are 32 bytes each. Other fields default to u64. Use the emitting program and transaction result when interpreting logs.

| Tag | Total bytes | Fields |
| --- | ---: | --- |
| 0 | 107 | Profile byte 5, genesis commitment, mint, reserve |
| 1 | 104 | Mint, Custody, recovered, inventory before, inventory after, N u16, absent count u16, present zero-withheld count u16 |
| 2 | 194 | Mint, source, authority, payee, amount, minimum, pre-burn supply, V, technical basis, payout, final supply |
| 3 | 362 | Mint, pool, temporary account, storage payer, reserve, processing commitment, prior sequence, new sequence, Q, burned, gross sale, native withholding, spendable input, effective HTFP reserve, SOL proceeds, temporary prefunding, 165-byte rent, actual advance, inventory before, inventory after, 40 reserved zero bytes, frame nonce |
| 4 | 130 | Mint, Volume, processing commitment, 16 reserved zero bytes, sequence |
| 5 | 90 | Mint, Volume, frame nonce, sequence, only when clearing an active frame |
| 6, 7 | — | No HTFP binary event |

## Custom errors

The same code can cover several failed checks. Runtime, sysvar and downstream CPI errors can also propagate. Identify their originating program before decoding a number.

| Code | Meaning | Code | Meaning |
| ---: | --- | ---: | --- |
| 7000 | Header, opcode, length, count or kind | 7016 | Genesis, mint economics, metadata bootstrap or epoch mismatch |
| 7001 | Identity, ownership or executable mismatch | 7017 | Occupied setup account |
| 7002 | Layout, data bounds or writable privilege | 7018 | Processing binding, PDA or commitment |
| 7003 | Duplicate or protected role | 7019 | Volume layout, owner, version or reserved data |
| 7004 | Unsupported extension, token state or CPI Guard | 7020 | Gross sale cap exceeded |
| 7005 | Missing signature, owner, threshold or payee mismatch | 7021 | Frame, nonce or guard conflict |
| 7006 | Invalid amount or unavailable quantity | 7022 | Instructions sysvar, terminal instruction or nonce |
| 7007 | Zero supply | 7023 | wSOL mint, native backing, temporary account or advance |
| 7008 | Zero payout or zero swap quote | 7024 | Temporary account failed to close |
| 7009 | Redemption below minimum | 7025 | Invalid market, effective reserve or swap eligibility |
| 7010 | Arithmetic failure | 7026 | Sequence exhausted |
| 7011 | Custody, inventory or withholding mismatch | 7027 | Technical record invalid |
| 7012 | Busy inventory guard | 7028 | Technical top-up required |
| 7013 | Failed CPI postcondition or settlement mismatch | 7029 | Reserve below recorded basis |
| 7014 | Invalid recovery source | 7030 | Stale, unnecessary or inexact top-up |
| 7015 | Profile or instruction disabled | 7031 | Insufficient sponsor balance |
