"""Freeze a two-window, four-pass tester run. Does not start processes."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt':
    ROOT = Path('\\\\?\\' + str(ROOT))
PRIOR = ROOT / 'reports/optimization/wave33_protected_runner_2024h2_2025'
RUN = ROOT / 'reports/optimization/wave33_nested_entry_2024h2_2025'
QA = ROOT / 'reports/qa/w33_nested_entry_20261128'
EA = 'Wave33NestedEntryVerifier'


def read(p):
    data = p.read_bytes()
    return data.decode('utf-16') if data[:2] in [b'\xff\xfe', b'\xfe\xff'] else data.decode('utf-8-sig')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def put(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def plain(path):
    return str(path).removeprefix('\\\\?\\')


def copy_checked(src, target, expected):
    assert sha(src) == expected, src
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
    assert sha(target) == expected, target


def preserve_failed_attempt(state):
    assert state['status'] == 'LAUNCHED_AWAIT_USER_RESUME'
    evidence = []
    for job in state['jobs']:
        runtime = Path(job['runtime'])
        report = runtime / (job['tag'] + '.xml')
        rows = list(ET.parse(report).iterfind('.//{urn:schemas-microsoft-com:office:spreadsheet}Row'))
        assert len(rows) == 1 and 'InpWaitForNestedM1' in ''.join(rows[0].itertext())
        logs = list((runtime / 'Tester/logs').glob('*.log'))
        assert logs
        journal = max(logs, key=lambda path: path.stat().st_mtime_ns)
        lines = [line.split('\t')[-1] for line in read(journal).splitlines()
                 if 'history check timeout' in line or 'no history data from' in line]
        assert len(lines) == 2, job['id']
        evidence.append(dict(id=job['id'], source_report_sha256=sha(report), source_tester_log_sha256=sha(journal),
                             completed_passes=0, observations=lines))
    failure = RUN / state['batch'] / 'history_timeout.json'
    assert not failure.exists()
    put(failure, dict(batch=state['batch'], status='NO_PASSES_HISTORY_CHECK_TIMEOUT', windows=evidence))
    return evidence


def main(retry=False):
    previous = json.loads(read(PRIOR / 'latest.json'))
    assert previous['status'] == 'ANALYSIS_COMPLETE_DO_NOT_ADOPT'
    latest = RUN / 'latest.json'
    assert retry == latest.exists()
    failed = json.loads(read(latest)) if retry else None
    if failed:
        preserve_failed_attempt(failed)
    log = read(QA / 'compile.log')
    assert re.search(r'Result:\s+0 errors,\s+0 warnings', log)
    binary = ROOT / f'mql/Experts/{EA}.ex5'
    assert binary.stat().st_mtime_ns >= binary.with_suffix('.mq5').stat().st_mtime_ns
    geometry = ROOT / 'reports/backtest/analysis/wave33_nested_entry_20261128/summary.json'
    cases = json.loads(read(geometry))
    for window, n in [('year2025', 472), ('year2024h2', 253)]:
        assert cases[window]['signals'] == n and cases[window]['counts']['LATER_BAR'] > 0
    old_deployment = json.loads(read(Path('\\\\?\\' + previous['output']) / 'deployment.json'))
    for name, digest in old_deployment['files_sha256'].items():
        assert sha(ROOT / name) == digest, name

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    token = uuid.uuid4().hex[:8]
    batch = f'{stamp}_UTC_{token}'
    out = RUN / batch
    out.mkdir(parents=True)
    runtime_root = Path('D:/CodexMT5Wave33Nested') / batch
    seed_symbols = Path('D:/CodexMT5Wave33H1Wait/20261029_050414_UTC_c2978fbf/off/bases/Bybit-Live/symbols')
    plan = ROOT / 'knowledge/experiments/2026-11-28-wave33-nested-m1-entry-plan.md'
    files = [binary, binary.with_suffix('.mq5'), ROOT / 'mql/Include/Wave33Visual/NestedEntryEngine.mqh',
             plan, geometry, QA / 'compile.log', Path(__file__).with_name('build_source.py'),
             Path(__file__).with_name('trigger_methods.txt'), Path(__file__).with_name('diagnose.py'), Path(__file__)]
    files = [ROOT / Path(plain(path)).relative_to(Path(plain(ROOT))) for path in files]
    frozen = {}
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        frozen[rel] = sha(p)
        copy_checked(p, out / 'frozen' / rel, frozen[rel])

    jobs = []
    for old, port in zip(previous['jobs'], [40100, 40110], strict=True):
        window = old['id']
        runtime = runtime_root / window
        src = Path(old['runtime'])
        for name in ('terminal64.exe', 'metatester64.exe'):
            copy_checked(src / name, runtime / name, old['artifact_sha256'][name])
        for name in ('accounts.dat', 'servers.dat'):
            path = src / 'config' / name
            copy_checked(path, runtime / 'config' / name, sha(path))
        assert len(old['cache_sha256']) == (15 if window == 'year2025' else 11)
        cache = old['cache_sha256'].copy()
        warmup = {}
        if retry:
            directory = Path('bases/Bybit-Live/history/XAUUSD+')
            earlier = {'year2025': ('2022', '2023'), 'year2024h2': ('2021', '2022')}
            for year in earlier[window]:
                rel = (directory / (year + '.hcc')).as_posix()
                assert rel not in cache
                warmup[rel] = sha(src / rel)
            cache.update(warmup)
        for name, digest in cache.items():
            assert Path(name).suffix in ['.tkc', '.hcc'] and not Path(name).name.startswith('2026')
            copy_checked(src / name, runtime / name, digest)
        assert {p.relative_to(seed_symbols).as_posix() for p in seed_symbols.rglob('*') if p.is_file()} == set(old['symbols_sha256'])
        for name, digest in old['symbols_sha256'].items():
            copy_checked(seed_symbols / name, runtime / 'bases/Bybit-Live/symbols' / name, digest)
        target = runtime / f'MQL5/Experts/{EA}.ex5'
        copy_checked(binary, target, sha(binary))

        settings = old['inputs'].copy()
        assert settings.pop('InpProtectAndRun') == 'false||false||0||true||Y'
        tag = f'w33ne_{stamp}_{token[:4]}_{window[6:8]}'
        assert len(tag) <= 30
        settings.update(InpWaitForNestedM1='false||false||0||true||Y', InpRunTag=tag)
        assert len(settings) == 86
        assert [key for key, value in settings.items() if value.endswith('||Y')] == ['InpWaitForNestedM1']
        profile = runtime / 'MQL5/Profiles/Tester' / (tag + '.set')
        profile.parent.mkdir(parents=True)
        profile.write_text(''.join(key + '=' + value + '\n' for key, value in settings.items()), encoding='ascii')
        init = read(src / 'config/common.ini')
        assert re.search(r'(?m)^Server=Bybit-Live\s*$', init)
        login = re.search(r'(?m)^Login=(\d+)\s*$', init).group(1)
        private = f'[Common]\nLogin={login}\nServer=Bybit-Live\nProxyEnable=0\nCertInstall=0\nKeepPrivate=0\nNewsEnable=0\n'
        public = '\n'.join(read(Path('\\\\?\\' + old['output']) / 'tester_public.ini').splitlines()) + '\n'
        for option, value in [('Expert', EA + '.ex5'), ('ExpertParameters', profile.name),
                              ('Report', tag + '.xml'), ('Port', str(port))]:
            public, count = re.subn(r'(?m)^' + option + r'=[^\r\n]*', lambda m: option + '=' + value, public)
            assert count == 1, option
        assert 'AllowLiveTrading=0' in public and 'UseRemote=0' in public and 'UseCloud=0' in public
        ini = runtime / (tag + '.ini')
        ini.write_text(private + public, encoding='ascii')
        (runtime / 'config/common.ini').write_text(private + public.split('[Tester]')[0], encoding='ascii')
        job_out = out / window
        job_out.mkdir()
        shutil.copyfile(profile, job_out / 'inputs.set')
        (job_out / 'tester_public.ini').write_text(public, encoding='ascii')
        jobs.append(dict(id=window, status='PREPARED', output=plain(job_out), runtime=str(runtime),
                         tag=tag, ini=str(ini), port=port, start=old['start'], end=old['end'],
                         entry_cutoff=old['entry_cutoff'], expected_passes=2,
                         files_sha256={p.relative_to(runtime).as_posix(): sha(p) for p in [ini, target, profile]},
                         cache_sha256=cache, warmup_added_sha256=warmup, symbols_sha256=old['symbols_sha256']))

    state = dict(status='PREPARED', batch=batch, jobs=jobs, output=plain(out),
                 previous_off_reference=previous['output'], symbol='XAUUSD+', period='M5->M1',
                 expected_passes=4, single_changed_parameter='InpWaitForNestedM1',
                 frozen_sha256=frozen, compiler_errors=0, compiler_warnings=0,
                 observed_source_hashes_unchanged=len(old_deployment['files_sha256']),
                 native_off_parity='PENDING', existing_data_limits=True, stop_after_launch=True)
    if failed:
        state['retry_of'] = failed['batch']
        state['retry_change'] = 'Earlier M1 history from the last successful runtimes; normalize INI line endings'
    put(out / 'status.json', state)
    put(RUN / 'latest.json', state)
    print(json.dumps(dict(status=state['status'], batch=batch, passes=4)))


def verify():
    state = json.loads(read(RUN / 'latest.json'))
    assert state['status'] == 'PREPARED' and len(state['jobs']) == 2
    output = RUN / state['batch']
    assert state == json.loads(read(output / 'status.json'))
    for rel, expected in state['frozen_sha256'].items():
        assert sha(ROOT / rel) == sha(output / 'frozen' / rel) == expected, rel
    for job in state['jobs']:
        runtime = Path(job['runtime'])
        for group in ['files_sha256', 'cache_sha256', 'symbols_sha256']:
            base = runtime / 'bases/Bybit-Live/symbols' if group == 'symbols_sha256' else runtime
            for rel, expected in job[group].items():
                assert sha(base / rel) == expected, rel
    print(f"Verified frozen files and caches for {state['batch']}")


if __name__ == '__main__':
    if sys.argv[1:] == ['--verify']:
        verify()
    elif sys.argv[1:] == ['--retry-history-timeout']:
        main(retry=True)
    else:
        assert not sys.argv[1:]
        main()
