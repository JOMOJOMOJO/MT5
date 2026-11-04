"""Bounded prelaunch source/manifest checks; never launches MT5."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
from collections import Counter

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "reports/qa/w33_rr_20261031"
checks = []


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def check(name, ok):
    checks.append({"name": name, "pass": bool(ok)})


def functions(text):
    result = {}
    for m in re.finditer(r"^(?:bool|void|string|double|int|ulong|long)\s+(\w+)\([^;]*?\)\s*\{", text, re.M):
        depth, end = 1, m.end()
        while depth:
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
            end += 1
        result[m[1]] = text[m.start():end]
    return result


old = read("mql/Experts/Wave33OppositeConflictVerifier.mq5")
ea = read("mql/Experts/Wave33RewardRatioVerifier.mq5")
adapter = read("mql/Include/Wave33Visual/RewardRatioExecution.mqh")
observer = read("mql/Include/Wave33Visual/FixedEntryRRObserver.mqh")
old_fn, new_fn = functions(old), functions(ea)
changed = sorted(k for k in old_fn if old_fn[k] != new_fn[k])
check("exactly eight declared integration functions changed", changed == sorted([
    "RunInputHash", "Plan", "Panel", "Config", "OnInit", "OnTick", "OnTradeTransaction", "OnDeinit"]))
for k in set(old_fn) - set(changed):
    check("unchanged EA function " + k, old_fn[k] == new_fn[k])
check("Plan uses common requested RR target", "W33RewardTarget(s.entry_price,s.sl_price,s.direction,InpRewardR," in new_fn["Plan"])
check("preorder uses common requested RR target", "W33RewardTarget(s.entry_price,s.sl_price,s.direction,InpRewardR," in adapter)
check("weightedfill uses common requested RR target", "W33RewardTarget(entry,g_records[i].initial_sl_price,d,InpRewardR," in adapter)
check("preorder records requestedRR rather than1", "s.intended_rr=InpRewardR;" in adapter and "s.intended_rr=1;" not in adapter)
check("Init rejects nonfinite RR", "!MathIsValidNumber(InpRewardR) || InpRewardR<=0" in new_fn["OnInit"])
check("no Init restriction to1R", "MathAbs(InpRewardR-1.0)>" not in new_fn["OnInit"])
check("native close comment attributed", '"W33_FIXED_RR_FILL_DRIFT"' in new_fn["OnTradeTransaction"] and '"W33_FIXED_RR_FILL_DRIFT"' in adapter)
check("settled fill native RR confirmed", '"FIXED_RR_TP_CONFIRMED"' in adapter)
check("observer invoked only outside engine decisions", "g_rr_observer.Tick(cohortTick);" in new_fn["OnTick"] and "OrderSend(" not in observer and "g_engine" not in observer)
check("observer closes even failed Init", new_fn["OnDeinit"].index("g_rr_observer.Close();") < new_fn["OnDeinit"].index("if(!g_ready)"))
check("observer open guarded", "if(!g_rr_observer.Open(" in new_fn["OnInit"])
check("cohort diagnostic restricted to source symbol", 'InpFixedEntryRRAudit && _Symbol!="XAUUSD+"' in new_fn["OnInit"])
check("observer default disabled", "input bool InpFixedEntryRRAudit=false;" in ea)
check("RR and observer selftests fail Init", "W33RunRewardRatioTests()!=0" in new_fn["OnInit"] and "W33RunFixedEntryRRObserverTests()!=0" in new_fn["OnInit"])
check("observer delegates common target", "W33RewardTarget(" in observer)
check("changed costs labelled unverified", "CHANGED_EXIT_COSTS_UNVERIFIED" in observer)
check("unstarted and active censoring output", "CENSORED_UNSTARTED" in observer and "CENSORED_AT_STOP" in observer)
keys = re.findall(r'FileWrite\(file,"([^"]+)"', new_fn["Config"])
check("config parameter names unique", not [k for k, count in Counter(keys).items() if count > 1])
check("metadata records optimization and observer file", '"optimization"' in new_fn["Config"] and '"fixed_entry_rr_file"' in new_fn["Config"])

inputs = set(re.findall(r"^input\s+\w+\s+(Inp\w+)=", ea, re.M))
check("80 inputs", len(inputs) == 80)
presets = {}
for path in sorted((ROOT / "presets/wave33").glob("Wave33RewardRatio_v201*.set")):
    values = dict(line.split("=", 1) for line in path.read_text().splitlines() if line.startswith("Inp"))
    check("complete preset " + path.name, set(values) == inputs)
    presets[path.name] = values
opt = presets["Wave33RewardRatio_v201_B_OPT_RR.set"]
check("two-point fullsearch RR range", opt["InpRewardR"] == "1.0||1.0||0.2||1.2||Y")
check("RR only optimized field", [k for k, v in opt.items() if "||" in v] == ["InpRewardR"])
check("native real tester orders and conflict policy retained", opt["InpEnableTesterOrders"] == opt["InpSkipBothConfirmedOpposite"] == "true")
for k in ["InpScaleOut", "InpStepSL", "InpExtendTPToWave1", "InpExitOnOppositeWave1", "InpH1BreakoutWait", "InpCloseBeforeWeekend"]:
    check("fixed disabled " + k, opt[k] == "false")
check("fixed risk and elapsed24h", opt["InpRiskPercent"] == "1.0" and opt["InpMaxHoldHours"] == "24.0")
baseline = dict(line.split("=", 1) for line in read("presets/wave33/Wave33OppositeConflict_v200_B_ON.set").splitlines() if line.startswith("Inp"))
check("no other strategy or rendering input changed", all(opt[k] == v for k, v in baseline.items() if k not in ("InpRewardR", "InpRunTag")))

cohort = pd.read_csv(QA / "cohort.csv", sep=";")
meta = json.loads((QA / "cohort_metadata.json").read_text())
check("frozen347 unique sorted input", len(cohort) == 347 and cohort.cohort_id.is_unique and cohort.entry_msc.is_monotonic_increasing)
check("frozen cohort hash", sha("reports/qa/w33_rr_20261031/cohort.csv") == meta["cohort_sha256"])
check("frozen source hash", sha(meta["source"]) == meta["source_sha256"])
check("input risk geometry", ((cohort.direction * (cohort.entry_price - cohort.sl_price)) > 0).all() and cohort.initial_risk_money.gt(0).all())
check("input native accounting reference", (cohort.native_net_cash / cohort.initial_risk_money - cohort.native_net_r).abs().max() < 1e-7)
prepare = read("reports/optimization/wave33_rr_2025/prepare.ps1")
check("symbol reference is frozen before v200", "FROZEN_PRE_V200_DATABASE_FILES_STATUS_AND_ORIGINAL_AUDIT_JSON" in prepare)
check("frozen source database mismatch fails preparation", "Source differs from frozen PRE-v200 database" in prepare)
check("postrun database changes not assumed harmless", "OPERATIONAL_POSTRUN_MUTATION_UNEXPLAINED" in prepare)
protected = json.loads((QA / "protected_before.json").read_text())
changed_protected = [path for path, h in protected.items() if sha(path) != h]
check("existing130 assets unchanged", len(protected) == 130 and not changed_protected)
for name in ["ea_compile_final.log", "pure_tests_compile.log"]:
    text = (QA / "build" / name).read_text(encoding="utf-16")
    check("clean compile " + name, bool(re.search(r"Result:\s+0 errors,\s+0 warnings", text)))

result = dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),
              status="PASS" if all(c["pass"] for c in checks) else "FAIL", checks=checks,
              checks_count=len(checks), changed_ea_functions=changed,
              unchanged_ea_functions=sorted(set(old_fn) - set(changed)),
              protected_existing_assets=len(protected), changed_protected=changed_protected,
              native_tests={"rr": 54, "fixed_entry_helper": 46, "compiled": True, "executed": False},
              native_equivalence_or_performance_verified=False)
(QA / "static_checks.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
failed = [c["name"] for c in checks if not c["pass"]]
print(json.dumps({"status": result["status"], "checks": len(checks), "failed": failed, "protected": len(protected)}))
if failed:
    raise SystemExit(1)

paths = list((ROOT / "mql/Include/Wave33Visual").glob("*.mqh"))
paths += [ROOT / ("mql/Experts/Wave33RewardRatioVerifier." + ext) for ext in ("mq5", "ex5")]
paths += [ROOT / ("mql/Scripts/Wave33RewardRatioTests." + ext) for ext in ("mq5", "ex5")]
paths += list((ROOT / "presets/wave33").glob("Wave33RewardRatio_v201*.set"))
paths += list((ROOT / "reports/optimization/wave33_rr_2025").glob("*.ps1"))
paths += [ROOT / "reports/optimization/wave33_rr_2025/PLAN.md", ROOT / "docs/validation/wave33-reward-ratio-v201.md", Path(__file__).resolve()]
paths += [QA / name for name in ("cohort.csv", "cohort_metadata.json", "protected_before.json", "static_checks.json", "independent_review.md")]
paths += list((QA / "build").glob("*.log"))
deployment = dict(recorded_at_utc=result["recorded_at_utc"], qa_status="BUILD_STATIC_PASS_NATIVE_PENDING",
                  version="2.01", single_optimized_parameter="InpRewardR", grid=[1.0, 1.2],
                  optimization=1, criterion=0, forward_mode=0,
                  tests=result["native_tests"], old_assets_unchanged=len(protected),
                  native_or_tester_launched=False, performance="NOT_RUN_NOT_ADOPTED",
                  files_sha256={p.relative_to(ROOT).as_posix(): sha(p.relative_to(ROOT)) for p in sorted(set(paths))})
(QA / "deployment.json").write_text(json.dumps(deployment, indent=2) + "\n", encoding="utf-8")
