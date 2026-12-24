"""Protect prior EAs/evidence and create fixed presets; never launch MT5."""
from pathlib import Path
import hashlib
import json
import os

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
QA = ROOT / 'reports/qa/w33_protected_runner_20261107'
QA.mkdir(parents=True, exist_ok=True)


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


protected_path = QA / 'protected_before.json'
if not protected_path.exists():
    files = list((ROOT / 'mql/Experts').glob('Wave33*.mq5')) + list((ROOT / 'mql/Experts').glob('Wave33*.ex5'))
    files += list((ROOT / 'mql/Include/Wave33Visual').glob('*.mqh')) + list((ROOT / 'presets/wave33').glob('*'))
    for run in ['reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6',
                'reports/backtest/runs/wave33_continuation_2024h2_2025/20261106_102011_UTC_4ac30f07']:
        base = ROOT / run
        files += list((base / 'analysis').glob('*')) + [base / 'status.json', base.parent / 'latest.json']
    files += list((ROOT / 'reports/qa/w33_current_20261106').glob('*'))
    files = [p for p in files if p.is_file() and not p.name.startswith(('ProtectedRunner', 'Wave33ProtectedRunner'))]
    protected_path.write_text(json.dumps({p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(files)}, indent=2) + '\n', encoding='utf-8')
before = json.loads(protected_path.read_text(encoding='utf-8-sig'))
for name, digest in before.items():
    assert sha(ROOT / name) == digest, name

template = ROOT / 'presets/wave33/Wave33RelativeCostRisk_v204_B_ON.set'
settings = dict(line.split('=', 1) for line in template.read_text(encoding='utf-8-sig').splitlines() if line and not line.startswith(';'))
assert len(settings) == 84
settings.update(InpRunTag='w33protect_v207', InpMagic='3327261107', InpReduceHighRelativeCostRisk='true',
                InpProtectAndRun='false', InpEntryCutoff='2026.01.01 00:00')
assert len(settings) == 86
for name, value in [('OFF', 'false'), ('ON', 'true'), ('OPT', 'false||false||0||true||Y')]:
    current = dict(settings)
    current['InpProtectAndRun'] = value
    p = ROOT / f'presets/wave33/Wave33ProtectedRunner_v207_B_{name}.set'
    p.write_text('; Frozen full-volume cap vs protected runner, no partial exits or parameter search.\n' +
                 '\n'.join(key + '=' + value for key, value in current.items()) + '\n', encoding='utf-8')
print(json.dumps({'status': 'ASSETS_PREPARED_NO_TERMINAL', 'protected_assets': len(before), 'inputs': len(settings), 'optimized_bool_only': 'InpProtectAndRun'}))
