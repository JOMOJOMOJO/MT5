"""Read-only frozen two-pass RR comparison; no terminal process launched."""
from pathlib import Path
import importlib.util
import json
import os
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
spec = importlib.util.spec_from_file_location("previous_reader", ROOT / "tools/wave33_visual/analyze_h1_wait_native.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
reader.BATCH = BATCH
reader.OUT = OUT
reader.EVENTS += ["FIXED_RR_TP_CONFIRMED"]

# Adapt only the old extractor's report lookup to actual MT5 optimization XML.
# The financial reference is XML Profit, not a synthetic HTML report.
ns = {"s": "urn:schemas-microsoft-com:office:spreadsheet"}
report = next((BATCH / "native").glob("*.xml"))
xml = ET.parse(report).getroot()
rows = []
for row in xml.findall(".//s:Table/s:Row", ns):
    rows.append(["".join(cell.itertext()).strip() for cell in row.findall("s:Cell/s:Data", ns)])
head = rows[0]
xml_rows = [dict(zip(head, row)) for row in rows[1:]]
assert len(xml_rows) == 2
native = {"rr1_0" if abs(float(row["InpRewardR"]) - 1) < 1e-9 else "rr1_2": row for row in xml_rows}
assert set(native) == {"rr1_0", "rr1_2"}


def native_reference(arm):
    row = native[arm]
    return {"Total Net Profit:": row["Profit"], "Total Trades:": row["Trades"], "Profit Factor:": row["Profit Factor"]}


reader.native_html = native_reference
positions, events, signals, waits, summary = {}, {}, {}, {}, {}
hashes, repairs = {}, []
for arm in ("rr1_0", "rr1_2"):
    for suffix in ("events", "raw_deals", "h1_breakout_wait"):
        p = reader.source(arm, suffix)
        hashes[p.relative_to(ROOT).as_posix()] = reader.sha(p)
    positions[arm], events[arm], signals[arm], waits[arm], summary[arm], fixed, raw = reader.extract(arm)
    summary[arm].pop("native_html")
    summary[arm]["native_optimization_row"] = native[arm]
    summary[arm]["equity_drawdown_percent_native"] = float(native[arm]["Equity DD %"])
    assert len(positions[arm]) == int(native[arm]["Trades"])
    repairs += fixed
    positions[arm].to_csv(OUT / ("positions_" + arm + ".csv"), index=False)
    print(json.dumps({"arm": arm, **{k: summary[arm][k] for k in ("n", "wins", "losses", "net_r", "net_cash", "max_loss_streak")}}), flush=True)

# Prior matching uses immutable structure/peak/revision/signal, not serial IDs.
paired = reader.pair(positions["rr1_0"], positions["rr1_2"],
                     {"off": signals["rr1_0"], "on": signals["rr1_2"]},
                     {"off": waits["rr1_0"], "on": waits["rr1_2"]})
assert abs(paired.delta_r.sum() - (summary["rr1_2"]["net_r"] - summary["rr1_0"]["net_r"])) < 1e-8
assert abs(paired.delta_cash.sum() - (summary["rr1_2"]["net_cash"] - summary["rr1_0"]["net_cash"])) < 1e-6
paired["rr1_0_net_r"], paired["rr1_2_net_r"] = paired.off_r, paired.on_r
removed_reasons = []
later_signals = signals["rr1_2"].set_index("candidate_key")
for row in paired.loc[paired.category.eq("REMOVED_OFF_POSITION")].itertuples():
    sid = later_signals.loc[row.candidate_key].setup_id if row.candidate_key in later_signals.index else ""
    skips = events["rr1_2"].loc[events["rr1_2"].setup_id.eq(sid) & events["rr1_2"].event_type.eq("SKIP")]
    removed_reasons.append(dict(candidate_key=row.candidate_key, rr1_setup_id=row.off_setup_id,
                                rr1_2_signal_setup_id=sid, rr1_2_skip_reason=skips.reason.iloc[-1] if len(skips) else "NO_MATCHED_SKIP"))
pd.DataFrame(removed_reasons).to_csv(OUT / "removed_native_reasons.csv", index=False)
attr = []
for cat, g in paired.groupby("category"):
    attr.append(dict(category=cat, n=len(g), rr1_0_wins=int(g.off_winner.eq(True).sum()),
                     rr1_0_losses=int(g.off_winner.eq(False).sum()), rr1_2_wins=int(g.on_winner.eq(True).sum()),
                     rr1_2_losses=int(g.on_winner.eq(False).sum()), rr1_0_r=float(g.off_r.sum()),
                     rr1_2_r=float(g.on_r.sum()), delta_r=float(g.delta_r.sum()), delta_cash=float(g.delta_cash.sum())))
matched = paired.loc[paired.off_setup_id.ne("") & paired.on_setup_id.ne("")]
migration = dict(n=len(matched), wins_to_losses=int((matched.off_winner.eq(True) & matched.on_winner.eq(False)).sum()),
                 losses_to_wins=int((matched.off_winner.eq(False) & matched.on_winner.eq(True)).sum()),
                 wins_kept=int((matched.off_winner.eq(True) & matched.on_winner.eq(True)).sum()),
                 losses_kept=int((matched.off_winner.eq(False) & matched.on_winner.eq(False)).sum()))
both = pd.concat(positions.values(), ignore_index=True)
monthly = pd.DataFrame([dict(arm=a, entry_month=m, **reader.stats(g)) for (a, m), g in both.groupby(["arm", "entry_month"])])
sides = pd.DataFrame([dict(arm=a, direction=d, **reader.stats(g)) for (a, d), g in both.groupby(["arm", "direction"])])
paired["week"] = pd.to_datetime(paired.original_signal_at, format=reader.FMT).dt.strftime("%G-W%V")
weeks = pd.date_range("2025-01-01", "2025-12-31", freq="D").strftime("%G-W%V").unique()
weekly = paired.groupby("week").agg(delta_r=("delta_r", "sum"), original_entries=("off_setup_id", lambda s: s.ne("").sum())).reindex(weeks, fill_value=0)
rng = np.random.default_rng(2012025)
ix = rng.integers(0, len(weekly), size=(20000, len(weekly)))
num = weekly.delta_r.to_numpy()[ix].sum(axis=1)
den = weekly.original_entries.to_numpy()[ix].sum(axis=1)
interval = np.quantile(num[den > 0] / den[den > 0], [.025, .975]).tolist()
summary["comparison"] = dict(delta_r=float(paired.delta_r.sum()), delta_cash=float(paired.delta_cash.sum()),
                             original_rr1_positions=len(positions["rr1_0"]), original_rr1_signals=len(signals["rr1_0"]),
                             attribution=attr, matched_migrations=migration,
                             delta_r_per_original_rr1_position=float(paired.delta_r.sum() / len(positions["rr1_0"])),
                             weekly_cluster_bootstrap_95_delta_r_per_original_position=interval,
                             weekly_clusters=len(weeks), bootstrap_reps=20000,
                             inference="DESCRIPTIVE_DEPENDENT_VIEWED_YEAR_NOT_NEW_OOS")
summary["limits"] = ["Only two frozen RR points; not globally optimal RR", "Viewed2025, no new OOS", "Model4 generated/mismatched tick limitations",
                     "Native EA future entries/position sizes may change; not fixed347", "Fixed-cohort price/cost proxies audited separately"]
for path, h in hashes.items():
    assert reader.sha(ROOT / path) == h
hashes[report.relative_to(ROOT).as_posix()] = reader.sha(report)
(OUT / "source_input_hashes.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
(OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
(OUT / "csv_repairs.json").write_text(json.dumps(repairs, indent=2) + "\n", encoding="utf-8")
paired.to_csv(OUT / "paired_trades.csv", index=False)
monthly.to_csv(OUT / "monthly.csv", index=False)
sides.to_csv(OUT / "sides.csv", index=False)
weekly.to_csv(OUT / "weekly_deltas.csv")

fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), constrained_layout=True)
for arm, color in [("rr1_0", "#697583"), ("rr1_2", "#198a73")]:
    g = positions[arm].sort_values(["exit_msc", "position_id"])
    axes[0].plot(pd.to_datetime(g.exit_msc, unit="ms"), g.net_r.cumsum(), label=arm, color=color)
    m = monthly.loc[monthly.arm.eq(arm)]
    axes[1].plot(m.entry_month, m.net_r, marker="o", label=arm, color=color)
axes[0].set_title("Closed-position net R (actual fees/swap included)")
axes[1].set_title("Monthly native net R by entry month")
axes[1].tick_params(axis="x", rotation=60)
for ax in axes:
    ax.axhline(0, color="#666", lw=.6)
    ax.grid(axis="y", alpha=.2)
    ax.legend()
fig.suptitle("2025 XAUUSD+ M5/M1 | FullTP1R vs1.2R | OriginalSL/24h\nNative EA (entries may change); fixed347 quote-path audited separately", fontsize=12)
fig.savefig(OUT / "comparison.png", dpi=160)
plt.close(fig)
print(json.dumps(summary["comparison"]), flush=True)
