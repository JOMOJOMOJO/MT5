"""Independent offline integrity audit of v202 frozen347 paired quote paths.

Never starts MT5, changes a source CSV, or treats quote profits as broker fills.
"""
from pathlib import Path
from collections import Counter
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING, ROUND_HALF_UP
import csv
import hashlib
import json
import os
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f"
REF = ROOT / "reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
COUNTS = Counter()
ERRORS = []
ARCHIVE_ISSUES = []


def check(name, ok, detail=None):
    COUNTS[name] += 1
    if not bool(ok):
        ERRORS.append(dict(check=name, detail=detail))


def archive_check(name, ok, detail=None):
    COUNTS[name] += 1
    if not bool(ok):
        ARCHIVE_ISSUES.append(dict(check=name, detail=detail))


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def local(path):
    value = str(path)
    return Path("\\\\?\\" + value) if os.name == "nt" and not value.startswith("\\\\?\\") else Path(value)


def sha(path):
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def values(path):
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) < 2:
                continue
            check("metadata unique key", row[0] not in result, row[0])
            result[row[0]] = ";".join(row[1:])
    return result


def one(folder, pattern):
    found = list(folder.glob(pattern))
    check("exact source match", len(found) == 1, pattern)
    return found[0]


def D(value):
    return Decimal(str(value))


def targets(row):
    # Decimal arithmetic is independent of terminal arithmetic. The documented
    # near-integer tolerance repairs encoded binary spread representation.
    entry, sl, peak, tick, point = map(D, [row.entry_price, row.sl_price, row.wave1_peak_price, row.source_tick_size, row.source_point])
    direction = int(row.direction)
    baseline_units = (entry + direction * (direction * (entry - sl))) / tick
    base = baseline_units.to_integral_value(rounding=ROUND_CEILING if direction > 0 else ROUND_FLOOR) * tick
    buffer = max(D(row.extra_buffer_points) * point, D(row.spread_points) * point, tick)
    units = (peak - direction * buffer) / tick
    nearest = units.to_integral_value(rounding=ROUND_HALF_UP)
    tolerance = max(D("1e-9"), abs(units) * D("8.8817841970012523e-16"))
    if abs(units - nearest) <= tolerance:
        units = nearest
    w1 = units.to_integral_value(rounding=ROUND_FLOOR if direction > 0 else ROUND_CEILING) * tick
    delta = direction * (w1 - base)
    group = "EXTEND" if delta > tick / 2 else "SHORTEN" if delta < -tick / 2 else "SAME"
    return float(base), float(w1), float(buffer), group


state = load(BATCH / "status.json")
deployment = load(BATCH / "deployment.json")
check("collected status", state["status"] == "RESULTS_COLLECTED")
check("single no-order diagnostic identity", state["optimization"] == 0 and state["orders_sent"] == 0 and state["expected_modes"] == ["rr1", "w1"])
check("frozen deployment identity", sha(BATCH / "deployment.json") == state["deployment_sha256"])
for name, digest in deployment["files_sha256"].items():
    for label, path in [("frozen artifact hash", BATCH / "frozen" / name), ("current implementation artifact hash", ROOT / name)]:
        actual = sha(path)
        (archive_check if actual is None else check)(label, actual == digest, name)
recovery = load(OUT / "archive_recovery.json")
check("recovery records original six missing files", len(recovery["original_missing"]) == 6)
check("recovery did not alter manifest or rerun", all(recovery[k] is False for k in ["original_manifest_modified", "source_or_result_csv_modified", "compiler_or_tester_reexecuted"]))
for item in recovery["original_missing"]:
    check("recovery original expected digest", item["expected_sha256"] == deployment["files_sha256"][item["file"]], item["file"])
    if item["status"] == "RECOVERED_BYTE_IDENTICAL":
        check("recovered frozen bytes match original digest", sha(BATCH / "frozen" / item["file"]) == item["expected_sha256"] == sha(ROOT / item["file"]), item["file"])
manifest = load(BATCH / "result_manifest.json")
for item in manifest:
    check("result evidence hash", sha(local(item["file"])) == item["sha256"], Path(item["file"]).name)
    if item["kind"] == "original":
        check("original source preserved", item["source_sha256"] == item["sha256"], Path(item["file"]).name)
protected = load(BATCH / "frozen/reports/qa/w33_w1_target_20261102/protected_before.json")
check("protected count140", len(protected) == 140)
for name, digest in protected.items():
    check("old asset unchanged", sha(ROOT / name) == digest, name)
for name, digest in state["job"]["artifact_sha256"].items():
    check("runtime binary/preset hash", sha(local(state["job"]["runtime"]) / name) == digest, name)
check("runtime private ini hash", sha(local(state["job"]["ini"])) == state["job"]["ini_sha256"])
check("frozen FILE_COMMON cohort hash", sha(local(state["cohort"]["file_common_path"])) == state["cohort"]["sha256"])
for name in ("ea_compile_final.log", "pure_tests_compile.log"):
    path = BATCH / "frozen/reports/qa/w33_w1_target_20261102/build" / name
    archive_check("archived compile proof available", path.is_file(), name)
    if path.is_file():
        log = path.read_text(encoding="utf-16")
        check("clean compile proof", bool(re.search(r"Result:\s+0 errors,\s+0 warnings", log)), name)

ea_source = (BATCH / "frozen/mql/Experts/Wave33Wave1TargetDiagnostic.mq5").read_text(encoding="utf-8")
observer_source = (BATCH / "frozen/mql/Include/Wave33Visual/FixedEntryWave1Observer.mqh").read_text(encoding="utf-8")
check("no trade submission source", not re.search(r"\b(?:OrderSend|OrderSendAsync)\s*\(", ea_source + observer_source))
check("paired identical Tick source", "g_rr1.Tick(tick);g_w1.Tick(tick);" in ea_source)
check("frozen known boundary source", "wave1Known<=signalKnown && signalKnown<=entryMsc" in observer_source)
journal_files = list((BATCH / "native").glob("journal*.log"))
journals = "\n".join(p.read_text(encoding="utf-8-sig") for p in journal_files)
agent_journals = [p.read_text(encoding="utf-8-sig") for p in journal_files if "Test passed in" in p.read_text(encoding="utf-8-sig") and "WAVE1_TARGET_TEST_SUMMARY" in p.read_text(encoding="utf-8-sig")]
check("native executing journal exists", bool(agent_journals))
agent = "\n".join(agent_journals)
check("native complete year", bool(re.search(r"2025\.01\.01\s+00:00.*2026\.01\.01\s+00:00", journals)))
check("native full quote count", "71083382 ticks, 353655 bars generated" in agent)
check("RR54 native helpers", "REWARD_RATIO_TEST_SUMMARY checks=54 failures=0" in agent)
check("W1 59 native helpers", "WAVE1_TARGET_TEST_SUMMARY checks=59 failures=0" in agent)
check("no init/test failure", not re.search(r"INIT_[A-Z_]*FAILED|(?:REWARD_RATIO|WAVE1_TARGET)_TEST_FAIL\s", agent))
check("no affirmative broker order", not re.search(r"\bmarket\s+(?:buy|sell)\s+\d|\bdeal\s+#\d+\s+(?:buy|sell)\b", agent, re.I))
check("native account stayed flat", "final balance 5000.00 USD" in agent)
config = values(one(BATCH / "source", "*_config.csv"))
old_config = values(one(REF / "rr1_0/source", "*_config.csv"))
check("actual diagnostic scope", config["ea_version"] == "2.02" and config["tester"] == "1" and config["optimization"] == "0" and config["orders_sent"] == "0")
check("actual source symbol", config["symbol"] == "XAUUSD+" and config["chart_tf"] == "PERIOD_M1")
contract_keys = ["point", "tick_size", "contract_size", "account_currency", "symbol_currency_profit", "terminal_build"]
for key in contract_keys:
    check("contract/build parity", config[key] == old_config[key], key)
check("native digits2", config["digits"] == "2")
cohort_path = BATCH / "frozen/reports/qa/w33_w1_target_20261102/cohort.csv"
cohort = pd.read_csv(cohort_path, sep=";").set_index("cohort_id").sort_index()
check("347 input cohort", len(cohort) == 347 and cohort.index.is_unique)
arms, summary_data, frames = {}, {}, {}
group_counts = None
for mode, number, label in [("rr1", 0, "RR1_BASELINE"), ("w1", 1, "W1_TARGET")]:
    path = one(BATCH / "source", "*_" + mode + "_fixed_entry_wave1.csv")
    summary = values(one(BATCH / "source", "*_" + mode + "_fixed_entry_wave1_summary.csv"))
    frame = pd.read_csv(path, sep=";").set_index("cohort_id").sort_index()
    frames[mode] = frame
    summary_data[mode] = summary
    check("347 output IDs", len(frame) == 347 and frame.index.is_unique and frame.index.tolist() == cohort.index.tolist(), mode)
    check("62 output columns", len(frame.columns) + 1 == 62, mode)
    check("mode identity", frame["mode"].eq(number).all() and frame.mode_name.eq(label).all(), mode)
    check("symbol identity", frame.symbol.eq("XAUUSD+").all(), mode)
    check("shared full native tick count", int(summary["observed_ticks"]) == 71083382 and int(summary["last_valid_tick_msc"]) == state["expected_last_valid_tick_msc"], mode)
    check("diagnostic zero order summary", int(summary["orders_sent_by_observer"]) == 0, mode)
    check("no bad quote or profit failures", all(int(summary[k]) == 0 for k in ["invalid_quote_ticks", "nonmonotonic_ticks", "profit_calc_failures"]), mode)
    check("all347 explicitly accounted", sum(int(summary[k]) for k in ["closed", "unstarted_censored", "active_censored", "target_unplaceable"]) == 347, mode)
    check("all347 closed this cohort", int(summary["closed"]) == 347 and frame.outcome.isin(["SL", "TP", "TIME_LIMIT_24H"]).all(), mode)
    for cid, row in frame.iterrows():
        src = cohort.loc[cid]
        for key in ["entry_msc", "entry_price", "sl_price", "volume", "initial_risk_money", "direction", "native_exit_msc", "native_exit_price", "native_net_cash", "native_net_r", "wave1_peak_price", "wave1_peak_known_msc", "signal_known_msc", "spread_points", "extra_buffer_points", "source_point", "source_tick_size", "source_digits"]:
            check("immutable input " + key, abs(float(row[key]) - float(src[key])) < 1e-7, [mode, cid])
        check("native reference reason", row.native_exit_reason == src.native_exit_reason, [mode, cid])
        for old, new in [("commission", "historical_commission"), ("swap", "historical_swap"), ("fee", "historical_fee")]:
            check("historical cost unchanged", abs(row[new] - src[old]) < 1e-8, [mode, cid, old])
        baseline, w1target, buffer, group = targets(src)
        target = baseline if number == 0 else w1target
        risk = row.direction * (row.entry_price - row.sl_price)
        check("entry-known anchors", 0 < row.wave1_peak_known_msc <= row.signal_known_msc <= row.entry_msc, [mode, cid])
        check("entry activation causal", row.activation_msc >= row.entry_msc, [mode, cid])
        check("exit causal", row.quote_exit_msc >= row.activation_msc and row.quote_exit_msc <= int(summary["last_valid_tick_msc"]), [mode, cid])
        check("24h deadline immutable", row.deadline_msc == row.entry_msc + 86400000, [mode, cid])
        check("independent target price", abs(row.target_price - target) < 1e-8, [mode, cid])
        check("independent baseline target", abs(row.baseline1r_target - baseline) < 1e-8, [mode, cid])
        check("independent W1 target", abs(row.wave1_inner_target - w1target) < 1e-8, [mode, cid])
        check("independent frozen buffer", abs(row.buffer_price - buffer) < 1e-8, [mode, cid])
        check("independent group", row.wave1_target_group == group, [mode, cid])
        check("all profitable target", row.direction * (target - row.entry_price) > 0 and str(row.target_placeable).lower() == "true", [mode, cid])
        check("W1 inside source buffer", row.direction * (row.wave1_peak_price - row.wave1_inner_target) >= buffer - 1e-8, [mode, cid])
        check("RR derives from fixed target", abs(row.rr - row.direction * (target - row.entry_price) / risk) < 1e-8, [mode, cid])
        if row.outcome == "SL":
            check("SL crossing", row.direction * (row.quote_exit_price - row.sl_price) <= 1e-8, [mode, cid])
        elif row.outcome == "TP":
            check("TP crossing", row.direction * (row.quote_exit_price - target) >= -1e-8, [mode, cid])
        else:
            check("time limit precedence", row.quote_exit_msc >= row.deadline_msc and row.direction * (row.quote_exit_price - row.sl_price) > 0 and row.direction * (row.quote_exit_price - target) < 0, [mode, cid])
        price_r = row.direction * (row.quote_exit_price - row.entry_price) / risk
        money = row.direction * (row.quote_exit_price - row.entry_price) * row.volume * 100
        check("price R arithmetic", abs(row.quote_exit_price_r - price_r) < 1e-8, [mode, cid])
        check("USD contract100 profit arithmetic", abs(row.quote_price_profit - money) < 1e-6, [mode, cid])
        check("fixed initial money R", abs(row.quote_price_profit / row.initial_risk_money - row.quote_price_profit_r) < 1e-8, [mode, cid])
        proxy = row.quote_price_profit + row.historical_commission + row.historical_swap + row.historical_fee
        check("historical proxy arithmetic", abs(row.net_cost_proxy - proxy) < 1e-7 and abs(row.net_cost_proxy_r - proxy / row.initial_risk_money) < 1e-8, [mode, cid])
    groups = frame.wave1_target_group.value_counts().to_dict()
    check("predefined156/190/1 groups", groups == {"SHORTEN": 190, "EXTEND": 156, "SAME": 1}, mode)
    group_counts = groups
    arms[mode] = dict(rows=len(frame), outcomes=frame.outcome.value_counts().to_dict(), groups=groups, quote_ticks=int(summary["observed_ticks"]), first_valid_tick_msc=int(summary["first_valid_tick_msc"]), last_valid_tick_msc=int(summary["last_valid_tick_msc"]))

rr1, w1 = frames["rr1"], frames["w1"]
for name in ["activation_msc", "activation_bid", "activation_ask", "entry_price", "sl_price", "volume", "initial_risk_money", "wave1_target_group"]:
    check("paired same initial information", rr1[name].equals(w1[name]), name)
old_path = one(REF / "rr1_0/source", "*_fixed_entry_rr.csv")
old = pd.read_csv(old_path, sep=";").set_index("cohort_id").sort_index()
check("old baseline same347 IDs", old.index.tolist() == rr1.index.tolist())
baseline_keys = ["outcome", "entry_msc", "entry_price", "sl_price", "target_price", "volume", "initial_risk_money", "activation_msc", "activation_bid", "activation_ask", "quote_exit_msc", "quote_exit_price", "quote_exit_price_r", "quote_price_profit", "quote_price_profit_r", "net_cost_proxy", "net_cost_proxy_r", "cost_status"]
for key in baseline_keys:
    if pd.api.types.is_numeric_dtype(rr1[key]):
        ok = np.allclose(rr1[key], old[key], atol=1e-8, rtol=0)
    else:
        ok = rr1[key].equals(old[key])
    check("prior RR1 observer baseline parity", ok, key)
native_residual = rr1.loc[rr1.cost_status.ne("SAME_EXIT_HISTORICAL_COSTS")]
check("four inherited native residual cases", len(native_residual) == 4)
check("inherited native residual sum", abs(native_residual.proxy_r_minus_native.sum() - (-0.759378229628)) < 1e-8)
missing_frozen = [name for name in deployment["files_sha256"] if not (BATCH / "frozen" / name).is_file()]
result = dict(status=("PASS_WITH_DATA_AND_ARCHIVE_LIMITATIONS" if ARCHIVE_ISSUES else "PASS_WITH_DATA_LIMITATIONS") if not ERRORS else "FAIL", check_evaluations=sum(COUNTS.values()), check_families=dict(COUNTS), errors=ERRORS,
              archive_status="INCOMPLETE_ORIGINAL_BUILD_LOG_EVIDENCE" if ARCHIVE_ISSUES else "COMPLETE", archive_issues=ARCHIVE_ISSUES,
              original_missing_frozen_files=[item["file"] for item in recovery["original_missing"]], byte_identical_recovered_frozen_files=[item["file"] for item in recovery["original_missing"] if item["status"] == "RECOVERED_BYTE_IDENTICAL"],
              missing_frozen_files=missing_frozen, missing_current_compile_logs=[name for name in missing_frozen if not (ROOT / name).is_file()],
              frozen_artifacts_declared=len(deployment["files_sha256"]), frozen_artifacts_present_and_hash_matched=sum(sha(BATCH / "frozen" / name) == digest for name,digest in deployment["files_sha256"].items()),
              result_artifacts_checked=len(manifest), old_assets_unchanged=len(protected), native_helper_checks_passed=113,
              contracts={k: config[k] for k in contract_keys + ["digits"]}, arms=arms,
              baseline_prior_observer_parity="EXACT347_OUTCOME_TIME_PRICE_AND_PNL" if not [e for e in ERRORS if "prior RR1" in e["check"]] else "FAILED",
              native_residual_cases=int(len(native_residual)), native_residual_r=float(native_residual.proxy_r_minus_native.sum()),
              limitations=["Three original compile logs are absent; fresh compilation with zero warnings is not established by this archive. Native executed113 helper checks all pass. Three original binary/preset omissions recovered byte-identically are explicitly recorded in archive_recovery.json", "Quote prices are not assured broker-executable, especially during session reopening", "All347 activation lags0 still do not establish intra-millisecond execution order", "Changed-exit swap/fee are not recomputed; historical-cost proxy not native counterfactual netprofit", "No orders sent: native report0trades is expected; later entries/compounding of a full strategy are not represented", "Previously viewed2025 and identical data inherits known generated6minutes/mismatch14minutes limitations"])
(OUT / "integrity_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
md = ["# v2.02 固定347件・独立実装/データ監査", "", f'判定：**{result["status"]}**。{result["check_evaluations"]:,}照合、データ/数学エラー{len(ERRORS)}、証拠保管の不足に該当する照合{len(ARCHIVE_ISSUES)}。', "", f'- 凍結manifest24件のうち{result["frozen_artifacts_present_and_hash_matched"]}件が存在しSHA一致。元の欠落6件中3件は元SHAと同一のバイナリ/SETから回復、元compile log3件は欠落のまま。archive_recovery.json参照。再コンパイル/テスター再実行なし。', "- 実行バイナリ/設定・回収証拠・既存140資産のSHA一致。欠落以外に凍結/現行ファイルのSHA相違なし。", "- native全期間、71,083,382ticks/353,655bars、54+59項目失敗0。注文送信sourceなし・native注文ログなし・残高5000のまま。", "- 両方式347件・62列。入口/SL/数量/リスク金額/①known/bufferを元入力へ全数照合。延長156・短縮190・同じ1。", "- Decimalによる独立の内側丸め、目標・価格R・金額R・歴史的費用proxyを確認。全数決着、配置不能・打切りなし。", "- 基準RR1は前回observerの347件のoutcome/時刻/価格/損益まで一致。元nativeとの差4件・合計−0.75938Rを継承。", "", "## 限定", ""] + ["- " + value for value in result["limitations"]]
if ARCHIVE_ISSUES:
    md += ["", "## 証拠保管の不足", "", "```json", json.dumps(ARCHIVE_ISSUES, ensure_ascii=False, indent=2), "```"]
if ERRORS:
    md += ["", "## エラー", "", "```json", json.dumps(ERRORS, ensure_ascii=False, indent=2), "```"]
(OUT / "integrity_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps({"status": result["status"], "checks": result["check_evaluations"], "errors": len(ERRORS), "archive_issues": len(ARCHIVE_ISSUES), "baseline": result["baseline_prior_observer_parity"]}))
if ERRORS:
    print(json.dumps(ERRORS[:10], ensure_ascii=False))
    raise SystemExit(1)
