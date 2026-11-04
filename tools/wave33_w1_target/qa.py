"""Prelaunch checks for the paired frozen-cohort diagnostic; never runs MT5."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
from collections import Counter

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "reports/qa/w33_w1_target_20261102"
checks = []


def text(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def sha(path):
    h = hashlib.sha256()
    with (ROOT / path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def check(name, ok):
    checks.append(dict(name=name, passed=bool(ok)))


ea = text("mql/Experts/Wave33Wave1TargetDiagnostic.mq5")
observer = text("mql/Include/Wave33Visual/FixedEntryWave1Observer.mqh")
tests = text("mql/Include/Wave33Visual/FixedEntryWave1ObserverTests.mqh")
check("exactly three diagnostic inputs", set(re.findall(r"^input\s+\w+\s+(Inp\w+)=", ea, re.M)) == {"InpRunTag", "InpCohortFile", "InpMaxHoldHours"})
check("single tester pass restricted to source symbol/timeframe", '!MQLInfoInteger(MQL_TESTER)' in ea and 'MQLInfoInteger(MQL_OPTIMIZATION)' in ea and '_Symbol!="XAUUSD+"' in ea and '_Period!=PERIOD_M1' in ea)
check("24h fixed", 'MathAbs(InpMaxHoldHours-24.0)>1e-12' in ea and 'row.entry_msc+86400000' in observer)
check("pure tests gate Init", 'W33RunRewardRatioTests()!=0' in ea and 'W33RunFixedEntryWave1Tests()!=0' in ea)
check("59 W1 synthetic checks declared without loops", tests.count("W33FixedW1TestCheck(") - 1 == 59 and not re.search(r"\b(?:for|while)\s*\(", tests))
check("control source and mode0", 'g_rr1.Open(InpRunTag+"_rr1",InpCohortFile,0,true)' in ea)
check("alternative same source and mode1", 'g_w1.Open(InpRunTag+"_w1",InpCohortFile,1,true)' in ea)
check("identical tick supplied to both", 'g_rr1.Tick(tick);g_w1.Tick(tick);' in ea)
check("partial Init and Deinit cleanup", ea.count('g_rr1.Close();') >= 3 and ea.count('g_w1.Close();') >= 2)
check("no order submission or Engine", all(token not in ea + observer for token in ['OrderSend(', 'OrderSendAsync(', 'CTrade ', 'CWave33Engine', 'g_engine']))
check("source known before signal before actual entry", 'wave1Known<=signalKnown && signalKnown<=entryMsc' in observer)
check("price buffer fixed to original entry inputs", 'MathMax(MathMax(extraPoints*point,spreadPoints*point),size)' in observer)
check("inside rounding by direction", 'direction>0?MathFloor(units):MathCeil(units)' in observer)
check("RR1 helper shared", 'W33RewardTarget(entry,sl,direction,1.0,size,digits,r.baseline_target)' in observer)
check("mode1 uses W1 fixed price", 'r.target=mode==0?r.baseline_target:r.wave1_target;' in observer)
check("group uses rounded targets half-tick", 'r.wave1_target-r.baseline_target' in observer and 'delta>size*.5' in observer)
check("unplaceable rows explicit", 'NOT_PLACEABLE_TARGET' in observer and 'm_unplaceable++' in observer)
check("unstarted and active censored rows explicit", 'CENSORED_UNSTARTED' in observer and 'CENSORED_AT_STOP' in observer)
check("native point/tick/digits checked", 'NATIVE_POINT_TICK_DIGITS_MISMATCH' in observer)
check("changed costs not claimed native", 'CHANGED_EXIT_COSTS_UNVERIFIED' in observer and 'NOT_NATIVE_BROKER_FILL_PNL' in observer)
check("numeric metadata keys unique", not [k for k, n in Counter(re.findall(r'FileWrite\(file,"([^"]+)"', ea)).items() if n > 1])
header = re.search(r'string outHeader="([^"]+)";', observer)
check("62-column observer schema", bool(header) and len(header[1].split(";")) == 62)
for key in ["cohort_rows", "started", "closed", "unstarted_censored", "active_censored", "target_unplaceable", "observed_ticks", "first_valid_tick_msc", "last_valid_tick_msc", "orders_sent_by_observer"]:
    check("summary key " + key, '"' + key + '"' in observer)
meta = json.loads((QA / "cohort_metadata.json").read_text())
c = pd.read_csv(QA / "cohort.csv", sep=";")
check("all347 inputs retained sorted and unique", len(c) == 347 and c.cohort_id.is_unique and c.entry_msc.is_monotonic_increasing)
check("23-column input", len(c.columns) == 23)
check("cohort hash frozen", sha("reports/qa/w33_w1_target_20261102/cohort.csv") == meta["cohort_sha256"])
check("SIGNAL ORDER FILL source join verified", all(meta["entry_known_checks"].values()))
check("all known boundaries causal", ((c.wave1_peak_known_msc <= c.signal_known_msc) & (c.signal_known_msc <= c.entry_msc)).all())
check("original risk geometry", (c.direction * (c.entry_price - c.sl_price) > 0).all())
check("original native cash R reconcile", (c.native_net_cash / c.initial_risk_money - c.native_net_r).abs().max() < 1e-7)
# Independent target construction uses only entry/SL/known W1/entry buffer.
risk = c.direction * (c.entry_price - c.sl_price)
buf = np.maximum.reduce([c.extra_buffer_points * c.source_point, c.spread_points * c.source_point, c.source_tick_size])
raw = c.wave1_peak_price - c.direction * buf
u = raw / c.source_tick_size
nearest = np.round(u)
u = np.where(np.abs(u - nearest) <= np.maximum(1e-9, np.abs(u) * 8.8817841970012523e-16), nearest, u)
target = np.round(np.where(c.direction > 0, np.floor(u), np.ceil(u)) * c.source_tick_size, 2)
base = np.round(c.entry_price + c.direction * risk, 2)
delta = c.direction * (target - base)
groups = {"extend": int((delta > c.source_tick_size * .5).sum()), "shorten": int((delta < -c.source_tick_size * .5).sum()), "same": int((delta.abs() <= c.source_tick_size * .5).sum())}
check("independent input group156/190/1", groups == {"extend": 156, "shorten": 190, "same": 1})
check("all W1 targets positive-direction", ((target > 0) & (c.direction * (target - c.entry_price) > 0)).all())
check("all target margins inside W1", (c.direction * (c.wave1_peak_price - target) >= buf - 1e-8).all())
protected = json.loads((QA / "protected_before.json").read_text())
changed = [p for p, h in protected.items() if sha(p) != h]
check("140 previous assets unchanged", len(protected) == 140 and not changed)
for name in ("ea_compile_final.log", "pure_tests_compile.log"):
    log = (QA / "build" / name).read_text(encoding="utf-16")
    check("fresh clean compile " + name, bool(re.search(r"Result:\s+0 errors,\s+0 warnings", log)))
for name in ("prepare.ps1", "launch.ps1", "collect_results.ps1"):
    check("runner available " + name, (ROOT / "reports/backtest/runs/wave33_w1_target_2025" / name).exists())
failed = [x["name"] for x in checks if not x["passed"]]
result = dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(), status="PASS" if not failed else "FAIL",
              checks=checks, checks_count=len(checks), changed_old_assets=changed, old_assets_unchanged=len(protected),
              input_groups=groups, pure_checks_compiled={"reward": 54, "wave1": 59},
              native_tests_executed=False, native_or_tester_launched=False, performance_verified=False)
(QA / "static_checks.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": result["status"], "checks": len(checks), "failed": failed, "protected": len(protected)}))
if failed:
    raise SystemExit(1)
files = [ROOT / ("mql/Experts/Wave33Wave1TargetDiagnostic." + ext) for ext in ("mq5", "ex5")]
files += [ROOT / ("mql/Scripts/Wave33Wave1TargetDiagnosticTests." + ext) for ext in ("mq5", "ex5")]
files += [ROOT / "mql/Include/Wave33Visual" / name for name in ("RewardRatio.mqh", "RewardRatioTests.mqh", "FixedEntryWave1Observer.mqh", "FixedEntryWave1ObserverTests.mqh")]
files += [ROOT / "presets/wave33/Wave33Wave1Target_v202_DIAG.set"]
files += list((ROOT / "reports/backtest/runs/wave33_w1_target_2025").glob("*.ps1"))
files += [ROOT / "reports/backtest/runs/wave33_w1_target_2025/PLAN.md", ROOT / "docs/validation/wave33-wave1-target-diagnostic-v202.md"]
files += list((ROOT / "tools/wave33_w1_target").glob("*.py"))
files += [QA / name for name in ("cohort.csv", "cohort_metadata.json", "protected_before.json", "static_checks.json", "independent_review.md")]
files += list((QA / "build").glob("*.log"))
deployment = dict(recorded_at_utc=result["recorded_at_utc"], qa_status="BUILD_STATIC_PASS_NATIVE_PENDING", version="2.02",
                  target="mql/Experts/Wave33Wave1TargetDiagnostic.ex5", modes=["RR1_BASELINE", "W1_TARGET"],
                  orders_sent_by_design=0, cohort_rows=347, static_checks=len(checks), pure_checks_compiled=result["pure_checks_compiled"],
                  native_tests_executed=False, native_or_tester_launched=False,
                  files_sha256={p.relative_to(ROOT).as_posix(): sha(p.relative_to(ROOT)) for p in sorted(set(files))})
(QA / "deployment.json").write_text(json.dumps(deployment, indent=2) + "\n", encoding="utf-8")
