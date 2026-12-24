# Q1 native spot convex cushion downside risk-budget — permanent TRAIN rejection

**NO RETUNE / NO PROMOTION / NO REAL ORDERS / NO HOLDOUT / NO PAPER ALTERATION.**

Ex-ante preregistration: [3735816](https://github.com/DnSiii/CryptoAI-Lab/commit/3735816bf152c50fbb40442ffc42c5523f70754d), before runner and oracle implementation; isolated branch `research/v99-r106-dot-cppi-native-train-20261224`.

Two deterministic runs used the same frozen Q1 rules. First run [51628478169](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51628478169) SUCCESS, artifact 17785259146. A second run [51628755150](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51628755150) SUCCESS, artifact 17784364163, changed only checkout fetch depth from full to 8 commits during first checkout. The two entire independent-verdict JSON log payloads are byte-identical; no strategy or cost parameters changed.

Original first-party four-leg archive independently authenticated 636 raw pages, 15,864 consecutive TRAIN hours per instrument across four legs, no missing hour, no validation or holdout. Preregistration/source date verified in Actions. Q1 spot uses BTC-USDT and ETH-USDT, conservative modeled execution costs (not historical real fills). The independent oracle separately recomputed every hourly signal, target, execution/cash/units, NAV, turnover, fee, risk state, regimes, terminal exit, passive envelope and gate using analytic piecewise fee solution rather than engine's bisection. Locally 16 model-only fee edge cases, t-1 future price perturbation, floor cash-lock mechanism also passed.

| TRAIN result, SIMULATED with modeled costs | severe 25bps per side | supersevere 60bps per side |
| --- | ---: | ---: |
| Total ROI | -17.5009% | -17.7767% |
| Hourly max drawdown | -19.8582% | -19.8847% |
| Positive folds | 1/5 | 1/5 |
| Worst fold | -10.6009% | -10.1201% |
| Daily profit factor | 0.760705 | 0.745840 |
| ROI excluding best single day | -20.3117% | -20.4954% |
| Positive active regimes | 1/6 | 1/6 |
| Entry count / daily adjustments | 1 / 631 | 1 / 631 |
| Modeled cost / initial 1 USDT | 0.0076336 | 0.0175364 |
| Cash-lock decision count | 0 | 0 |

Seven of nine numerical gates fail: positive return, >=4/5 positive folds, worst fold, PF, remove-best-day, strongest passive benchmark (cash beats this strategy), four of six positive regimes. Drawdown and entry/terminal gates pass. Original-source and independent accounting gate passes; native execution provenance absent. **Q1 PERMANENTLY REJECTED NO RETUNE.** The convex exposure mechanism managed downside relative to higher-loss passive spot assets but failed to produce growth or positive folds. It is not a profitable V99 architecture. Do not rescue by selecting a floor, multiplier, periods, threshold, fee rate, inversions or testing other variants post hoc.

## Source longevity
[CI 51628596823](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51628596823) SUCCESS: verified original artifact 12530930011 (expires 2027-01-21), 636 original pages, 15,864 TRAIN hours for each of four legs, 0 missing. Retained the original 641 files byte-identically with per-file SHA-256 manifest in same-repository artifact 17785602756 (fresh 90-day retention). This is source-only, no additional economic trial.

## Next research gate
A defensible new hypothesis needs a genuinely distinct independently sourced mechanism, not a new price threshold grid or an alteration to Q1. Secure original historical native execution, market depth/fee/margin/funding provenance before any promotion. I1 remains data/licensing blocked. Continue independent prospective public-source continuity in separate source-diagnostic branch. The validation/holdout remain sealed; no official paper/frozen/main/V98 modification.

### Read-only original Q1 failure attribution

[CI 51630339212](https://github.com/DnSiii/CryptoAI-Lab/actions/runs/51630339212) SUCCESS (artifact 17785109823) downloaded the original Q1 artifact 17785259146 and reconciled all 15,864 hourly rows per cost scenario; no additional economic trial, threshold selection or data access. Severe simulated ROI -17.5009% decomposes into mark-to-market effect -16.7376% initial capital and execution debit 0.7634%; supersevere -17.7767% = mark effect -16.0230% and execution debit 1.7536%. Mean daily target risk exposure only 8.6918% severe / 8.2122% supersevere, maximum 59.7223%, minimum 0.55% / 0.45%. The mechanism largely de-risked as its cushion deteriorated, but remained negative and failed growth requirements; the core failure was not merely costs. No posthoc parameter rescue. Rejection remains permanent.
