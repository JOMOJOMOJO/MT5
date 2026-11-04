"""One archived H1-direction-category check, no new cut or re-execution."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

SOURCE = Path('reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both')
BASE = Path('reports/backtest/analysis/wave33_regime_diagnosis_20261027/structure')
OUT = BASE/'annual_h1_direction'
FMT = '%Y.%m.%d %H:%M:%S'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    existing = pd.read_csv(BASE/'annual_extension/features.csv')
    old_audit = json.loads((BASE/'annual_extension/audit.json').read_text(encoding='utf-8'))
    assert len(existing) == 353 and existing.setup_id.is_unique and old_audit['status'] == 'PASS'
    with (SOURCE/'events.csv').open('rb') as stream:
        events_hash = hashlib.file_digest(stream,'sha256').hexdigest()
    assert events_hash == old_audit['inputs'][str(SOURCE/'events.csv')]
    cols = ['event_at','event_type','setup_id','h1_direction','direction','observed_pivot_tf',
            'observed_pivot_label','observed_pivot_price','observed_pivot_time','observed_pivot_known_at']
    e = pd.read_csv(SOURCE/'events.csv',sep=';',keep_default_na=False,usecols=cols,low_memory=False)
    e['sequence'] = np.arange(len(e))
    e['event_dt'] = pd.to_datetime(e.event_at,format=FMT)
    orders = e.loc[e.event_type == 'ORDER'].set_index('setup_id',drop=False)
    assert len(orders) == 353 and orders.index.is_unique and set(orders.index) == set(existing.setup_id)
    pivots = e.loc[(e.event_type == 'PIVOT_CONFIRMED') & (e.observed_pivot_tf == 'PERIOD_H1')].copy()
    pivots['known'] = pd.to_datetime(pivots.observed_pivot_known_at,format=FMT,errors='coerce')
    pivots['source'] = pd.to_datetime(pivots.observed_pivot_time,format=FMT,errors='coerce')
    pivots['price'] = pd.to_numeric(pivots.observed_pivot_price)
    pivots['is_high'] = pivots.observed_pivot_label.isin(['H','HH','LH'])
    rows = []
    for trade in existing.itertuples(index=False):
        o = orders.loc[trade.setup_id]
        assert o.sequence == trade.order_sequence
        p = pivots.loc[(pivots.sequence < o.sequence) & (pivots.known <= o.event_dt)]
        assert (p.source <= p.known).all() and (p.source <= o.event_dt).all()
        hi = p.loc[p.is_high].tail(2)
        lo = p.loc[~p.is_high].tail(2)
        enough = len(hi) == 2 and len(lo) == 2
        observed = o.h1_direction if o.h1_direction else 'UNAVAILABLE'
        expected = 'UNAVAILABLE_HISTORY' if not enough else 'H1_RANGE'
        if enough:
            hdelta = hi.iloc[-1].price-hi.iloc[0].price
            ldelta = lo.iloc[-1].price-lo.iloc[0].price
            trend = 1 if hdelta > 0 and ldelta > 0 else (-1 if hdelta < 0 and ldelta < 0 else 0)
            if trend:
                expected = 'WITH_H1' if trend == (1 if o.direction == 'LONG' else -1) else 'AGAINST_H1'
        match = observed == expected or (not enough and observed == 'H1_RANGE')
        base = {key:getattr(trade,key) for key in ['setup_id','direction','order_at','fill_at','exit_at','half_year',
                                                  'order_sequence','fill_sequence','native_cash','initial_risk_money','net_r']}
        rows.append(dict(**base,h1_logged_direction=observed,h1_history_complete=enough,
                         h1_rebuilt_direction=expected,h1_label_matches_rebuild=match,
                         h1_known_high_count=len(hi),h1_known_low_count=len(lo),
                         h1_pivot_sources='|'.join(p.source.astype(str).tolist()[-4:]),
                         h1_high_source_times='|'.join(hi.source.astype(str)),
                         h1_low_source_times='|'.join(lo.source.astype(str)),
                         h1_high_known_times='|'.join(hi.known.astype(str)),
                         h1_low_known_times='|'.join(lo.known.astype(str)),
                         h1_high_prices='|'.join(hi.price.astype(str)),h1_low_prices='|'.join(lo.price.astype(str))))
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT/'features.csv',index=False,encoding='utf-8-sig')
    categories = ['WITH_H1','AGAINST_H1','H1_RANGE','UNAVAILABLE']
    categories += sorted(set(frame.h1_logged_direction)-set(categories))
    cells = []
    for half in ['ALL','H1_JanJun','H2_JulDec']:
        fh = frame if half == 'ALL' else frame.loc[frame.half_year == half]
        for direction in ['ALL','LONG','SHORT']:
            fd = fh if direction == 'ALL' else fh.loc[fh.direction == direction]
            for category in categories:
                sub = fd.loc[fd.h1_logged_direction == category]
                r,cash = sub.net_r,sub.native_cash
                cells.append(dict(half_year=half,direction=direction,h1_direction=category,n=len(sub),
                                  wins=int((r > 1e-9).sum()),losses=int((r < -1e-9).sum()),
                                  net_r=r.sum(),mean_r=r.mean(),net_cash=cash.sum(),
                                  pf_r=r[r > 0].sum()/-r[r < 0].sum() if (r < 0).any() else np.nan,
                                  pf_cash=cash[cash > 0].sum()/-cash[cash < 0].sum() if (cash < 0).any() else np.nan,
                                  history_incomplete=int((~sub.h1_history_complete).sum()),
                                  label_rebuild_mismatches=int((~sub.h1_label_matches_rebuild).sum())))
    cells = pd.DataFrame(cells)
    cells.to_csv(OUT/'fixed_cells.csv',index=False,encoding='utf-8-sig')
    audit = dict(status='PASS' if frame.h1_label_matches_rebuild.all() else 'LOGGED_LABEL_ONLY_REBUILD_MISMATCH',
                 entries=353,source_version='1.80',source_year=2020,symbol='XAUUSD+',pair='M5/M1',
                 policy='Native ORDER.h1_direction categories only; no thresholds/extra filters',
                 native_cash_and_r_audit='Same validated353 map as ../annual_extension/audit.json',
                 category_counts=frame.h1_logged_direction.value_counts().to_dict(),
                 history_incomplete=int((~frame.h1_history_complete).sum()),
                 label_rebuild_mismatches=int((~frame.h1_label_matches_rebuild).sum()),
                 cold_range_ambiguity='H1_RANGE conflates insufficient2H/2L history and mixed/equal H/L structure; split audit only, keep native category.',
                 input_sha256={str(BASE/'annual_extension/features.csv'):hashlib.sha256((BASE/'annual_extension/features.csv').read_bytes()).hexdigest(),
                               str(SOURCE/'events.csv'):events_hash},
                 exclusions='Archived generated ticks0%real, different exits, previously examined. Not pristine OOS; never pooled with2025.')
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    print(cells.to_string(index=False))
    print('cold',audit['history_incomplete'],'rebuild_mismatches',audit['label_rebuild_mismatches'])


if __name__ == '__main__':
    main()
