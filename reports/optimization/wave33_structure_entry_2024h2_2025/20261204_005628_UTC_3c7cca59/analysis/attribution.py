"""Summarize matched MT5 positions and link the previously identified 108 old entries."""
from pathlib import Path

import pandas as pd


HERE = Path(__file__).resolve().parent
BATCH = HERE.parent
REPORTS = BATCH.parents[2]
audit = pd.read_csv(REPORTS / "backtest/analysis/wave33_wave1_definition_20261130/positions.csv")


def summaries(pairs, window, cohort):
    records = []
    for (old, new, category), rows in pairs.groupby(["before", "after", "category"]):
        a, b = rows.old_net_r, rows.new_net_r
        paired = a.notna() & b.notna()
        records.append(dict(
            period=window, cohort=cohort, before=old, after=new, category=category, records=len(rows),
            old_n=a.count(), old_wins=(a > 0).sum(), new_n=b.count(), new_wins=(b > 0).sum(),
            same_outcome_wins=(paired & (a > 0) & (b > 0)).sum(),
            win_to_loss=(paired & (a > 0) & (b < 0)).sum(), loss_to_win=(paired & (a < 0) & (b > 0)).sum(),
            old_sum_r=a.sum(), new_sum_r=b.sum(), delta_r=rows.delta_r.sum(), delta_usd=rows.delta_cash.sum(),
            later=(rows.entry_shift_minutes > 0).sum(), earlier=(rows.entry_shift_minutes < 0).sum(),
            median_minutes=rows.entry_shift_minutes.median() if paired.any() else None,
            old_median_planned_r=rows.old_planned_tp_r.dropna().median() if a.count() else None,
            new_median_planned_r=rows.new_planned_tp_r.dropna().median() if b.count() else None,
            old_median_apex_r=rows.old_apex_room_r.dropna().median() if a.count() else None,
            new_median_apex_r=rows.new_apex_room_r.dropna().median() if b.count() else None,
        ))
    return records


def main():
    output = []
    for window in ("year2024h2", "year2025"):
        folder = BATCH / window
        pairs = pd.read_csv(folder / "matched_positions.csv")
        positions = pd.read_csv(folder / "positions.csv")
        for (old, new), rows in pairs.groupby(["before", "after"]):
            for col in ("net_r", "net_cash"):
                difference = positions.loc[positions.arm == new, col].sum() - positions.loc[positions.arm == old, col].sum()
                assert abs(difference - rows["delta_r" if col == "net_r" else "delta_cash"].sum()) < 1e-7
        output.extend(summaries(pairs, window, "all"))
        baseline = positions.loc[positions.arm == 0]
        ref = audit.loc[audit.period == window]
        assert set(baseline.setup_id) == set(ref.setup_id)
        not_broken = ref.loc[~ref.closed_past_at_least_once_by_signal]
        selected = pairs.loc[(pairs.before == 0) & pairs.after.isin([2, 3]) & pairs.old_setup_id.isin(not_broken.setup_id)]
        assert all(len(g) == len(not_broken) for _, g in selected.groupby("after"))
        output.extend(summaries(selected, window, "old_line_unbroken_by_signal"))
    pd.DataFrame(output).to_csv(HERE / "attribution.csv", index=False)


if __name__ == "__main__":
    main()
