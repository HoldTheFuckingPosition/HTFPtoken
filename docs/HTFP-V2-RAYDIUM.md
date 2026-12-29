# HTFP V2 conversion and Raydium compatibility

## Launch and established markets

The immutable Config and Volume commitments identify the launch. The typed
[release gate](../tools/htfp_launch_manifest/README.md#typed-release-build)
requires a 2500/500 ppm BothToken pool. Its release-only InitializeProcessing
checks the funded pool, exact opening time, zero-fee window, rates, owners
and initial vault balances. Devnet V2 retains its original E1216 → E1218
genesis and 2500/2500 ppm commitment. It needs no initialization or migration.

Once initialized, Process reads **current** rates for every operation. No
additional HTFP percentage ceiling applies. A very high valid rate may leave
only a few lamports of SOL. An exact settlement can still be a poor trade.
The [operator](../tools/tax_bot/README.md#plan-directly-from-solana-rpc)
can wait. Someone must submit a transaction and a compatible, open CPMM must
execute it. HTFP uses no Raydium website, REST API, indexer or quote service.

## Account validation and arithmetic

* Authenticate the pinned executable and 236-byte AmmConfig key, program
  owner, discriminator, bool layout, index and canonical PDA bump. The PDA
  seed uses the big-endian index decoded from a little-endian u16. The
  original configuration hash stays in the commitment. A digest over the
  actual bytes checks for mutation **within** the CPI only. Across calls,
  creation price, creation switch, fee recipients, collection splits and
  unused padding do not price a sale. CreatorFeeShare is a separate
  [collection override](https://docs.raydium.io/products/cpmm/fees).
* The pinned 637-byte pool must reference the original creator, authority,
  config, LP mint, ordered mints, vaults, token programs and observation.
  Check authority bump, decimals, enabled BothToken input fees, swap bit,
  open time and activated HTFP tax. The 4075-byte observation must have
  the correct key, owner, type, bool, bounded index and pool link. History,
  observation cadence and the pool's recent epoch marker may advance.
  The input to D48 and pricing excludes all six fee liabilities. Native
  surplus outside the recorded wSOL amount cannot increase the quote.
* For booked Q divisible by eight, burn 3Q/8 and sell F = 5Q/8 gross.
  Require F ≤ floor(X/100) **before** withholding, where X and Y are
  effective HTFP and wSOL. I = F − ceil(8F/100). For trade, creator,
  protocol and fund rates t, c, p, f in ppm require t+c < 1000000 and
  p+f ≤ 1000000. These are the [CPMM rate domains](https://github.com/raydium-io/raydium-cp-swap/blob/3d69122790e97cd6aff24e8ba95940793773f58c/programs/cp-swap/src/instructions/admin/update_config.rs#L40-L70).
  Compute fee = ceil(I × (t+c)/1000000). The creator portion is
  floor(fee × c/(t+c)), or zero when both are zero. The trade portion is
  the remainder. Protocol and fund take their separately floored portions
  of trade. With Z = I − fee, require floor(Z × Y/(X+Z)) > 0.
* The [exact-input swap](https://docs.raydium.io/products/cpmm/instructions)
  uses that quote as its minimum. Require the exact credit after CPI.
  Check all six liabilities individually even when the total fee and price
  stay unchanged. Preserve all pool bytes except the three input liability
  deltas and internal epoch. Recheck observation structure, mint, supply,
  custody, withheld balances, vaults, LP counter, SOL backing and rent.
  The only HTFP signer in the swap is the tax PDA. Pool, observation,
  custody, temporary wSOL and the two vaults are writable. The reserve,
  rent payer, settlement signer, HTFP records and LP position stay outside.
  No return-data amount is trusted.
* [Process and Finalize](HTFP-V2-INTERFACE.md) form one atomic transaction.
  The settlement PDA closes temporary wSOL to the reserve, which refunds
  only the advance and restores any prefunding. The nonce and idle guards
  prevent reuse. A failed operation rolls back apart from network fees.
  An earlier finalized Recover stays booked. Recover, reserve payments,
  TopUp and Redeem have no live swap dependency.

## Reproduction and limits

The [curve description](https://docs.raydium.io/products/cpmm/math),
[pinned implementation](https://github.com/raydium-io/raydium-cp-swap/blob/3d69122790e97cd6aff24e8ba95940793773f58c/programs/cp-swap/src/curve/calculator.rs#L92-L142)
and [rounding helpers](https://github.com/raydium-io/raydium-cp-swap/blob/3d69122790e97cd6aff24e8ba95940793773f58c/programs/cp-swap/src/curve/fees.rs)
were checked against execution of the captured Devnet image. This comparison
does not authenticate the upstream build. Executable changes need provenance
review. A configuration update alone does not require a new HTFP image.

At the captured Devnet bank, direct CPMM and the new processor settled
18 of 21 paired cases. The [previous revision](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/1fedf9c198b9b5dba3af06f89fa956dff20152de)
settled four. Paused swaps and zero output failed atomically. Both rates
zero failed in the external CPMM's split path (6006). HTFP can price that
case without division by zero and would still require exact positive
settlement from any compatible implementation. The captured image could
settle a synthetic 950000 ppm total at just 269 lamports. The
[isolated launch test](../tests/release/README.md) covers a 2500/500
genesis and subsequent changes on the same release ELF.
