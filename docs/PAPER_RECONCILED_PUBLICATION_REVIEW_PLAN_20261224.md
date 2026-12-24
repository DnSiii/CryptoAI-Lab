# Reconciled paper output: review and prospective publication plan

**Current authorization: investigate, build and test candidate separately only. Do not merge, deploy or publish.**
This plan intentionally does not modify the eight canonical paper ledgers, the
official heartbeat, Frozen configuration, real order locks, or default branch.

## What is reconciled
The old continuation merge rounded a segment-normalized order value, scaled the
display, and left the unrounded value in segment-normalized units. The visible
mismatch count is 1,969. A further 34 raw values were affected even though
two-decimal rounding happened to coincide; their independent historical cutoff
receipts prove the same old merge and their raw units also need correction.
The three zero-display V16 legacy rows before November were reconstructed in
frozen historical source replays with exact archived curve/decision equality.
They require a distinct repeated replay proof before inclusion. Full candidate
patch coverage is therefore 2,006 adjustment rows (1,969 visible, 34 coincident,
3 exact recovered raw), not 2,006 trades or changes in profit. Capital, profit,
positions, market inputs, trade identities and timestamps remain canonical.

## Proposed append-only publication architecture (only after explicit authorization)
1. Freeze the original canonical `paper-results` head and archive its exact
   commits/blobs as the historical reference. No force-pushes or modifications
   to previously published order rows, equity, capital, trades or decisions.
2. Produce a fresh official market-data-only candidate in the existing frozen
   paper process, with real orders disabled, capturing the original archived
   base and the new append as a separate reviewed artifact.
3. Run the original `verify_published_paper_history.py` directly over all eight
   canonical histories plus the new tail. They must remain append-only and
   the original published prefix must be byte/field identical. Run the
   original six safety/freshness verifiers, unchanged, against a separately
   staged reconciled view backed by immutable archive/append hashes.
   The strict monetary gate and all adversarial proof tests must pass.
4. Produce the candidate sidecars with exact patch identity, prior values or
   field absence, new values and provenance. Freeze a sidecar manifest
   with the canonical baseline blob and canonical candidate ledger SHA256
   and projected-view SHA256. Require independent review of the artifact
   and code revisions and confirmation that current market timestamp is fresh.
5. Publish only after approval into a dedicated versioned reconciliation
   namespace (e.g. `reports/reconciled-v1/` + correction sidecars and the
   manifest), with original raw canonical ledger files retained. If the
   authorized workflow also advances canonical paper, it may **append only**
   to those original files and atomically point the separately published
   reconciled read view at the matching canonical candidate. Never rewrite
   original historical adjustments or weaken/rewrite safety verifiers.
6. Update dashboard consumers explicitly to the reconciled view only after
   review. Display provenance and distinguish retrospective gap recovery
   from observed live paper. Keep the previous pointer available for rollback;
   rollback restores an earlier view/pointer and never erases transactions.
7. Verify the resulting official heartbeat, all eight ledger timestamps,
   manifests, dashboard displayed timestamps and continuity after approved
   publication. A candidate gate or green CI is not official publication.

## Prerequisites for an actual release
- Independent repeated replay must reproduce both exact historical manifests,
  both full archived decision/equity curves and three exact unrounded raw values.
- Reconciled projection candidate gate must pass for a non-archived append and
  all six unchanged safety verifiers plus continuity.
- Re-run on the latest fresh source artifact immediately before an approved
  publication; an older December 24 artifact proving correctness is not
  proof of the newest market hour.
- Explicit authorization for any merge, deployment or official publication.
- No real trading or Frozen candidate change under this recovery plan.

## Verified candidate checkpoint (24 December, 16:40 UTC)
- Two exact historical frozen source replays succeeded, and the repeat used explicitly fetched immutable Git archive objects rather than the previous raw HTTP retrieval: [first 51624536229](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51624536229), [repeat 51625920590](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51625920590). Both data manifests and every historical archived equity/decision row match. The three raw V16 amounts are exact repeated candidate outputs, all strictly between R$0 and R$0.005. They are pinned in `v16_recovered_zero_receipts.json` and `v16_three_recovered_raw_sidecar.json`.
- [Full candidate gate 51626495105](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626495105) succeeded on failed-run artifact 17783533027, source run 51623393931. All eight canonical append histories are unchanged before cutoff; actual candidate extends through **2026-12-24 15:00 UTC** (12:00 SP). Original six safety and continuity verifiers passed, all six code blobs and frozen config blobs are unchanged, 11 adverse cases rejected, 2,006 historical patch rows, complete monetary integrity=true, unresolved=0, candidate quality gate=true. Archived-only fixture correctly rejected the fresh-candidate gate.
- Review-only artifact 17785121677 contains the four materialized sidecars, manifest and gate results (expires 2027-01-23). Manifest hashes all eight canonical candidate inputs; no canonical ledger or official heartbeat was published.
- [Independent read-view reconstruction 51626733620](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626733620) reproduced all four projected output digests from the exact artifact bytes and sidecars, rejected 16 tampering cases, verified all eight canonical hashes unchanged. The read-only renderer can reconstruct the separate view, never editing canonical files.
- Rechecked official `paper-results/reports/paper_runtime_status.json`: the official timestamp is still 2026-11-27 01:00 UTC for all five named engines. **Candidate passed; official recovery and publication have not occurred.**

The exact artifact IDs, run/job IDs, manifest and view hashes are in `research/paper_reconciliation_20261224/reconciled_candidate_gate_receipt.json`. Before approving publication, re-run the strict candidate gate against the then-newest fresh failed-run/paper candidate artifact, preserving the same original cutoffs and proof receipt scope; stopping or changing the existing official workflow is beyond this audit authorization. No automatic publication is configured on this branch.
