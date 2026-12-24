"""Bounded paired quote-path analysis. No order/native-strategy PnL claims."""
from pathlib import Path
import hashlib
import json
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
SOURCE = BATCH / "source"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(frame):
    cash = frame.net_cost_proxy.to_numpy(dtype=float)
    rr = frame.net_cost_proxy_r.to_numpy(dtype=float)
    ordered = frame.sort_values(["quote_exit_msc", "cohort_id"])
    current = longest = 0
    for value in ordered.net_cost_proxy:
        current = current + 1 if value < 0 else 0
        longest = max(current, longest)
    curve = np.r_[0.0, ordered.net_cost_proxy_r.cumsum().to_numpy()]
    return dict(n=len(frame), outcomes=frame.outcome.value_counts().to_dict(),
                priced_n=int(frame.quote_price_profit_r.notna().sum()),
                price_r=float(frame.quote_price_profit_r.sum()), price_cash=float(frame.quote_price_profit.sum()),
                historical_cost_proxy_r=float(np.nansum(rr)), historical_cost_proxy_cash=float(np.nansum(cash)),
                proxy_wins=int((cash > 0).sum()), proxy_losses=int((cash < 0).sum()),
                proxy_win_rate=float((cash > 0).sum() / len(frame)), proxy_mean_r=float(np.nanmean(rr)),
                average_positive_proxy_r=float(frame.loc[frame.net_cost_proxy_r.gt(0), "net_cost_proxy_r"].mean()),
                average_negative_proxy_magnitude_r=float(-frame.loc[frame.net_cost_proxy_r.lt(0), "net_cost_proxy_r"].mean()),
                proxy_pf=float(cash[cash > 0].sum() / -cash[cash < 0].sum()) if (cash < 0).any() else None,
                proxy_max_loss_streak=longest, closed_proxy_r_drawdown=float((np.maximum.accumulate(curve) - curve).max()),
                cost_status=frame.cost_status.value_counts().to_dict())


data, hashes, summary = {}, {}, {}
for mode in ("rr1", "w1"):
    path = next(SOURCE.glob("*_" + mode + "_fixed_entry_wave1.csv"))
    hashes[path.relative_to(ROOT).as_posix()] = sha(path)
    frame = pd.read_csv(path, sep=";")
    assert len(frame) == 347 and frame.cohort_id.is_unique
    assert frame.outcome.isin(["TP", "SL", "TIME_LIMIT_24H"]).all()
    assert frame.quote_price_profit_r.notna().all()
    data[mode] = frame
    summary[mode] = stats(frame)
    print(json.dumps({"mode": mode, **summary[mode]}), flush=True)
base = data["rr1"].set_index("cohort_id")
test = data["w1"].set_index("cohort_id").loc[base.index]
for col in ["entry_msc", "entry_price", "sl_price", "volume", "initial_risk_money", "direction",
            "wave1_peak_price", "wave1_peak_known_msc", "signal_known_msc", "spread_points", "buffer_price"]:
    assert np.allclose(base[col], test[col], rtol=0, atol=1e-8), col
paired = pd.DataFrame({"group": test.wave1_target_group, "direction": test.direction,
                       "entry_msc": test.entry_msc, "baseline_target": base.target_price, "wave1_target": test.target_price,
                       "target_rr": test.rr, "rr1_outcome": base.outcome, "w1_outcome": test.outcome,
                       "rr1_price_r": base.quote_price_profit_r, "w1_price_r": test.quote_price_profit_r,
                       "rr1_price_cash": base.quote_price_profit, "w1_price_cash": test.quote_price_profit,
                       "rr1_cost_proxy_r": base.net_cost_proxy_r, "w1_cost_proxy_r": test.net_cost_proxy_r,
                       "rr1_cost_proxy_cash": base.net_cost_proxy, "w1_cost_proxy_cash": test.net_cost_proxy})
paired["delta_price_r"] = paired.w1_price_r - paired.rr1_price_r
paired["delta_price_cash"] = paired.w1_price_cash - paired.rr1_price_cash
paired["delta_proxy_r"] = paired.w1_cost_proxy_r - paired.rr1_cost_proxy_r
paired["delta_proxy_cash"] = paired.w1_cost_proxy_cash - paired.rr1_cost_proxy_cash
paired["entry_month"] = pd.to_datetime(paired.entry_msc, unit="ms").dt.strftime("%Y-%m")
paired["entry_week"] = pd.to_datetime(paired.entry_msc, unit="ms").dt.strftime("%G-W%V")
paired["lost_tp"] = paired.rr1_outcome.eq("TP") & paired.w1_outcome.ne("TP")
paired["saved_sl"] = paired.rr1_outcome.eq("SL") & paired.w1_outcome.eq("TP")


def paired_stats(g):
    return dict(n=len(g), delta_price_r=float(g.delta_price_r.sum()), delta_price_cash=float(g.delta_price_cash.sum()),
                delta_historical_cost_proxy_r=float(g.delta_proxy_r.sum()), delta_historical_cost_proxy_cash=float(g.delta_proxy_cash.sum()),
                lost_tp=int(g.lost_tp.sum()), saved_sl=int(g.saved_sl.sum()),
                mean_target_rr=float(g.target_rr.mean()), median_target_rr=float(g.target_rr.median()))


groups = {name: paired_stats(g) for name, g in paired.groupby("group")}
assert {key: val["n"] for key, val in groups.items()} == {"EXTEND": 156, "SHORTEN": 190, "SAME": 1}
migrations = []
for (old, new), g in paired.groupby(["rr1_outcome", "w1_outcome"]):
    migrations.append(dict(from_outcome=old, to_outcome=new, **paired_stats(g)))
monthly = []
for (month, group), g in paired.groupby(["entry_month", "group"]):
    monthly.append(dict(entry_month=month, group=group, **paired_stats(g)))
side = [dict(direction=int(key), **paired_stats(g)) for key, g in paired.groupby("direction")]
weeks = pd.date_range("2025-01-01", "2025-12-31", freq="D").strftime("%G-W%V").unique()
weekly = paired.groupby("entry_week").agg(delta_price_r=("delta_price_r", "sum"), n=("delta_price_r", "size")).reindex(weeks, fill_value=0)
rng = np.random.default_rng(20261104)
ix = rng.integers(0, len(weeks), size=(20000, len(weeks)))
den = weekly.n.to_numpy()[ix].sum(axis=1)
samples = weekly.delta_price_r.to_numpy()[ix].sum(axis=1)[den > 0] / den[den > 0]
summary["comparison"] = dict(**paired_stats(paired), groups=groups, migrations=migrations, direction=side,
                             delta_price_r_per_original_entry=float(paired.delta_price_r.sum() / 347),
                             weekly_cluster_bootstrap_95_price_delta_per_original_entry=np.quantile(samples, [.025, .975]).tolist(),
                             inference="DESCRIPTIVE_VIEWED_YEAR_ONLY_DEPENDENCE_MAY_REMAIN_NOT_NEW_OOS")
summary["limits"] = ["No orders; prices are observed quotes, not promised broker fills",
                    "Historical costs copied; changed-exit swap/fee unverified",
                    "Prior RR1 baseline had4native residuals; check current baseline equality",
                    "2025 already viewed; group attribution is not independent validation of a new cap-only policy",
                    "No entry/SL/quantity changes; no normal-EA subsequent-candidate/compounding effect"]
assert abs(sum(x["delta_price_r"] for x in groups.values()) - paired.delta_price_r.sum()) < 1e-8
assert abs(summary["w1"]["price_r"] - summary["rr1"]["price_r"] - paired.delta_price_r.sum()) < 1e-8
for path, h in hashes.items():
    assert sha(ROOT / path) == h
paired.to_csv(OUT / "paired_paths.csv")
pd.DataFrame(monthly).to_csv(OUT / "monthly_groups.csv", index=False)
pd.DataFrame(migrations).to_csv(OUT / "migrations.csv", index=False)
pd.DataFrame(side).to_csv(OUT / "directions.csv", index=False)
(OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
(OUT / "source_input_hashes.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")

fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), constrained_layout=True)
for name, color in [("rr1", "#697583"), ("w1", "#198a73")]:
    g = data[name].sort_values(["quote_exit_msc", "cohort_id"])
    axes[0].plot(pd.to_datetime(g.quote_exit_msc, unit="ms"), g.net_cost_proxy_r.cumsum(), label=name, color=color)
axes[0].set_title("Cumulative historical-cost proxy R (not native PnL)")
axes[0].legend()
labels = ["EXTEND", "SHORTEN", "SAME"]
values = [groups[k]["delta_price_r"] for k in labels]
axes[1].bar(labels, values, color=["#198a73" if x >= 0 else "#c64c4c" for x in values])
axes[1].set_ylim(min(values) - 4, max(values) + 4)
for j, (label, value) in enumerate(zip(labels, values)):
    axes[1].annotate(f'{value:+.2f}R / {groups[label]["n"]} entries', (j, value), xytext=(0, 6 if value >= 0 else -6),
                     textcoords="offset points", ha="center", va="bottom" if value >= 0 else "top")
axes[1].set_title("Wave1-target minus fixed1R: price-R attribution")
for ax in axes:
    ax.axhline(0, color="#666", lw=.6)
    ax.grid(axis="y", alpha=.2)
fig.suptitle("2025 XAUUSD+ | Same347 entries/SL/volume/24h | RR1 vs inside Wave1 target\nObserved quote paths only; changed costs/session execution unresolved", fontsize=12)
fig.savefig(OUT / "comparison.png", dpi=160)
plt.close(fig)
print(json.dumps(summary["comparison"]), flush=True)
