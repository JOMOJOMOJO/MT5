"""Shared IO for the frozen continuation diagnostic; no terminal control."""
from pathlib import Path
import csv
import hashlib
import json
import os

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
RUN = ROOT / 'reports/backtest/runs/wave33_continuation_2024h2_2025'
QA = ROOT / 'reports/qa/w33_continuation_20261106'
EXPECTED = {'year2025': 347, 'year2024h2': 188}
COHORT_FIELDS = ['setup_id', 'entry_msc', 'entry_price', 'original_sl', 'direction',
                 'volume', 'risk_money', 'current_tp', 'native_exit_msc',
                 'native_exit_price', 'native_exit_reason', 'native_net_cash',
                 'native_net_r', 'commission', 'swap', 'fee']


def lp(path):
    path = Path(path)
    return Path('\\\\?\\' + str(path)) if os.name == 'nt' and path.is_absolute() and not str(path).startswith('\\\\?\\') else path


def relative(path):
    p = Path(path)
    assert not p.is_absolute() and '..' not in p.parts, path
    return ROOT / p


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def put(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def read_text(path):
    value = path.read_bytes()
    return value.decode('utf-16') if value[:2] in (b'\xff\xfe', b'\xfe\xff') else value.decode('utf-8-sig')


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=';'))


def tree(path):
    return {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob('*')) if p.is_file()}
