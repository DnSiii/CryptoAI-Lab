# V99 checkpoint identity review — synthetic-only candidate

The paper incremental runner calls `continue_frozen`. A checkpoint whose parent and satellite state timestamps were one hour older than the published cutoff replayed an interval using the wrong carried aggregate capital; its intermediate continuation curve changed the cutoff row. Wrong composite timestamps and invalid rebalance countdowns (zero, fraction, boolean, greater than 720) were silently accepted. No evidence is asserted about real historical checkpoints.

The candidate validates outer and both sleeve timestamps against the published cutoff, and requires an integer countdown in 1..720, before replay. It neither repairs old records nor alters strategy or allocation. It preserves the earlier axis and composite-admission gates. The included deterministic 850-hour, 6-symbol fictional fixture builds actual V99, checks six malformed cases and two valid continuations across a rebalance against the uninterrupted calculation at tolerance 1e-12. Prior synthetic axis/composite regression was rerun unchanged.

Review branch only. No licensed market data, actual trading, paper publication, backtest performance claim, or deployment. Legacy checkpoint migration remains subject to the same fail-closed timestamp validation and requires separately audited source evidence.
