# HTFPtoken release history and corrections

## 2026-12-29 · Current V2

The [dynamic fee upgrade](HTFP-V2-QUALIFICATION.md#dynamic-fees-on-devnet-v2)
followed the [LP lock and claims](HTFP-V2-QUALIFICATION.md#devnet-lock-and-fee-receipts)
and supersedes the executable at [1fedf9c](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/1fedf9c198b9b5dba3af06f89fa956dff20152de).
Use the reader at each historical revision for its corresponding receipts.

## 2026-12-28 · Scope of the existing receipts

The [installation](HTFP-V2-DEVNET-INSTALLATION.md) at Devnet slot 525,194,904 and [opening admission](HTFP-V2-DEVNET-LAUNCH-ADMISSION.md) at 525,197,385 predate economic initialization. The [E1216 receipts of 2026-11-24](HTFP-V2-DEVNET-E1216-RECEIPTS.md) supersede their statements about absent accounts and pending funding. The mint was issued, 800 bps scheduled for E1218, economic authorities revoked, Config, Inventory, Custody, reserve, technical record and Volume V2 initialized, allocations distributed and the official pool funded at active 0% by slot 525,613,577. The recorded 0.1 SOL economic reserve excludes 650,240 technical lamports. The initial LP was then in the creator account.

That checkpoint ends before intentional trading, processing, redemption, claims or LP locking on V2. It establishes neither current balances nor a fresh authorization. The 19 November processor cycle, creator claim and separate unsigned Fee Key simulation concern [Devnet V1](../evidence/devnet_processor_upgrade/README.md). Historical references to a fresh V2 initialization applied to the transition from V1. An upgrade of the initialized V2 instance must retain the existing accounts and commitments.

## Public source and retained local identifiers

The public repository's `main` at [2010dbd9](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/2010dbd9e04651edcfbd36d4651452e4535f258b) predates both V2 profiles. [PR #1](https://github.com/HoldTheFuckingPosition/HTFPtoken/pull/1) added D48 and the technical reserve. [PR #2](https://github.com/HoldTheFuckingPosition/HTFPtoken/pull/2) descends from PR #1. Its processor subtree at `85520a5c` still equals that at `4cd72832`, Git tree `e58d7056e4a964a7ff5869c5a2dbdc41278f208a`.

GitHub commit lookups returned 422 “No commit found” for the three local identifiers below on 2026-12-28. The retained Git objects allow the following narrower checks. Use public revisions when retrieving code.

| Local reference | Verifiable correspondence |
| --- | --- |
| [V1 receipt](../evidence/devnet_processor_upgrade/FOLLOWUP_2026-11-19.public.json) `source.publicReleaseCommit` = `2571953839ae848a9e23c45101ae343ef56ebfe2` | Both the retained publication checkout and [06889d98](https://github.com/HoldTheFuckingPosition/HTFPtoken/commit/06889d981984e8e0e219928f3e0ba55e5d89030f) have Git tree `beb8a69927fa6548bcab7c6d2bfbb062dafd387c` and parent `e50d8714e64c6ac4f0e954a38a79c91c3c6c53fb`. The two commit IDs differ. |
| V1 receipt `source.base` = `ddc478f8082c107bb8b3c70a2ba55f91a2c4d37f` | **Full public mapping unresolved.** This is the engineering base. The retained patch `htfp01-tested.patch` matches the receipt SHA-256 `6db9da41f5fe9ff3eba1bafebdb26ac6c84f7b6f246e1464efc8fc5ed67a1355`. Its processing diff against that base yields the public `06889d98` processing file, SHA-256 `d1fa3349c805490a9a8ae800e8b9f276e5d2ba726f6af1227ed80deceaa79349`. All Rust, Cargo and config inputs in the retained build list match that public revision. The processor README differs. |
| [Reserve guide](TECHNICAL-RESERVE.md) `e486cf164a1768ab05598d823764abb8ec26efaa` | The processor subtree equals [4457e8ba](https://github.com/HoldTheFuckingPosition/HTFPtoken/commit/4457e8ba8bde94d0638283724fdf580af7dec961), Git tree `0f655613ab67cc9be6c86e24e31e8c5b132f204e`. Whole trees differ on six paths covering licensing, documentation, opening checks and tests. The subsequent PR #1 head adds the reserve changes to `lib.rs` and `reserve_storage.rs`. |

For a public check, run `git rev-parse '06889d98^{tree}' '4457e8ba:programs/htfp-devnet-processor' '85520a5c:programs/htfp-devnet-processor'` in a checkout with both PR histories. The local publication record `htfp-github-objects.json` has SHA-256 `197c21cddbb6232700299334bc88aa4796d33b2fad724a68f065d40f7f9a16b4`. Public Git alone cannot attest to unpublished local objects.

## Baselines checked against retained stripped files

Use each historical guide at the stated revision. Identical lengths do not identify a build. These checks cover files, with no inference about the latest executable on any cluster.

| Profile and historical source | Retained stripped artifact | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| [Testnet metadata pilot](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/e50d8714e64c6ac4f0e954a38a79c91c3c6c53fb/programs/htfp-testnet) | `htfp_testnet.so` | 159664 | `2375ca3148cf5d8072420844ef74395dd7c50649970f144e73afffc5002d3055` |
| [Devnet V1](https://github.com/HoldTheFuckingPosition/HTFPtoken/tree/06889d981984e8e0e219928f3e0ba55e5d89030f/programs/htfp-devnet-processor) | `htfp-devnet-processor.so` | 237888 | `24a69877a349f365cec15c840b8b924779a0f9ec6621248b4f0aa2db93f3150d` |
| [PR #1 local D48, 2,500/500](https://github.com/HoldTheFuckingPosition/HTFPtoken/blob/ac9980a10003dd76d00a61285f035676893dd455/docs/TECHNICAL-RESERVE.md) | `htfp-v2-exact-rent-top-up.so` | 237904 | `cb4af1cd9983872691a74c4eb11e03ce6967ac9f8c044a55b1fed730968f56bc` |
| [PR #2 isolated Devnet V2, 2,500/2,500](https://github.com/HoldTheFuckingPosition/HTFPtoken/blob/85520a5c38b62c0ede6ae25febbcbc52ba380522/docs/HTFP-V2-DEVNET-VALIDATION.md) | `htfp-v2-isolated-devnet.so` | 237904 | `924ca1e2c7a6921c751a6549bf66bc1f2da76d88ea633b351fef480a160e7898` |

The [historical V1 ABI proposal](../config/devnet-processor/ABI.json) is 14,326 bytes with SHA-256 `2d404a6be5e526b10b16a46fc59ce617f48fb4959d4b36bd2964bb67e7a647d2`. For [V2](HTFP-V2-INTERFACE.md), both historical profiles use the 45,478-byte [processor lockfile](../programs/htfp-devnet-processor/Cargo.lock), SHA-256 `ccc1b2ee6bcef788786d371a6c3367fcc1cda389a4f14bdd4aeb71c5293de0fb`. Each market source contains a 1,282-byte preimage whose SHA-256 equals the corresponding Volume commitment.

| Market source | File bytes | File SHA-256 | Volume commitment |
| --- | ---: | --- | --- |
| [Local test market](../tests/production_volume/fixtures/test-market-profile.rs) | 11793 | `9b02a742992787656ea704993b33f027d0e36215e6aef26e85a179044d2d162e` | `601f578eab9fd1256eadd84c1d1bd84f5f6481312df91d19cb1b54b4c2e6fba4` |
| [Isolated Devnet V2](../programs/htfp-devnet-processor/profiles/isolated-devnet-v2-2500-2500.rs) | 11789 | `62fd3474093bf2796a393f256711ca5395d221875525a70efb682ca709656c99` | `581b50b271ca5aba3febc35c4906d1ba4181b855375c3c35a4f0ec77157c3168` |
