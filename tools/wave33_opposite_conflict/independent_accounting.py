"""Read-only native-deal accounting for the frozen v2.00 conflict comparison.

No MT5 library/process. Source CSVs and prior results remain untouched.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
from pathlib import Path
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
REL = Path("reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4")
OLD = Path("reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf")


def lp(p: Path) -> Path:
    p = p.absolute()
    return Path("\\\\?\\" + str(p)) if os.name == "nt" and not str(p).startswith("\\\\?\\") else p


def src(batch: Path, arm: str, suffix: str) -> Path:
    matches = list((batch / arm / "source").glob("*_" + suffix + ".csv"))
    assert len(matches) == 1, (arm, suffix)
    return matches[0]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_day(p: Path) -> tuple[pd.DataFrame, int]:
    # Only the known unquoted free-text reason field is reconstructed in memory.
    # The fixed tail columns are never shifted or source files rewritten.
    with p.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    head, repaired, count = rows[0], [], 0
    tail = len(head) - 5
    for row in rows[1:]:
        if len(row) > len(head):
            row = row[:4] + [";".join(row[4:-tail])] + row[-tail:]
            count += 1
        assert len(row) == len(head), (p.name, len(row))
        repaired.append(row)
    buf = io.StringIO()
    csv.writer(buf, delimiter=";").writerows([head] + repaired)
    buf.seek(0)
    return pd.read_csv(buf, sep=";"), count


def report(p: Path) -> dict:
    cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
             for x in re.findall(r"<td\b[^>]*>(.*?)</td>", p.read_text(encoding="utf-8-sig"), re.S | re.I)]
    aliases = {
        "net_cash": ["総損益:", "Total Net Profit:"],
        "gross_profit": ["総利益:", "Gross Profit:"],
        "gross_loss": ["総損失:", "Gross Loss:"],
        "pf": ["プロフィットファクター:", "Profit Factor:"],
        "positions": ["取引数:", "Total Trades:"],
        "balance_dd": ["残高最大ドローダウン:", "Balance Drawdown Maximal:"],
        "equity_dd": ["証拠金最大ドローダウン:", "Equity Drawdown Maximal:"],
        "maximum_consecutive_losses": ["最大連敗数 (金額):", "Maximum consecutive losses ($):"],
    }
    return {k: next((cells[cells.index(label) + 1] for label in labels if label in cells), "") for k, labels in aliases.items()}


def num(s: str) -> float:
    return float(s.replace(" ", "").replace(",", "").replace("\xa0", ""))


def longest(values) -> int:
    maximum = running = 0
    for value in values:
        running = running + 1 if value < -1e-9 else 0
        maximum = max(maximum, running)
    return maximum


def metrics(p: pd.DataFrame) -> dict:
    p = p.sort_values(["exit_msc", "position_id"])
    cash, r = p.net_cash.to_numpy(), p.net_r.to_numpy()
    curve = np.r_[0, np.cumsum(r)]
    balance = np.r_[5000, 5000 + np.cumsum(cash)]
    peak = np.maximum.accumulate(balance)
    return {
        "positions": len(p), "wins": int((cash > 0).sum()), "losses": int((cash < 0).sum()),
        "flat": int((cash == 0).sum()), "win_rate": float((cash > 0).mean()) if len(p) else None,
        "net_cash": float(cash.sum()), "net_r": float(r.sum()), "mean_r": float(r.mean()) if len(p) else None,
        "pf_position_cash": float(cash[cash > 0].sum() / -cash[cash < 0].sum()) if (cash < 0).any() else None,
        "pf_r": float(r[r > 0].sum() / -r[r < 0].sum()) if (r < 0).any() else None,
        "longest_loss_streak_close_order": longest(cash),
        "closed_position_r_dd": float((np.maximum.accumulate(curve) - curve).max()),
        "closed_position_cash_dd": float((peak - balance).max()),
        "closed_position_cash_dd_pct": float(((peak - balance) / peak).max() * 100),
        "profit": float(p.profit.sum()), "commission": float(p.commission.sum()),
        "swap": float(p.swap.sum()), "fee": float(p.fee.sum()),
        "over24h": int(p.hold_hours.gt(24.01).sum()),
    }


def read_events(p: Path) -> pd.DataFrame:
    cols = ["event_at", "event_type", "setup_id", "direction", "upper_break_confirmed_at", "wave1_start_time",
            "wave1_start_price", "wave1_peak_time", "wave1_peak_price", "wave1_revision", "signal_at", "signal_known_at",
            "entry_price", "sl_price", "tp_price", "fill_at", "exit_at", "exit_price", "exit_reason", "realized_r",
            "execution_net_cash", "execution_initial_risk_money", "execution_position_id"]
    keep = {"SIGNAL", "ORDER", "FILL", "EXIT", "FIXED_1R_TP_CONFIRMED", "TEST_END"}
    chunks = []
    for chunk in pd.read_csv(p, sep=";", usecols=cols, dtype=str, keep_default_na=False, chunksize=15000):
        chunks.append(chunk.loc[chunk.event_type.isin(keep)])
    return pd.concat(chunks, ignore_index=True)


def candidate_key(s: pd.Series) -> str:
    fields = ["direction", "upper_break_confirmed_at", "wave1_start_time", "wave1_start_price",
              "wave1_peak_time", "wave1_peak_price", "wave1_revision", "signal_at", "signal_known_at"]
    return hashlib.sha256("|".join(str(s[c]) for c in fields).encode()).hexdigest()[:32]


def arm_accounting(batch: Path, arm: str) -> tuple[pd.DataFrame, dict]:
    source = batch / arm / "source"
    raw_path, event_path, day_path = [src(batch, arm, s) for s in ["raw_deals", "events", "daytrade"]]
    raw, ev = pd.read_csv(raw_path, sep=";"), read_events(event_path)
    day, repairs = read_day(day_path)
    with src(batch, arm, "config").open(encoding="utf-8-sig", newline="") as handle:
        cfg_rows = list(csv.reader(handle, delimiter=";"))
    assert cfg_rows[0] == ["parameter", "value"]
    config = {row[0]: ";".join(row[1:]) for row in cfg_rows[1:]}
    raw["net"] = raw[["profit", "commission", "swap", "fee"]].sum(axis=1)
    checks = {"unique_deal_tickets": bool(raw.deal_ticket.is_unique), "no_inout_reverse_deals": bool(raw.entry.isin(["DEAL_ENTRY_IN", "DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"]).all())}
    by = {t: ev.loc[ev.event_type.eq(t)].copy() for t in ["SIGNAL", "ORDER", "FILL", "EXIT", "FIXED_1R_TP_CONFIRMED"]}
    assert by["SIGNAL"].setup_id.is_unique
    sig = by["SIGNAL"].set_index("setup_id")
    order = by["ORDER"].drop_duplicates("setup_id", keep="first").set_index("setup_id")
    rows = []
    for position, group in raw.groupby("position_id", sort=True):
        sid = group.setup_id.unique(); assert len(sid) == 1
        sid = sid[0]
        ins = group[group.entry.eq("DEAL_ENTRY_IN")].sort_values("time_msc")
        outs = group[group.entry.isin(["DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"])].sort_values("time_msc")
        assert len(ins) and len(outs), (arm, position, "unclosed or orphan deal")
        fills = by["FILL"].loc[by["FILL"].execution_position_id.eq(str(position))]
        exits = by["EXIT"].loc[by["EXIT"].execution_position_id.eq(str(position))]
        confirms = by["FIXED_1R_TP_CONFIRMED"].loc[by["FIXED_1R_TP_CONFIRMED"].execution_position_id.eq(str(position))]
        assert len(fills) == len(ins) == len(exits) == len(outs) == len(confirms) == 1, (arm, position, "fixed full-position exit reconciliation")
        f, x, c, o, s = fills.iloc[-1], exits.iloc[-1], confirms.iloc[-1], order.loc[sid], sig.loc[sid]
        volume = float(ins.volume.sum())
        entry = float((ins.price * ins.volume).sum() / volume)
        d = 1 if ins.iloc[0].type == "DEAL_TYPE_BUY" else -1
        sl = float(o.sl_price); risk_price = d * (entry - sl)
        risk_money = float(f.execution_initial_risk_money)
        cash = float(group.net.sum()); net_r = cash / risk_money
        first, last = int(ins.time_msc.min()), int(outs.time_msc.max())
        live = day.loc[day.position_id.eq(position) & day.remaining_volume.gt(0)]
        frozen = day.loc[day.position_id.eq(position) & day.event.eq("DAYTRADE_RISK_FROZEN")]
        assert len(frozen) == 1
        sl_error = max(abs(float(f.sl_price) - sl), abs(float(x.sl_price) - sl), *abs(live.broker_sl - sl))
        row = {
            "arm": arm, "position_id": int(position), "setup_id": sid, "candidate_key": candidate_key(s),
            "direction": "LONG" if d == 1 else "SHORT", "upper_break_confirmed_at": s.upper_break_confirmed_at,
            "signal_at": s.signal_at, "signal_known_at": s.signal_known_at,
            "wave1_start_time": s.wave1_start_time, "wave1_start_price": float(s.wave1_start_price),
            "wave1_peak_time": s.wave1_peak_time, "wave1_peak_price": float(s.wave1_peak_price), "wave1_revision": int(s.wave1_revision),
            "entry_msc": first, "exit_msc": last, "entry_at": str(pd.Timestamp(first, unit="ms")), "exit_at": str(pd.Timestamp(last, unit="ms")),
            "entry_month": str(pd.Timestamp(first, unit="ms").to_period("M")),
            "volume": volume, "entry_price": entry, "original_sl": sl, "risk_price": risk_price, "risk_money": risk_money,
            "confirmed_tp": float(c.tp_price), "exit_price": float(outs.iloc[-1].price), "net_cash": cash, "net_r": net_r,
            **{name: float(group[name].sum()) for name in ["profit", "commission", "swap", "fee"]},
            "exit_reason": x.exit_reason, "native_deal_reason": str(outs.iloc[-1].reason), "exit_comment": str(outs.iloc[-1].comment),
            "hold_hours": (last - first) / 3600000, "entry_deals": len(ins), "exit_deals": len(outs),
            "volume_error": float(outs.volume.sum() - volume), "exit_cash_error": float(x.execution_net_cash) - cash,
            "exit_r_error": float(x.realized_r) - net_r, "sl_error": float(sl_error),
            "tp_error": float(c.tp_price) - (entry + d * risk_price), "implied_contract": risk_money / risk_price / volume,
            "deadline_error_msc": int(frozen.iloc[0].deadline_msc - frozen.iloc[0].first_fill_msc - 86400000),
        }
        rows.append(row)
    p = pd.DataFrame(rows)
    assert p.candidate_key.is_unique
    checks.update({
        "all_fill_exit_positions_reconciled": len(p) == len(by["FILL"]) == len(by["EXIT"]) == len(by["FIXED_1R_TP_CONFIRMED"]),
        "full_volume_closed": bool(p.volume_error.abs().lt(1e-8).all()),
        "raw_cash_matches_exit_snapshot": bool(p.exit_cash_error.abs().lt(1e-7).all()),
        "raw_r_matches_exit_snapshot": bool(p.exit_r_error.abs().lt(1e-8).all()),
        "original_sl_preserved": bool(p.sl_error.abs().lt(1e-8).all()),
        "fixed1r_tp_confirmed_with_tick_rounding": bool(p.tp_error.abs().le(float(config["tick_size"]) + 1e-8).all()),
        "risk_contract_matches_config": bool(np.isclose(p.implied_contract, float(config["contract_size"]), atol=1e-7, rtol=0).all()),
        "deadline24h_from_first_fill": bool(p.deadline_error_msc.eq(0).all()),
    })
    m = metrics(p)
    h = report(next(source.glob("*.htm")))
    deal_profit = float(raw.loc[raw.net.gt(0), "net"].sum())
    deal_loss = float(raw.loc[raw.net.lt(0), "net"].sum())
    balance = np.r_[5000, 5000 + raw.sort_values(["time_msc", "deal_ticket"]).net.cumsum().to_numpy()]
    peak = np.maximum.accumulate(balance)
    deal_dd = float((peak - balance).max()); deal_dd_pct = float(((peak - balance) / peak).max() * 100)
    checks.update({
        "html_net_cash_matches_raw_deals": abs(m["net_cash"] - num(h["net_cash"])) < .005,
        "html_gross_profit_matches_deal_signs": abs(deal_profit - num(h["gross_profit"])) < .005,
        "html_gross_loss_matches_deal_signs": abs(deal_loss - num(h["gross_loss"])) < .005,
        "html_pf_matches_deal_signs_rounding": abs(deal_profit / -deal_loss - num(h["pf"])) <= .00500001,
        "html_trade_count_matches_positions": len(p) == int(num(h["positions"])),
        "html_balance_dd_matches_raw_deal_curve": abs(deal_dd - num(h["balance_dd"].split("(")[0])) < .005,
    })
    m.update(raw_deal_balance_dd=deal_dd, raw_deal_balance_dd_pct=deal_dd_pct)
    over = p.loc[p.hold_hours.gt(24.01)]
    details = {
        "status": "PASS_POSITION_ACCOUNTING" if all(checks.values()) else "FAIL_POSITION_ACCOUNTING",
        "checks": checks, "metrics": m, "native_html": h,
        "native_deal_sign_pf": deal_profit / -deal_loss,
        "daytrade_csv_free_text_repaired_in_memory": repairs,
        "exit_reason_counts": p.exit_reason.value_counts().to_dict(),
        "over24h_positions": over[["setup_id", "entry_at", "exit_at", "hold_hours", "exit_reason", "net_cash", "net_r"]].to_dict("records"),
        "test_end_closed_positions": int(p.exit_comment.str.contains("end of test", case=False).sum()),
        "unclosed_positions": int(p.volume_error.abs().gt(1e-8).sum()),
        "config": {k: config[k] for k in ["contract_size", "tick_size", "point", "volume_min", "volume_step", "symbol_calc_mode", "account_currency", "symbol_currency_profit", "stops_level", "freeze_level"]},
        "source_sha256": {p.name: sha(p) for p in [raw_path, event_path, day_path]},
    }
    return p, details


def compare(left: pd.DataFrame, right: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    a, b = left.set_index("candidate_key"), right.set_index("candidate_key")
    rows = []
    for key in sorted(set(a.index) | set(b.index)):
        x, y = (a.loc[key] if key in a.index else None), (b.loc[key] if key in b.index else None)
        category = "RETAINED" if x is not None and y is not None else ("REMOVED" if x is not None else "NEW")
        same_entry = bool(x is not None and y is not None and x.entry_msc == y.entry_msc and abs(x.entry_price - y.entry_price) < 1e-8 and abs(x.original_sl - y.original_sl) < 1e-8)
        same_exit = bool(x is not None and y is not None and x.exit_msc == y.exit_msc and abs(x.exit_price - y.exit_price) < 1e-8 and x.exit_reason == y.exit_reason)
        rows.append({
            "candidate_key": key, "category": category, "direction": (x if x is not None else y).direction,
            "off_setup_id": x.setup_id if x is not None else "", "on_setup_id": y.setup_id if y is not None else "",
            "off_r": float(x.net_r) if x is not None else 0., "on_r": float(y.net_r) if y is not None else 0.,
            "off_cash": float(x.net_cash) if x is not None else 0., "on_cash": float(y.net_cash) if y is not None else 0.,
            "same_entry_time_price_original_sl": same_entry, "same_exit_time_price_reason": same_exit,
            "same_volume": bool(x is not None and y is not None and abs(x.volume - y.volume) < 1e-8),
            "off_entry_month": x.entry_month if x is not None else "", "on_entry_month": y.entry_month if y is not None else "",
        })
    pairs = pd.DataFrame(rows)
    pairs["delta_r"] = pairs.on_r - pairs.off_r
    pairs["delta_cash"] = pairs.on_cash - pairs.off_cash
    out = {}
    for cat in ["RETAINED", "REMOVED", "NEW"]:
        g = pairs.loc[pairs.category.eq(cat)]
        out[cat.lower()] = {
            "n": len(g), "off_wins": int(g.off_cash.gt(0).sum()), "off_losses": int(g.off_cash.lt(0).sum()),
            "on_wins": int(g.on_cash.gt(0).sum()), "on_losses": int(g.on_cash.lt(0).sum()),
            "off_r": float(g.off_r.sum()), "on_r": float(g.on_r.sum()), "delta_r": float(g.delta_r.sum()),
            "off_cash": float(g.off_cash.sum()), "on_cash": float(g.on_cash.sum()), "delta_cash": float(g.delta_cash.sum()),
        }
    retained = pairs.loc[pairs.category.eq("RETAINED")]
    out.update({
        "delta_r": float(pairs.delta_r.sum()), "delta_cash": float(pairs.delta_cash.sum()),
        "retained_changed_entry": int((~retained.same_entry_time_price_original_sl).sum()),
        "retained_changed_exit": int((~retained.same_exit_time_price_reason).sum()),
        "retained_changed_volume": int((~retained.same_volume).sum()),
        "decomposition_r_matches": bool(abs(pairs.delta_r.sum() - (right.net_r.sum() - left.net_r.sum())) < 1e-8),
        "decomposition_cash_matches": bool(abs(pairs.delta_cash.sum() - (right.net_cash.sum() - left.net_cash.sum())) < 1e-7),
    })
    return pairs, out


def main():
    batch, old = lp(ROOT / REL), lp(ROOT / OLD)
    state = json.loads((batch / "status.json").read_text(encoding="utf-8-sig"))
    assert state["status"] == "RESULTS_COLLECTED"
    out = batch / "analysis"; out.mkdir(exist_ok=True)
    ps, arms = {}, {}
    for arm in ["off", "on"]:
        ps[arm], arms[arm] = arm_accounting(batch, arm)
        ps[arm].to_csv(out / ("independent_positions_" + arm + ".csv"), index=False)
    pairs, attribution = compare(ps["off"], ps["on"])
    # Requested output scope: pairs remain in JSON, not a new shared CSV name.
    prior, prior_audit = arm_accounting(old, "off")
    prior_pairs, parity = compare(prior, ps["off"])
    parity_checks = {
        "same_economic_candidates": len(prior_pairs) == len(prior) == len(ps["off"]) and prior_pairs.category.eq("RETAINED").all(),
        "same_entry_and_original_sl": bool(prior_pairs.same_entry_time_price_original_sl.all()),
        "same_exit_price_time_reason": bool(prior_pairs.same_exit_time_price_reason.all()),
        "same_volume": bool(prior_pairs.same_volume.all()),
        "same_each_cash_r": bool(prior_pairs.delta_r.abs().lt(1e-8).all() and prior_pairs.delta_cash.abs().lt(1e-7).all()),
        "same_contract_fields": prior_audit["config"] == arms["off"]["config"],
    }
    monthly = {arm: {month: metrics(g) for month, g in frame.groupby("entry_month")} for arm, frame in ps.items()}
    by_direction = {arm: {side: metrics(g) for side, g in frame.groupby("direction")} for arm, frame in ps.items()}
    result = {
        "status": "PASS_INDEPENDENT_ACCOUNTING" if all(a["status"] == "PASS_POSITION_ACCOUNTING" for a in arms.values()) and all(parity_checks.values()) else "FAIL_INDEPENDENT_ACCOUNTING",
        "arms": arms, "attribution": attribution, "pairs": pairs.to_dict("records"),
        "old_off_parity": {"checks": {k: bool(v) for k, v in parity_checks.items()}, "accounting": prior_audit["status"], "metrics": prior_audit["metrics"]},
        "monthly_entry_cohort": monthly, "direction": by_direction,
        "definition": "R=all native position cash(profit+commission+swap+fee)/immutable initial monetary risk; economic match excludes serial setup ID; close-order streak sorted exit_msc then position_id; broker timestamps timezone unverified",
        "cautions": ["2025 previously examined; no new OOS", "Native deal-sign PF differs position-net PF when entry commission is separate", "Native equity DD requires report path; balance DD independently rebuilt from raw deal cash", "24h execution can be deferred by closed-market quotes; no intervention assumed before actual executable quote"],
    }
    (out / "independent_accounting.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["# v2.00 年間独立ポジション会計", "", result["status"], "", "|項目|OFF|ON|", "|---|---:|---:|"]
    for key in ["positions", "wins", "losses", "net_cash", "net_r", "mean_r", "pf_position_cash", "longest_loss_streak_close_order", "raw_deal_balance_dd_pct"]:
        lines.append(f"|{key}|{arms['off']['metrics'][key]}|{arms['on']['metrics'][key]}|")
    lines += ["", "原本raw_dealsをposition_idで集約し、全費用と初期リスクからRを再計算。EXIT/FILL/全数量/元SL/1R TP/24h deadline/native HTMLを照合。", "", "## 元候補による帰属", "", "元点・終点・方向・revision・break/Signal knownで対応付け、変化し得るsetupIDのserialは対応キーにしない。"]
    for name, data in attribution.items():
        lines.append(f"- {name}: {json.dumps(data, ensure_ascii=False)}")
    lines += ["", "## 旧OFF再現", "", json.dumps({k: bool(v) for k, v in parity_checks.items()}, ensure_ascii=False), "", "## 限定", "", "24h超は休場をまたぐ実行可能時刻の制約を含む。部分利確はなく、原約定単位で収支を数える。nativeの証拠金DDと、raw-dealから再計算した残高DDを混同しない。2025年は既検討期間。", ""]
    (out / "independent_accounting.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"status": result["status"], "off": arms["off"]["metrics"], "on": arms["on"]["metrics"], "attribution": attribution, "parity": {k: bool(v) for k, v in parity_checks.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
