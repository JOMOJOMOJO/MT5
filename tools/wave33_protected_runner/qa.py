"""Freeze the reviewed full-volume exit comparison; no terminal invocation."""
import os
import re

from common import ROOT, RUN, QA, load, put, sha, read_text

checks = []


def check(name, passed):
    checks.append({'check': name, 'passed': bool(passed)})
    assert passed, name


before = load(QA / 'protected_before.json')
for name, digest in before.items():
    check('protected:' + name, sha(ROOT / name) == digest)
source = ROOT / 'mql/Experts/Wave33ProtectedRunnerVerifier.mq5'
binary = source.with_suffix('.ex5')
text = read_text(source)
old = read_text(ROOT / 'mql/Experts/Wave33RelativeCostRiskVerifier.mq5')
inputs = re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=', text, re.M)
check('86 input interface', len(inputs) == len(set(inputs)) == 86)
check('only two new inputs', set(inputs) - set(re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=', old, re.M)) == {'InpProtectAndRun', 'InpEntryCutoff'})


def body(src, name):
    stripped = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', lambda m: ' ' * len(m[0]), src, flags=re.S)
    found = re.search(r'\b' + name + r'\s*\([^;{}]*\)\s*\{', stripped)
    assert found, name
    start = stripped.index('{', found.start())
    depth = 1
    end = start + 1
    while depth:
        depth += (stripped[end] == '{') - (stripped[end] == '}')
        end += 1
    return src[start:end]


for name in ['Plan', 'FeedClosed', 'TesterExecutionContext']:
    check('baseline function unchanged:' + name, body(text, name) == body(old, name))
check('risk half standard ON', 'input bool InpReduceHighRelativeCostRisk=true;' in text)
check('tester entry guard retained', 'TESTER_ONLY_ORDER_GUARD' in text)
check('fixed new policy defaults OFF', 'input bool InpProtectAndRun=false;' in text)
check('strict observed paired contract retained', 'RelativeCostRiskContract.mqh' in text)
check('pure protected tests invoked', 'W33RunProtectedRunnerTests' in text)

dependencies = set()


def visit(path):
    path = type(ROOT)(os.path.normpath(str(path)))
    if path in dependencies:
        return
    assert path.is_file(), path
    assert os.path.commonpath([str(ROOT), str(path)]).casefold() == str(ROOT).casefold(), path
    dependencies.add(path)
    for include in re.findall(r'^\s*#include\s+"([^"]+)"', read_text(path), re.M):
        visit(path.parent / include)


visit(source)
compile_log = QA / 'ea_compile.log'
check('compile0errors0warnings', re.search(r'Result:\s+0 errors,\s+0 warnings', read_text(compile_log)) is not None)
check('fresh EX5 after all includes', binary.is_file() and binary.stat().st_mtime >= max(p.stat().st_mtime for p in dependencies))
reference = dict(line.split('=', 1) for line in read_text(ROOT / 'presets/wave33/Wave33RelativeCostRisk_v204_B_ON.set').splitlines() if line and not line.startswith(';'))
preset_paths = []
for mode, value in [('OFF', 'false'), ('ON', 'true'), ('OPT', 'false||false||0||true||Y')]:
    p = ROOT / f'presets/wave33/Wave33ProtectedRunner_v207_B_{mode}.set'
    lines = [line for line in read_text(p).splitlines() if line and not line.startswith(';')]
    values = dict(line.split('=', 1) for line in lines)
    check('preset complete:' + mode, len(lines) == len(values) == 86 and set(values) == set(inputs))
    check('one bool changed:' + mode, values['InpProtectAndRun'] == value)
    check('legacy policy inputs unchanged:' + mode, all(values[k] == v for k, v in reference.items() if k not in ['InpRunTag', 'InpMagic']))
    check('one optimized parameter:' + mode, [k for k,v in values.items() if v.endswith('||Y')] == (['InpProtectAndRun'] if mode == 'OPT' else []))
    preset_paths.append(p)
review_path = QA / 'independent_review.json'
review = load(review_path)
check('independent source review passed', review['status'].startswith('PASS') and not review['errors'])
for name, digest in review.get('files_sha256', {}).items():
    check('reviewed final artifact:' + name, sha(ROOT / name) == digest)
assets = list(dependencies) + [binary, compile_log, QA / 'protected_before.json', review_path, QA / 'independent_review.md',
    RUN / 'PLAN.md', RUN / 'prepare.ps1', RUN / 'launch.ps1', RUN / 'collect_results.ps1',
    ROOT / '.company/qa/2026-11-07-wave33-protected-runner.md', ROOT / 'docs/devlog/2026-11-07-wave33-protected-runner.md']
assets += preset_paths + sorted((ROOT / 'tools/wave33_protected_runner').glob('*.py'))
for p in assets:
    check('asset exists:' + p.name, p.is_file())
result = {'qa_status': 'BUILD_STATIC_PASS_NATIVE_PENDING', 'check_count': len(checks), 'checks': checks,
    'version': '2.07', 'compile_log': compile_log.relative_to(ROOT).as_posix(), 'compiled_errors': 0, 'compiled_warnings': 0,
    'independent_review': review_path.relative_to(ROOT).as_posix(), 'independent_review_sha256': sha(review_path),
    'native_test_marker': 'PROTECTED_RUNNER_TEST_SUMMARY', 'native_test_checks': 48,
    'files_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(assets))},
    'old_assets_unchanged': len(before), 'local_dependency_files': len(dependencies),
    'user_accepted_existing_tick_quality': True, 'pure_real_tick_certified': False,
    'normal_ea_or_preset_changed': False, 'native_tests_executed': False, 'native_comparison_executed': False,
    'stop_after_launch': True, 'policy': 'one bool: full current capTP vs full-volume virtual-trigger BE +0.5R ratchet; no partial/size rounding changes',
    'outcome_scope': 'native financial/entry attribution pending; no performance or adoption pass'}
put(QA / 'deployment.json', result)
print(__import__('json').dumps({k:result[k] for k in ['qa_status','check_count','old_assets_unchanged','local_dependency_files','native_comparison_executed']}))
