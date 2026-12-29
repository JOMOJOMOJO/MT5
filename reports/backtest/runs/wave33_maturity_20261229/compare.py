"""Compare the two reconciled MT5 arms, using the saved trade extracts only."""
import csv
import os
from pathlib import Path
from itertools import groupby

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
KEY = ["side", "origin", "signal"]


def read_arm(arm):
    tag = f"w33both_7036354{arm}"
    path = ROOT / tag
    df = pd.read_csv(path / "entry_changes.csv")
    trades = df.loc[df._merge != "left_only", KEY + [
        "setup_after", "at_after", "sample_after", "profit_after", "net_r_after", "tp_after"
    ]].copy()
    trades.columns = trades.columns.str.removesuffix("_after")
    deals = pd.read_csv(path / f"{tag}_raw_deals.csv", sep=";")
    ins = deals[deals.entry == "DEAL_ENTRY_IN"].set_index("setup_id")
    outs = deals[deals.entry == "DEAL_ENTRY_OUT"].set_index("setup_id")
    assert len(trades) == len(ins) == len(outs)
    trades["lots"] = ins.loc[trades.setup, "volume"].to_numpy()
    trades["exit"] = outs.loc[trades.setup, "time_msc"].to_numpy()
    assert np.allclose(trades.profit, deals.groupby("setup_id")[["profit", "commission", "swap", "fee"]]
                       .sum().sum(axis=1).loc[trades.setup])
    return trades.sort_values("exit")


def stats(df):
    p = df.profit
    loss_run = max((len(list(g)) for loss, g in groupby(p < 0) if loss), default=0)
    return dict(n=len(p), wins=int((p > 0).sum()), tp=int(df.tp.sum()),
                win_pct=round(100 * (p > 0).mean(), 2), net=round(p.sum(), 2),
                avg_r=round(df.net_r.mean(), 5), max_losses=loss_run,
                pf=round(p[p > 0].sum() / -p[p < 0].sum(), 4) if (p < 0).any() else None)


def b_flags():
    """Cache pre-order B decisions from A, where B was logged but not applied."""
    cache = ROOT / "a_checks.csv"
    if not cache.exists():
        path = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files/w33both_70363541_events.csv"
        with path.open("rb") as stream:
            checks = csv.reader((s.decode("ascii", errors="replace") for s in stream
                                 if b'"MATURITY_CHECK"' in s), delimiter=";")
            rows = [(r[4], r[3]) for r in checks if "A=0 " in r[3]]
        pd.DataFrame(rows, columns=["setup", "decision"]).to_csv(cache, index=False)
    checks = pd.read_csv(cache).set_index("setup")
    assert checks.index.is_unique
    return checks.decision.str.contains("B=1")


def main():
    a, ab = read_arm(1), read_arm(2)
    diff = a.merge(ab, on=KEY, how="outer", validate="1:1", indicator=True, suffixes=("_a", "_ab"))
    diff["delta_usd"] = (diff.profit_ab.fillna(0) - diff.profit_a.fillna(0)).round(2)
    flags = b_flags()
    assert set(flags.index) == set(a.setup)
    diff["b_at_a"] = diff.setup_a.map(flags)
    direct = diff[diff.b_at_a == True]
    assert (direct._merge == "left_only").all()
    print("B decisions in A", direct.groupby("sample_a").agg({"tp_a": ["sum", "size"], "profit_a": "sum"}))
    assert round(diff.delta_usd.sum(), 2) == round(ab.profit.sum() - a.profit.sum(), 2)
    diff.to_csv(ROOT / "a_to_ab.csv", index=False)
    same = diff[diff._merge == "both"]
    print("TP changes, lot changes", (same.tp_a != same.tp_ab).sum(), (same.lots_a != same.lots_ab).sum())
    print(diff.groupby("_merge", observed=True).delta_usd.agg(["size", "sum"]))
    rows = []
    for name, df in [("A", a), ("AB", ab), ("removed", a[a.setup.isin(diff.loc[diff._merge == "left_only", "setup_a"])]),
                     ("new", ab[ab.setup.isin(diff.loc[diff._merge == "right_only", "setup_ab"])])]:
        for scope, subset in [("all", df), ("from_2024_06_24", df[df["at"] >= "2024-06-24"]),
                              *df.groupby("sample"), *df.groupby("side")]:
            if len(subset):
                rows.append(dict(arm=name, scope=scope, **stats(subset)))
    summary = pd.DataFrame(rows)
    print(summary.to_string(index=False))
    summary.to_csv(ROOT / "arm_summary.csv", index=False)
    # Resample whole entry months to keep trades in the same month together.
    months = ab.groupby(ab["at"].str[:7]).net_r.agg(["sum", "size"])
    assert len(months) == 36
    sample = np.random.default_rng(332526).integers(0, len(months), (10000, len(months)))
    sums, counts = months.to_numpy()[sample].sum(axis=1).T
    print("AB mean R month bootstrap 95%", np.quantile(sums / counts, [.025, .975]))
    print("AB net without best trade / best entry month", ab.profit.sum() - ab.profit.max(),
          ab.profit.sum() - ab.groupby(ab["at"].str[:7]).profit.sum().max())


if __name__ == "__main__":
    main()
