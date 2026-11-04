"""Frozen v200 annual comparison. Offline only; never launches MT5."""
from pathlib import Path
import importlib.util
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
BATCH = ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
spec = importlib.util.spec_from_file_location("frozen_reader", ROOT / "tools/wave33_visual/analyze_h1_wait_native.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
reader.BATCH, reader.OUT = BATCH, OUT
reader.EVENTS += ["WAVE1_BREAK", "OPPOSITE_W1_CONFLICT", "INVALIDATE", "SIGNAL_CONFLICT_BLOCKED"]


def origin(row):
    cols = ["direction", "upper_break_confirmed_at", "wave1_start_time", "wave1_start_price"]
    return hashlib.sha256("|".join(str(row[k]) for k in cols).encode()).hexdigest()[:24]


positions, events, signals, waits, summary = {}, {}, {}, {}, {}
repairs, source_hashes = [], {}
for arm in ("off", "on"):
    for suffix in ("events", "raw_deals", "h1_breakout_wait"):
        p = reader.source(arm, suffix)
        source_hashes[p.relative_to(ROOT).as_posix()] = reader.sha(p)
    positions[arm], events[arm], signals[arm], waits[arm], summary[arm], fixed, raw = reader.extract(arm)
    repairs.extend(fixed)
    summary[arm]["net_r_per_original_off_signal"] = summary[arm]["net_r"] / len(signals["off"])
    positions[arm].to_csv(OUT / ("positions_" + arm + ".csv"), index=False)
    print(json.dumps({"arm": arm, **{k: summary[arm][k] for k in ("n", "wins", "losses", "net_r", "net_cash", "max_loss_streak")}}), flush=True)

paired = reader.pair(positions["off"], positions["on"], signals, waits)
assert abs(paired.delta_r.sum() - (summary["on"]["net_r"] - summary["off"]["net_r"])) < 1e-8
assert abs(paired.delta_cash.sum() - (summary["on"]["net_cash"] - summary["off"]["net_cash"])) < 1e-6
both = pd.concat(positions.values(), ignore_index=True)
monthly = pd.DataFrame([dict(arm=a, entry_month=m, **reader.stats(g)) for (a, m), g in both.groupby(["arm", "entry_month"])])
sides = pd.DataFrame([dict(arm=a, direction=d, **reader.stats(g)) for (a, d), g in both.groupby(["arm", "direction"])])
attr = []
for cat, g in paired.groupby("category"):
    attr.append(dict(category=cat, n=len(g), off_wins=int(g.off_winner.eq(True).sum()),
                     off_losses=int(g.off_winner.eq(False).sum()), on_wins=int(g.on_winner.eq(True).sum()),
                     on_losses=int(g.on_winner.eq(False).sum()), off_r=float(g.off_r.sum()),
                     on_r=float(g.on_r.sum()), delta_r=float(g.delta_r.sum()), delta_cash=float(g.delta_cash.sum())))

# Match cancellations to the original candidate origin, even if ON stops before
# the peak revision/entry which later exists in the counterfactual OFF path.
conflicts = events["on"].loc[events["on"].event_type.eq("OPPOSITE_W1_CONFLICT")].copy()
conflicts["origin_key"] = conflicts.apply(origin, axis=1)
assert conflicts.setup_id.is_unique and conflicts.origin_key.is_unique
off_signals = signals["off"].copy()
off_signals["origin_key"] = off_signals.apply(origin, axis=1)
assert off_signals.origin_key.is_unique
sig_by_id = off_signals.set_index("setup_id")
cancel_by_origin = conflicts.set_index("origin_key")
paired["direct_cancel_origin_key"] = ""
paired["direct_on_cancel_setup_id"] = ""
paired["direct_on_cancel_at"] = ""
for idx, row in paired.loc[paired.category.eq("REMOVED_OFF_POSITION")].iterrows():
    sig = sig_by_id.loc[row.off_setup_id]
    key = sig.origin_key
    if key in cancel_by_origin.index:
        c = cancel_by_origin.loc[key]
        # Causality in ON itself is separately audited by raw event ordinals.
        assert c.event_at <= sig.signal_known_at
        paired.loc[idx, ["direct_cancel_origin_key", "direct_on_cancel_setup_id", "direct_on_cancel_at"]] = [key, c.setup_id, c.event_at]

conflicts["off_signal_same_origin"] = conflicts.origin_key.isin(set(off_signals.origin_key))
off_positions_origins = {sig_by_id.loc[sid].origin_key for sid in positions["off"].setup_id}
conflicts["off_position_same_origin"] = conflicts.origin_key.isin(off_positions_origins)
dated = pd.to_datetime(paired.original_signal_at, format=reader.FMT)
paired["week"] = dated.dt.strftime("%G-W%V")
# Include all calendar trading weeks, including zero-difference weeks.
weeks = pd.date_range("2025-01-01", "2025-12-31", freq="D").strftime("%G-W%V").unique()
weekly = paired.groupby("week").agg(delta_r=("delta_r", "sum"), off_entries=("off_setup_id", lambda s: s.ne("").sum())).reindex(weeks, fill_value=0)
rng = np.random.default_rng(2002025)
ix = rng.integers(0, len(weekly), size=(20000, len(weekly)))
numerator = weekly.delta_r.to_numpy()[ix].sum(axis=1)
denominator = weekly.off_entries.to_numpy()[ix].sum(axis=1)
samples = numerator[denominator > 0] / denominator[denominator > 0]
interval = np.quantile(samples, [.025, .975]).tolist()
comparison = dict(delta_r=float(paired.delta_r.sum()), delta_cash=float(paired.delta_cash.sum()),
                  attribution=attr, original_off_positions=len(positions["off"]), original_off_signals=len(signals["off"]),
                  delta_r_per_original_off_position=float(paired.delta_r.sum()/len(positions["off"])),
                  weekly_cluster_bootstrap_95_delta_r_per_original_off_position=interval,
                  weekly_clusters=len(weeks), bootstrap_reps=20000,
                  bootstrap_qualification="descriptive paired-week resampling; viewed2025; no untouchedOOS; serial dependence may remain",
                  conflict_pairs=len(conflicts)//2, conflict_candidates=len(conflicts),
                  removed_directly_matched_cancel=int(paired.direct_on_cancel_setup_id.ne("").sum()),
                  signal_conflict_blocked=len(events["on"].loc[events["on"].event_type.eq("SIGNAL_CONFLICT_BLOCKED")]))
summary["comparison"] = comparison
summary["limits"] = ["Previously examined 2025, not new OOS", "XAUUSD+ only; generalization unestablished",
                     "Model4 contains generated/mismatched ticks; native audit required", "Closed R curve is not native intratrade equity DD",
                     "Two weekend holds can exceed24h; frozen first executable quote exit", "No threshold/month rescue retuning"]
for p, h in source_hashes.items():
    assert reader.sha(ROOT / p) == h
paired.to_csv(OUT / "paired_trades.csv", index=False)
monthly.to_csv(OUT / "monthly.csv", index=False)
sides.to_csv(OUT / "sides.csv", index=False)
conflicts.to_csv(OUT / "conflict_candidates.csv", index=False)
weekly.to_csv(OUT / "weekly_deltas.csv")
(OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(OUT / "csv_repairs.json").write_text(json.dumps(repairs, indent=2) + "\n", encoding="utf-8")
(OUT / "source_input_hashes.json").write_text(json.dumps(source_hashes, indent=2) + "\n", encoding="utf-8")

fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
for arm, color in [("off", "#697583"), ("on", "#198a73")]:
    g = positions[arm].sort_values(["exit_msc", "position_id"])
    axes[0, 0].plot(pd.to_datetime(g.exit_msc, unit="ms"), g.net_r.cumsum(), label=arm.upper(), color=color)
    m = monthly.loc[monthly.arm.eq(arm)]
    axes[0, 1].plot(m.entry_month, m.net_r, marker="o", label=arm.upper(), color=color)
axes[0, 0].set_title("Closed-position net R (costs included)")
axes[0, 1].set_title("Monthly net R by entry month")
axes[0, 1].tick_params(axis="x", rotation=60)
axes[0, 0].legend()
labels = [a["category"].replace("_OFF_POSITION", "").replace("_ON_POSITION", "").replace("RETAINED_SAME_ENTRY", "Retained") for a in attr]
values = [a["delta_r"] for a in attr]
axes[1, 0].bar(labels, values, color=["#198a73" if x >= 0 else "#c74c4c" for x in values])
axes[1, 0].set_title("ON minus OFF: matched native positions")
axes[1, 0].set_ylim(min(values) - .5, max(values) + .8)
for i, (v, a) in enumerate(zip(values, attr)):
    axes[1, 0].annotate(f'{v:+.3f}R / {a["n"]} trades', (i, v), ha="center", xytext=(0, 5), textcoords="offset points")
axes[1, 0].tick_params(axis="x", rotation=12)
month_delta = monthly.pivot(index="entry_month", columns="arm", values="net_r")
delta = month_delta.on - month_delta.off
axes[1, 1].bar(delta.index, delta, color=["#198a73" if x >= 0 else "#c74c4c" for x in delta])
axes[1, 1].set_title("Monthly delta R (ON minus OFF)")
axes[1, 1].tick_params(axis="x", rotation=60)
for ax in axes.flat:
    ax.axhline(0, color="#666", lw=.6)
    ax.grid(axis="y", alpha=.2)
fig.suptitle("Confirmed opposite Wave1 conflict | 2025 XAUUSD+ M5/M1 | Full1R/originalSL/24h\nViewed-year diagnostic; tick-quality limitations; no promotion claim", fontsize=12)
fig.savefig(OUT / "comparison.png", dpi=160)
plt.close(fig)
print(json.dumps(comparison), flush=True)
