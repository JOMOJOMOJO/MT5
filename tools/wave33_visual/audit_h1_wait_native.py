"""Independent, offline accounting for the frozen 2025 H1 wait comparison.

Reads only collected evidence. Never imports MetaTrader5 or starts a process.
All output belongs to batch/analysis/independent_accounting.*.
"""
from __future__ import annotations

import argparse
import csv as stdcsv
import hashlib
import io
import json
import re
from html import unescape
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf"


def csv(source: Path, suffix: str, **kwargs) -> tuple[pd.DataFrame, Path]:
    paths = list(source.glob("*" + suffix))
    assert len(paths) == 1, (source, suffix, len(paths))
    if suffix in ["_daytrade.csv", "_h1_breakout_wait.csv"]:
        # Two EA-local CSV writers leave free-text semicolons unquoted.
        # Repair only the free-text reason; never change the frozen evidence.
        prefix = 4 if suffix == "_daytrade.csv" else 3
        with paths[0].open(encoding="utf-8-sig", newline="") as handle:
            rows = list(stdcsv.reader(handle, delimiter=";"))
        head = rows[0]
        repaired = []
        for row in rows[1:]:
            if len(row) > len(head):
                tail = len(head) - prefix - 1
                row = row[:prefix] + [";".join(row[prefix:-tail])] + row[-tail:]
            assert len(row) == len(head), (paths[0].name, len(row), len(head))
            repaired.append(row)
        buf = io.StringIO()
        writer = stdcsv.writer(buf, delimiter=";")
        writer.writerows([head] + repaired)
        buf.seek(0)
        return pd.read_csv(buf, sep=";", low_memory=False, **kwargs), paths[0]
    return pd.read_csv(paths[0], sep=";", low_memory=False, **kwargs), paths[0]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def report_cells(path: Path) -> dict[str, str]:
    raw = path.read_bytes()
    text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    cells = [unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td\b[^>]*>(.*?)</td>", text, re.S | re.I)]
    wanted = ["総損益:", "総利益:", "総損失:", "プロフィットファクター:", "期待利得:", "取引数:", "残高最大ドローダウン:", "証拠金最大ドローダウン:", "残高相対ドローダウン:", "証拠金相対ドローダウン:"]
    return {label: cells[cells.index(label) + 1] for label in wanted if label in cells}


def number(value: str) -> float:
    return float(value.replace(" ", "").replace("\xa0", "").replace(",", ""))


def loss_streak(values) -> int:
    maximum = current = 0
    for x in values:
        current = current + 1 if x < -1e-9 else 0
        maximum = max(maximum, current)
    return maximum


def metrics(frame: pd.DataFrame) -> dict:
    frame = frame.sort_values(["exit_msc", "position_id"])
    pnl = frame.net_cash
    gross_win = float(pnl[pnl > 0].sum())
    gross_loss = float(pnl[pnl < 0].sum())
    rr = frame.realized_r
    curve = np.r_[0.0, rr.cumsum().to_numpy()]
    closed_cash = np.r_[5000.0, 5000.0 + pnl.cumsum().to_numpy()]
    peak = np.maximum.accumulate(closed_cash)
    return {
        "positions": len(frame), "wins": int((pnl > 1e-9).sum()), "losses": int((pnl < -1e-9).sum()),
        "breakeven": int((pnl.abs() <= 1e-9).sum()), "win_rate": float((pnl > 1e-9).mean()),
        "net_cash": float(pnl.sum()), "gross_profit": gross_win, "gross_loss": gross_loss,
        "profit_factor_cash": gross_win / -gross_loss if gross_loss < 0 else None,
        "net_r": float(rr.sum()), "mean_r": float(rr.mean()),
        "gross_win_r": float(rr[rr > 0].sum()), "gross_loss_r": float(rr[rr < 0].sum()),
        "profit_factor_r": float(rr[rr > 0].sum() / -rr[rr < 0].sum()),
        "longest_loss_streak_close_order": loss_streak(pnl),
        "closed_position_r_drawdown": float((np.maximum.accumulate(curve) - curve).max()),
        "closed_position_cash_drawdown": float((peak - closed_cash).max()),
        "closed_position_cash_drawdown_pct": float(((peak - closed_cash) / peak).max() * 100),
        "profit": float(frame.profit.sum()), "commission": float(frame.commission.sum()),
        "swap": float(frame.swap.sum()), "fee": float(frame.fee.sum()),
        "max_hold_hours": float(frame.hold_hours.max()),
    }


def audit_arm(batch: Path, arm: str):
    source = batch / arm / "source"
    deals, deal_path = csv(source, "_raw_deals.csv")
    cols = ["event_at", "event_type", "reason", "setup_id", "direction", "entry_price", "sl_price", "tp_price", "risk_points", "intended_rr", "actual_rr", "fill_at", "exit_at", "exit_reason", "realized_r", "execution_net_cash", "execution_initial_risk_money", "execution_position_id"]
    events, event_path = csv(source, "_events.csv", usecols=cols)
    day, day_path = csv(source, "_daytrade.csv")
    partial, partial_path = csv(source, "_partial.csv")
    waits, wait_path = csv(source, "_h1_breakout_wait.csv")
    report = next(source.glob("*.htm"))
    checks: dict[str, bool] = {}
    checks["unique_deal_ticket"] = bool(deals.deal_ticket.is_unique)
    checks["only_in_out_no_reverse"] = bool(deals.entry.isin(["DEAL_ENTRY_IN", "DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"]).all())
    deals["net_cash"] = deals[["profit", "commission", "swap", "fee"]].sum(axis=1)
    orders = events[events.event_type.eq("ORDER")].drop_duplicates("setup_id", keep="last").set_index("setup_id")
    fills = events[events.event_type.eq("FILL")]
    exits = events[events.event_type.eq("EXIT")]
    confirms = events[events.event_type.eq("FIXED_1R_TP_CONFIRMED")]
    records = []
    issues = []
    for pos, group in deals.groupby("position_id", sort=True):
        entry = group[group.entry.eq("DEAL_ENTRY_IN")].sort_values("time_msc")
        out = group[group.entry.isin(["DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"])].sort_values("time_msc")
        assert len(entry), f"Orphan exit position {pos}"
        ids = group.setup_id.dropna().unique()
        assert len(ids) == 1, (arm, pos, ids)
        setup = ids[0]
        fin = fills[fills.execution_position_id.eq(pos)]
        ex = exits[exits.execution_position_id.eq(pos)]
        confirm = confirms[confirms.execution_position_id.eq(pos)]
        assert len(fin) == len(entry) == 1 and len(out) == len(ex) == len(confirm) == 1, (arm, pos, len(fin), len(entry), len(out), len(ex), len(confirm))
        f, x, c = fin.iloc[-1], ex.iloc[-1], confirm.iloc[-1]
        original_sl = float(orders.loc[setup, "sl_price"])
        vol = float(entry.volume.sum())
        weighted_entry = float((entry.volume * entry.price).sum() / vol)
        d = 1 if entry.iloc[0].type == "DEAL_TYPE_BUY" else -1
        risk_price = d * (weighted_entry - original_sl)
        risk_money = float(f.execution_initial_risk_money)
        net = float(group.net_cash.sum())
        realised = net / risk_money
        exit_msc = int(out.time_msc.max())
        entry_msc = int(entry.time_msc.min())
        target = weighted_entry + d * risk_price
        observations = day[day.position_id.eq(pos)]
        live = observations[observations.remaining_volume.gt(0)]
        volume_error = float(out.volume.sum() - vol)
        cash_error = float(x.execution_net_cash - net)
        r_error = float(x.realized_r - realised)
        inferred_contract = risk_money / risk_price / vol
        stop_error = float(max([abs(f.sl_price - original_sl), abs(x.sl_price - original_sl), *abs(live.broker_sl - original_sl)]))
        tp_error = float(c.tp_price - target)
        fields_ok = abs(volume_error) < 1e-8 and abs(cash_error) < 1e-8 and abs(r_error) < 1e-8 and abs(stop_error) < 1e-8 and abs(tp_error) < 0.01000001 and abs(inferred_contract - 100) < 1e-7
        if not fields_ok:
            issues.append({"position_id": int(pos), "volume_error": volume_error, "cash_error": cash_error, "r_error": r_error, "sl_error": stop_error, "tp_error": tp_error, "implied_contract": inferred_contract})
        exit_reason = str(x.exit_reason)
        requested = day[(day.position_id.eq(pos)) & (day.event.eq("DAYTRADE_CLOSE_REQUEST"))]
        first_request_msc = int(requested.time_msc.min()) if len(requested) else None
        records.append({
            "arm": arm, "position_id": int(pos), "setup_id": setup, "direction": "LONG" if d == 1 else "SHORT",
            "entry_msc": entry_msc, "exit_msc": exit_msc,
            "entry_at": str(pd.Timestamp(entry_msc, unit="ms")), "exit_at": str(pd.Timestamp(exit_msc, unit="ms")),
            "entry_month": str(pd.Timestamp(entry_msc, unit="ms").to_period("M")),
            "exit_month": str(pd.Timestamp(exit_msc, unit="ms").to_period("M")),
            "volume": vol, "exit_volume": float(out.volume.sum()), "weighted_entry": weighted_entry,
            "original_sl": original_sl, "fixed_1r_tp": target, "confirmed_tp": float(c.tp_price),
            "risk_price": risk_price, "risk_money": risk_money, "exit_price": float(out.iloc[-1].price),
            "profit": float(group.profit.sum()), "commission": float(group.commission.sum()), "swap": float(group.swap.sum()), "fee": float(group.fee.sum()),
            "net_cash": net, "realized_r": realised, "exit_reason": exit_reason,
            "native_deal_reason": str(out.iloc[-1].reason), "exit_comment": str(out.iloc[-1].comment),
            "hold_hours": (exit_msc - entry_msc) / 3600000.0,
            "first_time_close_request_msc": first_request_msc,
            "deadline_msc": entry_msc + 86400000, "volume_reconciliation_error": volume_error,
            "exit_cash_error": cash_error, "exit_realized_r_error": r_error, "sl_preservation_error": stop_error,
            "confirmed_tp_price_error": tp_error, "implied_contract_size": inferred_contract,
            "entry_deals": len(entry), "exit_deals": len(out),
        })
    positions = pd.DataFrame(records)
    report_values = report_cells(report)
    aggregate = metrics(positions)
    checks["all_positions_closed_volume_reconciled"] = bool((positions.volume_reconciliation_error.abs() < 1e-8).all())
    checks["all_position_net_cash_and_r_match_exit_ledger"] = not issues
    checks["no_partial_exit_ledger"] = not events.event_type.eq("PARTIAL_EXIT").any()
    checks["one_entry_and_exit_deal_per_position"] = bool(positions.entry_deals.eq(1).all() and positions.exit_deals.eq(1).all())
    checks["every_fill_risk_has_original_sl_100oz_contract"] = bool(np.allclose(positions.implied_contract_size, 100, atol=1e-7, rtol=0))
    checks["every_position_has_1r_tp_confirmed"] = len(confirms) == len(positions)
    checks["original_sl_preserved"] = bool((positions.sl_preservation_error.abs() < 1e-8).all())
    checks["html_net_profit_matches_raw_deals"] = abs(aggregate["net_cash"] - number(report_values["総損益:"])) < .005
    # Native report signs each deal separately. Entry commission is a negative
    # deal even if that position eventually wins. Position-level PF remains the
    # principal economic measure, and both definitions are preserved explicitly.
    native_gross_win = float(deals.loc[deals.net_cash > 0, "net_cash"].sum())
    native_gross_loss = float(deals.loc[deals.net_cash < 0, "net_cash"].sum())
    ordered_cash = deals.sort_values(["time_msc", "deal_ticket"]).net_cash
    deal_balance = np.r_[5000.0, 5000.0 + ordered_cash.cumsum().to_numpy()]
    deal_peak = np.maximum.accumulate(deal_balance)
    raw_deal_dd = float((deal_peak - deal_balance).max())
    raw_deal_dd_pct = float(((deal_peak - deal_balance) / deal_peak).max() * 100)
    aggregate["raw_deal_balance_drawdown"] = raw_deal_dd
    aggregate["raw_deal_balance_drawdown_pct"] = raw_deal_dd_pct
    checks["html_gross_profit_matches_positive_deal_cash"] = abs(native_gross_win - number(report_values["総利益:"])) < .005
    checks["html_gross_loss_matches_negative_deal_cash"] = abs(native_gross_loss - number(report_values["総損失:"])) < .005
    checks["html_trade_count_matches_positions"] = len(positions) == int(number(report_values["取引数:"]))
    checks["html_profit_factor_rounding_matches"] = abs(native_gross_win / -native_gross_loss - number(report_values["プロフィットファクター:"])) <= .00500001
    checks["html_balance_drawdown_matches_raw_deal_curve"] = abs(raw_deal_dd - number(report_values["残高最大ドローダウン:"].split("(")[0])) < .005
    frozen = day[day.event.eq("DAYTRADE_RISK_FROZEN")]
    checks["one_daytrade_risk_freeze_per_position"] = len(frozen) == len(positions) and frozen.position_id.is_unique
    checks["24h_deadlines_from_first_fill"] = bool((frozen.deadline_msc - frozen.first_fill_msc == 86400000).all())
    checks["partial_log_has_no_execution"] = not partial.get("event", pd.Series(dtype=str)).astype(str).str.contains("FILLED|REQUEST|ACCEPT", regex=True).any()
    counts = events.event_type.value_counts().to_dict()
    time_positions = positions[positions.hold_hours.ge(24)]
    # Elapsed wall-clock 24h can expire while markets are closed. The source quotes
    # and rejection events, rather than just exit time, determine execution delay.
    time_summary = {
        "at_or_after_24h_positions": int(len(time_positions)),
        "time_exit_reason_positions": int(positions.exit_reason.str.contains("TIME_LIMIT").sum()),
        "forced_test_end_positions": int(positions.exit_comment.str.contains("end of test", case=False).sum()),
        "unclosed_positions": int((positions.volume - positions.exit_volume > 1e-8).sum()),
        "time_close_request_events": int(counts.get("DAYTRADE_CLOSE_REQUEST", 0)),
        "time_close_rejected_events": int(counts.get("DAYTRADE_CLOSE_REJECTED", 0)),
        "time_close_accepted_events": int(counts.get("DAYTRADE_CLOSE_ACCEPTED", 0)),
        "over_24h_details": time_positions[["position_id", "setup_id", "entry_at", "exit_at", "exit_reason", "hold_hours", "net_cash", "realized_r", "first_time_close_request_msc", "deadline_msc"]].to_dict("records"),
        "close_request_reasons": day[day.event.isin(["DAYTRADE_CLOSE_REQUEST", "DAYTRADE_CLOSE_REJECTED", "DAYTRADE_CLOSE_ACCEPTED"])][["at", "position_id", "event", "reason"]].to_dict("records"),
    }
    result = {
        "arm": arm, "metrics": aggregate, "checks": checks,
        "status": "PASS_POSITION_ACCOUNTING" if all(checks.values()) else "FAIL_POSITION_ACCOUNTING",
        "html_totals": report_values,
        "html_deal_sign_reconciliation": {"positive_deal_cash": native_gross_win, "negative_deal_cash": native_gross_loss, "profit_factor_deal_sign": native_gross_win / -native_gross_loss, "native_minus_position_gross_profit": native_gross_win - aggregate["gross_profit"], "native_minus_position_gross_loss": native_gross_loss - aggregate["gross_loss"]},
        "exit_reason_counts": positions.exit_reason.value_counts().to_dict(),
        "event_counts_relevant": {k: int(v) for k, v in counts.items() if any(z in k for z in ["FIXED", "FILL", "EXIT", "DAYTRADE_CLOSE"])},
        "entry_partial_log_rows": len(partial), "time_exit": time_summary,
        "maximum_abs_exit_r_error": float(positions.exit_realized_r_error.abs().max()),
        "maximum_abs_tp_price_error": float(positions.confirmed_tp_price_error.abs().max()),
        "issues": issues,
        "source_sha256": {p.relative_to(batch).as_posix(): digest(p) for p in [deal_path, event_path, day_path, partial_path, wait_path, report]},
    }
    return positions, result


def audit_attribution(positions: pd.DataFrame, out: Path) -> dict:
    """Rebuild the decomposition from independently audited raw-deal positions.

    No import/read of the root analysis or its paired output. Stable raw setup
    IDs can be used here only because they are unique per arm and ON is a subset;
    semantic-anchor identity is separately audited by the parent investigation.
    """
    off = positions[positions.arm.eq("off")].set_index("setup_id")
    on = positions[positions.arm.eq("on")].set_index("setup_id")
    assert off.index.is_unique and on.index.is_unique
    removed_ids = sorted(set(off.index) - set(on.index))
    added_ids = sorted(set(on.index) - set(off.index))
    pairs = []
    for sid in sorted(set(off.index) | set(on.index)):
        a = off.loc[sid] if sid in off.index else None
        b = on.loc[sid] if sid in on.index else None
        category = "removed" if b is None else ("added" if a is None else "same_entry")
        if a is not None and b is not None:
            # Millisecond scheduling differs with each terminal, while the EA
            # decision and the executable quote can be identical in one second.
            if int(a.entry_msc) // 1000 != int(b.entry_msc) // 1000 or abs(a.weighted_entry - b.weighted_entry) > 1e-8:
                category = "delayed"
        p = {"setup_id": sid, "category": category,
             "off_r": float(a.realized_r) if a is not None else 0.0,
             "on_r": float(b.realized_r) if b is not None else 0.0,
             "off_cash": float(a.net_cash) if a is not None else 0.0,
             "on_cash": float(b.net_cash) if b is not None else 0.0}
        p["delta_r"] = p["on_r"] - p["off_r"]
        p["delta_cash"] = p["on_cash"] - p["off_cash"]
        p["off_win"] = bool(a.net_cash > 0) if a is not None else None
        p["on_win"] = bool(b.net_cash > 0) if b is not None else None
        if a is not None and b is not None:
            p.update({
                "direction": a.direction, "off_entry_msc": int(a.entry_msc), "on_entry_msc": int(b.entry_msc),
                "off_entry": a.weighted_entry, "on_entry": b.weighted_entry,
                "off_exit_msc": int(a.exit_msc), "off_exit_reason": a.exit_reason,
                "on_exit_reason": b.exit_reason,
                "off_sl": a.original_sl, "on_sl": b.original_sl,
                "sl_shift": b.original_sl - a.original_sl,
                "off_risk_price": a.risk_price, "on_risk_price": b.risk_price,
                "risk_width_ratio": b.risk_price / a.risk_price,
                "off_tp": a.fixed_1r_tp, "on_tp": b.fixed_1r_tp,
                "target_shift": b.fixed_1r_tp - a.fixed_1r_tp,
                "twice_entry_shift": 2 * (b.weighted_entry - a.weighted_entry),
                "target_shift_formula_error": (b.fixed_1r_tp - a.fixed_1r_tp) - 2 * (b.weighted_entry - a.weighted_entry),
                "off_exit_before_on_entry": int(a.exit_msc) < int(b.entry_msc),
                "off_tp_before_on_entry": a.exit_reason == "DEAL_REASON_TP" and int(a.exit_msc) < int(b.entry_msc),
                "delay_minutes": (b.entry_msc - a.entry_msc) / 60000.0,
            })
        pairs.append(p)
    paired = pd.DataFrame(pairs)
    grouped = []
    for category, frame in paired.groupby("category"):
        grouped.append({"category": category, "n": len(frame),
            "off_wins": int(frame.off_win.fillna(False).sum()), "on_wins": int(frame.on_win.fillna(False).sum()),
            "off_r": float(frame.off_r.sum()), "on_r": float(frame.on_r.sum()),
            "delta_r": float(frame.delta_r.sum()), "off_cash": float(frame.off_cash.sum()),
            "on_cash": float(frame.on_cash.sum()), "delta_cash": float(frame.delta_cash.sum())})
    delayed = paired[paired.category.eq("delayed")]
    offwin = delayed.off_win.astype(bool)
    onwin = delayed.on_win.astype(bool)
    width = delayed.risk_width_ratio
    point_delta = float(on.realized_r.sum() - off.realized_r.sum())
    payload = {
        "method": "Independent raw-deal positions joined by unique raw setup_id; no root statistics read.",
        "status": "PASS_DECOMPOSITION",
        "checks": {
            "on_ids_subset_off": not added_ids,
            "no_added_positions": not added_ids,
            "decomposition_closes_r": abs(paired.delta_r.sum() - point_delta) < 1e-10,
            "decomposition_closes_cash": abs(paired.delta_cash.sum() - (on.net_cash.sum() - off.net_cash.sum())) < 1e-8,
            "all_delayed_later": bool(delayed.on_entry_msc.gt(delayed.off_entry_msc).all()),
            "all_delayed_original_sl_same": bool(delayed.sl_shift.abs().lt(1e-8).all()),
            "all_delayed_1r_target_shift_equals_twice_entry_shift": bool(delayed.target_shift_formula_error.abs().lt(1e-8).all()),
        },
        "groups": grouped,
        "removed_ids": removed_ids, "added_ids": added_ids,
        "delayed": {
            "count": len(delayed),
            "off_wins": int(offwin.sum()), "off_losses": int((~offwin).sum()),
            "on_wins": int(onwin.sum()), "on_losses": int((~onwin).sum()),
            "wins_to_losses": int((offwin & ~onwin).sum()),
            "losses_to_wins": int((~offwin & onwin).sum()),
            "off_exit_before_on_entry_count": int(delayed.off_exit_before_on_entry.sum()),
            "off_tp_before_on_entry_count": int(delayed.off_tp_before_on_entry.sum()),
            "risk_width_ratio_min": float(width.min()), "risk_width_ratio_q25": float(width.quantile(.25)),
            "risk_width_ratio_median": float(width.median()), "risk_width_ratio_mean": float(width.mean()),
            "risk_width_ratio_q75": float(width.quantile(.75)), "risk_width_ratio_max": float(width.max()),
            "risk_width_increased_count": int(width.gt(1 + 1e-9).sum()),
            "delay_minutes_min": float(delayed.delay_minutes.min()),
            "delay_minutes_median": float(delayed.delay_minutes.median()),
            "delay_minutes_max": float(delayed.delay_minutes.max()),
        },
        "delta_r": point_delta,
        "limits": ["Removed trades and prior TP timing are hindsight attribution, not observable entry predictions.", "Raw ID subset alone does not prove semantic identity; root separately checks candidate anchors.", "Delayed entries change stop width, TP, volume, fees and compound sizing; their results cannot be treated as simple winner/loser removal."],
    }
    payload["checks"] = {k: bool(v) for k, v in payload["checks"].items()}
    assert all(payload["checks"].values()), payload["checks"]
    paired.to_csv(out / "independent_accounting.attribution.csv", index=False)
    (out / "independent_accounting.attribution.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=Path, default=DEFAULT)
    args = parser.parse_args()
    batch = args.batch.resolve()
    out = batch / "analysis"
    out.mkdir(exist_ok=True)
    tables = []
    results = []
    for arm in ["off", "on"]:
        positions, result = audit_arm(batch, arm)
        tables.append(positions)
        results.append(result)
    all_positions = pd.concat(tables, ignore_index=True)
    attribution = audit_attribution(all_positions, out)
    splits = []
    for arm, frame in all_positions.groupby("arm"):
        for key in ["direction", "entry_month", "exit_month"]:
            for value, sample in frame.groupby(key):
                splits.append({"arm": arm, "split": key, "value": value, **metrics(sample)})
    all_positions.to_csv(out / "independent_accounting.positions.csv", index=False)
    pd.DataFrame(splits).to_csv(out / "independent_accounting.splits.csv", index=False)
    pd.DataFrame([{"arm": x["arm"], **x["metrics"]} for x in results]).to_csv(out / "independent_accounting.summary.csv", index=False)
    payload = {
        "study": "frozen2025_v198_h1_wait_off_on", "method": "independent raw deals grouped by original position; profit+commission+swap+fee; original weighted fill-to-SL monetary R",
        "status": "PASS_ACCOUNTING_WITH_DATA_LIMITATIONS" if all(x["status"].startswith("PASS") for x in results) else "FAIL_ACCOUNTING",
        "arms": results,
        "limits": [
            "Accounting pass is separate from profitability, data quality, OOS or live readiness.",
            "Model4 includes generated ticks for 6 missing minutes and 1466 price mismatches across 14 minute bars; see batch data_quality_warnings.json.",
            "Net realised R includes fees, swap and fill slippage, so price TP=1R is not net cash=1R.",
            "Native HTML gross totals/PF sign each deal separately; position-level gross totals/PF allocate entry commission to its eventual complete position. Net total is identical.",
            "Balance drawdown calculated after completed positions excludes entry commission timing, concurrent open P&L and intratrade equity. Native HTML equity DD is retained separately.",
            "Elapsed 24h can expire outside executable sessions; rejected requests and first executable exits are retained, not silently truncated.",
            "2025 reused data, one symbol, current entry policy; not pristine holdout or universal-currency evidence.",
        ],
    }
    (out / "independent_accounting.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    lines = ["# Independent native accounting audit", "", f"Status: {payload['status']}", "", "No tester/terminal launch; reads collected evidence only.", "", "| arm | positions | wins | losses | net cash USD | net R | PF cash | longest losing streak |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for result in results:
        m = result["metrics"]
        lines.append(f"| {result['arm']} | {m['positions']} | {m['wins']} | {m['losses']} | {m['net_cash']:.2f} | {m['net_r']:.6f} | {m['profit_factor_cash']:.6f} | {m['longest_loss_streak_close_order']} |")
    for result in results:
        lines += ["", f"## {result['arm']}", "", f"All checks: {result['status']}", "", "```json", json.dumps({"checks": result["checks"], "html_totals": result["html_totals"], "exit_reason_counts": result["exit_reason_counts"], "event_counts_relevant": result["event_counts_relevant"], "time_exit": result["time_exit"]}, ensure_ascii=False, indent=2), "```"]
    lines += ["", "## Limits", "", *[f"- {x}" for x in payload["limits"]], ""]
    (out / "independent_accounting.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"status": payload["status"], "arms": [{"arm": x["arm"], **x["metrics"], "checks": x["checks"], "time_exit_summary": {k: v for k, v in x["time_exit"].items() if not isinstance(v, list)}} for x in results], "independent_attribution": attribution}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
