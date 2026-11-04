"""One fixed W1-extension check on archived 2020 v1.80 M5/M1 trades only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path('reports/backtest/runs/wave33_v180_2020')
SOURCE = ROOT/'20261023_164915_831ff154/v180_b_both'
OUT = Path('reports/backtest/analysis/wave33_regime_diagnosis_20261027/structure/annual_extension')
FMT = '%Y.%m.%d %H:%M:%S'


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            value.update(block)
    return value.hexdigest()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    # Config free-text values contain unquoted semicolons; first delimiter is
    # structural, all later delimiters belong to the value.
    cfg = dict(line.split(';',1) for line in (SOURCE/'config.csv').read_text(encoding='utf-8-sig').splitlines()[1:] if ';' in line)
    assert cfg['ea_version'] == '1.80' and cfg['upper_tf'] == 'PERIOD_M5' and cfg['lower_tf'] == 'PERIOD_M1'
    assert cfg['symbol'] == 'XAUUSD+' and cfg['extend_wave1_before_fib'] == 'true'
    assert cfg['reward_r'] == '1.0' and cfg['extend_tp_to_wave1'] == 'true'
    e = pd.read_csv(SOURCE/'events.csv',sep=';',keep_default_na=False,low_memory=False)
    e['sequence'] = np.arange(len(e))
    e['event_dt'] = pd.to_datetime(e.event_at,format=FMT)
    fills,exits,orders = [e.loc[e.event_type == kind].set_index('setup_id',drop=False) for kind in ['FILL','EXIT','ORDER']]
    assert fills.index.is_unique and exits.index.is_unique and orders.index.is_unique
    assert len(fills) == 353 and set(fills.index) == set(exits.index) == set(orders.index)
    native = pd.read_csv(ROOT/'analysis/integrity/native_positions.csv').query("run == 'v180_B'").set_index('setup_id')
    integrity = json.loads((ROOT/'analysis/integrity/native_integrity.json').read_text(encoding='utf-8'))
    assert integrity['status'] == 'PASS'
    assert set(native.index) == set(fills.index)
    rows = []
    for sid,f in fills.iterrows():
        x,o,n = exits.loc[sid],orders.loc[sid],native.loc[sid]
        assert o.sequence < f.sequence < x.sequence
        assert o.event_dt <= f.event_dt <= x.event_dt
        assert pd.to_datetime(f.fill_at,format=FMT).year == 2020
        assert pd.to_datetime(o.wave1_peak_known_at,format=FMT) <= o.event_dt
        assert str(o.wave1_peak_fixed) == '1' and str(o.wave1_extension_pending) == '0'
        revision = int(float(o.wave1_revision))
        ext = revision > 0
        ext_events = e.loc[(e.setup_id == sid) & (e.event_type == 'WAVE1_EXTENDED_CONFIRMED') & (e.sequence < o.sequence)]
        assert (len(ext_events) > 0) == ext
        if ext:
            assert pd.to_datetime(o.wave1_extension_known_at,format=FMT) <= o.event_dt
            assert (ext_events.event_dt <= o.event_dt).all()
        risk_money,cash = float(x.execution_initial_risk_money),float(x.execution_net_cash)
        net_r = cash/risk_money
        assert risk_money > 0 and abs(net_r-float(x.realized_r)) < 1e-8
        assert abs(cash-float(n.net_cash)) < 1e-8 and abs(net_r-float(n.net_r)) < 1e-8
        assert abs(risk_money-float(n.risk_cash)) < 1e-8
        fill_at = pd.to_datetime(f.fill_at,format=FMT)
        rows.append(dict(setup_id=sid,direction=f.direction,order_at=o.event_at,fill_at=f.fill_at,exit_at=x.exit_at,
                         half_year='H1_JanJun' if fill_at.month <= 6 else 'H2_JulDec',
                         wave1_revision=revision,extended=ext,order_sequence=int(o.sequence),fill_sequence=int(f.sequence),
                         peak_known_at=o.wave1_peak_known_at,extension_known_at=o.wave1_extension_known_at,
                         native_cash=cash,initial_risk_money=risk_money,net_r=net_r,
                         exit_reason=x.exit_deal_reason))
    frame = pd.DataFrame(rows)
    assert abs(frame.net_r.sum()-integrity['runs']['v180_B']['sum_net_r']) < 1e-8
    assert abs(frame.native_cash.sum()-integrity['runs']['v180_B']['summary']['net']) < 1e-8
    frame.to_csv(OUT/'features.csv',index=False,encoding='utf-8-sig')
    cells = []
    for half in ['ALL','H1_JanJun','H2_JulDec']:
        fh = frame if half == 'ALL' else frame.loc[frame.half_year == half]
        for direction in ['ALL','LONG','SHORT']:
            fd = fh if direction == 'ALL' else fh.loc[fh.direction == direction]
            for ext in [False,True]:
                sub = fd.loc[fd.extended == ext]
                r = sub.net_r
                cash = sub.native_cash
                cells.append(dict(half_year=half,direction=direction,extended=ext,n=len(sub),
                                  wins=int((r > 1e-9).sum()),losses=int((r < -1e-9).sum()),
                                  net_r=r.sum(),mean_r=r.mean(),net_cash=cash.sum(),
                                  pf_r=r[r > 0].sum()/-r[r < 0].sum() if (r < 0).any() else np.nan,
                                  pf_cash=cash[cash > 0].sum()/-cash[cash < 0].sum() if (cash < 0).any() else np.nan))
    cells = pd.DataFrame(cells)
    cells.to_csv(OUT/'fixed_cells.csv',index=False,encoding='utf-8-sig')
    files = [SOURCE/'config.csv',SOURCE/'events.csv',ROOT/'analysis/integrity/native_positions.csv',ROOT/'analysis/integrity/native_integrity.json']
    audit = dict(status='PASS',count=353,unique_fill_exit_order=353,entry_year=2020,version=cfg['ea_version'],
                 symbol=cfg['symbol'],upper_tf=cfg['upper_tf'],lower_tf=cfg['lower_tf'],
                 policy='ONE fixed flag: ORDER.wave1_revision > 0; no new thresholds',
                 total_net_r=frame.net_r.sum(),total_net_cash=frame.native_cash.sum(),
                 native_cash_r_matches=353,peak_and_extension_known_before_order=353,
                 inputs={str(p):digest(p) for p in files},
                 tick_quality='0% real ticks; EVERY_TICK_GENERATION; see archived native_integrity.json',
                 exit_difference='v1.80 fixed RR1 TP extended toward W1 endpoint; opposite-W1 profit exit. Not v1.92 half1R/stepSL/24h.',
                 generalization='Archived, previously examined cohort; neither pristine OOS nor pooled with 2025.')
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    print(cells.to_string(index=False))


if __name__ == '__main__':
    main()
