# HTFP V2 qualification and Devnet receipts

## Dynamic fees on Devnet V2

On 29 December 2026 UTC, the [existing program](https://explorer.solana.com/address/EhBgdnHGhqpis7RruUvfo65yYFMTwsQE2i2K7ZrL1Svt?cluster=devnet)
was upgraded in place. The [Devnet build](../programs/htfp-devnet-processor/README.md#build-and-host-tests)
reproduced the exact 216752 bytes after the 45-byte ProgramData header,
SHA-256 `18a4421b688859c77e2a9407e05f67f545c3bfe91cbd01e12c412f1dba2e95a7`.
The mint, original commitments, authorities, pool, escrow of 37416563016139
LP units and single Fee Key were preserved. The previous records below
describe earlier images and balances.

All 251 transactions were simulated, finalized and reconciled. The table
shows both ends of the 247 writes and every other transaction. Fees are
in lamports.

| Devnet transaction | Finalized slot | Fee |
| --- | ---: | ---: |
| [Create buffer](https://explorer.solana.com/tx/2FMKuGDTYWjNCaY7poZXF4T6pYVCNMFw1LbMifbrua7YLoR8ja75KZ8ZDvNfm4TKqRqVR14LEXqSs3yM16TAJSu4?cluster=devnet) | 538237520 | 5000 |
| [First write](https://explorer.solana.com/tx/3hRWZTjo1evVMSF3qGaBbjkzApFP1UehENj9gAGGLJWKxzSX5ZrNmbVRLJuMDUwWDXix5WS8urTWTBevC3jep5Vt?cluster=devnet) | 538237528 | 10000 |
| [Last write](https://explorer.solana.com/tx/ZashKFkTxHQhLkyTNRrfNoHCDBkVGVSbCacwy9iHFNivezX3SZNmB3XaXVp2H37soZQGf2A5efJUF9Px8ibBdwk?cluster=devnet) | 538240288 | 10000 |
| [Upgrade](https://explorer.solana.com/tx/4ipHSZJ4QZ63ihGch8c27GCHVDNV99dyHZcrsaBiKb8r4J93ZiybMv6WM1C14aFUdsrc65nTRmv5JVWvNBAWfM4f?cluster=devnet) | 538240542 | 10000 |
| [Recover](https://explorer.solana.com/tx/3tsDUMLgf2tXkAD4ATXhyicbyWQR9brSFm72AXTwkX38APwD8cHboh3cakaJux5z79ZsPVkaaaj8jYAKKypBe2YJ?cluster=devnet) | 538240573 | 5000 |
| [Process and Finalize](https://explorer.solana.com/tx/2MfJaXxoCuPjGDuP29UkNkMRzpk8hfumFH3Fo1FxEu9dEqBFCp1UV6RuqY5pCbJyEAkgxanHnvXZuWAVQUGkZsau?cluster=devnet) | 538240598 | 5000 |

The [external payer](https://explorer.solana.com/address/4WKQg3Sm8bvHS8DBmxoiMMi4Fev4mJU6ZLwGSTg6jDna?cluster=devnet)
advanced 558561275 for the [buffer](https://explorer.solana.com/address/CqrMMU1eccPaUpKoFApQddcyxDSgvu5NwqG36p76b3iy?cluster=devnet).
The loader closed it and returned 577925275 to that same payer, including
19364000 released by the smaller ProgramData. No extension was needed.
Temporary wSOL rent of 754475 was restored in the settlement transaction.
Fees totaled 2495000. The payer went from 76243950877 to 76260819877.

Recover booked 81994664742586 raw units from three sources on top of
three units already booked. At 2500/2500 ppm, the next transaction burned
30747999278469 and sold 51246665464115 gross, below the D48 limit of
34984910941239577. The pool received 47146932226985 spendable after
4099733237130 native withholding. Minimum, output and reserve credit
all equaled 5365 lamports. The two verification calls cost the external
payer 10000 lamports. The reserve moved from 100645841 to 100651206,
including the unchanged technical basis of 650240. Volume returned idle
at sequence 2 with five units booked in custody. The temporary account
closed. Check the [reader](../tools/devnet_readback/README.md) for
later state and the [read-only operator](../tools/tax_bot/README.md)
for current rates.

The separate [typed release build](../tools/htfp_launch_manifest/README.md#typed-release-build)
produced 225632 bytes, SHA-256
`262e4d0567caa927f73d144edffa6e089232d0710c51809418dccab610e5ae23`.
The [isolated launch](../tests/release/README.md) exercised 51 signed
transactions, including 20 expected refusals. It used synthetic bindings,
a 2500/500 launch and subsequent live rate changes in one VM. Real
network bindings, funded allocations, wallet and metadata checks, opening
margin and independent review remain open. No production launch is approved.

## Devnet lock and fee receipts

On 29 December 2026 UTC, the existing **2500/2500 ppm BothToken** pool was
already open. The [official Devnet Locker](https://docs.raydium.io/reference/program-addresses)
received the full original LP position. Each transaction passed simulation
and finalized in the order shown. Amounts are raw HTFP or LP units and
wSOL lamports. HTFP credits are net of 8% withholding rounded up.

| Devnet transaction | Finalized slot | Result |
| --- | ---: | --- |
| [Creator claim](https://explorer.solana.com/tx/3fAmtESrK9y7b7yF6Xb11k9y6nhBCQN84Nuo3Y7XHYeZDqAt35uDuq6X4RH3f7J4Z4mHmvgLNNvxKyamKVKvK1at?cluster=devnet) | 538205059 | 353096975877 HTFP gross, 28247758071 withheld, 324849217806 net and 250 wSOL |
| [Burn & Earn lock](https://explorer.solana.com/tx/4ijXKntSPsX9a9uuTZjjGoc1zYRan75Jrb2PSJojVd3Z8yuzsw3MpqAChfFup9t3BNAZ34PPmDpQFbhdfkSsWHSN?cluster=devnet) | 538205079 | 37416573867639 LP to escrow, creator LP balance zero, one Fee Key |
| [Buy](https://explorer.solana.com/tx/4YeX8xfUqdRFqbxuVb4FJxmcrXb2a9YQADfpGFzENHkzp92eeU99yj8FzKuFVqfwoYw1D3Mv9saNSHWWGGgzMBL4?cluster=devnet) | 538205095 | 100000 existing wSOL for 800441547614046 net HTFP |
| [Sell](https://explorer.solana.com/tx/3434KAzyXLZD5msVxJ9cuJqn458WNn7e4hRiTd5tWY3Pfkk7CWrpJAWnW4Ggs7Y8gGNzE3ZFMZ6cqA6Zyvj6MGmA?cluster=devnet) | 538205112 | 100000000000000 gross HTFP for 10471 wSOL |
| [Fee Key claim](https://explorer.solana.com/tx/5qaF7NJGFxefjx2uVU3NwWrJkVYyLdHgytWsatZfesdjXG9jyiVfiFX3prBFzE6kSA853yeTNm8Co2235fqYLDkk?cluster=devnet) | 538205128 | 1014627561901 HTFP gross, 81170204953 withheld, 933457356948 net and 116 wSOL |

The [creator fee](https://docs.raydium.io/products/cpmm/fees) had no share
override and a zero protocol split. Both claims credited the founder
`8CSrB86ydGTHuDPiRwY7RWEeXoCQiHATaM8J2raLXgwT`. New creator fees from the
two swaps remained unclaimed. The HTFP SOL reserve stayed at 100645841
lamports including its 650240 technical basis. No public tax cycle ran.

The [Fee Key](https://explorer.solana.com/address/DLWXe1SqM28ia1X6b3xRQvdi4vRHG9FFEwvKWrQc8n1Y?cluster=devnet)
has supply one and no mint or freeze authority. The founder holds the key.
The [Locker position](https://explorer.solana.com/address/DLiZFQuvxbroGpGZUxMRcJxq6s7QcMz9EoToMvxUBSNV?cluster=devnet)
records 10851500 LP collected in the post-lock fee claim. The mint supply
and [escrow](https://explorer.solana.com/address/3W7Q2XVfFbmmry2GDCk5guncyvpCsRrKt6KNxXbFc8mW?cluster=devnet)
both fell by that amount to 37416563016139. The pool counter includes
another 100 virtual units. Read back the position with
[`--position`](../tools/devnet_readback/README.md).

The [tax operator](../tools/tax_bot/README.md) plans read-only by default.
At slot 538205176 it deferred a projected 5365 lamports of backing against
10000 lamports of estimated fees. Execution is confined to local banks.
The [offline 2500/500 rehearsal](../tools/htfp_launch_manifest/README.md#local-launch-rehearsal)
leaves pre-opening Locker acceptance and production qualification open.

## Finalized Devnet execution

**CONFIRMED · 28 December 2026 UTC.** The existing E1216 program was upgraded in place.
The [reviewed source](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/b1c67fbf164283346219183e83e49580ae66c974)
reproduced the exact 224272-byte sBPF v3 executable using the
[public build instructions](../programs/htfp-devnet-processor/README.md).
The finalized ProgramData SHA-256 after its 45-byte header is
`db1c1038f538340d399d2c713fdc122ceb341dc52aa88a72a69502199ccd7657`. The upgrade retained the authority, mint, pool, reserve,
LP position, original Volume commitment and idle sequence zero.

All 257 installation transactions finalized from slot 537851862 through
537855983. The [Buffer history](https://explorer.solana.com/address/9rXnU9eKhB8KvevABd8t9paa8z5Tbqbtuuye76qa7jNV?cluster=devnet)
covers creation, 254 writes of 880 bytes, the last 752 bytes and Upgrade.
The full Buffer matched the public build. The exact upgrade simulation and
finalized balances agreed. Six subsequent transactions each passed live simulation
and finalized in order. The table links the installation endpoints and all six tests.

| Transaction | Finalized slot | Fee in lamports |
| --- | ---: | ---: |
| [Create and initialize Buffer](https://explorer.solana.com/tx/dpnBqNQzpGTNv3XUR8Wb2PaYAhJJRyR76A5JaPB8p4eZ2iv353PBxrXUegR9847e4uVuvx4zPnofzTvQWP9KFZ3?cluster=devnet) | 537851862 | 5000 |
| [First write](https://explorer.solana.com/tx/K8442JAVPrUD2NonM9LC8M5Tr9ZQPrK8q5ayG2Aq7EwBb7P6tRcPBFhJQmU5DLDiVrExrreNdfisVeYAu8NJdK8?cluster=devnet) | 537851875 | 10000 |
| [Last write](https://explorer.solana.com/tx/2ARfhXHoff4bTUdy4jBTknY265vkAns6t6tRS4QZZ5xNnwFYoVwJSisc21F4RcHc5QujJ1tXBCQd9XDk6bTCVWtJ?cluster=devnet) | 537855845 | 10000 |
| [Upgrade](https://explorer.solana.com/tx/5zLCVncpPQUK4zeqa92xZh1TD6iU9bWNTJU3hP3Ckg8MoHVV8s4MhTe6htVJuSN82GPGkomgHEBtcTucMRR4XPh3?cluster=devnet) | 537855983 | 10000 |
| [Taxed transfer](https://explorer.solana.com/tx/3piWwBYCUUt5HzgCrSaYzd93V34mxyP6ydeZKzZ3i8711SWecNwaKxA5vPDUueZNGRT8xu9q7VrmhVHZoPk4qbrH?cluster=devnet) | 537855999 | 5000 |
| [Wrap and buy](https://explorer.solana.com/tx/4Fqoty5hR1y3dimXfHf8tnGPNRJDVqmNuqCq88YQsgmNRZWARDLf83JhsVewAGPae2ZJgx2BQ17rh1us9zsjo2aW?cluster=devnet) | 537856015 | 5000 |
| [Sell](https://explorer.solana.com/tx/5mhnXvuUze7XJTF1JtDajAb2GzXYYvW6usruxicxzkFQBXKYQNKMieUTCrK5goqDVnfTjVTGjxjERNQ8CTo71ZGA?cluster=devnet) | 537856148 | 5000 |
| [Recover](https://explorer.solana.com/tx/5vJyAzcdt5KpkshSDYo5Rcay5a4Z3fhtV1yQYaMSQ94n2ZpspDbrZx4hcJQZbBFFEiBLapQ5QGq3Q7jqcCsuJEu4?cluster=devnet) | 537856165 | 5000 |
| [Process and Finalize](https://explorer.solana.com/tx/4aUL7cw3Qgp9dRVxAWdvfiEVJNLi7NwmjKWMGz5j51puwsfGwPtnuAQpKgtZxqtLQBiY63GM6hyoJHeQSU1RsQdE?cluster=devnet) | 537856180 | 5000 |
| [Redeem](https://explorer.solana.com/tx/3v9nbitDSjd1Q6WkHWdq9xotFocn9BiNY8CcmBGnA2xDzyopX1P1wvjs8vPZZoAoxQYS2x7MSt3dNT83nAjnZN6Y?cluster=devnet) | 537856196 | 5000 |

At finalized read 537856219, the following checks held. Token
figures use raw units with seven decimals. SOL and wSOL use lamports.

| [Devnet wallet](HTFP-V2-READBACK.md#public-role-reconciliation) | Before | Gross debits | Included fees | After |
| --- | ---: | ---: | ---: | ---: |
| 4WK · funding and spill | 75618922342 | 580490275 | 2565000 | 76247842627 |
| 13XK · authority | 650240 | 0 | 0 | 650240 |
| 8CSr · initializer | 5445560 | 110000 | 10000 | 5335560 |
| P1 · participant one | 2158680 | 774475 | 20000 | 2138680 |
| P2 · redemption payee | 650240 | 0 | 0 | 660240 |

* Gross wallet debits were 581374750 including 2595000 in network fees.
  The 224317-byte ProgramData retained 577945875. The Buffer closed and
  4WK received 1209410560 including 577925275 of Buffer funding and
  631485285 from prior ProgramData funding.
* Transfer withholding was 8000000000000. The buy delivered 800775807018004
  net and the sale returned 10466 wSOL. SyncNative exposed an existing 733965
  surplus, leaving 744431 wSOL in the original account.
* Recover booked 85632678871131. Process burned 32112254576673 and sold
  53520424294455 gross. The pool received 49238790350898 spendable and
  4281633943557 withheld. The reserve gained 5601 after refunding the
  754475 advance. Custody and inventory retained 3. Volume finished idle at
  sequence 1. Both temporary accounts were absent.
* Redeem burned 1000000000000000 and paid P2 10000. Supply fell from
  10000000000000000000 to 9998967887745423327. The reserve moved from 100650240 to
  100645841 with technical basis 650240 and economic balance
  99995601. The 8% schedule and LP ownership were unchanged.
* The pool finished with 3499270830304461763 spendable HTFP
  and 400083933 wSOL. Protocol, fund and creator liabilities were
  42371637105, 14123879035 and 353096975877 HTFP units and 30, 10 and 250
  wSOL respectively.

**OPEN.** Mainnet qualification remains separate. The 28 December run made no LP move, claim
or authority change. V1 and Testnet were untouched. The local 2500/500 fixture covered 16
redemption and 18 top-up cases. Four copied-bank variants used the captured
CPMM and four used a cadence double. The public exercise used the official
2500/2500 Devnet pool. Recover and Redeem remain independent of live swaps.
Process requires a compatible swap and valid settlement.

## Original local qualification and proposal

The following sections record the earlier unsigned work and its assumptions.
The finalized results above supersede the projected amounts and status.
The public processor build stands alone. The exact historical replay also
requires the archived bank at slot 537840927 and separate local helpers.
The pre-upgrade checker pins the previous executable and will reject the upgraded state.

The proposal uses the existing E1216 deployment. All token amounts below are
integer base units at seven decimals. All SOL amounts are lamports unless shown as SOL.

## Review boundary

* [Source history](HTFP-SOURCE-HISTORY.md) separates historical main
  `2010dbd9e04651edcfbd36d4651452e4535f258b`, local PR #1
  `ac9980a10003dd76d00a61285f035676893dd455` and Devnet PR #2
  `85520a5c38b62c0ede6ae25febbcbc52ba380522`. PR #2 includes the later
  [E1216 receipts](HTFP-V2-DEVNET-E1216-RECEIPTS.md). Its rebuilt ELF matched
  the pre-upgrade executable byte for byte.
* Review the [swap checks](HTFP-V2-RAYDIUM.md) and [instruction reference](HTFP-V2-INTERFACE.md)
  alongside `git diff 85520a5c a225b93e135b668127462100ba8cb0c72dcc6019 -- programs`.
  Preserve the 89-byte Volume, both historical commitments, nonce, custody and
  rights. No reinitialization, migration, fee change or new authority.
* Supporting commits separate test profiles (`f46bd4e`), launch policy
  (`873156c`), public readback (`f7a1d9b`) and unsigned local execution
  (`980d9aa`). The Agave test lock is independent of the program lock.
  Launch policy `HTFP_LAUNCH_D48_V1` is separate from the schema. Checker
  exit 0 means no documented contradiction. The [example](../tools/htfp_launch_manifest/EXAMPLE.json)
  still has 26 open items, seven unverified assertions and readiness
  `NOT_ASSESSED`. Exit 1 flags contradictions such as the Devnet creator
  rate in a production dossier. Exit 2 flags invalid input, including a
  missing policy version. Unresolved launch evidence can coexist with exit 0.

## Stripped artifacts

The [build guide](../programs/htfp-devnet-processor/README.md) pins platform-tools
v1.54 and the [bindings](../tests/production_volume/README.md). Two independent
clean directories produced identical bytes for each candidate row.

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| PR #1 local reference | 237904 | `cb4af1cd9983872691a74c4eb11e03ce6967ac9f8c044a55b1fed730968f56bc` |
| PR #2 installed reference | 237904 | `924ca1e2c7a6921c751a6549bf66bc1f2da76d88ea633b351fef480a160e7898` |
| Local D48, 2500/500 only | 235856 | `6c88a158033c4acbafba8e29d7c7f244a6927d517e3f2c26a3d644594c878fa3` |
| Devnet v0 comparison only, inadmissible for upgrade | 235856 | `5b9bde0a307d7bf5f596b853326f70e0e211c4cc8dedce39466675faaac52334` |
| **Devnet V2 proposed sBPF v3**, 2500/2500 | **224272** | `db1c1038f538340d399d2c713fdc122ceb341dc52aa88a72a69502199ccd7657` |

The [finalized network gates and rent](HTFP-V2-READBACK.md) explain the v3
target. The installed v0 can still execute. A new v0 deployment failed the
local Agave verifier. Old LiteSVM in solders 0.26.0 rejects v3. Use LiteSVM
for legacy fixtures and staging the Buffer, then the [Agave 4.2 SVM](../tests/v2/svm/README.md)
for the native upgradeable loader and both comparison cycles. The runner
skips signature and blockhash validation. It cannot certify network admission
or emulate all features of RPC version 4.5.0.

## Results

| Status | Checks and observations |
| --- | --- |
| Passed on historical sources | PR #1 local processor 5 and legacy 7 host tests. PR #1 and PR #2 each passed 25 Python tests. PR #2 passed 5 opening tests. Both stripped binaries reproduced. |
| Failed on PR #2, corrected locally | Metadata 2/3 and isolated 4/5 passed with the old mint fixture (7016). Legacy 4/7 passed with mismatched bindings (7016 and 7018). Both Testnet modes lacked included files. Independent bootstrap captures, reciprocal negative cases, profile guards and restored sanitized inputs repair these failures. |
| Passed on candidate | 33 host tests across seven builds including 72 Testnet cases across the two modes, four intended build refusals, 26 Python tests plus five opening tests. No outstanding unexpected candidate test failure. |
| Passed on retained local market | Both revisions passed Process, 16 redemption cases including full supply and terminal zero supply, and 18 top-up cases. Two Process instructions with one Finalize used 1009 bytes and 461527 CU. Checked stale and missing Finalize, late rollback, same-clock calls, exhaustion and header rejection. |
| Passed on copied Devnet state | Two complete replays produced identical JSON. Both comparison cycles used the captured HTFP, CPMM and two token program images with only the HTFP executable upgraded on the candidate fork. Clock advanced one slot for visibility. No edited application balances, new mint or new pool. |
| Passed on isolated forks | Eight combinations of the two creation settings and observation cadence, 42 outage and recovery transactions including 35 expected refusals, six execution or post-CPI failures, D48 and rent boundaries. Failed message accounts reverted except the payer's 5000 fee. |
| Passed read-only | 30 historical account comparisons, 267 archived signatures in 263 transactions, 27 build identities, five dedicated roles, 41 negative readback checks. The latest comparison used finalized slot 537844800. |
| Blocked in this runtime | Exact 4.5 resize and spill execution. Predicted separately from the active gates, minimum balances and upstream implementation. An independent release review remains open. |
| Unrun in the local phase | Historical V1 signed external-wSOL harness, which generates keypairs and signs. Unsigned V2 native surplus and rollback cases ran separately. No public simulation, signing, installation, trading, claim, LP lock, authority change or Mainnet operation. |

The local 2500/500 market uses retained runtime images and synthetic balances.
PR #1 refused each of the three changed configurations with 7025. All four
candidate configurations reproduced the reference burn 3000000000003, sale
5000000000005, withholding 400000000001, spendable input 4600000000004,
SOL credit 11582 and remainder 23. A 938-byte call fell from 262889 to
262272 CU with unchanged settings.

On independent Devnet forks, all eight variants burned 3000000000000,
sold 5000000000000, withheld 400000000000 and credited 523. The four
ordinary-cadence runs used the captured CPMM. Four used an isolated
[test double](../tests/v2/cadence.rs) with real token CPIs and a 30-second
interval in place of 15 seconds. The observation was seeded 20 seconds
before the call. A separate failing double completed both token transfers
before returning an error. Other probes changed liabilities, LP or creator
rights, observation index or linkage after the transfers.

With the pool absent, Recover retained 8000000000000 in custody. A 7000
ordinary deposit and an independent holder redemption succeeded. Two
later half-lots credited 261 each and cleared the inventory. Prefunding
and unsolicited native surplus stayed separate. A synthetic rent rise
allowed exactly 128 and refused a stale top-up. A separate large transfer
tested a gross sale of 35000000000000000 at D48, refused the next lot above
the limit and admitted 35321066200000000 after recomputing reserves.
Zero output, incorrect account roles, paused swaps and malformed market
state failed atomically.

## Historical proposal for the in-place upgrade and bounded exercise

The unsigned proposal assumed no transaction authority. Exact identities, balances,
rent and active gates are in the [readback](HTFP-V2-READBACK.md).
The program remains `EhBgdnHGhqpis7RruUvfo65yYFMTwsQE2i2K7ZrL1Svt`
with ProgramData `7fiXo2ekC835cQqYgxHdppFkCURzvcNJdPSVkXv74WZz`.
The original [mint, pool and reserve](HTFP-V2-DEVNET-VALIDATION.md)
are also fixed.
The proposed payer and spill account is the prior funding source 4WK.
The existing 13XK upgrade authority also controls the new temporary Buffer.
P1 and P2 denote participants one and two. 8CSr is the original initializer.
Separate approval covered these roles, quantities and both test burns once. No other launch action is part of this proposal.

The unsigned file has 263 blockhash-free review messages with SHA-256
`53310889cbbb17e3d019892409c782b68da18bcee86148ab48a3dafc58840882`.
The actual ten wire shapes were quoted with a recent blockhash at finalized
slots 537844400–537844417. Fees exclude retries and priority fees.
Bytes include signature space. CU are local measurements.

| Order | Action and required signers | Count | Bytes each | CU each | Total fee |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | 4WK creates seeded Buffer and initializes it for 13XK | 1 | 397 | 2520 | 5000 |
| 2 | 4WK pays, 13XK writes consecutive 880-byte chunks | 254 | 1196 | 2370 | 2540000 |
| 3 | Same parties, final 752 bytes | 1 | 1068 | 2370 | 10000 |
| 4 | Same parties, Loader V3 Upgrade, spill to 4WK | 1 | 476 | 2520 | 10000 |
| 5 | P1 transfers 100000000000000 HTFP units to P2 | 1 | 319 | 4013 | 5000 |
| 6 | 8CSr wraps 100000 and buys, minimum net 800775807018004 | 1 | 684 | 26231 | 5000 |
| 7 | 8CSr sells 100000000000000 HTFP units, minimum 10466 wSOL | 1 | 630 | 26065 | 5000 |
| 8 | P1 runs Recover for P2, genesis holding and pool HTFP vault | 1 | 514 | 161189 | 5000 |
| 9 | P1 runs Process and Finalize in one transaction | 1 | 938 | 375009 | 5000 |
| 10 | P1 redeems 1000000000000000 units to P2, minimum 10000 | 1 | 563 | 178032 | 5000 |

### Costs and recoveries

| Payer | Gross wallet debits before refunds | Included fees | Destination and potential return |
| --- | ---: | ---: | --- |
| 4WK | 580490275 | 2565000 | Buffer rent 577925275. Expected total spill 1209410560 includes 631485285 of pre-existing ProgramData funds. |
| P1 | 774475 | 20000 | Temporary wSOL rent advance 754475 returned in Process. |
| 8CSr | 110000 | 10000 | 100000 into existing wSOL for the purchase. Sale output stays in wSOL. |
| **Total** | **581374750** | **2595000** | **0.581374750 SOL gross, 0.002595000 SOL network fees.** |

No extension is required. Local Agave 4.2 retained 237949 ProgramData
bytes, zeroed 13632 tail bytes and returned 1174308160. The padded image
hash is `a657db983cf1113d7501a301890232cd290c7173243a60c6aca8e1ca32384d5a`.
Devnet with SIMD-0433 should resize to 224317 bytes, retaining 577945875,
so the expected executable digest covers exactly 224272 bytes after the
45-byte header. Verify the **actual** refund and new allocation. With the
projected release 4WK ends at 76247842627. Before any refund its funding
headroom above the historical 70 SOL floor is 5618922342 at the start.
13XK has 650240 and pays no fees. Starting P1, P2 and 8CSr balances are
2158680, 650240 and 5445560. Projected native balances after the six
successes are 2138680, 660240 and 5335560. The deliberately rejected
minimum is an isolated probe only, excluded from this budget.

### Expected balance reconciliation on the frozen state

1. Only the loader accounts and payer may change during installation.
   Verify the original ProgramData link, new slot, exact bytes and retained
   authority after finalization. Re-read all protected accounts, including
   the same 89-byte idle Volume with sequence zero. Wait for executable
   visibility before proceeding. No reset, initialization or allocation.
2. Transfer withholding is 8000000000000. The buy delivers 870408485889135
   gross, withholding 69632678871131. The sale withholds 8000000000000.
   SyncNative also exposes 733965 from a prior rent difference in the
   existing wSOL account. End balances for 8CSr are 744431 wSOL and
   700775807018004 HTFP units. These tokens remain in their accounts.
3. Recover books 85632678871131 and clears source withholding. Process
   consumes 85632678871128, burns 32112254576673 and sells 53520424294455
   gross. The vault receives 49238790350898 spendable plus 4281633943557
   withheld. The pool's spendable HTFP and wSOL end at 3499270830304461763
   and 400083933. Check all six liabilities against the reference replay.
   The reserve receives exactly 5601. Custody and inventory both retain 3.
   Finalize leaves Volume idle at sequence one and no temporary balance.
4. A minimum of 10001 refused with 7009 locally. For 10000, the holder's
   specified payee P2 receives 10000 from the pre-burn formula. Supply
   becomes 9998967887745423327. Reserve moves from 100650240 to 100645841
   including the unchanged 650240 technical basis. Reconcile holder balances,
   mint authorities, fee schedule, metadata, LP ownership, program authority
   and the pool after every action. No claim or LP lock is part of this run.
   The quote inside Process protects settlement at execution time. It does
   not guarantee the same price between proposal and signature.

### Before signing and on failure

* Require explicit Devnet approval for the exact image, wallets, signers,
  spill, gross limits, instructions, minimums and burns. Re-read genesis,
  finalized identities, current image, state, features, rent, fees, current
  balances and absence of the proposed Buffer and temporary accounts.
  Confirm actual signer availability separately. Rebuild and compare each
  message under a fresh blockhash. Stop on drift and obtain a new review.
* Verify Buffer owner, authority, size, balance and all bytes before Upgrade.
  If interrupted, inspect finalized transaction statuses, blockhash expiry
  and written ranges before considering any retry. Do not duplicate an
  uncertain transfer. A partial Buffer can be resumed or closed only within
  explicit authority and budget. Paid fees are spent.
* Require finalized receipts and before/after deltas at each stage. If
  installation differs from the forecast, stop before trading. A new
  installation of the old v0 image is disabled. Preserve the current state
  and prepare a reviewed, separately authorized v3 correction if needed.
* If an economic step fails, preserve earlier finalized effects, account
  for fees, retain pending inventory and verify atomic rollback of that
  message. Requote and reconcile the remaining actions before any retry.
  Keep sanitized messages, signatures, slots, logs, amounts and hashes.
  No replacement mint, pool, authority or market fallback.

## Mainnet preparation only

| Area | Evidence on hand | Still open for Mainnet |
| --- | --- | --- |
| Market | Live Devnet V2 exception 2500/2500. Local retained market 2500/500. [Raydium index 0](https://api-v3.raydium.io/main/cpmm-config) lists the target 2500/500. | Verify on-chain creation availability, trade and creator settings, BothToken, fee owners, effective splits, CPMM and token binaries, pool, observation, vaults, LP mint and fee accounts. |
| Identity and rights | D33 design program `CseQKCWvi4EA2o3oa11Age4p4xKWSLuzjWCzitASrPJu` and reserve `33S4fefxDJ9Bz6KmHns37uvwcWSPQnsEyopAZ6YtJpdo`. | Verify Mainnet genesis, deployment, initializer, ProgramData, unique mint, custody, withholding PDA, technical basis, inventory and Volume commitments. No pilot identity is inherited. |
| Distribution | [Confirmed launch rules](PRODUCTION-LAUNCH-MANIFEST.md) and D48 checker. | Bind each participant and contribution, team, separate marketing, distributor, SOL funding accounts, official pool and reserve. Reconcile 55/35/5/5, distributor zero and 80/20 SOL. Verify distribution and funding at zero fee and actual 8% activation before first official trade. |
| LP and fees | Devnet V2 LP [locked after opening](#devnet-lock-and-fee-receipts). | Authenticate official Burn & Earn, lock 100% of received LP, verify escrow, Fee Key mint, owner and authority. Verify the common founder payout wallet for separate creator and Fee Key routes, including native withholding. |
| Finalization | Test authorities retained. | Review final metadata, persistent content, pointer and update rights, independent code and deployment review, revocation sequence, absent mint, freeze and fee configuration powers and eventual immutable program. |

## Reproduce the local evidence

Run from the candidate checkout with sibling reference trees and the retained
qualification files. The [build guide](../programs/htfp-devnet-processor/README.md)
and [fixture guide](../tests/production_volume/README.md) give the underlying
commands. The local wrappers below set the pinned compiler, solders import
path and separate build directories. Use fresh output names on a rerun.
The [host SVM build](../tests/v2/svm/README.md) uses its own Rust 1.97.1
environment. Keep the 537840927 snapshot unchanged. A new readback verifies
current eligibility separately.

```sh
source ../env.sh
bash ../sbf.sh pr1 baseline-local local
bash ../sbf.sh pr2 baseline-devnet devnet
bash ../sbf.sh candidate local local
bash ../sbf.sh candidate local-repro local
bash ../sbf.sh candidate devnet devnet
bash ../sbf.sh candidate devnet-repro devnet
bash ../sbfv3.sh candidate devnet-v3 devnet
bash ../sbfv3.sh candidate devnet-v3-repro devnet
for image in local devnet devnet-v3; do cmp "../$image.so" "../$image-repro.so"; done
CARGO_TARGET_DIR="$(mktemp -d)" bash tests/production_volume/test_build_profiles.sh
for tree in ../pr1 ../pr2 .; do (cd "$tree" && python3 -B -m unittest discover -s tests -v); done
for tree in ../pr2 .; do (cd "$tree" && python3 -B -m unittest discover -s validation/htfp-devnet-opening -v); done
bash ../run-fixtures.sh pr1 baseline-local
bash ../run-fixtures.sh candidate local
python3 -B tests/v2/compare_local.py --fixture-root "$fixture" --baseline ../baseline-local.so --candidate ../local.so
python3 -B ../readback/reconcile.py
python3 -B ../readback/reject.py
python3 -B tools/devnet_readback/check.py --offline ../readback/recheck.json --elf ../devnet-v3.so
bash tests/v2/build_cadence.sh "$root/double"
runner=../svm/target/debug/htfp-svm
python3 -B tests/v2/replay.py --snapshot ../readback/accounts.json --candidate ../devnet-v3.so \
  --runner "$runner" --cadence ../double/cadence-test-only.so
```

To check the retained message set offline, run `python3 -B ../verify-proposal.py`.
This decodes all messages, checks required signers and packet sizes, rebuilds
the ELF from the writes and calculates gross debits and the projected refund
from the saved quotes. The result is recorded in `../budget.json`.

The two replay outputs have SHA-256
`0b965d743716d4f630d3eb902b71d227db799f296c458ce37857e63be20f4809`.
The private qualification directory retains snapshots and comparison files
outside Git. Use the [readback commands](HTFP-V2-READBACK.md) for updated
public data. The following optional command requests public fee quotes
for the frozen proposal and creates a new local file. It has no signer
or transaction submission path.

```sh
python3 -B tests/v2/message_fees.py --snapshot ../readback/accounts.json --candidate ../devnet-v3.so \
  --runner "$runner" --messages ../unsigned-new.json
```
