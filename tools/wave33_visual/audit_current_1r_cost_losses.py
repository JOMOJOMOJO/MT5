"""Read-only deal attribution for fixed-1R wins/native net-loss discrepancies.

Selects the four current-2025 short positions from the pre-existing primary
constant-entry-spread barrier labels. Native realized P&L remains authoritative;
this script neither changes their loss labels nor simulates an alternative exit.
"""
from __future__ import annotations

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/backtest/analysis/wave33_htf_channel_validation_20261028"
BASE = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/paths"
MANIFEST = ROOT / "reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json"
D = Decimal


def fingerprint(path: Path) -> dict:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": digest.hexdigest(),
            "bytes": path.stat().st_size}


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def select_native(path: Path, setup_ids: set[str], source: str, expected_sha: str) -> tuple[list[dict], dict]:
    """Repair only excess unescaped semicolons within documented reason cells.

    The numeric suffix remains anchored to its header's exact column count;
    original files are never written. Trace retains original physical row.
    """
    identity = fingerprint(path)
    assert identity["sha256"] == expected_sha
    kept, repaired, total = [], 0, 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=";")
        header = next(reader)
        for physical_row, row in enumerate(reader, 2):
            total += 1
            extra = len(row) - len(header)
            was_repaired = extra > 0
            if extra:
                assert extra > 0 and source in {"partial", "daytrade"}
                index = header.index("reason")
                row = row[:index] + [";".join(row[index:index + extra + 1])] + row[index + extra + 1:]
                repaired += 1
            assert len(row) == len(header), (source, physical_row, len(row), len(header))
            data = dict(zip(header, row))
            if data["setup_id"] not in setup_ids:
                continue
            if source == "events" and data["event_type"] not in {"SIGNAL", "ORDER", "FILL", "EXIT", "SKIP", "INVALIDATE"}:
                continue
            kept.append({"source_kind": source, "source_path": identity["path"],
                         "source_sha256": identity["sha256"], "source_physical_row": physical_row,
                         "reason_semicolon_reassembled": was_repaired, **data})
    return kept, {**identity, "source_kind": source, "rows": total,
                  "unescaped_reason_rows_reassembled": repaired, "selected_rows": len(kept)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    labels_path, metadata_path = BASE / "barrier_labels.csv", BASE / "metadata.csv"
    labels = pd.read_csv(labels_path, keep_default_na=False)
    selected = labels.loc[labels.cohort.eq("current_2025_v192") & labels.rr.eq(1)
                          & labels.price_model.eq("SHORT_FIXED_ENTRY_SPREAD_PROXY")
                          & labels.status.eq("CONFIRMED_WIN") & labels.actual_net_r.lt(0)].copy()
    assert len(selected) == 4 and selected.sample_id.is_unique and selected.direction.eq("SHORT").all()
    metadata = pd.read_csv(metadata_path, keep_default_na=False).set_index("sample_id")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    protected = [labels_path, metadata_path, MANIFEST]
    sources, traces, audits, positions = [], {"raw_deals": [], "partial": [], "daytrade": [], "events": []}, [], {}
    for run, subset in selected.groupby("run"):
        ids = set(subset.setup_id)
        config_info = manifest[run]["source"]["config"]
        config_path = ROOT / config_info["path"]
        protected.append(config_path)
        config_identity = fingerprint(config_path)
        assert config_identity["sha256"] == config_info["sha256"]
        with config_path.open(encoding="utf-8-sig", newline="") as stream:
            config_rows = list(csv.reader(stream, delimiter=";"))
        config = {row[0]: row[1] for row in config_rows if len(row) == 2}
        assert config["account_currency"] == "USD"
        assert config["step_sl"] == "true" and D(config["partial_at_r"]) == 1
        assert D(config["step_start_r"]) == D("1.5")
        assert D(config["step_size_r"]) == D("0.5") and D(config["step_lag_r"]) == D("0.5")
        sources.append({**config_identity, "source_kind": "config", "account_currency": "USD",
                        "partial_at_r": config["partial_at_r"], "step_start_r": config["step_start_r"],
                        "step_size_r": config["step_size_r"], "step_lag_r": config["step_lag_r"]})
        for kind in traces:
            info = manifest[run]["source"][kind]
            path = ROOT / info["path"]
            protected.append(path)
            rows, audit = select_native(path, ids, kind, info["sha256"])
            traces[kind].extend(rows)
            sources.append(audit)
        info = manifest[run]["source"]["positions"]
        path = ROOT / info["path"]
        protected.append(path)
        identity = fingerprint(path)
        assert identity["sha256"] == info["sha256"]
        frame = pd.read_csv(path, keep_default_na=False)
        positions.update({row["setup_id"]: row for row in frame.to_dict("records") if row["setup_id"] in ids})
        sources.append({**identity, "source_kind": "positions", "rows": len(frame), "selected_rows": len(ids)})
    before = [fingerprint(path) for path in protected]
    cases = []
    for label in selected.itertuples(index=False):
        setup, sample_id = label.setup_id, label.sample_id
        deals = sorted((r for r in traces["raw_deals"] if r["setup_id"] == setup), key=lambda r: int(r["time_msc"]))
        partial = [r for r in traces["partial"] if r["setup_id"] == setup]
        day = [r for r in traces["daytrade"] if r["setup_id"] == setup]
        events = [r for r in traces["events"] if r["setup_id"] == setup]
        incoming = [r for r in deals if r["entry"] == "DEAL_ENTRY_IN"]
        outgoing = [r for r in deals if r["entry"] == "DEAL_ENTRY_OUT"]
        assert len(incoming) == 1 and len(outgoing) == 2
        enter, half, final = incoming[0], outgoing[0], outgoing[1]
        assert half["comment"] == "W33_DAY_HALF_TP1" and final["reason"] == "DEAL_REASON_SL"
        frozen = next(r for r in partial if r["event"] == "DAY_PARTIAL_FROZEN")
        assert sum(r["event"] == "DAY_PARTIAL_FILLED" for r in partial) == 1
        entry, sl, risk = D(enter["price"]), D(frozen["original_sl"]), D(frozen["fixed_risk_price"])
        volume, half_volume = D(enter["volume"]), D(half["volume"])
        assert risk == sl - entry and volume == 2 * half_volume and half_volume == D(final["volume"])
        assert D(frozen["target_price"]) == entry - risk
        assert all(D(r["broker_sl"]) == sl for r in day if D(r["remaining_volume"]) > 0)
        assert all(int(r["stage"]) == -1 and D(r["requested_sl"]) == 0 for r in day)
        assert all(D(r["broker_sl"]) == sl for r in partial)
        assert not any("SL_REQUEST" in r["event"] or "SL_MODIF" in r["event"] for r in day)
        price_profit = sum(D(r["profit"]) for r in deals)
        commission = sum(D(r["commission"]) for r in deals)
        swap = sum(D(r["swap"]) for r in deals)
        fee = sum(D(r["fee"]) for r in deals)
        net = price_profit + commission + swap + fee
        risk_money = D(frozen["initial_risk_money"])
        max_favorable = max(D(r["max_favorable_r"]) for r in day)
        assert 1 <= max_favorable < D("1.5")
        assert price_profit < 0 and commission < 0 and swap == 0 and fee == 0
        pos = positions[setup]
        assert abs(float(net) - float(pos["net_cash"])) < 1e-9
        assert abs(float(net / risk_money) - float(label.actual_net_r)) < 1e-9
        assert abs(float(net / risk_money) - float(metadata.loc[sample_id, "actual_net_r"])) < 1e-9
        assert int(enter["time_msc"]) < int(half["time_msc"]) < int(final["time_msc"])
        actual_entry_events = [r for r in events if r["event_type"] == "FILL"]
        assert actual_entry_events and abs(float(actual_entry_events[0]["entry_price"]) - float(entry)) < 1e-7
        cases.append({
            "sample_id": sample_id, "setup_id": setup, "run": label.run, "direction": "SHORT",
            "barrier_price_model": label.price_model, "barrier_1r_status": label.status,
            "barrier_resolution_minute": label.terminal_observed_bar,
            "entry_msc": enter["time_msc"], "half_exit_msc": half["time_msc"], "final_exit_msc": final["time_msc"],
            "entry_at": label.fill_at, "half_exit_at": pd.Timestamp(int(half["time_msc"]), unit="ms").isoformat(),
            "final_exit_at": pd.Timestamp(int(final["time_msc"]), unit="ms").isoformat(),
            "position_id": enter["position_id"], "entry": float(entry), "original_sl": float(sl),
            "fixed_risk_price": float(risk), "initial_risk_money": float(risk_money),
            "initial_volume": float(volume), "half_exit_volume": float(half_volume),
            "final_exit_volume": float(D(final["volume"])), "tp1_requested_price": float(entry - risk),
            "half_exit_price": float(D(half["price"])), "half_exit_price_r": float((entry - D(half["price"])) / risk),
            "half_profit_cash": float(D(half["profit"])), "final_exit_price": float(D(final["price"])),
            "final_exit_price_r": float((entry - D(final["price"])) / risk),
            "final_profit_cash": float(D(final["profit"])), "price_profit_cash": float(price_profit),
            "commission_cash": float(commission), "swap_cash": float(swap), "fee_cash": float(fee),
            "net_cash": float(net), "net_r": float(net / risk_money),
            "partial_favorable_deviation_from_target": float(entry - risk - D(half["price"])),
            "final_adverse_deviation_from_original_sl": float(D(final["price"]) - sl),
            "max_favorable_r_logged": float(max_favorable), "sl_stage_max": max(int(r["stage"]) for r in day),
            "sl_remained_original_until_final": True, "partial_did_not_move_sl": True,
            "net_matches_native_position_and_metadata": True,
            "finding": "HALF_AT_1R_REMAINDER_ORIGINAL_SL_WITH_ADVERSE_FILL_DIFFERENCE_AND_COMMISSION",
        })
        audits.append({"sample_id": sample_id, "deal_rows": len(deals), "partial_rows": len(partial),
                       "daytrade_rows": len(day), "execution_event_rows": len(events),
                       "chronological_fill_sequence": True, "exact_half_volume": True,
                       "no_step_sl_activation_before_1p5r": True, "native_cash_and_r_reconciled": True})
    after = [fingerprint(path) for path in protected]
    assert before == after
    write_csv(OUT / "current_1r_cost_losses.csv", cases)
    write_csv(OUT / "current_1r_cost_losses_deals_trace.csv", traces["raw_deals"])
    write_csv(OUT / "current_1r_cost_losses_management_trace.csv", traces["partial"] + traces["daytrade"])
    write_csv(OUT / "current_1r_cost_losses_events_trace.csv", traces["events"])
    totals = {key: sum(D(str(row[key])) for row in cases)
              for key in ["price_profit_cash", "commission_cash", "swap_cash", "fee_cash", "net_cash", "net_r"]}
    result = {
        "selected_positions": len(cases), "native_execution_started": False,
        "selection": "Current2025 primary constant-entry-spread SHORT fixed1R CONFIRMED_WIN but actual_net_r<0",
        "cash_totals": {k: float(v) for k, v in totals.items()},
        "findings": "All four close exactly half near +1R, retain original SL on remainder, then stop with small adverse fill difference; commissions dominate small net losses but price P&L is also slightly negative.",
        "causal_scope": "Existing chronological deal and management logs; retrospective attribution, no counterfactual exit implementation.",
        "not_fee_only_exactly": True,
        "interpretation": "Relabeling these four as price breakeven or barrier wins improves a reported win rate only; it does not improve native realized cash. Alternative full exit or SL changes need a fixed executable comparison including lost runners and costs.",
        "source_rows": sources, "source_before": before, "source_after": after,
        "all_sources_unchanged": before == after, "case_checks": audits,
        "limitations": ["Fixed1R short barrier uses constant entry-spread proxy; native raw deals are authoritative for actual P&L.",
                        "Original partial/daytrade CSV reason cells contain unescaped semicolons; only analysis copies reassemble excess columns inside reason, preserving numeric suffix and source physical row.",
                        "Broker clock/UTC mapping is unverified; ISO time strings are arithmetic formatting of supplied MT5 timestamps, not timezone verification."]}
    (OUT / "current_1r_cost_losses.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    table = ["| 日付 | 半分利確の価格損益 | 残りSLの価格損益 | 価格損益計 | 手数料 | 最終損益 | 最終R |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    table.extend(f"| {r['entry_at'][:10]} | {r['half_profit_cash']:+.2f} | {r['final_profit_cash']:+.2f} | {r['price_profit_cash']:+.2f} | {r['commission_cash']:+.2f} | {r['net_cash']:+.2f} | {r['net_r']:+.5f} |" for r in cases)
    text = """# 固定1R到達なのに実取引では負けとなった4件の照合

全4件が、**半分を+1R付近で利確し、残り半分は元のSLで決済したケース**だった。
ただし「価格損益は完全なゼロで、手数料だけがマイナス」ではない。SL約定価格が設定SLより不利になり、利確側の有利な価格差を差し引いても価格損益がわずかにマイナスだった。

""" + "\n".join(table) + f"""

合計は価格損益 {totals['price_profit_cash']:+.2f} USD、commission {totals['commission_cash']:+.2f} USD、swap/fee 0、実損益 {totals['net_cash']:+.2f} USD。手数料が損失額の約82.6%を占める。いずれも元のポジション単位に入口・部分決済・最終決済を合算した値。

## SLが動かなかった理由

daytradeの記録上の最大含み益は1.03〜1.45Rで、SLを+1Rへ上げる1.5R段階に達していない。全4件でstage=-1、SL変更要求なし、部分利確後もbroker SLは元のSLだった。これは現行の「1Rで半分利確し、1.5RでSLを1Rへ上げる」挙動と一致する。部分利確した瞬間の建値移動はこの運用には含まれていない。

## 分析上の意味

固定1Rの到達ラベルと、部分利確・ランナー込みの実損益ラベルは別物。4件を建値付近や固定1R勝ちとして数え直せば表示上の勝率は変わるが、**口座に残る実利益は改善しない**。入口が1Rまで動くことと、現在の出口で利益が残ることを分けて評価する。

全量1R決済や早いSL移動が有益かどうかは、この4件だけでは決められない。伸びたランナーの利益を失う影響と費用を含め、入口を固定した出口比較が必要。今回はEA・出口・設定を変更していない。

## 根拠と制約

- [4件の集計](current_1r_cost_losses.csv)
- [入口・部分・最終の全12約定](current_1r_cost_losses_deals_trace.csv)
- [部分利確・SL管理の全履歴](current_1r_cost_losses_management_trace.csv)
- [SIGNAL/ORDER/FILL/EXIT照合](current_1r_cost_losses_events_trace.csv)
- [SHA・数量・時系列・会計照合](current_1r_cost_losses.json)

ショート固定1Rラベルは入口スプレッド一定のAsk代理。実現損益はnative raw dealsを優先した。元CSVのreason列にある未エスケープのセミコロンは分析コピーでreason内へ戻し、数値列を末尾から固定した。元データは変更していない。ブローカー時計とUTCの対応は未検証。MT5・EA・バックテストは起動していない。
"""
    (OUT / "current_1r_cost_losses.md").write_text(text, encoding="utf-8")
    print(json.dumps({"positions": len(cases), **result["cash_totals"], "all_sources_unchanged": True}, indent=2))


if __name__ == "__main__":
    main()
