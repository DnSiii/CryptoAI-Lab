# V99 R106 original native trade, candle and L2 cross-source diagnostic

**DATA ONLY. No strategy fill/PnL, no order, no validation/holdout, no promotion.**

Existing native L2 source selected ETH-USDT spot 2023-08-12 UTC as smallest provider listed file, not a performance date. Its original book artifact 17785853646 has 1,657,831 actual original records independently replayed, 1,440 snapshots, no crossed/empty reconstructed book, no native seqId/checksum.

1. [CI 51632936125](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632936125) SUCCESS queried exact official public trade listing for two UTC+8 dates enclosing the chosen UTC day, downloaded two original ZIP files (408,777 and 325,369 bytes) from `static.okx.com`, no paid source. Original archive receipts in [artifact 17787985493](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632936125/artifacts/17787985493).
2. [Independent CI 51633182428](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51633182428) SUCCESS verified source hashes and exact schema instrument_name,trade_id,side,price,size,created_time. 74,737 original records over both local dates; 35,108 exact trades for UTC day, no duplicated trade ID, no local-date mismatch. Independently reverified 636-page original four-leg TRAIN candle source. All 24/24 hourly OHLC match exactly, base/quote volume exact 19/24; remaining five only decimal rounding (full exact deltas preserved, no interpolation). Source side field 20,646 buy / 14,462 sell, not independently bound to aggressor semantics. All normalized original selected-day rows + full audit retained [artifact 17787003042](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51633182428/artifacts/17787003042).
3. [CI 51633428461](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51633428461) SUCCESS aligns every one of 35,108 original public venue trade records to the last **strictly preceding** source L2 book record, replaying all 1,657,831 original records. Zero without prior quote. Same timestamp book record exists for 1,451 trades, explicitly excluded from prior alignment. All lag values positive, min 1ms, median 27ms, p95 267ms, p99 500ms, max 1,320ms. [Artifact 17787896644](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51633428461/artifacts/17787896644).

| Observed venue trade price vs strictly earlier archived quote | Count |
| --- | ---: |
| At prior ask | 19,114 |
| At prior bid | 12,491 |
| Inside prior spread | 37 |
| Above prior ask | 1,532 |
| Below prior bid | 1,934 |
| Total | 35,108 |

3,466 (9.87%) actual trade records lie outside the strictly prior observed BBO. This is **not** an observation of strategy slippage or venue error: changes between observations, distinct source arrival clocks, asynchronous tape and books, aggression/sweeps, and absent sequence provenance may contribute. The result directly illustrates why even real historic BBO must not be treated as guaranteed execution and why using same-time / later quote would create causal risk.

The same-day native source coherence is materially stronger than metadata alone. It neither supplies the 386 missing TRAIN L2 days nor authenticates historical native fee tier, exact funding marks, actual strategy positions/fills, clock delivery, exchange sequencing or receipt ordering. No inferred fills from candle or quote; no performance/promotional claim. Future source-specific research must keep native tape, quotes, and execution/account provenance separate. Official V99, Frozen, paper, main, V98 untouched.
