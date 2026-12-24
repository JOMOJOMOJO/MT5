"""Freeze cap-only experiment artifacts after compilation and independent review.

This script never starts a terminal or tester and does not certify profitability.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'reports/qa/w33_w1_cap_20261104'
RUN = ROOT / 'reports/optimization/wave33_w1_cap_2025'
EA = ROOT / 'mql/Experts/Wave33Wave1CapVerifier.mq5'
BASE = ROOT / 'mql/Experts/Wave33RewardRatioVerifier.mq5'
SCRIPT = ROOT / 'mql/Scripts/Wave33Wave1CapTests.mq5'
PRESET = ROOT / 'presets/wave33/Wave33Wave1Cap_v203_B_OPT.set'
checks = []


def check(name, ok):
    checks.append({'name': name, 'passed': bool(ok)})


def read(path):
    return path.read_text(encoding='utf-8-sig')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def includes(path, result):
    path = path.resolve()
    if path in result:
        return
    assert path.is_relative_to(ROOT), f'Local include escaped workspace: {path}'
    result.add(path)
    for target in re.findall(r'^\s*#include\s+"([^"]+)"', read(path), re.M):
        child = (path.parent / target).resolve()
        assert child.is_file(), f'Unresolved local include: {child}'
        includes(child, result)


ea = read(EA)
base = read(BASE)
base_inputs = set(re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=', base, re.M))
inputs = set(re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=', ea, re.M))
check('only added input is cap boolean', inputs == base_inputs | {'InpCapTPAtWave1'})
check('81 unique native inputs', len(inputs) == 81)
check('v203 isolated EA', '#property version "2.03"' in ea)
settings = dict(line.split('=', 1) for line in read(PRESET).splitlines() if line and not line.startswith(';'))
check('preset covers all inputs exactly', set(settings) == inputs)
optimized = [k for k, value in settings.items() if value.endswith('||Y')]
check('only cap flag explored', optimized == ['InpCapTPAtWave1'])
check('exact bool false true grid', settings.get('InpCapTPAtWave1') == 'false||false||0||true||Y')
check('baseline reward fixed1R', settings.get('InpRewardR') == '1.0')
base_settings = dict(line.split('=', 1) for line in read(ROOT / 'presets/wave33/Wave33RewardRatio_v201_B_OPT_RR.set').splitlines() if line and not line.startswith(';'))
allowed = {'InpRewardR', 'InpRunTag', 'InpFixedEntryRRAudit', 'InpFixedEntryRRFile', 'InpCapTPAtWave1'}
changed_inputs = [k for k in base_settings if settings.get(k) != base_settings[k] and k not in allowed]
check('all other baseline inputs identical', not changed_inputs)
for key in ('InpExtendTPToWave1', 'InpScaleOut', 'InpStepSL', 'InpExitOnOppositeWave1', 'InpCloseBeforeWeekend', 'InpFixedEntryRRAudit'):
    check('inactive policy ' + key, settings.get(key) == 'false')
check('no external observer cohort', settings.get('InpFixedEntryRRFile') == '')
check('24h held fixed', settings.get('InpMaxHoldHours') == '24.0')
check('test orders enabled only inside tester', settings.get('InpEnableTesterOrders') == 'true' and 'TesterExecutionContext' in ea)
protected = json.loads(read(QA / 'protected_before.json'))
changed_old = [p for p, digest in protected.items() if sha(ROOT / p) != digest]
check('211 previous assets unchanged', len(protected) == 211 and not changed_old)
for file, binary in [('ea_compile.log', EA.with_suffix('.ex5')), ('tests_compile.log', SCRIPT.with_suffix('.ex5'))]:
    p = QA / 'build' / file
    raw = p.read_bytes()
    log = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8-sig')
    check('raw clean compile log ' + file, bool(re.search(r'Result:\s+0 errors,\s+0 warnings', log)))
    check('compiled binary exists ' + binary.name, binary.is_file() and binary.stat().st_size > 0)
review = json.loads(read(QA / 'independent_review.json'))
check('independent source review pass', review.get('status') == 'PASS_PRELAUNCH_WITH_NATIVE_PENDING')
review_files = review.get('reviewed_files_sha256', {})
check('review hashes cover new source and adapter', EA.relative_to(ROOT).as_posix() in review_files and any(k.endswith('Wave1CapExecution.mqh') for k in review_files))
check('reviewed source unchanged', bool(review_files) and all(sha(ROOT / p) == h for p, h in review_files.items()))
closure = set()
includes(EA, closure)
includes(SCRIPT, closure)
check('new execution helper in dependency closure', any(p.name == 'Wave1CapExecution.mqh' for p in closure))
check('new cap target tests in dependency closure', any(p.name == 'Wave1CapTests.mqh' for p in closure))
for name in ('prepare.ps1', 'launch.ps1', 'collect_results.ps1', 'PLAN.md'):
    check('runner required ' + name, (RUN / name).is_file())
result = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'PASS' if all(c['passed'] for c in checks) else 'FAIL',
    'checks': checks, 'checks_count': len(checks), 'changed_old_assets': changed_old,
    'changed_unexpected_inputs': changed_inputs, 'old_assets_unchanged': len(protected),
    'dependency_closure': sorted(p.relative_to(ROOT).as_posix() for p in closure),
    'native_tests_executed': False, 'native_or_tester_launched': False, 'profitability_verified': False,
}
(QA / 'static_checks.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
failed = [c['name'] for c in checks if not c['passed']]
print(json.dumps({'status': result['status'], 'checks': len(checks), 'failed': failed}))
if failed:
    raise SystemExit(1)
files = closure | {EA.with_suffix('.ex5'), SCRIPT.with_suffix('.ex5'), PRESET}
files.add(ROOT / 'presets/wave33/Wave33RewardRatio_v201_B_RR100.set')
files |= set((ROOT / 'presets/wave33').glob('Wave33Wave1Cap_v203_*.set'))
files |= set((ROOT / 'tools/wave33_w1_cap').glob('*.py'))
files |= set((QA / 'build').glob('*.log'))
files |= {QA / n for n in ('protected_before.json', 'static_checks.json', 'independent_review.json', 'independent_review.md', 'reference_recombination.json')}
files |= {RUN / n for n in ('prepare.ps1', 'launch.ps1', 'collect_results.ps1', 'PLAN.md')}
files |= {ROOT / 'docs/validation/wave33-wave1-cap-native-v203.md', ROOT / '.company/qa/2026-11-04-wave33-wave1-cap-native.md'}
assert all(p.is_file() and p.stat().st_size > 0 for p in files)
deployment = {
    'recorded_at_utc': result['recorded_at_utc'], 'qa_status': 'BUILD_STATIC_PASS_NATIVE_PENDING',
    'version': '2.03', 'target': EA.with_suffix('.ex5').relative_to(ROOT).as_posix(),
    'single_optimized_parameter': 'InpCapTPAtWave1', 'grid': [False, True],
    'optimization': 1, 'criterion': 0, 'forward_mode': 0, 'native_or_tester_launched': False,
    'native_tests_executed': False, 'old_assets_unchanged': len(protected),
    'files_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(files)},
}
(QA / 'deployment.json').write_text(json.dumps(deployment, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'frozen_files': len(files), 'dependency_files': len(closure), 'deployment': str(QA / 'deployment.json')}))
