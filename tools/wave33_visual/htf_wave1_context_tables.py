"""Auxiliary source lineage/channel summaries; descriptive, no nomination."""
from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / 'reports/backtest/analysis/wave33_htf_wave1_rr1_20261028'
PRIOR = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/paths'


def summarize(frame, dimensions):
    rows = []
    assert not frame.duplicated(['sample_id', *[c for c in dimensions if c != 'year']]).any()
    for keys, group in frame.groupby(dimensions, dropna=False):
        keys = keys if isinstance(keys, tuple) else (keys,)
        n = len(group); win = int(group.status.eq('CONFIRMED_WIN').sum())
        loss = int(group.status.eq('CONFIRMED_LOSS').sum())
        unknown = int(group.status.isin(['AMBIGUOUS', 'CENSORED']).sum())
        rows.append(dict(zip(dimensions, keys), n=n, confirmed_tp=win, confirmed_sl=loss, unresolved=unknown,
                         tp_rate_lower_all=win/n, tp_rate_upper_all=(win+unknown)/n,
                         role='AUXILIARY_DESCRIPTIVE;NO_CUTOFF_SCAN_NO_PROMOTION_NO_P_VALUE'))
    return pd.DataFrame(rows)


def arm(directory):
    f = pd.read_csv(directory / 'entry_features.csv', keep_default_na=False)
    lines = pd.read_csv(directory / 'line_features.csv', keep_default_na=False)
    labels = pd.read_csv(PRIOR / 'barrier_labels.csv', keep_default_na=False)
    labels = labels.loc[labels.rr.eq(1) & labels.price_model.isin(['LONG_BID_OHLC','SHORT_FIXED_ENTRY_SPREAD_PROXY']), ['sample_id','status']]
    assert labels.sample_id.is_unique
    truth = lambda s: s.astype(str).str.lower().eq('true')
    for scope, mask in [('nearest_overall', truth(lines.is_nearest)),
                        ('nearest_ahead_within_1r', truth(lines.is_nearest_ahead) & lines.distance_r.gt(0) & lines.distance_r.le(1))]:
        chosen = lines.loc[mask].merge(labels, on='sample_id', validate='many_to_one')
        assert not chosen.duplicated(['sample_id','source_tf']).any()
        summarize(chosen, ['year','source_tf','line_kind']).to_csv(directory / f'{scope}_kind_groups.csv', index=False)
        summarize(chosen, ['year','source_tf','lineage','all_sources_predate_w1']).to_csv(directory / f'{scope}_lineage_groups.csv', index=False)
    channel = []
    for tf in ['h1','h4']:
        table = f[['sample_id','year',tf+'_channel_region']].rename(columns={tf+'_channel_region':'channel_region'}).copy()
        table['source_tf'] = tf.upper(); channel.append(table)
    channel = pd.concat(channel).merge(labels, on='sample_id', validate='many_to_one')
    summarize(channel, ['year','source_tf','channel_region']).to_csv(directory / 'channel_region_rr1_groups.csv', index=False)
    (directory / 'context_tables_audit.json').write_text(json.dumps(dict(status='PASS_OFFLINE_DESCRIPTIVE',
        unique_positions=len(f), double_count_within_each_tf_partition=False,
        source_lineage='B bar open relative to Wave1; all_sources_predate includes C; availability separately retained in raw lines',
        channel_region='planned entry vs base/parallel at ORDER; not arbitrary high-low pair',
        post_outcome_threshold_selection=False, ea_or_tester_started=False), indent=2)+'\n', encoding='utf-8')


if __name__=='__main__':
    arm(STUDY); arm(STUDY / 'native_sensitivity')
