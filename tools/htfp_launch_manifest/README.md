# HTFP offline launch dossier checker

This Python3.12 standard-library command compares a supplied documentary dossier with frozen HTFP policy. It performs no network calls, public verification, signing, transaction construction or deployment.

From repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tools python3 -B -m htfp_launch_manifest tools/htfp_launch_manifest/EXAMPLE.json
```

Supply exactly one explicit regular local JSON file. Reports go to stdout. Exit0 means no documentary contradiction was found; exit1 means contradictions; exit2 means invalid/unreadable input or CLI usage. **Exit0 never establishes approval, completeness or launch readiness.** Missing/provisional choices and external claims remain explicit. No quota, ledger, role or campaign configuration applies to product use.

The JSON envelope remains `HTFP_LAUNCH_DOSSIER_V1`. Every new input must also specify top-level `"policy_version": "HTFP_LAUNCH_D48_V1"`. The [2010dbd9 checker](https://github.com/HoldTheFuckingPosition/HTFPtoken/blob/2010dbd9e04651edcfbd36d4651452e4535f258b/tools/htfp_launch_manifest/policy.py) used the same schema with historical D14 per-call and global controls. Review any earlier dossier against [D48](../../docs/PRODUCTION-LAUNCH-MANIFEST.md) before assigning a version. The checker never infers a version from volume fields.

The report gives the applied `policy_version` and the input's `declared_policy_version` (null on invalid input). A missing or null version is invalid (exit 2). A different well-formed version contradicts the applied policy (exit 1). Both rules apply even if `volume` is absent. A D48 draft missing volume details can exit 0 with open items. The report always keeps readiness, approval and public verification separate.

The [incomplete example](EXAMPLE.json) illustrates the documented inputs and leaves the launch identity and ledger unresolved. The current checker applies D38/S141 to all four token tranches and D39 to SOL funding. Monetary inputs are canonical unsigned 64-bit decimal strings. The command reads at most 65,537 bytes and refuses files above 65,536 bytes or nonregular devices, pipes or directories.

Each supplied tranche total must match the confirmed 55/35/5/5 allocation. Missing tranche totals remain open in draft dossiers. Funding checks use gross raised lamports. Each supplied share must be the floor or ceiling of its confirmed fraction, and two supplied shares must add up to the raised total. Summarize the simple manual ledger in these totals. Actual participant amounts, contributor cutoff and rounding allocations remain launch inputs. Claimed addresses, authority removal, source hashes, URLs, receipts and approval labels remain unverified.

The production declaration `identity.metadata_mutability` must be `IMMUTABLE` if supplied. The content, URI, persistence and final authorities still need independent review. An accepted declaration does not verify the actual metadata or account state.

For production, declare `PER_CALL_GROSS_EFFECTIVE_RESERVE_ONLY`, a fraction of 1/100, enabled per-call control and disabled global control. Leave the old bucket capacity, refill, start, prestart and initial-credit fields absent or null. Prior Devnet dossiers describe a different profile.

Run the focused current-policy regression from the repository root:

```sh
python3 -B -m unittest discover -s tests -p test_launch_manifest_policy.py -v
```

The report's `policy_sources` pins the public D48 manifest by revision, path and SHA-256. The older specification and decision hashes remain under `archived_policy_sources` for provenance.
The historical M6B campaign is retained separately.

## Typed release build

The [release gate](release.py) accepts strict `HTFP_RELEASE_V1` data.
The [offline example](LOCAL_RELEASE.json) is a pinned synthetic input. Its
D33 program derives the intended reserve with `sol-vault`. The mint is a
disposable signer and the distributor holds the founder's Token-2022 ATA.
The production profile binds the sealed inline metadata, its exact linked
content digest, the fee schedule and the opening time. It keeps the
withholding PDA. The two older seeded pilot profiles keep their original
genesis and processing commitments.

Use Python 3.12 with solders 0.29.0, pinned Anza platform-tools v1.54 and
the cached locked dependencies. Run from the repository root with the
platform Rust and LLVM tools on PATH. Cargo regenerates the data before
compilation, verifies byte equality and compiles only the checked records.
The JSON and binary paths must be absolute. No external Rust is evaluated.

```sh
out=$(mktemp -d)
unset HTFP_PRODUCTION_POLICY_PROFILE HTFP_RELEASE_REVIEWED_SHA256
export HTFP_RELEASE_INPUT="$PWD/tools/htfp_launch_manifest/LOCAL_RELEASE.json"
export HTFP_RELEASE_BINDINGS="$out/release.bin"
export NO_DNA=1 CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
python3 -B -m tools.htfp_launch_manifest.release "$HTFP_RELEASE_INPUT" \
  --output "$HTFP_RELEASE_BINDINGS" > "$out/bindings.json"
python3 -B -m unittest tools.htfp_launch_manifest.test_release -v
for build in first second; do
  export CARGO_TARGET_DIR="$out/$build"
  cargo build --offline --locked --jobs 1 --no-default-features \
    --features release-profile --manifest-path programs/htfp-devnet-processor/Cargo.toml \
    --release --target sbpfv3-solana-solana
  llvm-objcopy --strip-all "$CARGO_TARGET_DIR/sbpfv3-solana-solana/release/htfp_devnet_processor.so" "$out/$build.so"
done
cmp "$out/first.so" "$out/second.so"
sha256sum "$out/"*.so
```

The [signed bank test](../../tests/release/production_bank.py) runs the actual
offline ELF using the matching retained Devnet account capture at slot
538213301 and synthetic roles. Its copied CPMM config substitutes 500 ppm
for the original 2500 ppm creator rate. The pool starts with 350 billion
spendable HTFP and 400 million wSOL lamports. The local E4 schedule, E6
activation and opening second 195 apply only to this fixture. The test
includes a pre-opening lock, fee claims, later rate changes, settlement and
redemption. With `snapshot` set to the external capture, run

```sh
python3 -B tests/release/production_bank.py --snapshot "$snapshot" \
  --elf "$out/first.so" --bindings "$out/bindings.json" \
  --sha256 "$(sha256sum "$out/second.so" | cut -d' ' -f1)"
```

### Scope of the gate

* The binary has a 559-byte genesis record, a 1282-byte processing record
  and its 32-byte SHA-256. The genesis hash enters the processing record.
  Each record binds the exact input file. Config and Volume store the
  respective commitments. Recompute the records when any binding changes.
* The synthetic build accepts only the pinned bytes. A production build
  requires `mode` set to `PRODUCTION`, independently verified official
  program and market identities, fresh typed values, and an independently
  reviewed exact input hash. Supply that same digest with
  `--reviewed-sha256` and `HTFP_RELEASE_REVIEWED_SHA256`. The `evidence`
  object must contain SHA-256 references for network, dependencies, wallets,
  ledger, rounding, metadata, opening, authority_plan and independent_review.
  These references identify external review records. The gate cannot verify
  the truth of a wallet claim or guarantee persistent hosting.
* Monetary fields use canonical unsigned decimal strings. The manual ledger
  must conserve the 55% participant tranche and gross SOL contributions.
  The gate checks adjacent integer shares and 80/20 totals. The final
  rounding decision and actual recipients remain open. The project keeps
  35% for the pool, 5% for Team and 5% for separate marketing.
* Before funding, recheck the landed schedule with `--opening FILE` and
  `--check "$HTFP_RELEASE_BINDINGS"` on the same release input. Supply an
  [opening dossier](OPENING.md) including the proposed time, funding
  observation and SHA-256 of the concatenated CPMM, pool and mint public
  key bytes in that order. The bound, genesis, mint, actual scheduling
  epoch, E+2 activation and selected opening time must agree. Require a
  zero-rate witness in each relevant transaction and stop on a missed
  window. Include InitializeProcessing after CPMM initialization in the same
  transaction so a failed admission also rolls back the deposit.
  Real timing margin, deployment, independent review and authority removal
  remain separate gates. The offline result conveys no launch approval.

## Local launch rehearsal

This older arithmetic and CPMM exercise omits HTFP. For the processor,
see the [typed release build](#typed-release-build) above.

Use Python 3.12 and the existing solders 0.26.0 Linux environment. The
[bank tests](test_rehearsal.py) use the bundled SPL runtime. The full
[rehearsal](rehearsal.py) additionally needs the retained
[2500/500 fixture](../../tests/production_volume/README.md). Set
`fixture` to its root containing `chain-config.bin` and the three frozen
`mainnet-read-002/mainnet-{cpmm,legacy,token2022}.payload.so` images.
The command checks each digest locally. There are no network calls,
deployment artifacts, wallet inputs or persistent signing identities.

```sh
python3 -B -m unittest tools.htfp_launch_manifest.test_rehearsal -v
python3 -B -m tools.htfp_launch_manifest.rehearsal --fixture-root "$fixture"
```

Disposable signers exercise one issuance, immutable inline metadata and
pointer, fee scheduling and revocations in LiteSVM. Synthetic contributions
fund a 55/35/5/5 ledger and 80/20 split. The bank's zero-data rent basis
is tracked separately from contributions. A checked transfer of the last
13 marketing units enforces zero withholding in the same transaction as
CPMM InitializeV2. The [opening bound](OPENING.md) uses synthetic Tower
geometry, coverage and finality assumptions. The schedule comes from the
landed local instruction and decoded mint. The bank rejects early swaps
and accepts a taxed trade at the calculated opening. D48 limits are
calculated from decoded vault balances and liabilities.

The D33 program ID is a design input for derivation only. No HTFP program
is installed by this rehearsal. The production-intent market uses 2500/500
ppm BothToken. The Devnet image binds 2500/2500, E1216/E1218, specific
names, an empty URI and a mutable initializer at bootstrap. Both historical
profiles require the initializer's seeded addresses `htfp-devnet1-mint-v1`
and `htfp-devnet1-holding-v1`. The rehearsal checks both derivations and
keeps its disposable mint signer and associated holding account separate. Final production identities,
metadata content and permanence, actual epoch anchors, timing margin,
program authority removal and independent review remain open.

This older exercise stops at LP issuance for the lock check. The separate
signed bank test covers pre-opening escrow and Fee Key ownership using
the official Devnet pair. Production acceptance still requires verification
against the final release tuple.
