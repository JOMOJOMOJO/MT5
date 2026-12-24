"""Freeze the four-pass full-volume profit-protection comparison; never launch."""
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import uuid

from common import ROOT, RUN, QA, load, put, sha, tree, read_text

RUN.mkdir(parents=True, exist_ok=True)
assert not (RUN / 'latest.json').exists(), 'Never replace a prepared/active/results pointer'
deployment_path = QA / 'deployment.json'
dep = load(deployment_path)
assert dep['qa_status'] == 'BUILD_STATIC_PASS_NATIVE_PENDING'
for name, digest in dep['files_sha256'].items():
    assert sha(ROOT / name) == digest, name
compile_log = ROOT / dep.get('compile_log', 'reports/qa/w33_protected_runner_20261107/ea_compile.log')
assert re.search(r'Result:\s+0 errors,\s+0 warnings', read_text(compile_log)), 'Compiler pass missing'
binary = ROOT / 'mql/Experts/Wave33ProtectedRunnerVerifier.ex5'
source = binary.with_suffix('.mq5')
assert binary.is_file() and binary.stat().st_mtime >= source.stat().st_mtime
assert dep['files_sha256'][binary.relative_to(ROOT).as_posix()] == sha(binary)

preset = ROOT / 'presets/wave33/Wave33ProtectedRunner_v207_B_OPT.set'
lines = [line for line in preset.read_text(encoding='utf-8-sig').splitlines() if line and not line.startswith(';')]
settings = dict(line.split('=', 1) for line in lines)
assert len(lines) == len(settings) == 86
assert [key for key, value in settings.items() if value.endswith('||Y')] == ['InpProtectAndRun']
assert settings['InpProtectAndRun'] == 'false||false||0||true||Y'
for key, expected in {'InpReduceHighRelativeCostRisk': 'true', 'InpCapTPAtWave1': 'true', 'InpRewardR': '1.0',
                      'InpRelativeCostThreshold': '0.0305', 'InpHighRelativeCostMultiplier': '0.5',
                      'InpScaleOut': 'false', 'InpStepSL': 'false', 'InpExtendTPToWave1': 'false',
                      'InpExitOnOppositeWave1': 'false', 'InpCloseBeforeWeekend': 'false', 'InpMaxHoldHours': '24.0',
                      'InpEnableTesterOrders': 'true', 'InpFixedEntryRRAudit': 'false'}.items():
    assert settings[key] == expected, (key, settings[key])

parent_base = ROOT / 'reports/backtest/runs/wave33_continuation_2024h2_2025'
parent = load(parent_base / 'latest.json')
assert parent['status'] == 'ANALYSIS_COMPLETE_NO_EXIT_CHANGE'
parent_jobs = {job['id']: job for job in parent['jobs']}
assert set(parent_jobs) == {'year2025', 'year2024h2'}
symbols_seed = Path('D:/CodexMT5Wave33H1Wait/20261029_050414_UTC_c2978fbf/off/bases/Bybit-Live/symbols')
symbol_hashes = tree(symbols_seed)
assert symbol_hashes == parent_jobs['year2025']['symbols_sha256'] == parent_jobs['year2024h2']['symbols_sha256']

sources = {}
total_bytes = 0
for window in ['year2025', 'year2024h2']:
    job = parent_jobs[window]
    runtime = Path(job['runtime'])
    cache = job['cache_sha256']
    assert len(cache) == (15 if window == 'year2025' else 11)
    for name, digest in cache.items():
        basename = Path(name).name
        assert basename.endswith(('.hcc', '.tkc')) and not basename.startswith('2026'), 'Protected2026 payload must not be read'
        assert sha(runtime / name) == digest, (window, name)
        total_bytes += (runtime / name).stat().st_size
    binaries = {name: sha(runtime / name) for name in ['terminal64.exe', 'metatester64.exe']}
    assert all(binaries[name] == job['artifact_sha256'][name] for name in binaries)
    sources[window] = {'runtime': runtime, 'cache': cache, 'binary': binaries}
assert sources['year2025']['binary'] == sources['year2024h2']['binary']
assert shutil.disk_usage('D:/').free > total_bytes + (2 << 30)
assert shutil.disk_usage(Path.cwd().anchor).free > (1 << 30)

stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
token = uuid.uuid4().hex[:8]
batch = stamp + '_UTC_' + token
out = RUN / batch
runtime_root = Path('D:/CodexMT5Wave33ProtectedRunner') / batch
assert not out.exists() and not runtime_root.exists()
out.mkdir()
jobs = []
for window, start, end, cutoff, port, code in [
        ('year2025', '2025.01.01', '2026.01.01', '2026.01.01 00:00:00', 40000, '25'),
        ('year2024h2', '2024.07.01', '2025.01.03', '2025.01.01 00:00:00', 40010, '24')]:
    seed = sources[window]['runtime']
    runtime = runtime_root / window
    for directory in ['config', 'MQL5/Experts', 'MQL5/Profiles/Tester']:
        (runtime / directory).mkdir(parents=True, exist_ok=True)
    for name in ['terminal64.exe', 'metatester64.exe']:
        shutil.copyfile(seed / name, runtime / name)
    for name in ['accounts.dat', 'servers.dat']:
        shutil.copyfile(seed / 'config' / name, runtime / 'config' / name)
    identity = read_text(seed / 'config/common.ini')
    server = re.search(r'(?m)^Server=(.+)$', identity)[1].strip()
    login = re.search(r'(?m)^Login=(\d+)\s*$', identity)[1]
    assert server == 'Bybit-Live'
    symbols_target = runtime / 'bases/Bybit-Live/symbols'
    shutil.copytree(symbols_seed, symbols_target)
    assert tree(symbols_target) == symbol_hashes
    for name, digest in sources[window]['cache'].items():
        dest = runtime / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(seed / name, dest)
        assert sha(dest) == digest
    target_binary = runtime / 'MQL5/Experts/Wave33ProtectedRunnerVerifier.ex5'
    shutil.copyfile(binary, target_binary)
    tag = 'w33pr_' + stamp + '_' + token[:4] + '_' + code
    assert len(tag) <= 30
    values = dict(settings, InpRunTag=tag, InpEntryCutoff=cutoff)
    set_path = runtime / 'MQL5/Profiles/Tester' / (tag + '.set')
    set_path.write_text(''.join(key + '=' + value + '\n' for key, value in values.items()), encoding='ascii')
    job_out = out / window
    job_out.mkdir()
    shutil.copyfile(set_path, job_out / 'inputs.set')
    disabled = '[Experts]\nEnabled=0\nAllowLiveTrading=0\nAllowDllImport=0\n'
    private = f'[Common]\nLogin={login}\nServer={server}\nProxyEnable=0\nCertInstall=0\nKeepPrivate=0\nNewsEnable=0\n'
    public = disabled + f'''[Tester]
Expert=Wave33ProtectedRunnerVerifier.ex5
ExpertParameters={set_path.name}
Symbol=XAUUSD+
Period=M1
Model=4
ExecutionMode=0
Optimization=1
OptimizationCriterion=0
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
Report={tag}.xml
'''
    ini = runtime / (tag + '.ini')
    ini.write_text(private + public, encoding='ascii')
    (runtime / 'config/common.ini').write_text(private + disabled, encoding='ascii')
    (job_out / 'tester_public.ini').write_text(public, encoding='ascii')
    artifacts = [runtime / 'terminal64.exe', runtime / 'metatester64.exe', target_binary, set_path]
    jobs.append({'id': window, 'status': 'PREPARED', 'runtime': str(runtime), 'output': str(job_out).removeprefix('\\\\?\\'),
        'tag': tag, 'ini': str(ini), 'ini_sha256': sha(ini), 'port': port, 'start': start, 'end': end,
        'entry_cutoff': cutoff, 'expected_passes': 2, 'inputs': values,
        'artifact_sha256': {p.relative_to(runtime).as_posix(): sha(p) for p in artifacts},
        'cache_sha256': dict(sources[window]['cache']), 'symbols_sha256': dict(symbol_hashes),
        'source_runtime': str(seed), 'source_cache_sha256': dict(sources[window]['cache']),
        'shared_guard_name': 'w33rrisk_contract_' + tag + '.txt'})

for window, source_info in sources.items():
    assert all(sha(source_info['runtime'] / name) == digest for name, digest in source_info['cache'].items()), window
assert tree(symbols_seed) == symbol_hashes
for name, digest in dep['files_sha256'].items():
    path = ROOT / name
    assert sha(path) == digest, name
    target = out / 'frozen' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)
    assert sha(target) == digest
shutil.copyfile(deployment_path, out / 'deployment.json')
shutil.copyfile(RUN / 'PLAN.md', out / 'PLAN.md')
state = {'status': 'PREPARED', 'batch': batch, 'output': str(out).removeprefix('\\\\?\\'), 'jobs': jobs,
    'optimization': 1, 'expected_passes': 4, 'single_changed_parameter': 'InpProtectAndRun',
    'symbol': 'XAUUSD+', 'source_server': 'Bybit-Live', 'common_files': str(Path(__import__('os').environ['APPDATA']) / 'MetaQuotes/Terminal/Common/Files'),
    'deployment_sha256': sha(out / 'deployment.json'), 'stop_after_launch': True, 'auto_analysis': False,
    'native_performance': 'NOT_RUN', 'historical_cost_fidelity': 'NOT_ESTABLISHED',
    'data_quality': 'USER_ACCEPTED_EXISTING_GENERATED_DISCARDED_TICK_LIMITATIONS_FOR_FIXED_COMPARISON; NOT_PURE_REAL_TICKS',
    'data_repair_or_exclusion': False, 'protected_2026_payload_read': False,
    'year2024h2_followup': 'Only entries strictly before2025Jan1; manage existing positions throughJan2; no new2025 orders',
    'boundary_policy': 'Record native test-end/open-position censoring separately; do not relabel as ordinary24h exits',
    'comparison_policy': 'COMMON_OBSERVED_COST_CONTRACT; actual native fees and changed entry/quantity paths; no fixed535-entry promise'}
put(out / 'status.json', state)
put(RUN / 'latest.json', state)
print(__import__('json').dumps({'status': 'PREPARED', 'batch': batch, 'expected_passes': 4, 'terminal_started': False}))
