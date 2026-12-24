# Paper order-notional reconciliation — 24 Dec 2026

## Scope and evidence
The official paper heartbeat remains on 27 Nov 01:00 UTC. Workflow 51617204610 completed with a failure in `verify_paper_cycle_v13.py` line 83 after the six engines ran. This is not proof that a V99 strategy failed. The branch `fix/paper-reconciliation-20261208` was identical to main at a078210 at audit time. That commit corrects new continuation segments but leaves published prefixes untouched.

The published immutable V13 Git blob is `1ba7530659c6f0711ceb2b3e74fd8a773954fa7b` (2,358,137 bytes). It contains 1,799 adjustments, 370 raw/display inconsistencies spanning 187 decision hours, 4 Nov 19:00 UTC to 27 Nov 01:00 UTC.

For all 187 hours, the preceding and succeeding ledger publication commits were retrieved from the actual paper-results commit history; their cutoff and terminal capitals were cross-checked against the immutable final equity curve. The attached receipt set records exact commit and ledger blob SHA identifiers. The legacy merge (before a078210) scaled only fields ending in `_brl` and left `order_value_brl_unrounded` in segment-normalized units. It also scaled a previously rounded display value, causing double rounding. Every one of the 370 mismatches exactly reproduces the archived displayed amount using the historic merge formula and the independently observed cutoff factor. No factor was selected from the order value to force reconciliation.

## Candidate-only correction
The proposed sidecar rescales the original raw notional with the verified historical cutoff factor, then rounds display once. It changes only the two order-value fields, not P&L, capital, positions, trades, returns, or equity. 101 of the 370 candidate displays differ by exactly R$0.01 (maximum), aggregate display change R$-0.19. That difference is NOT profit/loss.

Run from repo root with an immutable copy of the published V13 ledger:

```
python scripts/audit_v13_order_notional_recovery.py \
  /path/to/immutable/paper_v13_ledger.json \
  research/paper_reconciliation_20261224/v13_publication_receipts.json \
  > /tmp/v13-candidate-sidecar.json
```

Tested the actual committed CLI with pinned GitHub source and exact official ledger bytes: PASS 1,799 total, 370/370 explained, 101 displays, delta -0.19, max 0.01. Additionally tested rejection on omitted receipt, incorrect capital, non-distinct commit IDs and changed ledger bytes; all rejected.

The tool only emits a candidate sidecar. It cannot mutate or publish the official paper ledger. Its receipts should be independently re-fetched before any approved correction publication.

## Remaining scope
V14 has 539/2,235 inconsistencies; V15 535/2,299; V16 525/1,977. V99's composite ledger has no decision rows, so do not attribute those historical mismatches to it. Total 1,969 mismatches across V13–V16; the V13 proof here is not an approval of the other engines. Inspect the failed-run diagnostic artifact for the exact append, since the current audit only proves the pre-existing published prefix. Continue with independent V14/V15/V16 receipt audits and a separate provenance-aware correction view/epoch under review. No verifier relaxation, historical overwrite, merge, real orders, or publication performed.
