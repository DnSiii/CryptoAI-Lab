# Recovery projection proof — 24 December 2026

**Status: no merge, no publication, no real orders.** This branch is isolated.

## Fully independent publication receipts
The original shared-cutoff diagnosis has now been substantiated by per-engine own ledger publication headers (347 V13 receipts checked, an additional 993 V14-V16 headers fetched beyond the 42 previous samples). The exact preceding/succeeding commit, ledger blob SHA, cutoff, through-time and local-engine capital were checked against each engine's immutable final curve for every affected hour.

| Engine | Affected decision hours | Independently accounted adjustments |
|---|---:|---:|
| V13 | 187 | 370 |
| V14 | 191 | 539 |
| V15 | 192 | 535 |
| V16 | 193 | 525 |

All 1,969 historically scaled raw/display mismatches reproduce the old double-rounded merge of a segment-normalized raw amount with the capital at the publication cutoff.

The strict default auditor is unchanged in its acceptance rule. V13/V14/V15 pass the exact independent receipts. V16 has 3 legacy zero displays with no raw proof, unrelated to the 525 scaling defects. An explicit pinned incomplete diagnostic mode records these as unresolved and computes the 525 proven sidecar changes, never claiming complete integrity. The candidate projection changes only the two fields of each proven row and reverses its own changes to prove all other fields equal the canonical ledger. Appended rows must pass strict new raw/display/side checks.

## Real CI, not just unit tests
- [Archived fixture CI 51623265075](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51623265075) and [rerun at updated script 51623384502](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51623384502): SUCCESS. Runs the original history checker on the canonical archive, then the six original safety verifiers on the separately staged candidate bytes. The old V13 verification defect is reproduced on original bytes. Production-like gate exits 2 on unresolved historical raw and archive-only data.
- [Failed-run artifact CI 51623442966](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51623442966): SUCCESS. Read-only GitHub Actions downloaded exact artifact 17780811922 from failed run 51615923410. Its embedded baseline matches the official archive byte-for-byte for all eight tracks. The unchanged published-history verifier confirmed a clean preserved prefix. The actual failed-run append goes through 2026-12-24T14:00:00Z for every track. New decision counts: V13 221, V14 226, V15 233, V16 226, core comparator 221, opportunity comparator 21, combined comparator 232; V99 composite advanced to the same cutoff. Six original official verifiers passed on the candidate view. Strict production-style gate still exits 2 because V16 has the three unresolved legacy raw values. No official heartbeat or result was advanced.

The CI fixture success means the audit behaved correctly including expected refusal of the release gate; it does **not** mean this software was published or approved for production.

## Three unresolved V16 original order amounts
- 18 September 07:00 UTC UNIUSDT, first published in recovery from 16 September 14:00 to 1 October 11:00 (source run 36860634807, code 857a1cdbfa4db06e2fef22d00392eb5cec78c194).
- 4 October 04:00 UTC BTCUSDT and 7 October 17:00 UTC ETHUSDT, first published in recovery from 1 October 16:00 to 13 October 15:00 (source run 38431286838, code 9771f35e9baa53d212b77458876ee3aa5f7071cc).

The first-publication ledger blobs and previous cutoff ledger blobs are pinned in the unresolved receipts. Both historical workflows uploaded audit artifacts, but those artifacts are now absent from the API; retrieved original logs contain no exact raw/order notional for these events. The stored eight-decimal position weights are not exact raw execution notionals. Do not create values from rounded weights.

[Historical forensic replay 51624143677](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51624143677) attempts public canonical reconstruction, truncation to each historical cutoff, and exact execution of the two pinned historical source commits and historical dependency versions. It must reproduce the entire archived decision and capital curves exactly before it is permitted to emit candidate raw values. This is forensic verification, not a revised strategy or permission to publish.

If this exact replay fails, recover the original canonical market cache or independently authenticated historical inputs/engine checkpoints. Do not relax the official verifier or rewrite the old paper. A separate review and explicit publication approval remain required even if these forensic amounts can eventually be proven.

## Forensic retry checkpoint
The initial forensic run 51624143677 reconstructed and truncated 96 public canonical input files at both cutoffs but failed before the engine executed: sparse historical checkouts omitted the checked-in frozen component snapshot, producing KeyError 1428. The component exists in the identical historical blob `04ede2be701818d396cd3806c32942332bb7efb9` in both historical source commits. The working branch now includes the frozen report checkout and narrows the final guard to actual source/ledger writes; a local sync report is expected and never published.

- Corrected forensic workflow commit: `6a64fd98f54e1f9e16229d62859052ef667c2775`
- [Corrected forensic run 51624536229](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51624536229)
- Resume by checking that exact run's jobs/logs. A success headline alone is not sufficient: require `EXACT_ARCHIVED_REPLAY_MATCH_CANDIDATE_ONLY` for each relevant case and confirm exact archived equity and decision counts plus all three candidate raw outputs. Pin and independently verify any candidate values before generating a new sidecar. If source-replay data differs, fail closed and seek the original authenticated canonical cache. No permission to publish or merge is implied.
