"""Freeze entry-known Wave1 anchors for a paired quote-path diagnostic."""
from pathlib import Path
import hashlib
import json
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
REF = ROOT / "reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24"
OUT = ROOT / "reports/qa/w33_w1_target_20261102"
OUT.mkdir(exist_ok=True)
positions_path = REF / "analysis/positions_rr1_0.csv"
events_path = next((REF / "rr1_0/source").glob("*_events.csv"))
pos = pd.read_csv(positions_path).sort_values(["entry_msc", "position_id"])
assert len(pos) == 347 and pos.setup_id.is_unique and pos.candidate_key.is_unique
cols = ["event_type", "event_at", "setup_id", "wave1_peak_price", "wave1_peak_known_at", "wave1_peak_fixed",
        "signal_known_at", "spread_points", "order_sent_at", "sl_price"]
parts = []
for chunk in pd.read_csv(events_path, sep=";", usecols=cols, dtype=str, keep_default_na=False, chunksize=15000):
    f = chunk.loc[chunk.setup_id.isin(set(pos.setup_id)) & chunk.event_type.isin(["SIGNAL", "ORDER", "FILL"])]
    if len(f):
        parts.append(f)
events = pd.concat(parts, ignore_index=True)
stages = {}
for stage in ("SIGNAL", "ORDER", "FILL"):
    stage_rows = events.loc[events.event_type.eq(stage)]
    assert stage_rows.setup_id.is_unique and len(stage_rows) == 347
    stages[stage] = stage_rows.set_index("setup_id").loc[pos.setup_id]
checks = {}
for field in ("wave1_peak_price", "spread_points"):
    signal = stages["SIGNAL"][field].astype(float).to_numpy()
    order = stages["ORDER"][field].astype(float).to_numpy()
    fill = stages["FILL"][field].astype(float).to_numpy()
    checks[field + "_same_signal_order_fill"] = bool(np.all(signal == order) and np.all(order == fill))
    assert checks[field + "_same_signal_order_fill"]
assert np.all(stages["SIGNAL"].wave1_peak_price.astype(float).to_numpy() == pos.wave1_peak_price.to_numpy())
fmt = "%Y.%m.%d %H:%M:%S"
known = pd.to_datetime(stages["SIGNAL"].wave1_peak_known_at, format=fmt).astype("int64").to_numpy() // 1000000
signal_time = pd.to_datetime(stages["SIGNAL"].signal_known_at, format=fmt).astype("int64").to_numpy() // 1000000
entry = pos.entry_msc.to_numpy(dtype="int64")
checks["known_peak_before_signal_before_fill"] = bool(np.all(known <= signal_time) and np.all(signal_time <= entry))
checks["all_peak_fixed"] = bool(stages["SIGNAL"].wave1_peak_fixed.isin(["1", "true"]).all())
assert all(checks.values())
records = []
for j, row in enumerate(pos.itertuples()):
    records.append(dict(cohort_id=row.candidate_key, entry_msc=int(row.entry_msc), entry_price=row.entry_price,
                        sl_price=row.initial_sl, volume=row.volume, initial_risk_money=row.risk_money,
                        direction=1 if row.direction == "LONG" else -1, commission=row.commission,
                        swap=row.swap, fee=row.fee, native_exit_msc=int(row.exit_msc), native_exit_price=row.exit_price,
                        native_exit_reason=row.exit_reason, native_net_cash=row.net_cash, native_net_r=row.net_r,
                        wave1_peak_price=row.wave1_peak_price, wave1_peak_known_msc=int(known[j]), signal_known_msc=int(signal_time[j]),
                        spread_points=float(stages["ORDER"].spread_points.iloc[j]), extra_buffer_points=10.0,
                        source_point=0.01, source_tick_size=0.01, source_digits=2))
cohort = pd.DataFrame(records)
assert cohort.cohort_id.is_unique and cohort.entry_msc.is_monotonic_increasing
path = OUT / "cohort.csv"
cohort.to_csv(path, index=False, sep=";", float_format="%.16g", lineterminator="\n")
metadata = dict(scope="FROZEN347_PAIRED_QUOTE_PATH_NOT_BROKER_ORDERS", rows=len(cohort), columns=list(cohort),
                source_positions=positions_path.relative_to(ROOT).as_posix(), source_events=events_path.relative_to(ROOT).as_posix(),
                source_sha256={p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (positions_path, events_path)},
                cohort_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), entry_known_checks=checks,
                symbol="XAUUSD+", point=0.01, tick_size=0.01, digits=2, buffer_policy="max(original extra10points,ORDER spread,1tick); round insideW1",
                native_reference="priorRR1,347 actual entries; old known4 quote/native residuals remain qualification",
                price_and_cost_scope="quote prices plus historical-cost proxy; changed swap/fee not reestimated",
                EA_trading_policy_changed=False, tester_launched=False)
(OUT / "cohort_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"rows": len(cohort), "columns": len(cohort.columns), "checks": checks, "sha256": metadata["cohort_sha256"]}))
