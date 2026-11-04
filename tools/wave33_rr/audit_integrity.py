"""Independent offline integrity audit of the fixed v201 two-pass native run."""
from pathlib import Path
import csv
from collections import Counter
import hashlib
import json
import math
import os
import re
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24"
OUT = BATCH / "analysis"
OUT.mkdir(exist_ok=True)
ERRORS = []
COUNTS = Counter()


def check(name, condition, detail=None):
    COUNTS[name] += 1
    if not bool(condition):
        ERRORS.append(dict(check=name, detail=detail))


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def local(path):
    text = str(path)
    return Path("\\\\?\\" + text) if os.name == "nt" and not text.startswith("\\\\?\\") else Path(text)


def values(path):
    # Config free text can contain unquoted semicolons. Preserve the suffix.
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f, delimiter=";"):
            if len(row) >= 2:
                check("config unique key", row[0] not in result, row[0])
                result[row[0]] = ";".join(row[1:])
    return result


def source(arm, suffix):
    files = list((BATCH / arm / "source").glob("*_" + suffix + ".csv"))
    check("one source file", len(files) == 1, [arm, suffix])
    return files[0]


state = load(BATCH / "status.json")
deploy = load(BATCH / "deployment.json")
revision = load(ROOT / "reports/qa/w33_rr_20261031/collection_revision.json")
check("collected state", state["status"] == "RESULTS_COLLECTED")
check("fixed run identity", state["optimization"] == 1 and state["optimization_criterion"] == 0 and state["forward_mode"] == 0)
check("two RR passes", sorted(state["reward_grid"]) == ["1.0", "1.2"] and len(state["passes"]) == 2)
check("frozen deployment manifest", sha(BATCH / "deployment.json") == state["deployment_sha256"])
for name, digest in deploy["files_sha256"].items():
    frozen = BATCH / "frozen" / name
    check("frozen artifact sha", sha(frozen) == digest, name)
    current = ROOT / name
    if name == "reports/optimization/wave33_rr_2025/collect_results.ps1":
        check("collector recorded revision", digest == revision["before_sha256"] and sha(current) == revision["after_sha256"])
        check("collector revision did not alter tests or sources", not revision["test_gate_removed"] and not revision["source_files_changed"] and not revision["tester_restarted"])
    else:
        check("current source artifact sha", sha(current) == digest, name)
manifest = load(BATCH / "result_manifest.json")
for item in manifest:
    check("collected evidence sha", sha(local(item["file"])) == item["sha256"], Path(item["file"]).name)
    if item["kind"] == "original":
        check("original evidence preserved", item["source_sha256"] == item["sha256"], Path(item["file"]).name)

protected = load(ROOT / "reports/qa/w33_rr_20261031/protected_before.json")
for name, digest in protected.items():
    check("old EA include preset unchanged", sha(ROOT / name) == digest, name)

inputs = state["job"]["inputs"]
check("80 frozen inputs", len(inputs) == 80)
optimized = [name for name, value in inputs.items() if "||" in str(value)]
check("only RR optimized", optimized == ["InpRewardR"] and inputs["InpRewardR"] == "1.0||1.0||0.2||1.2||Y")
private_ini = local(state["job"]["ini"])
ini_text = private_ini.read_text(encoding="utf-8-sig")
check("private ini sha preserved", sha(private_ini) == state["job"]["ini_sha256"])
check("local only", all(flag in ini_text for flag in ["UseLocal=1", "UseRemote=0", "UseCloud=0", "Optimization=1", "Model=4"]))
for name, digest in state["job"]["artifact_sha256"].items():
    check("runtime EA preset binaries preserved", sha(local(state["job"]["runtime"]) / name) == digest, name)
for name in ["ea_compile_final.log", "pure_tests_compile.log"]:
    path = BATCH / "frozen/reports/qa/w33_rr_20261031/build" / name
    check("clean compile evidence", bool(re.search(r"Result:\s+0 errors,\s+0 warnings", path.read_text(encoding="utf-16"))), name)

logs = {p.name: p.read_text(encoding="utf-8-sig") for p in (BATCH / "native").glob("*.log")}
all_logs = "\n".join(logs.values())
check("native optimization total2 complete", "optimization finished, total passes 2" in all_logs)
xml_file = next((BATCH / "native").glob("*.xml"))
ns = {"ss": "urn:schemas-microsoft-com:office:spreadsheet"}
xml_rows = ET.fromstring(xml_file.read_bytes()).findall("ss:Worksheet/ss:Table/ss:Row", ns)
matrix = [[cell.text or "" for cell in row.findall("ss:Cell/ss:Data", ns)] for row in xml_rows]
xml_records = [dict(zip(matrix[0], row)) for row in matrix[1:]]
check("actual native XML two RR rows", len(xml_records) == 2 and sorted(float(r["InpRewardR"]) for r in xml_records) == [1.0, 1.2])
xml_by_rr = {float(row["InpRewardR"]): row for row in xml_records}

reference = ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4"
old_config = values(next((reference / "on/source").glob("*_config.csv")))
contract_keys = ["terminal_build", "point", "tick_size", "account_currency", "symbol_currency_profit", "symbol_calc_mode", "volume_min", "volume_step", "contract_size", "stops_level", "freeze_level"]
arm_results = {}
core_markers = {"REWARD_RATIO_TEST_SUMMARY": 54, "FIXED_ENTRY_RR_TEST_SUMMARY": 46, "OPPOSITE_CONFLICT_TEST_SUMMARY": 76}
selected = ["ORDER", "FILL", "EXIT", "FIXED_RR_TP_CONFIRMED", "FIXED_TP_REBASE_REQUEST", "FIXED_TP_REBASE_REJECTED", "FIXED_TP_MARKET_CLOSE_REQUEST"]
cols = ["event_at", "event_type", "setup_id", "direction", "entry_price", "sl_price", "tp_price", "actual_rr", "intended_rr", "reason", "fill_at", "exit_at"]
for arm in state["passes"]:
    name, rr, tag = arm["id"], float(arm["reward_r"]), arm["tag"]
    config = values(source(name, "config"))
    check("actual input RR", float(config["reward_r"]) == rr and config["optimization"] == "1" and config["resolved_run_tag"] == tag, name)
    check("contract fields same prior v200", all(config[k] == old_config[k] for k in contract_keys), name)
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "_-") else "_" for c in tag[:80])
    test_path = BATCH / name / "source" / (safe + "_h1efficiency_policy_tests.csv")
    check("H1 test45 per actual pass", "SUMMARY;PASS;45;0" in test_path.read_text(encoding="utf-8-sig"), name)
    journals = [(key, txt) for key, txt in logs.items() if tag in txt]
    check("one native execution log per tag", len(journals) == 1, [name, [x[0] for x in journals]])
    for marker, n in core_markers.items():
        found = re.findall(marker + r" checks=(\d+) failures=(\d+)", journals[0][1])
        check("native test per executing agent", found == [(str(n), "0")], [name, marker, found])
    bars = {}
    for kind in ["lower_bars", "upper_bars"]:
        path = source(name, kind)
        ref = next((reference / "on/source").glob("*_" + kind + ".csv"))
        digest = sha(path)
        check("full bar bytes same prior baseline", digest == sha(ref), [name, kind])
        with path.open("rb") as f:
            rows = sum(block.count(b"\n") for block in iter(lambda: f.read(1 << 20), b"")) - 1
        bars[kind] = dict(rows=rows, sha256=digest)
    tick_summary = values(source(name, "fixed_entry_rr_summary"))
    check("observed native tick count", int(tick_summary["observed_ticks"]) == 71083382, name)
    events = pd.concat([c.loc[c.event_type.isin(selected)] for c in pd.read_csv(source(name, "events"), sep=";", usecols=cols, dtype=str, keep_default_na=False, chunksize=20000)], ignore_index=True)
    orders = events.loc[events.event_type.eq("ORDER")].drop_duplicates("setup_id", keep="first").set_index("setup_id")
    fills = events.loc[events.event_type.eq("FILL")].groupby("setup_id", sort=False).tail(1).set_index("setup_id")
    confirmations = events.loc[events.event_type.eq("FIXED_RR_TP_CONFIRMED")].set_index("setup_id")
    exits = events.loc[events.event_type.eq("EXIT")].set_index("setup_id")
    raw = pd.read_csv(source(name, "raw_deals"), sep=";")
    check("raw entry setup set equals fills", set(raw.loc[raw.entry.eq("DEAL_ENTRY_IN"), "setup_id"]) == set(fills.index), name)
    check("confirmation and EXIT per filled setup", set(fills.index) == set(confirmations.index) == set(exits.index) and confirmations.index.is_unique, name)
    for sid, entries in raw.loc[raw.entry.eq("DEAL_ENTRY_IN")].groupby("setup_id"):
        weighted = float(np.average(entries.price, weights=entries.volume))
        order, fill, confirmed, exit_row = orders.loc[sid], fills.loc[sid], confirmations.loc[sid], exits.loc[sid]
        d = 1 if fill.direction == "LONG" else -1
        sl = float(order.sl_price)
        check("actual weighted fill matches", abs(weighted - float(fill.entry_price)) < 1e-8, [name, sid])
        original_price_risk = d * (weighted - sl)
        raw_target = weighted + d * original_price_risk * rr
        target = round((math.ceil(raw_target / .01 - 1e-9) if d > 0 else math.floor(raw_target / .01 + 1e-9)) * .01, 2)
        check("native broker confirmed requested RR target", abs(float(confirmed.tp_price) - target) < 1e-8, [name, sid, target, confirmed.tp_price])
        check("native confirmation after fill before exit", fill.fill_at <= confirmed.event_at <= exit_row.exit_at, [name, sid])
        for stage in (fill, confirmed, exit_row):
            check("original SL unchanged in execution snapshots", abs(float(stage.sl_price) - sl) < 1e-8, [name, sid])
            check("requested RR retained in execution snapshots", abs(float(stage.intended_rr) - rr) < 1e-8, [name, sid])
    xml = xml_by_rr[rr]
    cash = float(raw[["profit", "commission", "swap", "fee"]].sum().sum())
    check("native XML tradecount actualfills", int(xml["Trades"]) == len(fills), name)
    check("native XML profit actualdeals", abs(float(xml["Profit"]) - cash) < .011, name)
    check("native XML final balance", abs(float(xml["Result"]) - (5000 + cash)) < .011, name)
    arm_results[name] = dict(reward_r=rr, native_log=journals[0][0], contract_fields={k: config[k] for k in contract_keys}, bars=bars,
                            event_counts=events.event_type.value_counts().to_dict(), filled_setups=len(fills), raw_net_cash=cash,
                            actual_rr_min=float(pd.to_numeric(confirmations.actual_rr).min()), actual_rr_max=float(pd.to_numeric(confirmations.actual_rr).max()),
                            native_xml=xml)

preflight = load(BATCH / "preflight_reference_audit.json")
check("frozen pre v200 database SHA reference checked", preflight["source_database_files_match_frozen_pre_v200"] and preflight["frozen_status_and_original_audit_database_entries_equal"])
result = dict(status="PASS_WITH_DATA_LIMITATIONS" if not ERRORS else "FAIL", check_evaluations=sum(COUNTS.values()),
              check_families=dict(COUNTS), errors=ERRORS, frozen_artifacts_checked=len(deploy["files_sha256"]), result_artifacts_checked=len(manifest),
              old_assets_unchanged=len(protected), input_delta=["InpRewardR"], arms=arm_results,
              collector_revision=revision,
              limitations=["2025 was previously examined; no new OOS or forward proof", "Native optimization journals do not reprint generated/mismatched-minute warnings; fixed source/bar identity inherits baseline6generated/14mismatch/1466ticks qualification",
                           "Both observer summaries record71083382observed ticks; this is not pure-real-tick certification",
                           "Initial11contract/build fields match oldnative; post-terminal symbolDB mutation remains unexplained and is not declared harmless",
                           "SL unchanged assertion is for all observed execution snapshots plus frozen source; private broker-state history is not separately captured",
                           "Fixed347 quote/costproxy outcome audit is separate; no broker-fill equivalence claimed here"])
(OUT / "integrity_audit.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
lines = ["# Wave33 v2.01 RR2条件の独立実装・データ監査", "", f'判定：**{result["status"]}**。{result["check_evaluations"]:,}照合、エラー{len(ERRORS)}。MT5の起動・再テスト・元証跡の変更なし。', "",
         "- 凍結82artifactと回収41artifactのSHAを照合。旧130 EA/Include/presetも不変。collectorの正規化名修正だけは旧/新SHAを既知の変更記録と照合した。",
         "- 入力80、RRだけの2条件全探索。native XMLに1.0/1.2の2行。両実行AgentでRR54/観測46/競合76の失敗0、H1は各passの正規化済みCSV45項目失敗0。",
         "- M1/M5の全CSVは両条件と旧v2.00 ONでbyte一致。初期契約/build11項目も旧nativeと一致。",
         "- 全FILLの実約定を原dealで加重平均し、元SLと要求RRから独立に丸めたTPがbroker確認イベントと一致。入口/確認/出口のSLも元値を保持。",
         "", "| 条件 | 実FILL/TP確認/EXIT | native原deal純益 | 実際の確認RR範囲 |", "|---|---:|---:|---:|"]
for name, info in arm_results.items():
    lines.append(f'| {name} | {info["filled_setups"]} | ${info["raw_net_cash"]:.2f} | {info["actual_rr_min"]:.8f}〜{info["actual_rr_max"]:.8f} |')
lines += ["", "RRは利益側ティック丸めで指定値以上になることがある。1.2が1Rへ戻された実装ではない。", "", "## 限定", ""]
lines += ["- " + s for s in result["limitations"]]
lines += ["", "元sourceと会計の独立結果は別に参照する。詳細な検査名・件数・元XML値はintegrity_audit.jsonを正とする。", ""]
(OUT / "integrity_audit.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"status": result["status"], "checks": result["check_evaluations"], "errors": ERRORS[:10]}))
if ERRORS:
    raise SystemExit(1)
