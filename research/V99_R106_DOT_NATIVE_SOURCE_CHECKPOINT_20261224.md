# V99 R106 isolated Dot source-evidence checkpoint — 2026-12-24

**Research only: NO promotion, NO official paper changes, NO real orders. No economic trials or holdout access.** This branch is separate from the research branch at `afbacc96ef1327dbb168817c95b197646816d54c`; no code is merged into the original research branch, main, Frozen, or paper-results.

## Evidence verified in this cycle

- Legacy R106 paper CI [51609514260](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51609514260) failed correctly before paper replay: the old five-track references cross the paper boundary, and F1/F3 have capped legacy operations. Source proof SHA256 `f188c4d95761c4ddf4719f4d86bfab0faa54a65f79d576f42ce3cc4f09e17089`. No candidate can make that unchanged epoch admissible.
- Independently ran the existing durable-chain audit locally against immutable receipt branch head `c1f35043ce60462846649bfd3fca15698df068e7`: 305 paired UTC hours / 1696 observed-span hours; 1391 hours lack a pair; 40 adjacent candle continuity links pass; 11 original pairs quarantined for clock skew >25 min; 222 same-run pair claims but longest same-run claimed consecutive continuity = 1 hour (0 consecutive links). Last pair 2026-12-24T11 UTC. No missing-hour reconstruction.
- Read the real GitHub workflow run metadata. Latest 10 scheduled invocations each for hourly source receipt, native terms and pair audit were successful, but their *actual* execution gaps were often 4–8h. On 24 Dec source ran 03:41 and 11:54Z; native terms ran 03:41 and 10:56Z; as-of pair audit ran 01:56 and 09:25Z. The separate same-run paired capture workflow had one push run (11 Nov) and no scheduled runs. Merely labeling a task hourly does not attest every hour.
- Dot's direct cloud GET to official OKX public funding-rate-history returned 403. No evasion of provider restriction was attempted. GitHub Actions continued to use the existing lawful official public HTTPS source.

| Original evidence | CI | Verified observations |
| --- | --- | --- |
| Public actual rates + mark snapshots + L2 quotes + clocks | [51626118098](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626118098) **SUCCESS** | 10 tests; 5 swaps; 40 actual public-rate rows; 17 raw objects; raw-byte manifest replay. Artifact **17783379762** |
| Original event time and adjacent 1-minute mark observations | [51626423985](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626423985) **SUCCESS** | 6 tests; 5 latest public settled-rate events with exact adjacent closed mark candles; 7 mark/clock raw objects alongside renewed rate capture. Artifact **17783538456** |
| Same-run one-hour all source types integrated | [51626696100](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626696100) **SUCCESS** | 16 tests; five markets + native contract terms + 40 actual public funding-rate rows + 5 event mark minute pairs + depth quotes. End 2026-12-24T16:39:43.367394Z; latest close 16:00Z; next eligible causal boundary 18:00Z; artifact **17784492033** |

Public funding history's `realizedRate` is the actual market-wide rate as documented by [OKX](https://www.okx.com/docs-v5/en/#public-data-rest-api-get-funding-rate-history), not a particular account's cashflow. Mark candle observations are *not* guaranteed settlement bounds or exact marks. Public quotes are not fills. These captures all occurred during 16Z, so they are not counted as consecutive hours.

## Immediate next invocation (strictly after 17:00Z and fresh confirmed 17Z candles)

Create/update `research/v99_r106_dot_adjacent_wake.json` **on this isolated branch only**:

```json
{"previous_run_id":"51626696100","previous_artifact_id":"17784492033"}
```

The push-triggered isolated workflow `.github/workflows/v99-r106-dot-native-bundle-continuity.yml` (commit `6354f791cf59f504fa1a1e27bc3e65d5637c8e50`) checks baseline run and artifact metadata via GitHub read-only token, downloads the previous original bundle (not a fabricated fixture), captures the full new hour, and requires two distinct workflow IDs, strictly adjacent UTC capture buckets and confirmed market closes, stable original overlapping OHLCV, actual rate value overlap, and unchanged repeated event mark observations. CI retains current raw objects even when this gate rejects. Do not count same-hour repeats or gaps as consecutive; if late/blocked, retain the new verified single-hour source as the next baseline and start a new pair. Do not backfill.

For further distinct-hour captures choose the matching prior **successful** immutable bundle artifact ID and edit wake JSON with the latest SHA. Each new push is an explicit source-only capture, not paper, and no modifications to main are required. The first-party HTTP data are not independently exchange signed. Even a two-hour continuity PASS does not authorize a financial epoch or transfer a Binance model to OKX.

## Remaining decisions

The old immutable R106 research epoch cannot be resurrected. A new native prospective epoch needs a separate, causal, predeclared accounting architecture and original fee tier, executable position/fill evidence, exact settlement mark and position-specific funding cashflow reconciliation. Fee estimates, quote snapshots and public realized rates cannot satisfy those gates. Record those concrete dependencies. R106 strategy economic hypotheses remain TRAIN-only; D1/C1/D2/D3 remain rejected, and I1 still lacks 658/661 licensed Deribit historical days. No extrapolation or shopping without user authorization. No financial claim from structural CI or source evidence alone.

### Baseline integration control (verified after checkpoint)

[51627085385](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51627085385) **SUCCESS**. GitHub authenticated baseline artifact metadata and digest `sha256:7caa3eb44b36b52465ad1b8654c145c0cd77bbf6f3c57160e03df7e10d903e8c`, actually downloaded artifact 17784492033 read-only, regenerated full original bundle manifest, and explicitly rejected both duplicate run IDs and duplicate capture hours. This proves baseline artifact retrieval/negative-control gate, NOT a two-hour or economic pass. Wait until the next distinct real acquisition hour.

### Verified genuinely adjacent source hours, 17Z

CI [51630117856](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51630117856) SUCCESS verified all five raw official OKX closes exactly 17:00 UTC at 17:01:20.388Z, artifact 17786895213. Only after this witness the isolated wake file was created at commit cd00d1706f84da4ab543b6bcb4e97df931c37490. CI [51630251103](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51630251103) SUCCESS: `DATA_ONLY_TWO_CONSECUTIVE_NATIVE_SOURCE_BUNDLES_OBSERVED`, raw re-audited independently from prior/current artifacts, 16Z→17Z distinct runs, confirmed candles advanced exactly 1h; 20 stable candle overlaps, 40 stable actual public funding-rate overlaps, 5 stable repeated event mark-minute observations. Current capture end 17:02:00.249976Z, latest market close 17Z, earliest future decision 19Z. Artifact 17785712328; current manifest SHA256 2ab1a171427a392f1a8f995aa56ede6e2daee18c3975a2dd75ad8b46c927323a. This closes the *two-hour observed-native-public-source continuity* prerequisite, not economic eligibility or a new paper epoch. Existing single-bundle status flags are deliberately false until aggregate continuity comparison verifies them.

**Next actual hour:** after independently confirming the 18Z candle closed for all five contracts (current official source bytes + clock), update the existing `research/v99_r106_dot_adjacent_wake.json` on this branch using its current blob SHA, with `{"previous_run_id":"51630251103","previous_artifact_id":"17785712328"}`. Do not send duplicate requests in 17Z. The previous artifact has an extra continuity report at its root; the bundle audit compares exact original source subdirectories, preserving previous raw evidence. Repeat only one acquisition per real UTC hour, and stop/resume safely on missing hour, source revisions or provider refusal. No payment or real orders.

### Verified genuinely adjacent third source hour, 18Z

[CI 51639552462](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51639552462) SUCCESS witnessed raw official confirmed closes exactly 18:00 UTC across all five contracts at 18:00:46.912454Z, artifact 17788329693. Only after this verified closure, and matching old wake blob SHA 761da57b1339d32bc370aa03a4bc49c88f1dea3f, updated once at commit c198271d907df8fa7890efecf8fc4988139d81a0. [CI 51639675998](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51639675998) SUCCESS reproduced 17Z→18Z pair from actual distinct original artifacts, 20 stable confirmed candle overlaps, 40 stable actual public rate overlaps, 5 stable repeated funding mark-minute observations. Capture end 18:01:40.233436Z, source eligibility 20Z, current artifact 17788359888, current manifest SHA256 f59155920ca24c178239ac546f3d7186938408d35cae2d2e7eb63b3d3dd84537. The 16Z/17Z/18Z chain is three actual observations; not a financial epoch. Terms/quote/funding public receipts are not executed account evidence.

**Next distinct hour 19Z:** after raw official confirmed close witness for all five instruments, verify wake blob latest (now 1ef623db3494e1359064b530f54e4ac5bdad61b5) still points to 51630251103/17785712328; then update ONCE to `{"previous_run_id":"51639675998","previous_artifact_id":"17788359888"}`. Do not backfill or count repeated 18Z. No changes official paper/main or orders/holdout.
