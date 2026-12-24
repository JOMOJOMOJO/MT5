"""Freeze all actual ON fills and broker-confirmed current TP; no terminal IO."""
from pathlib import Path
import hashlib
import json
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
REF = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
OUT = ROOT / 'reports/qa/w33_continuation_20261106'
OUT.mkdir(parents=True, exist_ok=True)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


protected_path = OUT / 'protected_before.json'
if not protected_path.exists():
    protected = list((ROOT / 'mql/Experts').glob('Wave33*.mq5')) + list((ROOT / 'mql/Experts').glob('Wave33*.ex5'))
    protected += list((ROOT / 'mql/Include/Wave33Visual').glob('*.mqh')) + list((ROOT / 'presets/wave33').glob('*'))
    protected += list((REF / 'analysis').glob('*')) + [REF / 'status.json', REF.parent / 'latest.json']
    protected += list((ROOT / 'reports/qa/w33_current_20261106').glob('*'))
    names = {'Wave33ContinuationDiagnostic.mq5', 'Wave33ContinuationDiagnostic.ex5', 'ContinuationPath.mqh', 'ContinuationPathTests.mqh'}
    protected = [p for p in protected if p.is_file() and p.name not in names and not p.name.startswith('Wave33Continuation_')]
    protected_path.write_text(json.dumps({p.relative_to(ROOT).as_posix(): sha(p) for p in protected}, indent=2) + '\n', encoding='utf-8')
for name, digest in load(protected_path).items():
    assert sha(ROOT / name) == digest, name
assert load(REF / 'analysis/completion_audit.json')['same_all_535_entry_sltp_exit_paths']
assert load(REF / 'analysis/independent_accounting.json')['accounting_errors'] == []
assert load(REF / 'analysis/integrity_audit.json')['errors'] == []
records = []
all_ids = set()
checks = []
for window, count in [('year2025', 347), ('year2024h2', 188)]:
    position_path = REF / f'analysis/positions_{window}_on.csv'
    cap_path = next((REF / window / 'on/source').glob('*_wave1_cap.csv'))
    pos = pd.read_csv(position_path).sort_values(['entry_msc', 'position_id']).reset_index(drop=True)
    cap = pd.read_csv(cap_path, sep=';', keep_default_na=False)
    confirmed = cap.loc[cap.phase.eq('CONFIRMED')].set_index('setup_id')
    assert len(pos) == count and pos.setup_id.is_unique and len(confirmed) == count and confirmed.index.is_unique
    assert set(pos.setup_id) == set(confirmed.index)
    confirmed = confirmed.loc[pos.setup_id].reset_index()
    direction = np.where(pos.direction.eq('LONG'), 1, -1)
    assert pos.direction.isin(['LONG', 'SHORT']).all()
    assert np.all(confirmed.direction.to_numpy() == direction)
    for cap_field, pos_field in [('entry', 'entry_price'), ('original_sl', 'initial_sl'),
                                  ('initial_risk_money', 'risk_money'), ('filled_volume', 'volume')]:
        assert np.allclose(confirmed[cap_field], pos[pos_field], rtol=0, atol=1e-8), (window, cap_field)
    assert np.allclose(confirmed.selected_tp, confirmed.broker_tp, rtol=0, atol=1e-9)
    risk = direction * (pos.entry_price - pos.initial_sl)
    tp_r = direction * (confirmed.broker_tp - pos.entry_price) / risk
    assert (risk > 0).all() and (tp_r > 0).all() and (tp_r <= 1.0 + 0.01 / risk).all()
    assert np.allclose(pos.net_cash / pos.risk_money, pos.net_r, rtol=0, atol=1e-10)
    assert (pos.exit_msc >= pos.entry_msc).all()
    assert all(';' not in x and '"' not in x and '\n' not in x for x in pos.setup_id)
    assert not all_ids.intersection(set(pos.setup_id))
    all_ids.update(pos.setup_id)
    cohort = pd.DataFrame({
        'setup_id': pos.setup_id, 'entry_msc': pos.entry_msc.astype('int64'), 'entry_price': pos.entry_price,
        'original_sl': pos.initial_sl, 'direction': direction, 'volume': pos.volume,
        'risk_money': pos.risk_money, 'current_tp': confirmed.broker_tp,
        'native_exit_msc': pos.exit_msc.astype('int64'), 'native_exit_price': pos.exit_price,
        'native_exit_reason': pos.exit_reason, 'native_net_cash': pos.net_cash, 'native_net_r': pos.net_r,
        'commission': pos.commission, 'swap': pos.swap, 'fee': pos.fee,
    })
    target = OUT / f'cohort_{window}.csv'
    cohort.to_csv(target, sep=';', index=False, float_format='%.16g', lineterminator='\n')
    assert len(target.read_text(encoding='utf-8').splitlines()[0].split(';')) == 16
    meta = {
        'id': window, 'file': target.relative_to(ROOT).as_posix(), 'sha256': sha(target), 'rows': count,
        'first_entry_msc': int(pos.entry_msc.min()), 'last_entry_msc': int(pos.entry_msc.max()),
        'max_deadline_msc': int(pos.entry_msc.max()) + 86400000,
        'confirmed_tp_differs_request': int((np.abs(confirmed.broker_tp - pos.request_tp) > 1e-9).sum()),
        'native_wins': int(pos.net_cash.gt(0).sum()), 'native_losses': int(pos.net_cash.lt(0).sum()),
        'native_cost_cash': float(pos.net_cash.sum()),
        'source_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in [position_path, cap_path]},
        'tp_provenance': 'exact one CONFIRMED broker_tp=selected_tp per native actual fill; not inferred from exit price',
    }
    records.append(meta)
    checks.append({'window': window, 'confirmed_tp_count': count, 'filled_geometry_risk_volume_match': True,
                   'all_original_ids_retained': True, 'tp_confirmed_with_broker': True, 'fixed_no_reweighting': True})
assert len(all_ids) == 535
manifest = {'status': 'FROZEN_ALL535_ACTUAL_ON_FILLED_COHORT', 'symbol': 'XAUUSD+', 'windows': records,
            'schema': list(cohort), 'total_rows': 535, 'checks': checks,
            'scope': 'QUOTE_PATH_DIAGNOSTIC; no new native orders, entry selection, risk allocation or TP changes',
            'clock': 'native broker epoch-millisecond convention preserved; calendar not independently UTC-mapped',
            'strict_deadline': 'entry_msc+86400000; later quotes separate from within24h MFE/targets',
            'year2024h2_followup': 'Only188 original H2 entries; replay through2025.01.03 for final24h/Jan1 holiday followup. No additional2025 entries.',
            'cost_scope': 'reference native costs only; changed-exit swap/commission/fee not estimated',
            'protected_2026_payload_read': False, 'tester_launched': False}
(OUT / 'cohort_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': manifest['status'], 'windows': [{k:r[k] for k in ['id','rows','sha256','confirmed_tp_differs_request']} for r in records]}))
