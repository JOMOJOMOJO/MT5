"""Read-only reuse of already frozen Wave33 features and RR1 path labels.

No MT5, EA, parameter optimization, fresh feature selection or old-output writes.
These are descriptive prior-study summaries, not native fixed-1R outcomes.
"""
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
STRUCT = ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/structure'
OUT = ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030/prior_evidence'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''): h.update(block)
    return h.hexdigest()


def metrics(frame):
    n = len(frame)
    tp = int(frame.rr1_status.eq('CONFIRMED_WIN').sum())
    sl = int(frame.rr1_status.eq('CONFIRMED_LOSS').sum())
    unknown = n - tp - sl
    return dict(n=n, rr1_tp=tp, rr1_sl=sl, rr1_unknown=unknown,
                rr1_reach_lower=tp/n if n else np.nan,
                rr1_reach_upper=(tp+unknown)/n if n else np.nan,
                label='SAVED_M1_BARRIER_PROXY_NOT_NATIVE_NET_R_OR_PROFIT_PROBABILITY')


def cells(frame, features):
    rows = []
    for (cohort, year), group in frame.groupby(['cohort', 'year'], sort=True):
        for direction in ['ALL', 'LONG', 'SHORT']:
            selected = group if direction == 'ALL' else group.loc[group.direction.eq(direction)]
            for feature in features:
                for value in sorted(selected[feature].fillna('NA').astype(str).unique()):
                    sub = selected.loc[selected[feature].fillna('NA').astype(str).eq(value)]
                    rows.append(dict(cohort=cohort, year=int(year), direction=direction,
                                     feature=feature, group=value, **metrics(sub)))
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = [OLD/'multiyear/features.csv', OLD/'paths/labels_wide.csv',
             OLD/'paths/metadata.csv', OLD/'multiyear/frozen_2020_cuts.json',
             STRUCT/'features.csv', OLD/'inventory/cohort_manifest.json']
    hashes = {p.relative_to(ROOT).as_posix(): sha(p) for p in files}
    features = pd.read_csv(files[0], keep_default_na=False)
    labels = pd.read_csv(files[1], keep_default_na=False)
    meta = pd.read_csv(files[2], keep_default_na=False)
    cuts = json.loads(files[3].read_text(encoding='utf-8'))
    assert features.sample_id.is_unique and labels.sample_id.is_unique
    assert len(features) == len(labels) == 1127
    assert set(features.sample_id) == set(labels.sample_id) == set(meta.sample_id)
    frame = features.merge(labels[['sample_id','rr1_status','rr1_possible_results']],
                           on='sample_id', validate='one_to_one')
    revision = pd.to_numeric(frame.wave1_revision, errors='coerce')
    frame['wave1_extended'] = np.where(revision.isna(), 'NA', np.where(revision.gt(0), 'YES', 'NO'))
    duration = pd.to_numeric(frame.wave1_duration_min, errors='coerce')
    low = cuts['wave1_duration_min']['low']; high = cuts['wave1_duration_min']['high']
    assert (low, high) == (40.0, 65.0)
    frame['wave1_duration_frozen2020'] = np.select(
        [duration.isna(), duration.le(low), duration.le(high)],
        ['NA', 'LOW_le40min', 'MID_40to65min'], default='HIGH_gt65min')
    all_cells = cells(frame, ['wave1_extended', 'wave1_duration_frozen2020'])
    all_cells.to_csv(OUT/'existing_feature_rr1_cells.csv', index=False)
    contrasts = []
    extension = all_cells.loc[all_cells.feature.eq('wave1_extended')]
    for (cohort, year, direction), group in extension.groupby(['cohort','year','direction']):
        yes = group.loc[group.group.eq('YES')].iloc[0]
        no = group.loc[group.group.eq('NO')].iloc[0]
        contrasts.append(dict(cohort=cohort, year=int(year), direction=direction,
                              extension_n=int(yes.n), no_extension_n=int(no.n),
                              difference_confirmed_tp_fraction=yes.rr1_reach_lower-no.rr1_reach_lower,
                              difference_identification_lower=yes.rr1_reach_lower-no.rr1_reach_upper,
                              difference_identification_upper=yes.rr1_reach_upper-no.rr1_reach_lower,
                              uncertainty='CENSOR_IDENTIFICATION_RANGE_NOT_CONFIDENCE_INTERVAL'))
    pd.DataFrame(contrasts).to_csv(OUT/'extension_rr1_contrasts.csv', index=False)
    minimal = frame[['sample_id','cohort','year','direction','order_at','wave1_revision',
                     'wave1_duration_min','wave1_extended','wave1_duration_frozen2020',
                     'rr1_status','rr1_possible_results']]
    minimal.to_csv(OUT/'existing_features_and_rr1.csv', index=False)
    structure = pd.read_csv(STRUCT/'features.csv')
    current = structure.merge(frame[['sample_id','cohort','year','rr1_status','rr1_possible_results']],
                              on='sample_id', validate='one_to_one')
    assert len(current) == 100
    pre_features = ['flag_pre_countertrend_at_least_half','flag_wave1_larger_than_preleg',
                    'flag_wave1_breaks_pre8_outer']
    complete = current.preorigin_complete8.astype(str).str.lower().eq('true')
    for name in pre_features:
        current[name] = current[name].map(lambda v: 'YES' if str(v).lower() == 'true' else 'NO')
        current.loc[~complete, name] = 'NA'
    pre_cells = cells(current, pre_features)
    pre_cells.to_csv(OUT/'existing_preorigin_100_rr1_cells.csv', index=False)
    current[['sample_id','cohort','year','direction','preorigin_complete8',*pre_features,
             'rr1_status','rr1_possible_results']].to_csv(OUT/'existing_preorigin_100_labels.csv', index=False)
    inventory = {
        'archive_2020_v180B': {
            'events': 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/events.csv',
            'lower_bars': 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv',
            'upper_bars': 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/upper_bars.csv',
            'orders': 353, 'years': [2020], 'same_ex5_proven': False,
            'exit': 'W1-target-extension plus opposite-W1-positive-exit; different from current fixed1R',
            'ticks': 'generated; native real tick0%'},
        'archive_2023_2024_v180B': {
            **{key: value['path'] for key,value in json.loads(files[5].read_text())['source'].items()},
            'orders': 674, 'year_counts': {'2023':301,'2024':373}, 'same_ex5_proven': False,
            'exit': 'same configured v180 family; not current fixed1R',
            'ticks': 'native contemporaneous quality report unverified'},
        'current_2025_v192': {
            'source_manifest': 'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json',
            'orders':100, 'months':'2025Jan-Mar; two independent starting accounts',
            'exit':'half1R_stepSL_24h; not current fixed1R',
            'ticks':'FebMar has fallback minutes'},
        'feature_source': 'ORDER snapshot before quote/order; never EXIT anchors',
        'preorigin_source': 'first WAVE1_BREAK event cutoff, normalized prior8 M5 pivots; 8 NA among100',
        'new_shape_materials': ['events have PIVOT_CONFIRMED tf/time/price/known and WAVE1 lifecycle',
                                'ORDER anchors and revision are common across archived years',
                                'double-top shape, mature continuation leg and exact initial-to-final growth not in all-year common features; reconstruct events required'],
    }
    for cohort in ['archive_2020_v180B','archive_2023_2024_v180B']:
        assert (ROOT/inventory[cohort]['events']).exists()
        assert (ROOT/inventory[cohort]['upper_bars']).exists()
    (OUT/'source_inventory.json').write_text(json.dumps(inventory, ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    after = {p.relative_to(ROOT).as_posix(): sha(p) for p in files}
    assert hashes == after
    audit = dict(status='PASS_EXISTING_FEATURE_REUSE_ONLY', original_files_unchanged=True,
                 native_or_tester_started=False, new_features_selected_from_outcomes=False,
                 entries=1127, archived_entries=1027, current_v192_auxiliary=100,
                 feature_cells=len(all_cells), preorigin_cells=len(pre_cells),
                 current_preorigin_na=int((~complete).sum()), source_hashes=hashes,
                 limitations=['RR1 is saved M1 barrier proxy; short Ask not saved; unknowns retained',
                              'Current v192 actual exits are not fixed1R; archived source/EX5/ticks differ',
                              'Previously examined years are not fresh OOS',
                              'Duration is not a direct measure of mature Elliott wave count',
                              'No new double-top classifier or mature-leg result in this subtask'])
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ['status','entries','feature_cells','preorigin_cells','current_preorigin_na']},ensure_ascii=False))


if __name__ == '__main__': main()
