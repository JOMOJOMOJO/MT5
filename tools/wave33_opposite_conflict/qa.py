"""Static integration audit. Does not start MT5 or claim native test success."""
from pathlib import Path
import hashlib
import json
import re
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "reports/qa/w33_opposite_conflict_20261031"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


checks = []


def check(name, ok):
    checks.append({"name": name, "pass": bool(ok)})


def functions(text):
    result = {}
    pattern = r"^(?:bool|void|string|double|int|ulong|long)\s+(\w+)\([^;]*?\)\s*\{"
    for m in re.finditer(pattern, text, re.M):
        level, end = 1, m.end()
        while level:
            if text[end] == "{":
                level += 1
            elif text[end] == "}":
                level -= 1
            end += 1
        result[m[1]] = text[m.start():end]
    return result


old_ea = read("mql/Experts/Wave33HTFHumanLinesVerifier.mq5")
ea = read("mql/Experts/Wave33OppositeConflictVerifier.mq5")
engine = read("mql/Include/Wave33Visual/OppositeConflictEngine.mqh")
old_engine = read("mql/Include/Wave33Visual/Engine.mqh")
policy = read("mql/Include/Wave33Visual/OppositeConflict.mqh")
old_fn, new_fn = functions(old_ea), functions(ea)
changed = sorted(name for name in old_fn if old_fn[name] != new_fn.get(name))
check("EA changes limited to five integration functions", changed == sorted([
    "RunInputHash", "MergeExecution", "HandleSignal", "Config", "OnInit"]))
for name in old_fn:
    if name not in changed:
        check("unchanged EA function " + name, old_fn[name] == new_fn.get(name))

# Undo every approved addition. Exact equality proves no hidden OFF-path edits
# to the original engine; it does not prove native execution equivalence.
normalized = engine.replace("CWave33ConflictSeries", "CWave33Series").replace(
    "CWave33ConflictEngine", "CWave33Engine").replace(
    "WAVE33_OPPOSITE_CONFLICT_ENGINE_MQH", "WAVE33_VISUAL_ENGINE_MQH")
begin = normalized.index("   // Resolve only after BOTH directions")
end = normalized.index("   void AppendObstacles", begin)
normalized = normalized[:begin] + normalized[end:]
remove = [
    '#include "OppositeConflict.mqh"',
    "   bool m_skip_confirmed_opposite,m_order_ever_submitted[2];",
    "      m_order_ever_submitted[i]=false;",
    "         m_order_ever_submitted[i]=false;",
    "            bool everSubmitted=m_order_ever_submitted[side];",
    "            m_order_ever_submitted[side]=everSubmitted;",
    "      m_skip_confirmed_opposite=false;",
    "   void SetConfirmedOppositePolicy(const bool enabled=false) { m_skip_confirmed_opposite=enabled; }",
    "         ResolveConfirmedOppositeConflict(knownAt);",
    "            // A rejected request is still an actual submission attempt. This",
    "            // sticky guard belongs only to the new conflict policy.",
    "            if(submitted) m_order_ever_submitted[i]=true;",
]
for line in remove:
    check("approved engine addition present: " + line.strip(), line in normalized.split("\n"))
    normalized = "\n".join(part for part in normalized.split("\n") if part != line)
check("Engine exact parity after removing declared additions", normalized == old_engine)
check("atomic policy only called once by engine", engine.count("W33InvalidateConfirmedOppositePair(") == 1)
check("gate after both LowerStructure updates", "for(int slot=0;slot<2;slot++) LowerStructure(slot,knownAt);\n         ResolveConfirmedOppositeConflict(knownAt);\n         return true;" in engine)
check("sticky history protects both legs", "m_order_submitted[0] || m_order_ever_submitted[0],m_order_submitted[1] || m_order_ever_submitted[1]" in engine)
check("both invalidations explicit", engine.count('"EXCLUSION","OPPOSITE_CONFIRMED_W1_CONFLICT"') == 2)
check("no fabricated shared endpoints", "connected_shared_time=" not in policy and "connected_shared_price=" not in policy)
check("stale signal blocked before order planning", new_fn["HandleSignal"].index('"SIGNAL_CONFLICT_BLOCKED"') < new_fn["HandleSignal"].index("Plan(s,reason)"))
check("invalidated status survives execution merge", 's.skip_reason!="OPPOSITE_CONFIRMED_W1_CONFLICT"' in new_fn["MergeExecution"])
check("tester OnInit fails on self-test failure", 'W33RunOppositeConflictTests()!=0' in new_fn["OnInit"] and 'INIT_OPPOSITE_CONFLICT_TEST_FAILED' in new_fn["OnInit"])

inputs = set(re.findall(r"^input\s+\w+\s+(Inp\w+)=", ea, re.M))
check("78 declared inputs", len(inputs) == 78)
presets = {}
for p in sorted((ROOT / "presets/wave33").glob("Wave33OppositeConflict_v200*.set")):
    d = dict(line.split("=", 1) for line in p.read_text().splitlines() if line.startswith("Inp"))
    check("complete preset " + p.name, set(d) == inputs)
    check("new policy setting " + p.name, d["InpSkipBothConfirmedOpposite"] == ("true" if "_ON" in p.name else "false"))
    presets[p.name] = d
off, on = [presets["Wave33OppositeConflict_v200_B_" + arm + ".set"] for arm in ("OFF", "ON")]
delta = sorted(k for k in off if k != "InpRunTag" and off[k] != on[k])
check("single annual policy delta", delta == ["InpSkipBothConfirmedOpposite"])
for flag in ["InpScaleOut", "InpStepSL", "InpExtendTPToWave1", "InpExitOnOppositeWave1", "InpH1BreakoutWait", "InpCloseBeforeWeekend", "InpDraw", "InpHTFDraw"]:
    check("annual fixed OFF " + flag, off[flag] == on[flag] == "false")
check("annual fixed RR1 and 24h", off["InpRewardR"] == on["InpRewardR"] == "1.0" and off["InpMaxHoldHours"] == on["InpMaxHoldHours"] == "24.0")

protected = json.loads((QA / "protected_before.json").read_text())
changed_protected = [p for p, h in protected.items() if digest(p) != h]
check("all protected existing assets unchanged", not changed_protected)
for log in ["ea_compile.log", "policy_tests_compile.log"]:
    text = (QA / "build" / log).read_text(encoding="utf-16")
    check("clean fresh compile " + log, re.search(r"Result:\s+0 errors,\s+0 warnings", text) is not None)

result = {
    "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    "status": "PASS" if all(c["pass"] for c in checks) else "FAIL",
    "checks": checks,
    "checks_count": len(checks),
    "changed_ea_functions": changed,
    "unchanged_ea_functions": sorted(set(old_fn) - set(changed)),
    "existing_files_unchanged": len(protected) - len(changed_protected),
    "changed_protected": changed_protected,
    "native_policy_tests": {"compiled": True, "executed": False, "planned_checks": 76},
    "native_equivalence_or_performance_verified": False,
}
(QA / "static_checks.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
failed = [c["name"] for c in checks if not c["pass"]]
print(json.dumps({"status": result["status"], "checks": len(checks), "failed": failed, "protected_unchanged": result["existing_files_unchanged"]}))
if failed:
    raise SystemExit(1)

paths = [p for p in (ROOT / "mql/Include/Wave33Visual").glob("*.mqh")]
paths += [ROOT / ("mql/Experts/Wave33OppositeConflictVerifier." + ext) for ext in ("mq5", "ex5")]
paths += [ROOT / ("mql/Scripts/Wave33OppositeConflictTests." + ext) for ext in ("mq5", "ex5")]
paths += list((ROOT / "presets/wave33").glob("Wave33OppositeConflict_v200*.set"))
paths += [ROOT / "tools/wave33_opposite_conflict/qa.py", ROOT / "docs/validation/wave33-opposite-conflict-v200.md"]
paths += list((ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025").glob("*.ps1"))
paths += [ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025/PLAN.md"]
paths += [ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025/symbol_snapshot_recovery_evidence.json"]
paths += [QA / "static_checks.json", QA / "protected_before.json", QA / "independent_review.md"]
paths += [QA / "preflight_selection_cache.json"]
paths += list((QA / "build").glob("*.log"))
deployment = {
    "recorded_at_utc": result["recorded_at_utc"],
    "qa_status": "BUILD_STATIC_PASS_NATIVE_PENDING",
    "version": "2.00",
    "target": "mql/Experts/Wave33OppositeConflictVerifier.ex5",
    "single_changed_parameter": "InpSkipBothConfirmedOpposite",
    "existing_files_unchanged": len(protected),
    "static_checks": len(checks),
    "native_policy_tests": result["native_policy_tests"],
    "native_or_tester_launched": False,
    "performance_decision": "UNTESTED_NOT_ADOPTED",
    "files_sha256": {p.relative_to(ROOT).as_posix(): digest(p.relative_to(ROOT)) for p in sorted(set(paths))},
}
(QA / "deployment.json").write_text(json.dumps(deployment, indent=2) + "\n", encoding="utf-8")
