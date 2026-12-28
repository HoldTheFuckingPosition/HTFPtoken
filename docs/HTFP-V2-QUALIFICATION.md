# HTFP V2 qualification and unsigned Devnet proposal · 28 December 2026

**Local qualification passed. Public installation and public functional validation remain unexecuted.**
No signatures were generated, no key material was read and no public state was written.
The proposal uses the existing E1216 deployment. All token amounts below are
integer base units at seven decimals. All SOL amounts are lamports unless shown as SOL.

## Review boundary

* [Source history](HTFP-SOURCE-HISTORY.md) separates historical main
  `2010dbd9e04651edcfbd36d4651452e4535f258b`, local PR #1
  `ac9980a10003dd76d00a61285f035676893dd455` and Devnet PR #2
  `85520a5c38b62c0ede6ae25febbcbc52ba380522`. PR #2 includes the later
  [E1216 receipts](HTFP-V2-DEVNET-E1216-RECEIPTS.md). Its rebuilt ELF matches
  the installed executable byte for byte.
* Review the [swap checks](HTFP-V2-RAYDIUM.md) and [instruction reference](HTFP-V2-INTERFACE.md)
  alongside `git diff 85520a5c a225b93e135b668127462100ba8cb0c72dcc6019 -- programs`.
  Preserve the 89-byte Volume, both historical commitments, nonce, custody and
  rights. No reinitialization, migration, fee change or new authority.
* Supporting commits separate test profiles (`f46bd4e`), launch policy
  (`873156c`), public readback (`f7a1d9b`) and unsigned local execution
  (`980d9aa`). The Agave test lock is independent of the program lock.
  Launch policy `HTFP_LAUNCH_D48_V1` is separate from the schema. Checker
  exit 0 establishes dossier consistency only. Exit 2 reports missing inputs
  and exit 1 reports inconsistencies, including a D14/D48 mismatch.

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
| Unrun | Historical V1 signed external-wSOL harness, which generates keypairs and signs. Unsigned V2 native surplus and rollback cases ran separately. No public simulation, signing, installation, trading, claim, LP lock, authority change or Mainnet operation. |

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

## Proposed in-place upgrade and bounded exercise

**No budget or transaction authority is assumed.** Exact identities, balances,
rent and active gates are in the [readback](HTFP-V2-READBACK.md).
The program remains `EhBgdnHGhqpis7RruUvfo65yYFMTwsQE2i2K7ZrL1Svt`
with ProgramData `7fiXo2ekC835cQqYgxHdppFkCURzvcNJdPSVkXv74WZz`.
The original [mint, pool and reserve](HTFP-V2-DEVNET-VALIDATION.md)
are also fixed.
The proposed payer and spill account is the prior funding source 4WK.
The existing 13XK upgrade authority also controls the new temporary Buffer.
P1 and P2 denote participants one and two. 8CSr is the original initializer.
These payer, recipient and test quantity choices require separate approval,
including the two test burns. No other launch action is part of this proposal.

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
| LP and fees | Devnet V2 LP still held by creator. | Authenticate official Burn & Earn, lock 100% of received LP, verify escrow, Fee Key mint, owner and authority. Verify the common founder payout wallet for separate creator and Fee Key routes, including native withholding. |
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
