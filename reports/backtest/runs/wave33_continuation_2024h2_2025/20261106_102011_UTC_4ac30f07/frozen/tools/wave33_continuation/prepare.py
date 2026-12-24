"""Freeze two no-order quote-path jobs. Never starts a terminal or compiler."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import csv
import re
import shutil
import uuid

from common import ROOT, RUN, QA, EXPECTED, COHORT_FIELDS, load, put, sha, tree, relative, read_text, rows

parser = argparse.ArgumentParser()
parser.add_argument('--cohort-manifest', default='reports/qa/w33_continuation_20261106/cohort_manifest.json')
parser.add_argument('--qa-manifest', default='reports/qa/w33_continuation_20261106/deployment.json')
args = parser.parse_args()
RUN.mkdir(parents=True, exist_ok=True)
assert not (RUN / 'latest.json').exists(), 'Never replace a prepared/active/result experiment pointer'
cohort_path, deploy_path = relative(args.cohort_manifest), relative(args.qa_manifest)
cohort_manifest, deployment = load(cohort_path), load(deploy_path)
assert deployment['status'] == 'BUILD_STATIC_INDEPENDENT_REVIEW_PASS'
assert cohort_manifest['symbol'] == 'XAUUSD+'
for name, digest in deployment['files_sha256'].items():
    assert sha(relative(name)) == digest, name
compile_log = relative(deployment['compile_log'])
assert re.search(r'Result:\s+0 errors,\s+0 warnings', read_text(compile_log)), 'Compiler pass missing'
review_path = relative(deployment['independent_review'])
assert sha(review_path) == deployment['independent_review_sha256']
review = load(review_path)
assert review['status'].startswith('PASS') and not review['errors']
binary = ROOT / 'mql/Experts/Wave33ContinuationDiagnostic.ex5'
source = binary.with_suffix('.mq5')
assert binary.is_file() and binary.stat().st_mtime >= source.stat().st_mtime
assert deployment['files_sha256'][binary.relative_to(ROOT).as_posix()] == sha(binary)
windows = {w['id']: w for w in cohort_manifest['windows']}
assert set(windows) == set(EXPECTED)
cohorts = {}
for window, count in EXPECTED.items():
    meta = windows[window]
    path = relative(meta['file'])
    assert meta['rows'] == count and sha(path) == meta['sha256']
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter=';')
        assert reader.fieldnames == COHORT_FIELDS
        data = list(reader)
    assert len(data) == count and len({r['setup_id'] for r in data}) == count
    times = [int(r['entry_msc']) for r in data]
    assert times == sorted(times)
    assert all((datetime.fromtimestamp(t / 1000, timezone.utc).year == (2025 if window == 'year2025' else 2024)) for t in times)
    cohorts[window] = path

previous = load(ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6/status.json')
assert previous['status'] == 'ANALYSIS_COMPLETE_RESEARCH_CANDIDATE_NOT_ADOPTED'
parent_jobs = {j['id']: j for j in previous['jobs']}
seed_symbols = Path('D:/CodexMT5Wave33H1Wait/20261029_050414_UTC_c2978fbf/off/bases/Bybit-Live/symbols')
symbol_hashes = tree(seed_symbols)
assert symbol_hashes == parent_jobs['year2025']['symbols_sha256'] == parent_jobs['year2024h2']['symbols_sha256']
native_root = Path('D:/CodexMT5Wave33Continuation')
sources = {}
total_cache_bytes = 0
for window in EXPECTED:
    parent = parent_jobs[window]
    runtime = Path(parent['runtime'])
    cache = {}
    for name, digest in parent['cache_sha256'].items():
        # Allow only parent frozen cache list; never enumerate/read 2026 payload.
        basename = Path(name).name
        assert not basename.startswith('2026') and basename.endswith(('.hcc', '.tkc'))
        assert sha(runtime / name) == digest, (window, name)
        cache[name] = digest
        total_cache_bytes += (runtime / name).stat().st_size
    assert len(cache) == (15 if window == 'year2025' else 9)
    cache_files = {name: runtime / name for name in cache}
    if window == 'year2024h2':
        # Follow only the frozen H2 entries beyond their final24h deadline.
        # Jan1 holiday may require a later first quote. No2025 entry is added.
        next_seed = Path(parent_jobs['year2025']['runtime'])
        for name in ['bases/Bybit-Live/history/XAUUSD+/2025.hcc', 'bases/Bybit-Live/ticks/XAUUSD+/202501.tkc']:
            digest = parent_jobs['year2025']['cache_sha256'][name]
            assert sha(next_seed / name) == digest
            cache[name] = digest
            cache_files[name] = next_seed / name
            total_cache_bytes += (next_seed / name).stat().st_size
    for name in ['terminal64.exe', 'metatester64.exe']:
        assert sha(runtime / name) == parent['artifact_sha256'][name]
    sources[window] = (runtime, cache, cache_files)
assert shutil.disk_usage('D:/').free > total_cache_bytes + (2 << 30)

stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
token = uuid.uuid4().hex[:8]
batch = stamp + '_UTC_' + token
out, runtime_root = RUN / batch, native_root / batch
assert not out.exists() and not runtime_root.exists()
out.mkdir()
common = Path(__import__('os').environ['APPDATA']) / 'MetaQuotes/Terminal/Common/Files'
common.mkdir(parents=True, exist_ok=True)
jobs = []
for window, start, end, port, code in [('year2025', '2025.01.01', '2026.01.01', 39900, '25'),
                                       ('year2024h2', '2024.07.01', '2025.01.03', 39910, '24')]:
    seed, cache, cache_files = sources[window]
    runtime = runtime_root / window
    for part in ['config', 'MQL5/Experts', 'MQL5/Profiles/Tester']:
        (runtime / part).mkdir(parents=True, exist_ok=True)
    for name in ['terminal64.exe', 'metatester64.exe']:
        shutil.copyfile(seed / name, runtime / name)
    for name in ['accounts.dat', 'servers.dat']:
        shutil.copyfile(seed / 'config' / name, runtime / 'config' / name)
    identity = read_text(seed / 'config/common.ini')
    server = re.search(r'(?m)^Server=(.+)$', identity)[1].strip()
    login = re.search(r'(?m)^Login=(\d+)\s*$', identity)[1]
    assert server == 'Bybit-Live'
    symbols = runtime / 'bases/Bybit-Live/symbols'
    shutil.copytree(seed_symbols, symbols)
    assert tree(symbols) == symbol_hashes
    for name, digest in cache.items():
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cache_files[name], target)
        assert sha(target) == digest
    target_binary = runtime / 'MQL5/Experts' / binary.name
    shutil.copyfile(binary, target_binary)
    tag = 'w33ct_' + stamp + '_' + token[:4] + '_' + code
    assert len(tag) <= 30
    cohort_name = tag + '_cohort.csv'
    cohort_common = common / cohort_name
    assert not cohort_common.exists()
    shutil.copyfile(cohorts[window], cohort_common)
    assert sha(cohort_common) == windows[window]['sha256']
    inputs = {'InpCohortFile': cohort_name, 'InpRunTag': tag, 'InpMaxHours': '24.0'}
    settings = runtime / 'MQL5/Profiles/Tester' / (tag + '.set')
    settings.write_text(''.join(k + '=' + v + '\n' for k, v in inputs.items()), encoding='ascii')
    job_out = out / window
    job_out.mkdir()
    shutil.copyfile(settings, job_out / 'inputs.set')
    shutil.copyfile(cohorts[window], job_out / 'cohort.csv')
    disabled = '[Experts]\nEnabled=0\nAllowLiveTrading=0\nAllowDllImport=0\n'
    private = f'[Common]\nLogin={login}\nServer={server}\nProxyEnable=0\nCertInstall=0\nKeepPrivate=0\nNewsEnable=0\n'
    public = disabled + f'''[Tester]
Expert={binary.name}
ExpertParameters={settings.name}
Symbol=XAUUSD+
Period=M1
Model=4
ExecutionMode=0
Optimization=0
ForwardMode=0
FromDate={start}
ToDate={end}
Deposit=5000
Currency=USD
Leverage=100
UseLocal=1
UseRemote=0
UseCloud=0
Port={port}
Visual=0
ReplaceReport=0
ShutdownTerminal=1
Report={tag}.htm
'''
    ini = runtime / (tag + '.ini')
    ini.write_text(private + public, encoding='ascii')
    (runtime / 'config/common.ini').write_text(private + disabled, encoding='ascii')
    (job_out / 'tester_public.ini').write_text(public, encoding='ascii')
    artifacts = [runtime / 'terminal64.exe', runtime / 'metatester64.exe', target_binary, settings]
    jobs.append({'id': window, 'status': 'PREPARED', 'runtime': str(runtime), 'output': str(job_out).removeprefix('\\\\?\\'),
                 'tag': tag, 'ini': str(ini), 'ini_sha256': sha(ini), 'port': port, 'start': start, 'end': end,
                 'expected_rows': EXPECTED[window], 'expected_passes': 1, 'inputs': inputs,
                 'artifact_sha256': {p.relative_to(runtime).as_posix(): sha(p) for p in artifacts},
                 'cache_sha256': cache, 'symbols_sha256': symbol_hashes,
                 'cohort': {'file_common_name': cohort_name, 'file_common_path': str(cohort_common),
                            'sha256': sha(cohort_common), 'rows': EXPECTED[window]},
                 'source_runtime': str(seed), 'source_cache_before': {str(cache_files[name]): digest for name, digest in cache.items()},
                 'entry_window_start': start, 'entry_window_end_exclusive': '2026.01.01' if window == 'year2025' else '2025.01.01',
                 'followup_end_exclusive': end})

for window, (seed, cache, cache_files) in sources.items():
    assert all(sha(cache_files[name]) == digest for name, digest in cache.items()), window
assert tree(seed_symbols) == symbol_hashes
for name, digest in deployment['files_sha256'].items():
    path = relative(name)
    assert sha(path) == digest, name
    target = out / 'frozen' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)
    assert sha(target) == digest
shutil.copyfile(deploy_path, out / 'deployment.json')
shutil.copyfile(cohort_path, out / 'cohort_manifest.json')
shutil.copyfile(RUN / 'PLAN.md', out / 'PLAN.md')
state = {'status': 'PREPARED', 'batch': batch, 'output': str(out).removeprefix('\\\\?\\'), 'jobs': jobs,
         'optimization': 0, 'expected_passes': 2, 'expected_rows': 535, 'orders_sent': 0,
         'source_server': 'Bybit-Live', 'symbol': 'XAUUSD+', 'model': 4, 'common_files': str(common),
         'deployment_sha256': sha(out / 'deployment.json'), 'cohort_manifest_sha256': sha(out / 'cohort_manifest.json'),
         'stop_after_launch': True, 'auto_analysis': False,
         'diagnostic_scope': 'FIXED535_ENTRY_BIDASK_CONTINUATION_ONLY_NO_ORDER_OR_PROFITABILITY_CLAIM',
         'native_performance': 'NO_ORDER_DIAGNOSTIC_NOT_RUN', 'historical_cost_fidelity': 'NOT_ESTABLISHED',
         'data_quality': 'Cached parent streams; known generated/mismatch limitations retained; no pure-real-tick claim'}
put(out / 'status.json', state)
put(RUN / 'latest.json', state)
print(__import__('json').dumps({'status': 'PREPARED', 'batch': batch, 'expected_passes': 2, 'expected_rows': 535, 'terminal_started': False}))
