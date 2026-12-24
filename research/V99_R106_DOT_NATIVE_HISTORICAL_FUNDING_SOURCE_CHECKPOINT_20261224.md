# V99 R106 public OKX historical funding archive: source advance, no economics

Two data-only CI runs established free first-party source payload and explicit time coverage:

- [CI 51631415308](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51631415308) SUCCESS: original metadata artifact 17786090915 verified, capped HTTPS downloads returned 42/42 exact provider-listed BTC/ETH perpetual archives (Jan/2022–Sep/2023, UTC+8 monthly files wholly within TRAIN), no request failures; 56,274 compressed bytes and 3,730 CSV rows. Original compressed bytes, exact source URL, SHA-256, member hash, header and receipt preserved in [artifact 17787085648](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51631415308/artifacts/17787085648), digest sha256:79c3f5b1931cef924e6b5147717d06109d8e86a8ffe558066204e798011ba59e.
- [Independent CI 51631722657](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51631722657) SUCCESS: original artifact metadata, all archive/member hashes, exact header instrument_name,funding_rate,funding_time, instrument identity, finite Decimal rate, all 3730 Unix-ms timestamps and local listing month reconciled. No duplicate, no overlap outside TRAIN, no month mismatch. Explicit observed event CSV plus missing reference timestamps in [artifact 17786683626](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51631722657/artifacts/17786683626).

| Observed public archive metric | BTC-USDT-SWAP | ETH-USDT-SWAP |
|---|---:|---:|
| Original unique observations | 1,865 | 1,865 |
| Earliest timestamp UTC | 2022-01-16 16:00:00 | 2022-01-16 16:00:00 |
| Latest timestamp UTC | 2023-09-30 08:00:00 | 2023-09-30 08:00:02 |
| Exact match to 1,983-point nominal 8h TRAIN reference | 1,863 | 1,689 |
| Nominal reference absent at exact timestamp | 120 | 294 |
| Off-reference observations | 2 | 176 |
| Duplicate observations | 0 | 0 |

1,690 exact shared timestamps. BTC and ETH both exhibit one 16h observed gap, other irregular spacing, ETH substantial second-level jitter. **A nominal reference is NOT the certified venue settlement schedule.** No index snapping, rate fill-forward, synthetic funding event, or assumptions about event simultaneity. Exact publication availability to historical decision is not proven by archive timestamp.

Provider's [historical market data page](https://www.okx.com/historical-data) advertises perpetual rates from March 2022 but actual listed original archives returned earlier data (Jan 16, 2022). Preserve receipt-based scope, not marketing promise. [Official funding API specification](https://my.okx.com/docs-v5/) distinguishes predicted `fundingRate`, actual `realizedRate`, `fundingTime` and potentially variable funding intervals. CSV header `funding_rate` alone does not bind predicted vs realized semantics, trade-level position eligibility or account-specific cashflow. Public source is first-party HTTP, not exchange-signed financial evidence.

**No promotion / no strategy trial / no complete TRAIN funding source.** The first 38+ days remain missing; last boundary local Oct 1 file was intentionally not fetched to avoid access across VALIDATION. Historical exact mark at funding, native fee/position/margin, fill/slippage and L2 continuity remain absent. Original public funding bytes are now a documented research source, not permission to relabel accounting or replay rejected F1/F3. Next step: new source-backed preregistration only with a distinct mechanism and independently verified appropriate semantics; forward continuity capture remains separate. No changes official V99, paper, Frozen, main or V98.
