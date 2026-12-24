"""Collect completed no-order diagnostics only after the user resumes work."""
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import re
import shutil

from common import ROOT, RUN, EXPECTED, load, put, lp, sha, read_text, rows

latest = RUN / 'latest.json'
state = load(latest)
assert state['status'] in ['LAUNCHED_AWAIT_USER_RESUME', 'PARTIALLY_LAUNCHED_AWAIT_USER_RESUME', 'RESULTS_COLLECTED']
assert state['optimization'] == 0 and state['orders_sent'] == 0
out, common = lp(state['output']), lp(state['common_files'])
assert sha(out / 'deployment.json') == state['deployment_sha256']
deployment = load(out / 'deployment.json')
for name, digest in deployment['files_sha256'].items():
    assert sha(out / 'frozen' / name) == digest, name


def key_values(path):
    data = rows(path)
    assert data and set(data[0]) == {'parameter', 'value'}, path.name
    values = {r['parameter']: r['value'] for r in data}
    assert len(values) == len(data), 'Duplicate summary/config key'
    return values


def table(path, columns):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter=';')
        assert reader.fieldnames and len(reader.fieldnames) == columns
        assert len(set(reader.fieldnames)) == columns
        data = list(reader)
    assert all(None not in r and all(value is not None for value in r.values()) for r in data), path.name
    return data


ready = []
warnings = []
for job in state['jobs']:
    assert job['status'] in ['LAUNCHED_AWAIT_USER_RESUME', 'RESULTS_COLLECTED']
    window, runtime = job['id'], lp(job['runtime'])
    expected = EXPECTED[window]
    logs = sorted(set((runtime / 'logs').glob('*.log')) | set((runtime / 'Tester/logs').glob('*.log')) |
                  set((runtime / 'Tester').glob('Agent-*/logs/*.log')))
    assert logs, 'No native logs'
    tester = '\n'.join(read_text(p) for p in (runtime / 'Tester/logs').glob('*.log'))
    combined = '\n'.join(read_text(p) for p in logs)
    assert re.search(r'last test passed with result "successfully finished"|automatic testing finished', tester, re.I), window
    assert not re.search(r'stopped by user', tester, re.I), 'User stop is not completion'
    assert f'CONTINUATION_SUMMARY rows={expected} ' in combined
    assert 'CONTINUATION_DIAGNOSTIC_READY orders_sent=0' in combined
    assert 'CONTINUATION_DIAGNOSTIC_CLOSED reason=1 orders_sent=0' in combined
    assert 'CONTINUATION_TEST_SUMMARY tests=36 failures=0' in combined, 'Native36 pure helper checks missing'
    assert re.search(r'final balance 5000\.00 USD', combined), 'No-order final balance mismatch'
    assert not re.search(r'INIT_CONTINUATION_[A-Z_]*(?:FAILED|EXISTS)|CONTINUATION_(?:TEST_FAIL|SCHEMA_ERROR)', combined), window
    if deployment.get('native_test_marker'):
        marker = re.escape(deployment['native_test_marker'])
        count = int(deployment['native_test_checks'])
        counter = deployment.get('native_test_counter', 'tests')
        assert re.search(marker + rf' {re.escape(counter)}={count} failures=0', combined), 'Native helper checks missing'
    sources = {suffix: common / (job['tag'] + '_' + suffix + '.csv') for suffix in ['continuation', 'targets', 'summary', 'config']}
    assert all(p.is_file() for p in sources.values()), window
    summary, config = key_values(sources['summary']), key_values(sources['config'])
    assert summary['schema'] == 'CONTINUATION_STRICT_QUOTES_V1'
    assert int(summary['cohort_rows']) == expected and int(summary['target_rows']) == expected * 7
    assert int(summary['csv_schema_errors']) == 0 and int(summary['orders_sent_by_observer']) == 0
    assert config['ea_version'] == '2.06' and config['symbol'] == 'XAUUSD+' and config['chart_tf'] == 'PERIOD_M1'
    assert config['cohort_file'] == job['cohort']['file_common_name'] and summary['source_csv'] == config['cohort_file']
    assert config['resolved_run_tag'] == job['tag'] and float(config['max_hours']) == 24
    assert config['tester'] in ['1', 'true'] and config['optimization'] in ['0', 'false']
    assert int(config['orders_sent']) == 0
    main = table(sources['continuation'], 71)
    target = table(sources['targets'], 18)
    cohort_path = lp(job['cohort']['file_common_path'])
    assert sha(cohort_path) == job['cohort']['sha256']
    cohort = rows(cohort_path)
    ids = {r['setup_id'] for r in cohort}
    assert len(main) == expected and len(ids) == expected and len({r['setup_id'] for r in main}) == expected
    assert {r['setup_id'] for r in main} == ids, 'Missing/new diagnostic cohort row'
    assert len(target) == expected * 7 and {r['setup_id'] for r in target} == ids
    target_sets = {}
    for row in target:
        target_sets.setdefault(row['setup_id'], []).append(row['target_name'])
    assert all(len(names) == len(set(names)) == 7 for names in target_sets.values())
    originals = {r['setup_id']: r for r in cohort}
    for row in main:
        source = originals[row['setup_id']]
        for key in ['entry_msc', 'entry_price', 'original_sl', 'direction', 'volume', 'risk_money', 'current_tp',
                    'native_exit_msc', 'native_exit_price', 'native_net_cash', 'native_net_r']:
            assert abs(float(row[key]) - float(source[key])) <= 1e-7, (row['setup_id'], key)
        assert row['native_exit_reason'] == source['native_exit_reason']
        assert int(row['deadline_msc']) == int(source['entry_msc']) + 86400000
    cache_after = {}
    for name, digest in job['cache_sha256'].items():
        cache_after[name] = sha(runtime / name)
        assert cache_after[name] == digest, 'Diagnostic runtime cache changed; preserve/review before collection acceptance'
    source_after = {}
    for name, digest in job['source_cache_before'].items():
        source_after[name] = sha(lp(name))
        assert source_after[name] == digest, 'Parent cached evidence changed'
    for key in ['censored', 'native_exit_unprobed', 'invalid_quotes', 'nonmonotonic_quotes']:
        if int(summary[key]):
            warnings.append({'window': window, 'kind': 'OBSERVER_QUALITY', 'field': key, 'value': int(summary[key])})
    if int(summary['started']) != expected:
        warnings.append({'window': window, 'kind': 'UNSTARTED_COHORT', 'expected': expected, 'started': int(summary['started'])})
    for path in logs:
        for line in read_text(path).splitlines():
            if re.search(r'no real ticks|generat.{0,25}ticks|mismatch|unmatched', line, re.I):
                warnings.append({'window': window, 'kind': 'NATIVE_JOURNAL', 'journal': path.name, 'line': line})
    ready.append((job, sources, logs, summary, cache_after, source_after))

# Write normal result state only after both jobs and original535 denominators pass.
manifest, completion = [], []
for job, sources, logs, summary, cache_after, source_after in ready:
    dest = lp(job['output']) / 'source'
    dest.mkdir(exist_ok=True)
    for name, path in sources.items():
        target = dest / path.name
        digest = sha(path)
        if target.exists():
            assert sha(target) == digest
        else:
            shutil.copyfile(path, target)
        assert sha(target) == digest
        manifest.append({'window': job['id'], 'kind': name, 'source': str(path), 'file': str(target).removeprefix('\\\\?\\'), 'sha256': digest})
    native = lp(job['output']) / 'native'
    native.mkdir(exist_ok=True)
    reports = [p for p in lp(job['runtime']).glob(job['tag'] + '*') if p.suffix.lower() in ['.htm', '.html', '.xml']]
    assert reports, 'Native report missing'
    private = read_text(lp(job['ini']))
    login = re.search(r'(?m)^Login=(\d+)\s*$', private)[1]
    for number, path in enumerate(list(logs) + reports):
        text = read_text(path).replace(login, '[REDACTED_ACCOUNT]')
        text = re.sub(r'\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b', '[REDACTED_IP]', text)
        text = re.sub(r'''(?i)(encoding\s*=\s*["'])utf-16''', r'\1utf-8', text)
        target = native / (path.name if path.suffix.lower() in ['.htm', '.html', '.xml'] else f'journal_{number:02}.log')
        if target.exists():
            assert target.read_text(encoding='utf-8') == text
        else:
            target.write_text(text, encoding='utf-8')
        manifest.append({'window': job['id'], 'kind': 'native_redacted', 'source': str(path),
                         'source_sha256': sha(path), 'file': str(target).removeprefix('\\\\?\\'), 'sha256': sha(target)})
    put(lp(job['output']) / 'cache_after.json', {'runtime_cache_sha256': cache_after, 'parent_source_cache_sha256': source_after})
    completion.append({'window': job['id'], 'expected_rows': job['expected_rows'], 'summary': summary,
                       'normal_native_end': True, 'orders_sent': 0, 'runtime_and_parent_cache_unchanged': True})
    job['status'] = 'RESULTS_COLLECTED'
put(out / 'result_manifest.json', manifest)
put(out / 'native_completion.json', completion)
put(out / 'data_quality_warnings.json', warnings)
put(out / 'data_quality_limits.json', {'pure_real_tick_certified': False,
    'historical_changed_exit_costs_estimated': False, 'both_entry_windows_previously_viewed': True,
    'inherited_2025_limits': 'Parent cached stream has known generated/mismatched minutes. Warning absence in current journals does not erase them.',
    'year2024h2_followup': 'Only188 H2 entries; runtime through2025.01.03 is follow-up, not extra2025 entry research.',
    'interpretation': 'Quote-path collection only. Not a native profit comparison, not validation of a new exit rule.'})
state['status'] = 'RESULTS_COLLECTED'
state['collected_at_utc'] = datetime.now(timezone.utc).isoformat()
state['native_performance'] = 'NO_ORDER_QUOTE_PATHS_COLLECTED_ANALYSIS_PENDING'
put(out / 'status.json', state)
put(latest, state)
print(json.dumps({'status': state['status'], 'diagnostic_jobs': 2, 'original_entries': 535, 'orders_sent': 0, 'terminal_started': False}))
