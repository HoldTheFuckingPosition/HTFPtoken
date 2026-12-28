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
