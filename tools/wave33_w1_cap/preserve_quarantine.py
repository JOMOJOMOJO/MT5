"""Preserve a completed run rejected by the original control-parity gate.

Never starts MT5, weakens the collector, or marks these data accepted.
"""
from pathlib import Path
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
LATEST = ROOT / 'reports/optimization/wave33_w1_cap_2025/latest.json'
state = json.loads(LATEST.read_text(encoding='utf-8-sig'))
BATCH = Path(state['output'])
if os.name == 'nt' and not str(BATCH).startswith('\\\\?\\'):
    BATCH = Path('\\\\?\\' + str(BATCH))
OUT = BATCH / 'quarantine'
RUNTIME = Path(state['job']['runtime'])
COMMON = Path(os.environ['APPDATA']) / 'MetaQuotes/Terminal/Common/Files'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_text(path):
    b = path.read_bytes()
    enc = 'utf-16' if b[:2] in (b'\xff\xfe', b'\xfe\xff') else ('utf-16-le' if b.count(b'\0') > len(b)//5 else 'utf-8-sig')
    return b.decode(enc)


private = read_text(Path(state['job']['ini']))
login = re.search(r'(?m)^Login=(\d+)\s*$', private)
assert login


def redact(text):
    text = text.replace(login[1], '[REDACTED_ACCOUNT]')
    text = re.sub(r'(?im)(\b(?:login|account|password|investor|authorization)\s*[:=]\s*)[^\r\n]*', r'\1[REDACTED]', text)
    return re.sub(r'\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b', '[REDACTED_IP]', text)


manifest = []


def preserve(source, dest, mode='original'):
    source_hash = sha(source)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if mode == 'original':
        if not dest.exists():
            shutil.copyfile(source, dest)
        assert sha(dest) == source_hash, str(dest)
    else:
        value = redact(read_text(source))
        value = re.sub(r'''(?i)(encoding\s*=\s*["'])utf-16''', r'\1utf-8', value)
        value = re.sub(r'''(?i)(charset\s*=\s*["']?)utf-16''', r'\1utf-8', value)
        if dest.exists():
            assert dest.read_text(encoding='utf-8') == value
        else:
            dest.write_text(value, encoding='utf-8')
    assert sha(source) == source_hash, 'Source changed during quarantine archive'
    manifest.append({'source': str(source), 'source_sha256': source_hash,
                     'file': dest.relative_to(BATCH).as_posix(), 'sha256': sha(dest),
                     'size': dest.stat().st_size, 'mode': mode})


assert state['status'] in ('LAUNCHED_AWAIT_USER_RESUME', 'VALIDATION_BLOCKED_CONTROL_PARITY')
configs = sorted(COMMON.glob(state['tag_prefix'] + '*_config.csv'))
assert len(configs) == 2
main_logs = sorted((RUNTIME / 'Tester/logs').glob('*.log'))
assert any(re.search(r'optimization finished, total passes 2\b', read_text(p), re.I) for p in main_logs)
assert not any('stopped by user' in read_text(p) for p in main_logs)
by_arm = {}
for config in configs:
    with config.open(encoding='utf-8-sig', newline='') as f:
        values = {row['parameter']: row['value'] for row in csv.DictReader(f, delimiter=';')}
    arm = 'cap_on' if values['cap_tp_at_wave1'] in ('true', '1') else 'cap_off'
    assert arm not in by_arm
    tag = config.name.removesuffix('_config.csv')
    sources = set(COMMON.glob(tag + '*.csv'))
    safe = re.sub('[^A-Za-z0-9_-]', '_', tag[:80])
    policy = COMMON / (safe + '_h1efficiency_policy_tests.csv')
    assert policy.exists()
    sources.add(policy)
    for kind in ('lower_bars', 'upper_bars'):
        assert sha(COMMON / (tag + '_' + kind + '.csv')) == state['baseline_bars_sha256'][kind]['sha256']
    for p in sorted(sources):
        preserve(p, OUT / arm / 'source' / p.name)
    by_arm[arm] = {'tag': tag, 'source_files': len(sources)}
    for p in state['passes']:
        if p['id'] == arm:
            p['tag'] = tag
            p['native_status'] = 'COMPLETED_QUARANTINED_CONTROL_PARITY_FAILED'

logs = set(main_logs) | set((RUNTIME / 'logs').glob('*.log'))
for d in (RUNTIME / 'Tester').glob('Agent-*'):
    logs.update((d / 'logs').glob('*.log'))
for i, p in enumerate(sorted(logs), 1):
    preserve(p, OUT / 'native' / f'journal_{i:02}.log', 'redacted_utf8')
for p in sorted(RUNTIME.glob(state['tag_prefix'] + '*')):
    if p.suffix.lower() in ('.xml', '.htm', '.html'):
        preserve(p, OUT / 'native' / p.name, 'redacted_utf8')
    elif p.suffix.lower() in ('.png', '.gif'):
        preserve(p, OUT / 'native' / p.name)

record = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
          'status': 'QUARANTINED_CONTROL_ECONOMIC_PARITY_FAILED',
          'batch': state['batch'], 'completed_passes': 2, 'full_year_bar_hashes': 'MATCH_PREVIOUS_BOTH_ARMS',
          'failed_collector_gate': 'CapOFF failed prior native RR1 economic parity',
          'normal_result_collection_accepted': False, 'adoption_allowed': False,
          'files': manifest, 'arms': by_arm, 'tester_or_compiler_launched': False}
(BATCH / 'quarantine_manifest.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
state['status'] = 'VALIDATION_BLOCKED_CONTROL_PARITY'
state['native_performance'] = 'QUARANTINED_DESCRIPTIVE_ONLY_CONTROL_ECONOMIC_DRIFT'
state['quarantine_manifest'] = 'quarantine_manifest.json'
state['completed_passes'] = 2
state['normal_result_collection_accepted'] = False
for p in (LATEST, BATCH / 'status.json'):
    p.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': record['status'], 'files': len(manifest), 'arms': by_arm}))
