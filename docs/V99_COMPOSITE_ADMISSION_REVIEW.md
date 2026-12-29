# V99 composite admission review — 2026-12-29

**REVIEW ONLY — synthetic code integrity check.** This is not a strategy
upgrade, a validated forward result, an order authorization, or permission
to resume any market-data workflow. Original baseline, official histories,
frozen engine/parameters, and production gates remain untouched.

In both historical and paper V99 composite wrappers, the prior code
inner-joined and silently dropped unavailable timestamps, accepted
negative fees, accepted out-of-bounds target weights by clipping, and
could allocate capital to a sleeve whose source equity had already reached
zero. Nonfinite input could yield an invalid transfer-cost result.

The proposed admission rejects incomplete/hourly-inconsistent samples,
invalid source equity/position/target values, nonpositive or noninteger
rebalance periods and invalid transfer cost. Ruin is held for a separately
reviewed policy instead of silently resurrecting a sleeve. Valid ordinary
capital arithmetic is preserved. No strategy retuning and no simulated
performance ranking. Source snapshots and synthetic review in private archive.

Local exact-source comparison: 240 normal deterministic 240-hour
composite comparisons across both modules bit-exact; 54 bad-input cases
rejected; full build entry on two fictional 850-hour feeds bit-exact.
No real market data accessed or generated. Re-run branch regression:

    PYTHONPATH=src python -m unittest discover -s tests -p 'test_v99_composite_admission.py' -v

Keep review separate from main. Do not merge or drive operational jobs
until separate independent dataset rights, audit and release approval.
