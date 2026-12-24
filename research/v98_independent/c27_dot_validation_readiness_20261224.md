# V98 Independent C27 — continuation audit / validation firewall (24 Dec 2026)

Status: **TRAINING ENGINE AUDIT ONLY.** No future observations, Phase083, external engine internals, real orders, deployment, selection or promotion. Diagnostic branch `research/v98-independent-dot-audit-20261224`, based on authoritative V98 head `4422a5edbe03103051c467dd5a0d830df3535b32`; research branch untouched.

## Verified evidence at handoff

- The authoritative V98 source head remained identical to 4422a5e at the start of this audit. CI [45335735090](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/45335735090) (24 Nov, completed SUCCESS) already tested fixed training source, native price/funding, and 15,048 continuation hours in two fresh interpreters for 1x, 2x, 4x, byte-identical economic rows. This was not pending execution, just pending independent validation.
- Candidate lock `6c609dac` original runner blob `e7228dc8`, current runner `a8de44e0`: compared retrieved source; imports, replay and run functions are text-identical. Post-lock change adds CLI checkpoint export; frozen C26 model and C27 governor still match locked blob hashes. Continuation kernel blob `dfcbed24` pinned separately.
- Existing locked training 27,048 hours (Dec 2022 warmup through 2025-12-31). All figures below are **same inspected training**, not forward profit or superior V98 proof.

| Cost stress | Final equity from 10,000 | Return | Max drawdown | Approx CAGR using 1096 days (2023-25) |
|---|---:|---:|---:|---:|
| 1x | 15169.21 | +51.69% | 13.44% | 14.90% |
| 2x | 15041.86 | +50.42% | 13.50% | 14.57% |
| 4x | 14904.88 | +49.05% | 13.60% | 14.23% |
| 8x | 14413.54 | +44.14% | 13.81% | 12.96% |
| 12x | 13789.28 | +37.89% | 14.02% | 11.30% |

These cost multiples multiply a 6bp modeled transaction cost, **not leverage**. Funds are not traded. Daily mark-to-market PF 1.2904 and 369/1096 positive days at 1x; 348 negative and 379 flat. Active-day win rate 369/(369+348)=51.46%, all-day 33.67%; do not equate. The older Phase241 family required >50% positive days of calendar days; C27 training gate checks positive net/every 4x annual fold, not the complete independent selection standard. Do not lower or silently reinterpret a precommitted threshold to approve this candidate. CAGR is descriptive and not a validated metric.

## New diagnostic implementation

- `v98_c27_independent_continuation_audit_20261224.py` independently recomputes open-to-open native price and funding, fees, unit-based prior queue, safety/strategic clock, drawdown, terminal close, and terminal carry for all five cost scenarios, checks fixed training split and fresh-process stitch against full frozen runner, and demands historical training manifest hashes before replay. Historical checkpoint pins for 1x/2x/4x, reconstructed and independently compared 8x/12x at the same untouched training cutoff.
- Adversarial synthetic unit tests reject tampered gross/funding/equity/fee/turnover, order-clock/off-clock buys, queue/terminal/carry corruption. CI [51626230872](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626230872) passed identity and all 3 tests, but failed before economic replay because original 30-day-retention pinned source artifacts 13444665313 and 13464271018 now return HTTP404. This is a genuine operational blocker.
- Fallback [51626430118](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626430118) at 23ba0c4: acquire original provider-checksummed 148 price + 148 funding monthly archives using existing V98 source tooling, training dates ONLY. Must reproduce EXACT historical canonical manifest hashes before replay:
  - clean4 prices 01e7bdeb8bcaf34ee898e322cf20f4479c0e25a9066b40f8cd2446286259f8a8
  - native funding f33094dfc065aa862a529d46f36e15f8a418ab085780214a0423488d2ff49622
  Preserve original provenance and canonical files in replacement artifact only when both match. Poll actual run/logs; never infer success from launch. Hash mismatch means STOP (provider archive revision or packaging difference must be independently audited, no silent substitution). New artifact references must be verified and communicated to authoritative research automation for any further replay.
  
## Independent validation remains locked

A source receipt claiming `window_precommitted=true` plus an arbitrary reference is not independent attestation. Current prospective modules return `economic_replay_allowed=false`; the continuation wrapper receives caller-provided digests and must not be presented as a release gate. Before any 2026+ data read, the research coordinator must separately record and authorize an immutable complete validation protocol:

1. Independent custodian provenance, untouched-data proof, explicit contaminated Phase083 intervals, exact validation start/end and untouched disjoint final holdout. Continuity from trained next-open state requires first prospective open 2026-01-01T00:00Z OR complete independently authenticated unscored chronological bridge; no invented reset, gaps or hand-waved carry. If contamination precludes this, freeze a prospectively seeded new candidate and do not call it C27 validation.
2. Exact exchange/product/1h Clean4 universe; no XRP/cross-exchange substitution. Raw archive SHA-256/checksum receipts and a complete native funding schedule per asset, including edge/interior events, native settlement chronology and evidence of schedule changes. Canonical conversion must be deterministic and fail on gaps or post-window bars. Metadata/read-only custody review must precede opening actual data.
3. All 1x/2x/4x/8x/12x fixed costs and native unscaled funding, explicit capital denominator, chronological fixed folds/regimes, exact causal boundaries, final mark convention, independent audit output schema. Define complete pass/fail thresholds before data, including growth, realistic costs, PF/payoff, all-day vs active-day positivity, drawdown, hard caps, concentration, tails, and regime coverage. Do not select thresholds to rescue known C27 training. Do not treat annual training diagnostic or 8x/12x stress as validation.
4. Export and independently bind a distinct terminal checkpoint for each of five cost paths, exact frozen code identity and source receipts. Verify handoff and perform independent accounting including starting carry, pending orders, price gaps, funding cashflows, queue and byte-identical reproducibility. A single caller-supplied digest is insufficient.
5. Separate frozen validation runner must report every preregistered metric and reject any failed gate, without access to final holdout. Results held by validation custodian, no feedback for tuning. Only after independent candidate gate passes may authorized external benchmark comparisons occur. Any new architecture/configuration requires separate preregistration and a genuinely untouched sample.

No independent window or gate is authorized by this readiness memo. No future data opened. No modifications to main, paper, Frozen, other engines, locked architecture or its primary branch.

## Completed evidence addendum (24 Dec, 13:42 SP)

- [51626430118](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626430118) **SUCCESS**. All 296 provider-checksummed monthly archives reacquired, both historical manifest hashes matched exactly, both original 1/2/4x checkpoint hashes and full frozen ledger outputs reproduced. All five independent cashflow/clock/carry audits PASS; each 15,048-hour straight replay and 6,000 + 9,048-hour fresh-process stitch identical to frozen reference. Additional 8x checkpoint SHA256 `07b73ae0f5facf7973a373c3c3f4caef239c838afbfa5fc27836b46bfa54a3a5`; 12x `46abc5af72c09d0ebde46606d76e1843b5ef94d9d83eb26b1d6051f125099cae`.
- Replacement restored canonical data + source receipt artifact **17784384588** (digest sha256:d6519eb41d1942eadfdb4b7e206b8a86aed112978056f27b38f0de15ca73e1a7, expires 2027-03-24). Audited result artifact **17784148732** (sha256:b76106edfc7f5ef337dae2fe889e22a9c8537710fbb5c8e1c48332437a245e36) same run. Authoritative research workflow must stop searching for expired IDs, accept this exact source run/branch+digest, resolve each manifest, and enforce historical manifest pins before reuse. Do not remove branch/provenance checks or permit arbitrary replacement.
- [51626900040](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51626900040) **SUCCESS**, 4/4 tests. New metadata-only opening gate binds the five independently reconciled training checkpoint digests to the precise 2026-01-01T00:00Z boundary and rejects a gap, swapped cost state, wrong source or wrong absolute index even with matching supplied digest. The helper cannot authorize future market reads. Independent custody/validation contract still absent.
- Five complete carry-state JSON exports: [51627058162](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51627058162) pending terminal at time of launch. Poll and use only upon success, matching all observed checkpoint SHA256 and verified parent artifact/run identity. Existing 8x/12x checkpoint hashes are training evidence only.
