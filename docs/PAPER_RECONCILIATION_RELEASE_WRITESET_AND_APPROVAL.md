# Paper reconciled release — isolated implementation and write boundary

**No merge, no official writes, no pointer activation, no real orders.** These are source review files and review-only release artifacts.

## Code change set proposed for review
The small production subset, if separately approved, consists of:
- `scripts/audit_v13_order_notional_recovery.py`, `scripts/stage_paper_recovery_projection.py`, `scripts/render_reconciled_read_view.py`, `scripts/build_paper_reconciliation_release_bundle.py`, `scripts/paper_reconciliation_activation_contract.py`.
- Pinned evidence in `research/paper_reconciliation_20261224/`: four `v*_publication_receipts.json`, `rounding_coincident_scale_receipts.json`, `v16_recovered_zero_receipts.json`. Review also `v16_three_recovered_raw_sidecar.json`, the independent replay and candidate gate receipts.
- `scripts/paper_reconciled_dashboard_input.py`, `scripts/build_cryptoai_dashboard.py`, `scripts/augment_dashboard_v13.py`, `scripts/build_performer_dashboard.py`, `dashboard/paper_classic.js`. The dashboard verifies hashes and uses the immutable restored source commit for reconciled operations. It fails closed if the active manifest, raw canonical data, pointer, heartbeat or rendered view differ.
- Install the two reviewed workflow proposals under their real workflow names **only after approval**: `docs/proposed-v13-paper-reconciled-workflow.yml` into `.github/workflows/v13-paper.yml` and `docs/proposed-cryptoai-dashboard-workflow.yml` into `.github/workflows/cryptoai-dashboard.yml`. They currently live in docs; they do not run or write anything.
- Tests `scripts/test_paper_reconciled_candidate.py`, `scripts/test_paper_reconciliation_release_bundle.py`, `tests/test_reconciled_dashboard_reader.js`.
- Do not merge the entire audit branch or move its branch-only forensic/review workflows to main. No frozen configurations, six official safety verifiers, continuity verifier, V98/V99 research branches, or paper engine generation scripts are edited.

## Approval scope and fresh gate
First activation or reactivation after suspension must be manually dispatched with `activate_reconciled_release=true` only after explicit owner authorization. `allow_automatic_continuation=true` is a separate explicit ongoing owner authorization. If it is not granted, the first publication may be valid but future automatic retries must not publish. A successful CI or an active pointer without the ongoing authorization flag alone does not grant continuation.
The contract rechecks exact canonical baselines, prior pointer digest, all six unchanged verifier and frozen configuration blob identities, review bundle hashes and latest closed UTC hour. If any input has advanced or the hour changes, rebuild and revalidate; do not publish an old artifact. Dashboard-only commits can be preserved by constructing the transaction from the latest official head, but only if the raw canonical ledgers and pointer lease remain exact. The final push is ordinary non-force fast-forward. A race is a failed push and requires a new review, never force.

## Exact authorized publication write set
The review bundle contains these 35 proposed files (26 canonical ledger/state/snapshot/sync files and nine reconciled view/sidecar/manifest files):
- `reports/paper_v13_ledger.json`
- `reports/paper_v14_ledger.json`
- `reports/paper_v15_ledger.json`
- `reports/paper_v16_ledger.json`
- `reports/paper_v99_ledger.json`
- `reports/paper_core_comparison_v1_ledger.json`
- `reports/paper_opportunity_v1_ledger.json`
- `reports/paper_combined_v1_ledger.json`
- `reports/paper_v13_snapshot.json`
- `reports/paper_v14_snapshot.json`
- `reports/paper_v15_snapshot.json`
- `reports/paper_v16_snapshot.json`
- `reports/paper_v99_snapshot.json`
- `reports/paper_core_comparison_v1_snapshot.json`
- `reports/paper_opportunity_v1_snapshot.json`
- `reports/paper_combined_v1_snapshot.json`
- `state/paper_v13_state.json`
- `state/paper_v14_state.json`
- `state/paper_v15_state.json`
- `state/paper_v16_state.json`
- `state/paper_v99_state.json`
- `state/paper_opportunity_v1_state.json`
- `state/paper_v15_universe.json`
- `reports/paper_data_sync_v13.json`
- `reports/paper_data_sync_v15.json`
- `reports/paper_comparison_v1.json`
- `reports/reconciled-v1/active/sidecars/v13_historical_notional_correction_sidecar.json`
- `reports/reconciled-v1/active/views/paper_v13_ledger.json`
- `reports/reconciled-v1/active/sidecars/v14_historical_notional_correction_sidecar.json`
- `reports/reconciled-v1/active/views/paper_v14_ledger.json`
- `reports/reconciled-v1/active/sidecars/v15_historical_notional_correction_sidecar.json`
- `reports/reconciled-v1/active/views/paper_v15_ledger.json`
- `reports/reconciled-v1/active/sidecars/v16_historical_notional_correction_sidecar.json`
- `reports/reconciled-v1/active/views/paper_v16_ledger.json`
- `reports/reconciled-v1/active/manifest.json`

Exactly two additional official files must be generated **only after the explicit approval and final fresh gate**, atomically in the same fast-forward commit:
- `reports/reconciled-v1/active.json`: ACTIVE pointer, exact manifest SHA, release ID, cutoff and the separate automatic-continuation authorization flag.
- `reports/paper_runtime_status.json`: real official heartbeat timestamp and matching reconciliation release ID/manifest SHA with the five engine timestamps.

Thus the allowlist is 37 paths. Some may already be byte-identical and need no Git diff. The review tree intentionally contains neither active pointer nor official heartbeat. Existing historical rows in all eight raw ledgers remain byte/field-exact prefix; their files are advanced only by the verified fresh append. The corrections live in the separate views and sidecars, never overwrite the historical canonical prefix. Prior official Git commits preserve the original archive. No force push.

After that authorized official commit, trigger the dashboard under its reviewed workflow. It restores one exact paper-results commit and all eight canonical hashes, reconciled active pointer, manifest and view files. It must recheck the official raw/active generation lease immediately before its ordinary fast-forward dashboard commit, or refuse to publish stale dashboard data. Existing dashboard output paths: `dashboard/dashboard_data.json` plus its normal static assets (`index.html`, `app_v2.js`, `nevryn.css`, `layout_fix.css`, `layout_fix.js`, `backtest_only.js`, `paper_classic.css`, `paper_classic.js`, `v99_research.js`, `v98_research.js`, `app.js`, `styles.css`). This is a separate normal dashboard commit, not a new canonical paper history commit. The browser loads reconciled ledger bytes by exact source Git commit and verifies SHA256; if the live pointer is suspended/mismatched or bytes are tampered, it suppresses operations and warns rather than silently falling back to the bad raw history. ChatGPT-hosted dashboard/source deployment requires a separate check of which published consumer reads this GitHub output; do not alter Site hosting until explicitly authorized.

## Rollback
After owner authorization, a rollback is a single new fast-forward commit changing only `reports/reconciled-v1/active.json` from ACTIVE to SUSPENDED using the reviewed pure suspension contract (record reason and workflow run ID). Never reverse or erase the eight canonical ledgers or rewrite the official heartbeat. Automatic continuation is blocked and dashboards refuse to publish a new mixed generation; a previously rendered immutable view remains dated/stale and operations fail closed when observing the suspended pointer. A later explicit reactivation requires a fresh verified candidate. No force-push.

## Current review evidence
- Full strict candidate gate 51626495105 and independent reader 51626733620 passed without official publication.
- Review bundle 51628039569 passed strict fresh gate on retry 51625147094 artifact 17783538511, through 24 Dec 15 UTC, fresh as of 16:48 UTC. Artifact 17784894581 contains a review-only tree and proposals, not an active pointer or official heartbeat.
- The proposed production workflow documents are YAML-syntax checked and isolated. The official original workflows remain unchanged.

## Updated release review checkpoint
[Final review-only run 51628657198](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51628657198) succeeded on latest completed retry 51626740219/artifact 17785710494. Release ID `reconciled-v1-20261224T15-df63699b4783`, cutoff 2026-12-24 15:00 UTC (=12:00 São Paulo), fresh and exactly the latest closed UTC hour as of 16:52:01 UTC. Review-only artifact `17786025694` (3,087,448 bytes, expires 23 Jan 2027) stores the 35-path proposed tree, gate result, separate sidecars/verified render digests, inactive pointer/heartbeat/rollback proposals. The exact 35 file hashes, gate/proposal hashes and current official baseline are in `PAPER_RECONCILIATION_RELEASE_REVIEW_RECEIPT_20261224.json`.

The final CI additionally exercised the pure activation contract: it rejected missing authorization, automatic continuation without existing owner-authorized active release, and stale cutoff; a simulated authorized active pointer passed the read-view manifest and browser tests, a simulated suspended pointer blocked new dashboard builds, tampered canonical or verified view files and missing active pointer failed closed. Both official/proof checkouts remained untouched. No active pointer or heartbeat exists inside the proposed tree. As soon as the next UTC hour closes, this review bundle is no longer a fresh release and the latest retry artifact must be reverified before any authorized apply.
