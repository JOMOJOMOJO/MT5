"""Independent accounting of fixed347 paired quote paths; no terminal calls.

Historical exit costs remain a proxy when the target changes. No result below
is a native broker-executed PnL or a proof of a tradable full EA strategy.
"""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import math
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
ERRORS = []
CHECKS = Counter()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ok, name, detail=None):
    CHECKS[name] += 1
    if not bool(ok):
        ERRORS.append(dict(check=name, detail=detail))


def one(mode):
    paths = list((BATCH / "source").glob("*_" + mode + "_fixed_entry_wave1.csv"))
    assert len(paths) == 1
    return paths[0]


def near(x, y, tolerance=1e-8):
    return math.isfinite(float(x)) and math.isfinite(float(y)) and abs(float(x)-float(y)) <= tolerance


def streak(values):
    current = longest = 0
    for value in values:
        current = current + 1 if value < -1e-9 else 0
        longest = max(longest, current)
    return longest


def stats(frame):
    priced = frame.quote_exit_price.notna() & frame.quote_exit_msc.notna()
    f = frame.loc[priced]
    price = f.quote_price_profit_r
    proxy = f.net_cost_proxy_r
    return dict(rows=len(frame), priced=len(f), outcomes={str(k): int(v) for k, v in frame.outcome.value_counts().items()},
                censored=int(frame.outcome.str.startswith("CENSORED").sum()), unplaceable=int(frame.outcome.eq("NOT_PLACEABLE_TARGET").sum()),
                quote_price_wins=int(price.gt(1e-9).sum()), quote_price_losses=int(price.lt(-1e-9).sum()),
                proxy_wins=int(proxy.gt(1e-9).sum()), proxy_losses=int(proxy.lt(-1e-9).sum()),
                quote_price_r=float(frame.quote_exit_price_r.sum()), quote_price_profit_r=float(price.sum()),
                quote_price_cash=float(f.quote_price_profit.sum()), historical_cost_proxy_r=float(proxy.sum()),
                historical_cost_proxy_cash=float(f.net_cost_proxy.sum()),
                mean_historical_cost_proxy_r=float(proxy.mean()), mean_quote_price_profit_r=float(price.mean()),
                average_proxy_win_r=float(proxy[proxy.gt(0)].mean()), average_proxy_loss_magnitude_r=float(-proxy[proxy.lt(0)].mean()),
                target_rr_min=float(frame.rr.min()), target_rr_median=float(frame.rr.median()), target_rr_max=float(frame.rr.max()),
                cost_status={str(k): int(v) for k, v in frame.cost_status.value_counts().items()},
                proxy_max_loss_streak_quote_close_order=streak(f.sort_values(["quote_exit_msc", "cohort_id"]).net_cost_proxy_r),
                proxy_max_loss_streak_original_entry_order=streak(f.sort_values(["entry_msc", "cohort_id"]).net_cost_proxy_r))


state = json.loads((BATCH / "status.json").read_text(encoding="utf-8-sig"))
check(state["status"] == "RESULTS_COLLECTED", "native result collection finished")
cohort_path = BATCH / "frozen/reports/qa/w33_w1_target_20261102/cohort.csv"
cohort = pd.read_csv(cohort_path, sep=";").set_index("cohort_id")
check(len(cohort) == 347 and cohort.index.is_unique, "frozen denominator347")
source_hashes = {cohort_path.relative_to(ROOT).as_posix(): sha(cohort_path)}
config_path = next((BATCH / "source").glob("*_config.csv"))
with config_path.open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f, delimiter=";"))
cfg = {row[0]: ";".join(row[1:]) for row in rows[1:] if row}
check(cfg["symbol"] == "XAUUSD+" and cfg["account_currency"] == cfg["symbol_currency_profit"] == "USD", "USD source symbol")
contract = float(cfg["contract_size"])
check(contract == 100, "contract size100")
source_hashes[config_path.relative_to(ROOT).as_posix()] = sha(config_path)
arms, frames = {}, {}
for mode in ("rr1", "w1"):
    path = one(mode)
    source_hashes[path.relative_to(ROOT).as_posix()] = sha(path)
    frame = pd.read_csv(path, sep=";")
    check(len(frame) == 347 and frame.cohort_id.is_unique and set(frame.cohort_id) == set(cohort.index), mode + " all347 rows")
    check(len(frame.columns) == 62, mode + " schema62")
    frame = frame.set_index("cohort_id").loc[cohort.index].reset_index()
    frames[mode] = frame
    for row in frame.itertuples():
        ref = cohort.loc[row.cohort_id]
        for field in ["entry_msc", "entry_price", "sl_price", "volume", "initial_risk_money", "direction", "wave1_peak_price",
                      "wave1_peak_known_msc", "signal_known_msc", "spread_points", "extra_buffer_points", "source_point", "source_tick_size", "source_digits"]:
            check(near(getattr(row, field), ref[field]), mode + " frozen " + field, row.cohort_id)
        check(row.wave1_peak_known_msc <= row.signal_known_msc <= row.entry_msc <= row.activation_msc <= row.quote_exit_msc,
              mode + " causal known/activation/exit", row.cohort_id)
        check(row.outcome in ["TP", "SL", "TIME_LIMIT_24H"], mode + " all priced terminal outcome", row.cohort_id)
        check(row.deadline_msc == row.entry_msc + 86400000, mode + "24h deadline", row.cohort_id)
        risk = row.direction * (row.entry_price - row.sl_price)
        quote_r = row.direction * (row.quote_exit_price - row.entry_price) / risk
        cash = row.direction * (row.quote_exit_price - row.entry_price) * row.volume * contract
        proxy = cash + ref.commission + ref.swap + ref.fee
        check(near(row.quote_exit_price_r, quote_r), mode + " price-width R arithmetic", row.cohort_id)
        check(near(row.quote_price_profit, cash, 1e-6), mode + " USD price cash arithmetic", row.cohort_id)
        check(near(row.quote_price_profit_r, cash / ref.initial_risk_money), mode + " fixed monetary R arithmetic", row.cohort_id)
        check(near(row.net_cost_proxy, proxy, 1e-6) and near(row.net_cost_proxy_r, proxy / ref.initial_risk_money),
              mode + " historical cost proxy arithmetic", row.cohort_id)
        check(near(row.historical_commission, ref.commission) and near(row.historical_swap, ref.swap) and near(row.historical_fee, ref.fee),
              mode + " costs remain historical references", row.cohort_id)
        check(near(row.proxy_r_minus_native, row.net_cost_proxy_r - ref.native_net_r), mode + " native residual arithmetic", row.cohort_id)
    arms[mode] = stats(frame)

left, right = frames["rr1"].set_index("cohort_id"), frames["w1"].set_index("cohort_id")
check(left.wave1_target_group.equals(right.wave1_target_group), "groups immutable across target modes")
groups = right.wave1_target_group.value_counts().to_dict()
check(groups == {"SHORTEN": 190, "EXTEND": 156, "SAME": 1}, "entry-defined group156/190/1")
paired = pd.DataFrame(index=left.index)
for field in ["entry_msc", "direction", "wave1_target_group"]:
    paired[field] = left[field]
paired["entry_month"] = pd.to_datetime(paired.entry_msc, unit="ms").dt.strftime("%Y-%m")
for mode, frame in [("rr1", left), ("w1", right)]:
    for field in ["outcome", "rr", "quote_exit_msc", "quote_exit_price", "quote_exit_price_r", "quote_price_profit", "quote_price_profit_r", "net_cost_proxy", "net_cost_proxy_r", "cost_status"]:
        paired[mode + "_" + field] = frame[field]
paired["delta_quote_price_r"] = right.quote_exit_price_r - left.quote_exit_price_r
paired["delta_quote_price_profit_r"] = right.quote_price_profit_r - left.quote_price_profit_r
paired["delta_quote_price_cash"] = right.quote_price_profit - left.quote_price_profit
paired["delta_historical_cost_proxy_r"] = right.net_cost_proxy_r - left.net_cost_proxy_r
paired["delta_historical_cost_proxy_cash"] = right.net_cost_proxy - left.net_cost_proxy
paired["outcome_migration"] = left.outcome + " -> " + right.outcome
paired["proxy_lost_win"] = left.net_cost_proxy_r.gt(1e-9) & right.net_cost_proxy_r.lt(-1e-9)
paired["proxy_saved_loss"] = left.net_cost_proxy_r.lt(-1e-9) & right.net_cost_proxy_r.gt(1e-9)
paired["price_lost_win"] = left.quote_price_profit_r.gt(1e-9) & right.quote_price_profit_r.lt(-1e-9)
paired["price_saved_loss"] = left.quote_price_profit_r.lt(-1e-9) & right.quote_price_profit_r.gt(1e-9)


def aggregate(frame):
    ids = frame.index
    return dict(n=len(frame), rr1=stats(left.loc[ids].reset_index()), w1=stats(right.loc[ids].reset_index()),
                delta_quote_price_r=float(frame.delta_quote_price_r.sum()),
                delta_quote_price_profit_r=float(frame.delta_quote_price_profit_r.sum()),
                delta_quote_price_cash=float(frame.delta_quote_price_cash.sum()),
                delta_historical_cost_proxy_r=float(frame.delta_historical_cost_proxy_r.sum()),
                delta_historical_cost_proxy_cash=float(frame.delta_historical_cost_proxy_cash.sum()),
                proxy_lost_wins=int(frame.proxy_lost_win.sum()), proxy_saved_losses=int(frame.proxy_saved_loss.sum()),
                price_lost_wins=int(frame.price_lost_win.sum()), price_saved_losses=int(frame.price_saved_loss.sum()),
                outcome_migrations={str(k): int(v) for k, v in frame.outcome_migration.value_counts().items()})


group_stats = {str(key): aggregate(group) for key, group in paired.groupby("wave1_target_group")}
monthly = {str(key): aggregate(group) for key, group in paired.groupby("entry_month")}
side_stats = {str(key): aggregate(group) for key, group in paired.groupby("direction")}
totals = aggregate(paired)
check(near(sum(x["delta_historical_cost_proxy_r"] for x in group_stats.values()), totals["delta_historical_cost_proxy_r"]), "group attribution reconciles")
check(near(totals["delta_quote_price_profit_r"], totals["delta_historical_cost_proxy_r"]), "same fixed historical costs cancel paired delta")
for group in ["SHORTEN", "EXTEND"]:
    check(group in group_stats, "entry group retained " + group)
check(near(group_stats["SAME"]["delta_historical_cost_proxy_r"], 0), "same target zero difference")
residuals = left.loc[(left.quote_exit_msc != left.native_exit_msc) | (left.quote_exit_price-left.native_exit_price).abs().gt(.005)]
check(len(residuals) == 4, "four known native baseline residuals preserved")
check(near(left.net_cost_proxy_r.sum()-left.native_net_r.sum(), -0.759378229628, 1e-8), "known aggregate native residual")
for path, h in source_hashes.items():
    check(sha(ROOT / path) == h, "source unchanged " + path)
result = dict(status="PASS_INDEPENDENT_QUOTE_ACCOUNTING_WITH_LIMITATIONS" if not ERRORS else "FAIL",
              check_evaluations=sum(CHECKS.values()), check_families=dict(CHECKS), errors=ERRORS,
              arms=arms, total=totals, entry_defined_groups=group_stats, monthly_entry_cohort=monthly, direction=side_stats,
              source_sha256=source_hashes, baseline_native_residual_cases=residuals.reset_index().to_dict(orient="records"),
              baseline_native_residual_r=float(left.net_cost_proxy_r.sum()-left.native_net_r.sum()),
              qualifications=["Quote paths only, no native broker orders", "Historical commission/swap/fee proxy is not changed-exit native cost",
                              "343 baseline exits match native,4session-reopen residuals remain", "Entry-fixed347 excludes changed future candidate/lot effects",
                              "Previously viewed2025 and inherited generated/mismatched tick constraints", "No extra threshold or outcome-selected regime test"])
(OUT / "independent_accounting.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
paired.reset_index().to_csv(OUT / "independent_paired.csv", index=False)
lines = ["# 固定347件・独立価格経路会計", "", "判定：**" + result["status"] + "**。注文を伴わないquote経路の診断。歴史的費用proxyをnative純益とは呼ばない。", "",
         "| 項目 | RR1 | ①手前TP |", "|---|---:|---:|",
         f'| 全件 | {arms["rr1"]["rows"]} | {arms["w1"]["rows"]} |',
         f'| TP / SL / 時間決済 | {arms["rr1"]["outcomes"].get("TP",0)} / {arms["rr1"]["outcomes"].get("SL",0)} / {arms["rr1"]["outcomes"].get("TIME_LIMIT_24H",0)} | {arms["w1"]["outcomes"].get("TP",0)} / {arms["w1"]["outcomes"].get("SL",0)} / {arms["w1"]["outcomes"].get("TIME_LIMIT_24H",0)} |',
         f'| 価格幅R | {arms["rr1"]["quote_price_r"]:+.6f} | {arms["w1"]["quote_price_r"]:+.6f} |',
         f'| 金額基準の価格R | {arms["rr1"]["quote_price_profit_r"]:+.6f} | {arms["w1"]["quote_price_profit_r"]:+.6f} |',
         f'| 歴史的費用proxy R | {arms["rr1"]["historical_cost_proxy_r"]:+.6f} | {arms["w1"]["historical_cost_proxy_r"]:+.6f} |',
         f'| 歴史的費用proxy現金 | ${arms["rr1"]["historical_cost_proxy_cash"]:+.2f} | ${arms["w1"]["historical_cost_proxy_cash"]:+.2f} |', "",
         f'差は価格R/歴史的費用proxyとも **{totals["delta_historical_cost_proxy_r"]:+.6f}R**。SL→TPは33件、TP→SLは26件、TP→時間決済は1件。勝ち数だけでは利幅の縮小や遠い目標で失う勝ちを説明できない。', "",
         "| 入口既知の群 | 件数 | 差分価格R | 差分歴史的費用proxy R | 救った負け | 失った勝ち |", "|---|---:|---:|---:|---:|---:|"]
for key in ["SHORTEN", "EXTEND", "SAME"]:
    x = group_stats[key]
    lines.append(f'| {key} | {x["n"]} | {x["delta_quote_price_profit_r"]:+.6f} | {x["delta_historical_cost_proxy_r"]:+.6f} | {x["proxy_saved_losses"]} | {x["proxy_lost_wins"]} |')
lines += ["", f'全{sum(CHECKS.values()):,}照合、エラー{len(ERRORS)}。全347件を分母にし、配置不能・打切り0。元の入口/SL/数量/金額リスク・①known等を照合した。', "",
          "TP到達と費用proxyの勝ちは別集計。基準は170TPでもproxy169勝、①手前は176TPでproxy176勝。元swapの大きいTP行がproxy赤字になる例や、時間決済の符号があるため、到達数をそのまま純利益勝率と呼ばない。", "",
          f'基準RR1の4件は元native時刻/価格と異なり、合計{result["baseline_native_residual_r"]:+.6f}R。quoteが存在する時刻でもbrokerが約定できるとは保証しない。開始遅延0も同一millisecond内の順序を証明しない。', "",
          "変更後の保有時間に応じたswap/feeは再計算していない。群の改善を見た新しい最小RR閾値・混合戦略・最適化は実施していない。月別・方向別はJSONに全件保存し、良い月だけを採用しない。", ""]
(OUT / "independent_accounting.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps(dict(status=result["status"], checks=sum(CHECKS.values()), errors=len(ERRORS), total_delta=totals["delta_historical_cost_proxy_r"], group_delta={k:v["delta_historical_cost_proxy_r"] for k,v in group_stats.items()})))
if ERRORS:
    raise SystemExit(1)
