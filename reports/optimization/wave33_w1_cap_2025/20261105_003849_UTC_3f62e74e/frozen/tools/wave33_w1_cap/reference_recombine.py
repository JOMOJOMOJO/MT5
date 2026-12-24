"""Describe the already-viewed cohort; never claim this is a new native run."""
from datetime import datetime, timezone
from pathlib import Path
import csv
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/paired_paths.csv'
OUT = ROOT / 'reports/qa/w33_w1_cap_20261104/reference_recombination.json'
rows = list(csv.DictReader(SOURCE.open(encoding='utf-8-sig', newline='')))
assert len(rows) == 347 and len({r['cohort_id'] for r in rows}) == 347
assert sum(r['group'] == 'SHORTEN' for r in rows) == 190
metrics = {}
for name in ('price_r', 'price_cash', 'cost_proxy_r', 'cost_proxy_cash'):
    baseline = sum(float(r['rr1_' + name]) for r in rows)
    selected = sum(float(r[('w1_' if r['group'] == 'SHORTEN' else 'rr1_') + name]) for r in rows)
    metrics[name] = {'baseline': baseline, 'recombined': selected, 'difference': selected - baseline}
record = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'POST_SELECTION_REFERENCE_ONLY_NOT_NEW_VALIDATION',
    'source': SOURCE.relative_to(ROOT).as_posix(),
    'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    'rows': len(rows), 'shortened': 190, 'other_baseline': 157,
    'metrics': metrics,
    'actual_native_profit': 'NOT_ESTABLISHED',
    'new_costs_reestimated': False,
    'warning': 'Different original risk cash per trade: positive sum R need not mean positive cash. No future entries or sizing recomputed.',
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': record['status'], 'rows': len(rows), 'metrics': metrics}))
