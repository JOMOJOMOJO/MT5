"""Check the two entry observations on older, different EA cohorts at fixed 1R."""
import json

import numpy as np
import pandas as pd

from observe import batch, hash_file, root


DEST = root / 'reports/backtest/analysis/wave33_expectancy_20261128'
ARCHIVE = root / 'reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_sensitivity'
FIELDS = ['setup_id', 'event_type', 'event_at', 'observed_pivot_tf', 'observed_pivot_label',
          'observed_pivot_time', 'observed_pivot_known_at', 'observed_pivot_price', 'direction',
          'wave1_start_time', 'wave1_start_price', 'wave1_start_known_at', 'wave1_peak_time',
          'wave1_peak_price', 'wave1_peak_known_at', 'wave1_peak_fixed', 'wave1_extension_pending']


def backtrack(events, first, event_kind, ids):
    parts = []
    for chunk in pd.read_csv(events, sep=';', usecols=FIELDS, chunksize=25000):
        pivot = chunk.event_type.eq('PIVOT_CONFIRMED') & chunk.observed_pivot_tf.eq('PERIOD_M1')
        order = chunk.event_type.eq(event_kind) & chunk.setup_id.isin(ids)
        parts.append(chunk.loc[pivot | order])
    data = pd.concat(parts)
    pivots = data[data.event_type.eq('PIVOT_CONFIRMED')].copy().sort_values('observed_pivot_time', kind='stable')
    pivot_times = pivots.observed_pivot_time.to_numpy()
    results = []
    for event in data.loc[data.event_type.eq(event_kind)].itertuples():
        a, b = event.wave1_start_time, event.wave1_peak_time
        assert first <= a < b and event.wave1_start_known_at <= event.event_at and event.wave1_peak_known_at <= event.event_at
        assert str(event.wave1_peak_fixed).lower() in ['true', '1'] and str(event.wave1_extension_pending).lower() in ['false', '0']
        direction = 1 if event.direction == 'LONG' else -1
        points = []
        segment = pivots.iloc[pivot_times.searchsorted(a, 'right'):pivot_times.searchsorted(b, 'left')]
        segment = segment[(segment.index < event.Index) & (segment.observed_pivot_known_at <= event.event_at)].sort_index()
        usable = True
        prev_time, prev_known, prev_type = '', '', None
        for v in segment.itertuples():
            t, known, label, price = v.observed_pivot_time, v.observed_pivot_known_at, v.observed_pivot_label, v.observed_pivot_price
            assert label in ['HH','LH','H','L','HL','LL'] and t <= known <= v.event_at <= event.event_at and price > 0
            high = label in ['HH','LH','H']
            if t < prev_time or known < prev_known or (t == prev_time and high != prev_type):
                usable = False
                break
            if not points or points[-1][0] != high:
                points.append((high, price))
            elif (high and price > points[-1][1]) or (not high and price < points[-1][1]):
                points[-1] = (high, price)
            prev_time, prev_known, prev_type = t, known, high
        path = [event.wave1_start_price, *(p for _, p in points), event.wave1_peak_price]
        span = direction*(path[-1]-path[0])
        assert span > 0
        ratio = np.maximum(-direction*np.diff(path), 0).sum()/span if usable else np.nan
        results.append((event.setup_id, ratio))
    result = pd.Series(dict(results), name='backtrack_ratio')
    assert len(results) == len(ids) == len(result) and set(result.index) == set(ids)
    return result


def classify(r):
    return np.select([r.isna(), r >= 1, r >= .5], ['unavailable','ge1','0.5-1'], default='lt0.5')


def main():
    recent = pd.read_csv(DEST / 'entry_positions.csv').set_index('setup_id')
    for window, g in recent.groupby('window'):
        folder = batch / window / 'off/source'
        s = next(folder.glob('*_events.csv'))
        first = pd.read_csv(next(folder.glob('*_lower_bars.csv')), sep=';', nrows=1).bar_time.iloc[0]
        ratios = backtrack(s, first, 'SIGNAL', set(g.index)).reindex(g.index)
        native = pd.read_csv(next(folder.glob('*_chop.csv')), sep=';').query('source_event=="SIGNAL"').set_index('setup_id').loc[g.index]
        assert np.allclose(ratios, native.backtrack_ratio.where(native.status.ne('UNAVAILABLE')), equal_nan=True)
        assert (classify(ratios) == g.wave1_backtrack).all()
    archive = pd.read_csv(ARCHIVE / 'feature_outcomes.csv')
    sources = json.loads((ARCHIVE / 'source_manifest.json').read_text(encoding='utf-8'))['sources_before']
    history = archive[(archive.rr == 1) & (archive.entry_month < '2024-07')].copy()
    assert set(history.year) == {2020,2023,2024} and history.sample_id.is_unique
    history['period'] = history.year.map({2020:'2020',2023:'2023',2024:'2024H1'})
    for cohort, g in history.groupby('cohort'):
        folder = ('reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both'
                  if cohort == 'archive_2020_v180B' else
                  'reports/backtest/analysis/wave33_winner_features_20261027/inventory/frozen_v180_2023_2024')
        path = root / folder / 'events.csv'
        assert hash_file(path) == sources[folder+'/events.csv']['sha256']
        first = pd.read_csv(root / folder / 'lower_bars.csv', sep=';', nrows=1).bar_time.iloc[0]
        ratios = backtrack(path, first, 'ORDER', set(g.setup_id))
        history.loc[g.index, 'backtrack_ratio'] = g.setup_id.map(ratios)
    history['h4_toward'] = history.h4_channel_region.map({'adverseoutside':'yes','favorableoutside':'no',
                                                           'inside':'no','unavailable':'unavailable'})
    available = history.h4_channel_available
    toward = np.where(history.direction.eq('LONG'), history.planned_entry < history.h4_channel_lower_at_entry,
                      history.planned_entry > history.h4_channel_upper_at_entry)
    assert (toward[available] == history.loc[available,'h4_toward'].eq('yes')).all()
    history['choppy_w1'] = np.select([history.backtrack_ratio.isna(), history.backtrack_ratio >= 1], ['unavailable','yes'],default='no')
    history[['sample_id','cohort','period','direction','status','possible_results','backtrack_ratio',
             'choppy_w1','h4_toward']].to_csv(DEST/'legacy_entries.csv',index=False)
    rows = []
    for feature in ['h4_toward','choppy_w1']:
        for (period, condition), g in history.groupby(['period',feature]):
            won, lost = g.status.eq('CONFIRMED_WIN').sum(), g.status.eq('CONFIRMED_LOSS').sum()
            unresolved = len(g)-won-lost
            rows.append(dict(period=period,feature=feature,flag=condition,n=len(g),confirmed_tp=won,confirmed_sl=lost,
                             unresolved=unresolved,min_hit_rate=won/len(g),max_hit_rate=(won+unresolved)/len(g)))
    df = pd.DataFrame(rows)
    df.to_csv(DEST / 'legacy_context_bounds.csv',index=False)
    print(df[df.flag.eq('yes')].round(4).to_string(index=False))


if __name__ == '__main__':
    main()
