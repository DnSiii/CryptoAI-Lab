# V99 R106 native L2 historical payload and single-day reconstruction checkpoint

**DATA ONLY / NO FINANCIAL EPOCH / NO FILL SIMULATION / NO ORDERS / NO PROMOTION.**

The full official TRAIN listing census (134 metadata requests, 0 unknown; 275/661 listed days per leg, 386 without listings; [CI 51629637742](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51629637742), artifact 17786430620) yielded 1,100 public archive listings. A source-only deterministic selector chose the smallest published sizeMB, lexical tie-break, unrelated to prices or returns.

- [CI 51632108547](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632108547) SUCCESS recorded the correct transport cap veto: published 28.89 sizeMB was >30,000,000 actual Content-Length. No bytes acquired then.
- [CI 51632225633](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632225633) SUCCESS: one corrected operational byte cap 32,000,000 for the same listing and safe tar.gz parser; exactly 30,288,119 bytes from `static.okx.com`, original SHA-256 `7ef6dd1af9a2e3800a4c2263f817527434ca31d8e93b3dc0681931003188b83e`. ETH-USDT spot 2023-08-12 full-day declared archive, one 260,005,546-byte member. Original compressed bytes + receipt retained [artifact 17785853646](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632225633/artifacts/17785853646).
- [Independent CI 51632503504](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632503504) SUCCESS: reverified immutable artifact metadata and original raw SHA, full archive member SHA `3e212650e6a6a4a03a02dc58a330e4b8a7e69e972be471f853d4abca883baa10` and reconstructed all 1,657,831 ordered native L2 records using independent Decimal sorted-price maps. No cross/lock, no empty sides, no unknown level deletion, no timestamp regression or adjacent duplicate timestamp, 400 bid and ask depth. Report in [artifact 17786847802](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51632503504/artifacts/17786847802).

| Metric | Original ETH-USDT spot native archive day |
|---|---:|
| Snapshot records | 1,440 (one per minute) |
| Incremental update records | 1,656,391 |
| All records | 1,657,831 |
| Earliest timestamp UTC | 2023-08-12 00:00:00.017 |
| Latest timestamp UTC | 2023-08-12 23:59:59.992 |
| Maximum observed timestamp gap | 1,690 ms |
| Timestamp regressions / wrong declared date | 0 / 0 |
| Crossed/locked or empty reconstructed books | 0 / 0 |
| Unknown level deletions | 0 |
| Exact record fields | action, asks, bids, instId, ts |
| Venue sequence or checksum fields present | NO |

This is much stronger than metadata-only evidence for the one source day: actual original native book data and deterministic source replay. **However it is not exchange-certified sequence continuity or executable fill evidence.** The supplied archive omits sequence IDs and checksums, so monotonic archive timestamps cannot prove no intermediate venue updates were lost; [official books API documentation](https://www.okx.com/docs-v5/en/) describes sequence IDs for validating incremental sequencing. It also lacks strategy-side queue, order acknowledgments, realized fills, fee tier, exact account position and funding marks. Missing 386 historical days remain a hard blocker for complete TRAIN L2; selected day covers just one leg. Never extrapolate or bridge missing dates; no full 235.5 GB download or paid source acquired. Continue native public prospective continuity separately; partial historical source can support a properly segregated source-feasibility diagnostic only.
