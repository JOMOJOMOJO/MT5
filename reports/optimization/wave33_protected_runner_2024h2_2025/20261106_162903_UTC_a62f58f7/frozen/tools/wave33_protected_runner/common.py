"""Shared file IO for one fixed protected-runner experiment; no process control."""
from pathlib import Path
import csv
import hashlib
import json
import os

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
RUN = ROOT / 'reports/optimization/wave33_protected_runner_2024h2_2025'
QA = ROOT / 'reports/qa/w33_protected_runner_20261107'


def lp(path):
    path = Path(path)
    return Path('\\\\?\\' + str(path)) if os.name == 'nt' and path.is_absolute() and not str(path).startswith('\\\\?\\') else path


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1 << 20), b''):
            h.update(part)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def put(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def read_text(path):
    data = path.read_bytes()
    return data.decode('utf-16') if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data.decode('utf-8-sig')


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter=';')
        result = list(reader)
    assert all(None not in row and all(value is not None for value in row.values()) for row in result), path.name
    return result


def tree(path):
    return {p.relative_to(path).as_posix(): sha(p) for p in sorted(path.rglob('*')) if p.is_file()}
