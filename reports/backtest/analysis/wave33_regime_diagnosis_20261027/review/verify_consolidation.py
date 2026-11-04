"""Independent algebra/table-integrity review; never launches MT5."""
from pathlib import Path
import hashlib
import importlib.util
import json
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = HERE.parents[4]
SCRIPT = ROOT / 'tools/wave33_visual/regime_consolidate.py'
spec = importlib.util.spec_from_file_location('reviewed_consolidation', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
frame = pd.read_csv(BASE / 'all_features.csv', low_memory=False)
results = pd.read_csv(BASE / 'all_fixed_contrasts.csv')
cells = pd.read_csv(BASE / 'all_fixed_cells.csv')
overlaps = pd.read_csv(BASE / 'selected_overlap_cells.csv')
assert len(frame) == 100 and frame.sample_id.is_unique
flags = [c for c in frame if '__flag_' in c]
assert len(flags) == len(results) == 47 and set(flags) == set(results.flag)
assert len(cells) == 47 * 12 * 3
rng = np.random.default_rng(731019)
checks, max_error = 0, 0.0
for flag in flags:
    sub = frame[frame[flag].notna()].copy()
    x, y = sub[flag].to_numpy(float), sub.net_r.to_numpy(float)
    strata = (sub.entry_month + '|' + sub.direction).to_numpy()
    design = np.column_stack([np.array(strata == k, dtype=float) for k in np.unique(strata)] + [x])
    for rep in range(21):
        weights = np.ones(len(sub)) if rep == 0 else rng.integers(0, 5, len(sub)).astype(float)
        got = module.beta(x, y, strata, weights)[0]
        if not np.isfinite(got):
            continue
        rootw = np.sqrt(weights)
        expected = np.linalg.lstsq(design * rootw[:, None], y * rootw, rcond=None)[0][-1]
        error = abs(got - expected)
        max_error = max(max_error, error)
        assert error < 1e-9, (flag, rep, got, expected)
        checks += 1
    row = results[results.flag == flag].iloc[0]
    assert int(row.n_true) == int((x == 1).sum())
    assert int(row.n_false) == int((x == 0).sum())
    assert int(row.n_missing) == 100 - len(sub)
    if pd.notna(row.stratified_beta):
        direct = np.linalg.lstsq(design, y, rcond=None)[0][-1]
        assert abs(float(row.stratified_beta) - direct) < 1e-9
    actual = cells[(cells.flag == flag) & (cells.dimension == 'all')]
    assert len(actual) == 3 and actual.n.sum() == 100
    for state, value in [('TRUE', 1), ('FALSE', 0)]:
        cell = actual[actual.state == state].iloc[0]
        selected = frame[frame[flag].eq(value)]
        assert int(cell.n) == len(selected)
        assert abs(float(cell.net_r) - selected.net_r.sum()) < 1e-9
        assert int(cell.wins) == int((selected.net_r > 0).sum())
        assert int(cell.losses) == int((selected.net_r < 0).sum())
sorted_results = results.sort_values('permutation_p', kind='stable')
ps = sorted_results.permutation_p.to_numpy(float)
independent_holm = [min(1.0, max((47 - j) * ps[j] for j in range(i + 1))) for i in range(47)]
assert np.max(np.abs(sorted_results.holm47_p.to_numpy(float) - independent_holm)) < 1e-12
assert np.all((ps >= 1 / 20001 - 1e-12) & (ps <= 1))
assert np.all(np.abs(ps * 20001 - np.round(ps * 20001)) < 1e-8)
for name, group in overlaps.groupby('flags'):
    assert group.n.sum() == 100
    assert abs(group.net_r.sum() - frame.net_r.sum()) < 1e-9
    assert set(group.interpretation) == {'POST_SCREEN_OVERLAP_DIAGNOSTIC_NOT_A_FILTER_BACKTEST'}
assert not (results.holm47_p < .05).any()
summary = {'status': 'PASS_WITH_EXPLORATORY_LIMITS', 'entries': len(frame),
           'flags': len(flags), 'cells': len(cells), 'weighted_beta_independent_lstsq_checks': checks,
           'max_abs_weighted_beta_error': max_error, 'holm47_independent_match': True,
           'all_overlaps_partition_100_entries': True, 'holm47_below_005': 0,
           'permutation_add_one_grid_correct': True,
           'reviewed_script_sha256': hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
           'review_scope': 'Code and frozen table integrity; not independent entry replay or causal/profitability validation'}
(HERE / 'consolidation_independent_audit.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
print(json.dumps(summary, indent=2))
