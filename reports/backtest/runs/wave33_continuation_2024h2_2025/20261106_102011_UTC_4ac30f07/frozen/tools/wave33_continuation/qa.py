"""Freeze build/source/cohort QA for one no-order native diagnostic."""
import re

from common import ROOT, RUN, QA, EXPECTED, COHORT_FIELDS, load, put, sha, rows, read_text

checks = []


def check(name, passed):
    checks.append({'check': name, 'passed': bool(passed)})
    assert passed, name


protected = load(QA / 'protected_before.json')
for name, digest in protected.items():
    check('unchanged:' + name, sha(ROOT / name) == digest)
source = ROOT / 'mql/Experts/Wave33ContinuationDiagnostic.mq5'
helper = ROOT / 'mql/Include/Wave33Visual/ContinuationPath.mqh'
tests = ROOT / 'mql/Include/Wave33Visual/ContinuationPathTests.mqh'
binary = source.with_suffix('.ex5')
compile_log = QA / 'ea_compile.log'
text, core = read_text(source), read_text(helper)
inputs = re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=', text, re.M)
check('exact three no-order diagnostic inputs', set(inputs) == {'InpRunTag', 'InpCohortFile', 'InpMaxHours'} and len(inputs) == 3)
check('no native trade calls in diagnostic source/dependencies', not re.search(r'\b(?:OrderSend|OrderSendAsync|PositionClose|PositionModify)\s*\(', text + core + read_text(tests)))
check('native test scope guarded', 'MQL_TESTER' in text and 'MQL_OPTIMIZATION' in text and '_Symbol!="XAUUSD+"' in text)
check('strict deadline and activation policies documented', 'STRICTLY' in text and 'later' in text and 'first later quote' in text)
check('pure timing tests included in diagnostic EA', 'ContinuationPathTests.mqh' in text)
check('fresh native compiler0errors0warnings', re.search(r'Result:\s+0 errors,\s+0 warnings', read_text(compile_log)) is not None)
check('fresh binary after all sources', binary.is_file() and binary.stat().st_mtime >= max(p.stat().st_mtime for p in [source, helper, tests]))
cohort = load(QA / 'cohort_manifest.json')
check('all535 real fills preserved', cohort['total_rows'] == 535 and sum(w['rows'] for w in cohort['windows']) == 535)
for meta in cohort['windows']:
    p = ROOT / meta['file']
    data = rows(p)
    check('cohort hash:' + meta['id'], sha(p) == meta['sha256'])
    check('cohort schema:' + meta['id'], list(data[0]) == COHORT_FIELDS)
    check('all IDs:' + meta['id'], len(data) == EXPECTED[meta['id']] == len({r['setup_id'] for r in data}))
    for name, digest in meta['source_sha256'].items():
        check('native cohort source hash:' + name, sha(ROOT / name) == digest)
review_path = QA / 'independent_review.json'
review = load(review_path)
check('independent review passed', review['status'].startswith('PASS') and not review['errors'])
for name, digest in review.get('files_sha256', {}).items():
    check('independently reviewed artifact:' + name, sha(ROOT / name) == digest)
assets = [source, helper, tests, ROOT / 'mql/Include/Wave33Visual/RewardRatio.mqh', binary, compile_log, QA / 'ea_compile_attempt1.log',
          QA / 'cohort_manifest.json', QA / 'cohort_year2025.csv', QA / 'cohort_year2024h2.csv', QA / 'protected_before.json',
          review_path, QA / 'independent_review.md', RUN / 'PLAN.md', RUN / 'prepare.ps1', RUN / 'launch.ps1', RUN / 'collect_results.ps1',
          ROOT / '.company/qa/2026-11-06-wave33-continuation-diagnostic.md', ROOT / 'docs/devlog/2026-11-06-wave33-continuation-diagnostic.md']
assets += sorted((ROOT / 'tools/wave33_continuation').glob('*.py'))
for p in assets:
    check('artifact exists:' + p.name, p.is_file())
status = {
    'status': 'BUILD_STATIC_INDEPENDENT_REVIEW_PASS', 'check_count': len(checks), 'checks': checks,
    'compile_log': compile_log.relative_to(ROOT).as_posix(), 'compiled_errors': 0, 'compiled_warnings': 0,
    'independent_review': review_path.relative_to(ROOT).as_posix(), 'independent_review_sha256': sha(review_path),
    'files_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in assets},
    'historical_assets_unchanged': len(protected), 'native_tests_executed': False, 'native_diagnostic_executed': False,
    'native_test_marker': 'CONTINUATION_TEST_SUMMARY', 'native_test_checks': 36, 'native_test_counter': 'tests',
    'orders_allowed': False, 'trading_policy_changed': False, 'protected_2026_payload_read': False,
    'native_performance': 'NO_ORDER_PATH_DIAGNOSTIC_PENDING; no profitability or changed-cost claim',
}
put(QA / 'deployment.json', status)
print(__import__('json').dumps({k: status[k] for k in ['status', 'check_count', 'historical_assets_unchanged', 'native_diagnostic_executed']}))
