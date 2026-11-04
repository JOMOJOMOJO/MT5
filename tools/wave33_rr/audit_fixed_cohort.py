"""Independent offline audit of the frozen347 quote paths; never starts MT5.

Quote-path/cost-proxy results are not native broker fill or changed-swap PnL.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import math
import os
import csv

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
ERRORS: list[dict] = []
CHECKS: dict[str, int] = {}


def check(ok, name, detail=None):
    CHECKS[name] = CHECKS.get(name, 0) + 1
    if not bool(ok):
        ERRORS.append({"name": name, "detail": detail})


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def one(arm, suffix):
    paths = list((BATCH / arm / "source").glob("*_" + suffix + ".csv"))
    assert len(paths) == 1, (arm, suffix, paths)
    return paths[0]


def native_reason(value):
    return {"DEAL_REASON_SL": "SL", "DEAL_REASON_TP": "TP"}.get(value, value)


def target(entry, sl, direction, rr, tick=.01):
    raw = entry + direction * abs(entry - sl) * rr
    units = raw / tick
    # Independent arithmetic uses the old Gold rounding convention, also
    # preserved by the new common helper at this price/precision scale.
    rounded = math.ceil(units - 1e-9) if direction > 0 else math.floor(units + 1e-9)
    return round(rounded * tick, 2)


def summary_stats(frame):
    priced = frame.quote_exit_msc.notna() & frame.quote_exit_price.notna()
    result = dict(rows=len(frame), outcomes={str(k): int(v) for k, v in frame.outcome.value_counts().items()},
                  censored=int(frame.outcome.str.startswith("CENSORED").sum()), priced=int(priced.sum()),
                  price_r=float(frame.quote_exit_price_r.sum()), price_profit_r=float(frame.quote_price_profit_r.sum()),
                  price_profit_cash=float(frame.quote_price_profit.sum()),
                  historical_cost_proxy_r=float(frame.net_cost_proxy_r.sum()),
                  historical_cost_proxy_cash=float(frame.net_cost_proxy.sum()),
                  cost_status={str(k): int(v) for k, v in frame.cost_status.value_counts().items()},
                  exact_timestamp_activation=int(frame.activation_lag_msc.eq(0).sum()),
                  activation_lag_msc_min=float(frame.activation_lag_msc.min()),
                  activation_lag_msc_max=float(frame.activation_lag_msc.max()),
                  native_reference_net_r=float(frame.native_net_r.sum()),
                  native_reference_net_cash=float(frame.native_net_cash.sum()),
                  proxy_minus_native_r=float(frame.proxy_r_minus_native.sum()),
                  proxy_minus_native_cash=float(frame.proxy_cash_minus_native.sum()),
                  same_native_outcome=int(frame.apply(lambda r: r.outcome == native_reason(r.native_exit_reason), axis=1).sum()))
    return result


state = json.loads((BATCH / "status.json").read_text(encoding="utf-8-sig"))
check(state["status"] == "RESULTS_COLLECTED", "collection completed")
cohort_path = BATCH / "frozen/reports/qa/w33_rr_20261031/cohort.csv"
cohort = pd.read_csv(cohort_path, sep=";").set_index("cohort_id")
check(len(cohort) == 347 and cohort.index.is_unique, "frozen347 cohort")
check(digest(cohort_path) == state["cohort"]["sha256"], "frozen cohort SHA")
paths, frames, before = {}, {}, {}
config_free_text_repairs = {}
base_fields = ["entry_msc", "entry_price", "sl_price", "volume", "initial_risk_money", "direction",
               "native_exit_msc", "native_exit_price", "native_exit_reason", "native_net_cash", "native_net_r"]
for arm, rr in [("rr1_0", 1.0), ("rr1_2", 1.2)]:
    path = one(arm, "fixed_entry_rr")
    paths[arm] = path
    before[path.relative_to(ROOT).as_posix()] = digest(path)
    before[one(arm, "config").relative_to(ROOT).as_posix()] = digest(one(arm, "config"))
    d = pd.read_csv(path, sep=";").set_index("cohort_id")
    frames[arm] = d
    check(len(d) == 347 and d.index.is_unique and set(d.index) == set(cohort.index), arm + " all347 IDs")
    check(d.shape[1] == 45, arm + " documented46 columns")
    check(d.rr.sub(rr).abs().max() < 1e-10, arm + " requested RR")
    check(d.symbol.eq("XAUUSD+").all(), arm + " source symbol")
    config = {}
    config_free_text_repairs[arm] = 0
    with one(arm, "config").open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle, delimiter=";")
        assert next(rows) == ["parameter", "value"]
        for cells in rows:
            assert len(cells) >= 2 and cells[0] not in config
            config_free_text_repairs[arm] += int(len(cells) > 2)
            config[cells[0]] = ";".join(cells[1:])
    check(float(config["contract_size"]) == 100 and config["symbol_currency_profit"] == "USD", arm + " USD contract100")
    for cid, row in d.iterrows():
        original = cohort.loc[cid]
        for field in base_fields:
            if field in ("native_exit_reason",):
                check(row[field] == original[field], arm + " original " + field, cid)
            else:
                check(abs(row[field] - original[field]) < 1e-8, arm + " original " + field, cid)
        for output, source in [("historical_commission", "commission"), ("historical_swap", "swap"), ("historical_fee", "fee")]:
            check(abs(row[output] - original[source]) < 1e-8, arm + " reference cost " + source, cid)
        check(abs(row.target_price - target(row.entry_price, row.sl_price, row.direction, rr)) < 1e-8,
              arm + " rounded requested target", cid)
        check(row.deadline_msc == row.entry_msc + 86400000, arm + " elapsed24h deadline", cid)
        check(row.activation_msc >= row.entry_msc and row.activation_lag_msc == row.activation_msc - row.entry_msc,
              arm + " activation as of source fill timestamp", cid)
        check(row.profit_calculation == "ORDERCALCPROFIT_OK" or str(row.outcome).startswith("CENSORED"),
              arm + " priced or explicitly censored", cid)
        if str(row.outcome).startswith("CENSORED"):
            check(row.cost_status == "CENSORED", arm + " censor status", cid)
            continue
        check(row.quote_exit_msc >= row.activation_msc and row.quote_exit_msc >= row.entry_msc,
              arm + " causal quote exit", cid)
        risk = row.direction * (row.entry_price - row.sl_price)
        price_r = row.direction * (row.quote_exit_price - row.entry_price) / risk
        cash = row.direction * (row.quote_exit_price - row.entry_price) * row.volume * 100
        check(abs(price_r - row.quote_exit_price_r) < 1e-8, arm + " priceR arithmetic", cid)
        check(abs(cash - row.quote_price_profit) < 1e-6, arm + " USD pricePnL arithmetic", cid)
        check(abs(row.quote_price_profit / row.initial_risk_money - row.quote_price_profit_r) < 1e-8,
              arm + " original monetaryR arithmetic", cid)
        proxy = cash + row.historical_commission + row.historical_swap + row.historical_fee
        check(abs(proxy - row.net_cost_proxy) < 1e-6 and abs(proxy / row.initial_risk_money - row.net_cost_proxy_r) < 1e-8,
              arm + " historical-cost proxy arithmetic", cid)
        check(abs(row.net_cost_proxy_r - row.native_net_r - row.proxy_r_minus_native) < 1e-8,
              arm + " native reference residual", cid)
        same = row.quote_exit_msc == row.native_exit_msc and abs(row.quote_exit_price - row.native_exit_price) <= .005 and row.outcome == native_reason(row.native_exit_reason)
        check(row.cost_status == ("SAME_EXIT_HISTORICAL_COSTS" if same else "CHANGED_EXIT_COSTS_UNVERIFIED"),
              arm + " cost-status truthfulness", cid)
        if row.outcome == "SL":
            check(row.direction * (row.quote_exit_price - row.sl_price) <= 1e-8, arm + " SL quote crossing", cid)
        elif row.outcome == "TP":
            check(row.direction * (row.quote_exit_price - row.target_price) >= -1e-8, arm + " TP quote crossing", cid)
        elif row.outcome == "TIME_LIMIT_24H":
            check(row.quote_exit_msc >= row.deadline_msc and row.direction * (row.quote_exit_price - row.sl_price) > 0 and
                  row.direction * (row.quote_exit_price - row.target_price) < 0, arm + " time after stop-target precedence", cid)
        else:
            check(False, arm + " undocumented outcome", cid)

a = frames["rr1_0"].sort_index()
b = frames["rr1_2"].sort_index()
for field in base_fields + ["activation_msc", "activation_bid", "activation_ask", "activation_lag_msc"]:
    if field == "native_exit_reason":
        check(a[field].equals(b[field]), "pair immutable " + field)
    else:
        check((a[field] - b[field]).abs().max() < 1e-8, "pair immutable " + field)
check(not ((a.outcome == "SL") & (b.outcome != "SL")).any(), "higher target cannot rescue a fixed-path SL")
check(not ((a.outcome == "TIME_LIMIT_24H") & (b.outcome == "TP")).any(), "higher target cannot newly hit before same deadline")
unchanged_sl = a.outcome.eq("SL")
check((a.loc[unchanged_sl, "quote_exit_msc"] == b.loc[unchanged_sl, "quote_exit_msc"]).all() and
      (a.loc[unchanged_sl, "quote_exit_price"] - b.loc[unchanged_sl, "quote_exit_price"]).abs().max() < 1e-8,
      "all old SL exits unchanged")

pair_cols = ["direction", "entry_msc", "entry_price", "sl_price", "outcome", "target_price", "quote_exit_msc", "quote_exit_price",
             "quote_exit_price_r", "quote_price_profit_r", "quote_price_profit", "net_cost_proxy_r", "net_cost_proxy", "cost_status",
             "activation_lag_msc", "native_exit_reason", "native_net_r"]
pairs = a[pair_cols].join(b[pair_cols], lsuffix="_rr1_0", rsuffix="_rr1_2")
pairs["migration"] = pairs.outcome_rr1_0 + " -> " + pairs.outcome_rr1_2
pairs["delta_price_r"] = pairs.quote_exit_price_r_rr1_2 - pairs.quote_exit_price_r_rr1_0
pairs["delta_price_profit_r"] = pairs.quote_price_profit_r_rr1_2 - pairs.quote_price_profit_r_rr1_0
pairs["delta_price_cash"] = pairs.quote_price_profit_rr1_2 - pairs.quote_price_profit_rr1_0
pairs["delta_historical_cost_proxy_r"] = pairs.net_cost_proxy_r_rr1_2 - pairs.net_cost_proxy_r_rr1_0
pairs["delta_historical_cost_proxy_cash"] = pairs.net_cost_proxy_rr1_2 - pairs.net_cost_proxy_rr1_0
pairs.to_csv(OUT / "fixed_cohort_pairs.csv")
groups = []
for migration, g in pairs.groupby("migration"):
    groups.append(dict(migration=migration, n=len(g), delta_price_r=float(g.delta_price_r.sum()),
                       delta_price_profit_r=float(g.delta_price_profit_r.sum()), delta_price_cash=float(g.delta_price_cash.sum()),
                       delta_historical_cost_proxy_r=float(g.delta_historical_cost_proxy_r.sum())))

residual = a.loc[a.cost_status.ne("SAME_EXIT_HISTORICAL_COSTS")].copy()
residual_cases = []
for cid, row in residual.iterrows():
    residual_cases.append(dict(cohort_id=cid, direction=int(row.direction), entry_at=str(pd.to_datetime(row.entry_msc, unit="ms")),
                               outcome=row.outcome, quote_exit_at=str(pd.to_datetime(row.quote_exit_msc, unit="ms")),
                               native_exit_at=str(pd.to_datetime(row.native_exit_msc, unit="ms")),
                               exit_msc_residual=int(row.exit_msc_residual), quote_price=float(row.quote_exit_price),
                               native_price=float(row.native_exit_price), proxy_minus_native_r=float(row.proxy_r_minus_native),
                               native_net_r=float(row.native_net_r), historical_swap=float(row.historical_swap)))
after = {path: digest(ROOT / path) for path in before}
check(before == after, "source bytes unchanged during audit")
summary = dict(status="PASS_QUOTE_PATH_WITH_NATIVE_RESIDUAL_LIMITATIONS" if not ERRORS else "FAIL", checks=CHECKS,
               check_evaluations=sum(CHECKS.values()), errors=ERRORS,
               arms={arm: summary_stats(d) for arm, d in frames.items()}, migrations=groups,
               comparison=dict(original_cohort=347,
                               delta_price_r=float(pairs.delta_price_r.sum()),
                               delta_price_profit_r=float(pairs.delta_price_profit_r.sum()),
                               delta_price_cash=float(pairs.delta_price_cash.sum()),
                               delta_historical_cost_proxy_r=float(pairs.delta_historical_cost_proxy_r.sum()),
                               delta_historical_cost_proxy_cash=float(pairs.delta_historical_cost_proxy_cash.sum()),
                               lost_TP=int(((a.outcome == "TP") & (b.outcome == "SL")).sum()),
                               kept_TP=int(((a.outcome == "TP") & (b.outcome == "TP")).sum()),
                               rescued_SL_to_TP=int(((a.outcome == "SL") & (b.outcome == "TP")).sum())),
               baseline_residual_cases=residual_cases,
               source_sha256=before, cohort_sha256=digest(cohort_path),
               config_free_text_semicolon_rows_joined_read_only=config_free_text_repairs,
               limitations=["Observed quote is not assured broker-executable at every tick, especially around session reopening",
                            "Four baseline cases differ from native time/price; all activation lags0 does not establish same intra-ms sequence",
                            "Changed-exit swap/fee are not reestimated; historical-cost proxy is not native counterfactual net PnL",
                            "Fixed347 entries do not represent changed normalEA subsequent candidates/volumes",
                            "Previously viewed2025 and native generated/mismatch tick limitations remain"])
(OUT / "fixed_cohort_audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
lines = ["# 固定347入口のRR1.0/1.2経路：独立監査", "", f'判定：**{summary["status"]}**。{summary["check_evaluations"]:,}照合、エラー{len(ERRORS)}。', "",
         "これは注文を出さない観測quote経路であり、EA全体のnative成績や、変更出口の厳密な費用後損益ではない。", "",
         "| 固定347件 | RR1.0 | RR1.2 |", "|---|---:|---:|"]
for label, key in [("TP先着", "TP"), ("SL先着", "SL"), ("24h時間切れ", "TIME_LIMIT_24H")]:
    lines.append(f'| {label} | {int(a.outcome.eq(key).sum())} | {int(b.outcome.eq(key).sum())} |')
lines += [f'| 打切り | {summary["arms"]["rr1_0"]["censored"]} | {summary["arms"]["rr1_2"]["censored"]} |',
          f'| 価格差の合計R | {a.quote_exit_price_r.sum():+.6f} | {b.quote_exit_price_r.sum():+.6f} |',
          f'| 歴史的費用を据え置いたproxy R | {a.net_cost_proxy_r.sum():+.6f} | {b.net_cost_proxy_r.sum():+.6f} |', "",
          "両側の全347ID・入口・元SL・数量・初期リスク・元native参照が一致。targetを独立計算し、LONG Bid/SHORT Askの出口quoteがSL/TPを満たすこと、24hと優先順位、金額/価格R、cost proxyを照合した。開始遅延は双方全件0msだが、同一ms内の前後関係は別問題。", "",
          "## 何が変わったか", "", "| 遷移 | 件数 | 価格差R | 歴史的費用proxy差R |", "|---|---:|---:|---:|"]
for row in groups:
    lines.append(f'| {row["migration"]} | {row["n"]} | {row["delta_price_r"]:+.6f} | {row["delta_historical_cost_proxy_r"]:+.6f} |')
lines += ["", "元のTP170件のうち154件は1.2Rへ届いたが、16件は待っている間に元SLへ戻った。元SL175件はすべて同じ時刻・価格のSLで、SL→TPへ救済された例はない。時間切れ2件も変わらない。1.2Rまで伸びる勝ちの上積みより、失う16件の損失化が大きかった。", "",
          "## RR1.0と元nativeの残差", "",
          f'RR1.0観測の費用proxy合計は元nativeより{a.proxy_r_minus_native.sum():+.6f}R違う。343件は同じ時刻/価格/理由のnative出口に一致し、以下4件は異なる。', "",
          "| ID | 種別 | 観測出口 | native出口 | 時刻差ms | proxy−native R |", "|---|---|---|---|---:|---:|"]
for row in residual_cases:
    lines.append(f'| {row["cohort_id"]} | {row["outcome"]} | {row["quote_exit_at"]} | {row["native_exit_at"]} | {row["exit_msc_residual"]} | {row["proxy_minus_native_r"]:+.6f} |')
lines += ["", "4件はいずれも01:00前後の観測quoteに対しnativeが01:01頃で、休場明けの実行可否/リトライ等と整合し得る。しかし、この表だけで原因を確定しない。quoteがあることとbrokerがその時刻・価格で約定することを同一視しない。", "",
          "固定コホートの差は約−1.462851Rの価格経路効果として扱い、歴史的費用proxyをそのままnative1.2Rの純益と呼ばない。通常EAの原約定会計を別に確認する。生成/不整合tick、既検討2025年、変更された保有時間のswap/費用、後続入口の変化という限定を保持する。", "",
          "機械可読：[監査JSON](fixed_cohort_audit.json)、[全347対応](fixed_cohort_pairs.csv)。", ""]
(OUT / "fixed_cohort_audit.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"status": summary["status"], "checks": summary["check_evaluations"], "errors": len(ERRORS), **summary["comparison"]}))
if ERRORS:
    raise SystemExit(1)
