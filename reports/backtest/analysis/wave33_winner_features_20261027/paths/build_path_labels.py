"""Fixed 1/2/3R barrier diagnostics from saved OHLC; never starts MT5.

This is an interval/ambiguity audit, not a tick backtest or strategy return.
Actual fills/initial SL are fixed; actual exits are deliberately ignored.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent
REGIME = ROOT / 'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
ANNUAL = ROOT / 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both'
FMT = '%Y.%m.%d %H:%M:%S'
MINUTE = pd.Timedelta(minutes=1)
INPUTS = {}


def hash_file(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def record(p):
    INPUTS[str(p.relative_to(ROOT)).replace('\\', '/')] = hash_file(p)


def load_bars(paths):
    frames = []
    for p in paths:
        record(p)
        f = pd.read_csv(p, sep=';')
        assert set(f.tf) == {'PERIOD_M1'} and set(f.symbol) == {'XAUUSD+'}
        for c in ['bar_time', 'closed_at', 'known_at']:
            f[c] = pd.to_datetime(f[c], format=FMT)
        assert f.bar_time.is_unique and f.bar_time.is_monotonic_increasing
        assert ((f.closed_at - f.bar_time) == MINUTE).all()
        assert (f.high >= f[['open', 'close', 'low']].max(axis=1)).all()
        assert (f.low <= f[['open', 'close', 'high']].min(axis=1)).all()
        f['source_path'] = str(p.relative_to(ROOT)).replace('\\', '/')
        frames.append(f)
    frame = pd.concat(frames, ignore_index=True)
    repeated = frame.loc[frame.bar_time.duplicated(False)]
    # Combining adjacent archived runs is allowed only when overlapping OHLC agree.
    for _, g in repeated.groupby('bar_time'):
        assert len(g[['open', 'high', 'low', 'close']].drop_duplicates()) == 1
    overlap = int(frame.bar_time.duplicated().sum())
    frame = frame.sort_values(['bar_time', 'known_at']).drop_duplicates('bar_time').set_index('bar_time')
    return frame, overlap


def prepare():
    entries_path = REGIME / 'entries.csv'
    manifest_path = REGIME / 'source_manifest.json'
    record(entries_path); record(manifest_path)
    primary = pd.read_csv(entries_path)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    metadata = []
    for run, rec in manifest.items():
        event_path = ROOT / rec['source']['events']['path']
        config_path = ROOT / rec['source']['config']['path']
        record(event_path); record(config_path)
        assert hash_file(event_path) == rec['source']['events']['sha256']
        assert hash_file(config_path) == rec['source']['config']['sha256']
        cfg = dict(line.split(';', 1) for line in config_path.read_text(encoding='utf-8-sig').splitlines()[1:] if ';' in line)
        point = float(cfg['point'])
        e = pd.read_csv(event_path, sep=';', keep_default_na=False, low_memory=False)
        orders = e.loc[e.event_type == 'ORDER'].set_index('setup_id')
        fills = e.loc[e.event_type == 'FILL'].set_index('setup_id')
        for _, t in primary.loc[primary.run == run].iterrows():
            o, f = orders.loc[t.setup_id], fills.loc[t.setup_id]
            assert isinstance(o, pd.Series) and isinstance(f, pd.Series)
            spread = float(o.spread_points) * point
            metadata.append(dict(cohort='current_2025_v192', sample_id=t.sample_id, run=run,
                                 setup_id=t.setup_id, symbol='XAUUSD+', direction=t.direction,
                                 order_at=o.event_at, fill_at=t.fill_at, fill_timestamp_precision='milliseconds',
                                 fill_msc=int(t.fill_msc), actual_exit_at=t.exit_at, entry_month=t.entry_month,
                                 entry_price=float(t.entry_price), initial_sl=float(t.initial_sl),
                                 risk_price=float(t.original_risk_price), entry_spread_price=spread,
                                 actual_net_r=float(t.net_r), actual_winner=float(t.net_r) > 0,
                                 point=point, source_version='1.92', source_exit='half1R_stepSL_24h',
                                 tick_limit='full_tickstream_not_exported;FebMar_some_generated_minutes'))
    # Previously examined different-version archive: keep entirely separate.
    annual_features_path = REGIME / 'structure/annual_extension/features.csv'
    record(annual_features_path)
    a = pd.read_csv(annual_features_path)
    event_path, config_path = ANNUAL / 'events.csv', ANNUAL / 'config.csv'
    record(event_path); record(config_path)
    e = pd.read_csv(event_path, sep=';', keep_default_na=False, low_memory=False)
    orders, fills = [e.loc[e.event_type == k].set_index('setup_id') for k in ['ORDER', 'FILL']]
    cfg = dict(line.split(';', 1) for line in config_path.read_text(encoding='utf-8-sig').splitlines()[1:] if ';' in line)
    assert cfg['ea_version'] == '1.80'
    point = float(cfg['point'])
    for _, t in a.iterrows():
        o, f = orders.loc[t.setup_id], fills.loc[t.setup_id]
        entry, sl = float(f.entry_price), float(f.sl_price)
        metadata.append(dict(cohort='archive_2020_v180B', sample_id='archive_2020_v180B|' + t.setup_id,
                             run='v180_B', setup_id=t.setup_id, symbol='XAUUSD+', direction=t.direction,
                             order_at=o.event_at, fill_at=t.fill_at, fill_timestamp_precision='seconds_only',
                             fill_msc=int(pd.Timestamp(t.fill_at).value // 1_000_000),
                             actual_exit_at=t.exit_at, entry_month=str(pd.Timestamp(t.fill_at).to_period('M')),
                             entry_price=entry, initial_sl=sl, risk_price=abs(entry - sl),
                             entry_spread_price=float(o.spread_points) * point, actual_net_r=float(t.net_r),
                             actual_winner=float(t.net_r) > 0, point=point, source_version='1.80',
                             source_exit='fixedRR1_extended_toward_W1_oppositeprofit',
                             tick_limit='0percent_real_ticks_generated'))
    # Additional archive: same logged v1.80 strategy settings; code identity is
    # not established. Keep separate cohort and year, never silently pool.
    inv = OUT.parent / 'inventory'
    frozen = json.loads((inv / 'cohort_manifest.json').read_text(encoding='utf-8'))
    config_path = ROOT / frozen['source']['config']['path']
    event_path = inv / 'v180_2023_2024_entry_events.csv'
    record(config_path); record(event_path)
    cfg = dict(line.split(';',1) for line in config_path.read_text(encoding='utf-8-sig').splitlines()[1:] if ';' in line)
    point = float(cfg['point'])
    e = pd.read_csv(event_path,sep=';',keep_default_na=False,low_memory=False)
    e['selected_sequence'] = np.arange(len(e))
    orders,fills,exits = [e.loc[e.event_type==k].set_index('setup_id') for k in ['ORDER','FILL','EXIT']]
    assert all(x.index.is_unique for x in [orders,fills,exits])
    assert len(fills)==674 and set(fills.index)==set(exits.index) and set(fills.index)<=set(orders.index)
    annual_checks=[]
    for sid,f in fills.iterrows():
        o,x=orders.loc[sid],exits.loc[sid]
        assert o.selected_sequence<f.selected_sequence<x.selected_sequence
        assert o.event_at<=f.event_at<=x.event_at
        entry,sl=float(f.entry_price),float(f.sl_price)
        money,cash=float(x.execution_initial_risk_money),float(x.execution_net_cash)
        assert money>0 and abs(cash/money-float(x.realized_r))<1e-8
        assert f.event_at[:4] in ['2023','2024']
        annual_checks.append(dict(setup_id=sid,order_before_fill_before_exit=True,cash_r_match=True,initial_risk_money=money,net_cash=cash,net_r=cash/money))
        metadata.append(dict(cohort='archive_2023_2024_v180B',sample_id='archive_2023_2024_v180B|'+sid,
            run='v180_2023_2024',setup_id=sid,symbol='XAUUSD+',direction=f.direction,
            order_at=o.event_at,fill_at=f.event_at,fill_timestamp_precision='seconds_only',
            fill_msc=int(pd.Timestamp(f.event_at).value//1_000_000),actual_exit_at=x.exit_at,
            entry_month=str(pd.Timestamp(f.event_at).to_period('M')),entry_price=entry,initial_sl=sl,
            risk_price=abs(entry-sl),entry_spread_price=float(o.spread_points)*point,
            actual_net_r=cash/money,actual_winner=cash>0,point=point,source_version='1.80',
            source_exit='fixedRR1_extended_toward_W1_oppositeprofit',tick_limit='native_tick_quality_and_EX5_identity_unverified'))
    pd.DataFrame(annual_checks).to_csv(inv/'annual_integrity_checks.csv',index=False)
    meta = pd.DataFrame(metadata)
    assert len(meta) == 1127 and meta.sample_id.is_unique
    for _, t in meta.iterrows():
        assert t.risk_price > 0 and t.entry_spread_price >= 0
        assert abs(abs(t.entry_price - t.initial_sl) - t.risk_price) < 1e-7
        assert (t.entry_price > t.initial_sl) == (t.direction == 'LONG')
    meta.to_csv(OUT / 'metadata.csv', index=False, encoding='utf-8-sig')
    return meta, manifest


def partial_step(active, outcomes, high_hit, low_hit):
    """An entry/deadline bar may have touched a level outside eligible time.

    Keep the survival branch plus every possible touched barrier; this never
    turns an entry-minute touch into a proven executable TP/SL.
    """
    if active and high_hit:
        outcomes.add('TP')
    if active and low_hit:
        outcomes.add('SL')
    return active, outcomes


def label(t, bars, rr, model):
    entry = pd.Timestamp(int(t.fill_msc), unit='ms')
    deadline = entry + pd.Timedelta(hours=24)
    direction = 1 if t.direction == 'LONG' else -1
    shift = t.entry_spread_price if model == 'SHORT_FIXED_ENTRY_SPREAD_PROXY' else 0.0
    target = t.entry_price + direction * rr * t.risk_price
    stop = t.initial_sl
    active, outcomes, causes = True, set(), set()
    start = entry.floor('min')
    first_terminal = None
    last_seen = None
    examined = 0
    favorable_max = -math.inf
    adverse_min = math.inf
    end = deadline.floor('min')
    # Every scheduled minute is required until resolution. Missing sessions are
    # censored because no native tick/session schedule was exported.
    for stamp in pd.date_range(start, end, freq='min'):
        if not active:
            break
        if stamp not in bars.index:
            causes.add('DATASET_END' if stamp > bars.index.max() else 'OBSERVATION_GAP')
            outcomes.add('UNKNOWN')
            active = False
            first_terminal = stamp
            break
        b = bars.loc[stamp]
        last_seen = stamp
        examined += 1
        hi, lo, op = float(b.high) + shift, float(b.low) + shift, float(b.open) + shift
        favorable = hi if direction == 1 else lo
        adverse = lo if direction == 1 else hi
        tp_hit = direction * (favorable - target) >= -1e-9
        sl_hit = direction * (adverse - stop) <= 1e-9
        is_entry = stamp == start
        is_deadline = stamp == end
        if is_entry or is_deadline:
            if tp_hit or sl_hit:
                causes.add('PARTIAL_ENTRY_BAR' if is_entry else 'PARTIAL_DEADLINE_BAR')
            active, outcomes = partial_step(active, outcomes, tp_hit, sl_hit)
            if is_deadline:
                outcomes.add('TIMEOUT')
                active = False
                first_terminal = deadline
            continue
        favorable_max = max(favorable_max, direction * (favorable - t.entry_price) / t.risk_price)
        adverse_min = min(adverse_min, direction * (adverse - t.entry_price) / t.risk_price)
        # A full-bar open beyond one barrier identifies that branch before its
        # later high/low. Gap fill value is unknown; only touch order is labeled.
        open_tp = direction * (op - target) >= -1e-9
        open_sl = direction * (op - stop) <= 1e-9
        assert not (open_tp and open_sl)
        if open_tp or open_sl:
            outcomes.add('TP' if open_tp else 'SL')
            causes.add('OPEN_BEYOND_BARRIER')
            active = False
            first_terminal = stamp
        elif tp_hit or sl_hit:
            if tp_hit:
                outcomes.add('TP')
            if sl_hit:
                outcomes.add('SL')
            if tp_hit and sl_hit:
                causes.add('SAME_FULL_BAR_TP_SL')
            active = False
            first_terminal = stamp
    assert not active
    if 'UNKNOWN' in outcomes:
        status = 'CENSORED'
    elif len(outcomes) > 1:
        status = 'AMBIGUOUS'
    else:
        status = {'TP': 'CONFIRMED_WIN', 'SL': 'CONFIRMED_LOSS', 'TIMEOUT': 'TIMEOUT'}[next(iter(outcomes))]
    return dict(cohort=t.cohort, sample_id=t.sample_id, run=t.run, setup_id=t.setup_id,
                direction=t.direction, entry_month=t.entry_month, order_at=t.order_at,
                fill_at=t.fill_at, rr=rr, price_model=model, status=status,
                possible_results='|'.join(sorted(outcomes)), ambiguity_or_censor_reasons='|'.join(sorted(causes)),
                entry_price=t.entry_price, initial_sl=stop, target_price=target,
                original_risk_price=t.risk_price, assumed_ask_minus_bid=shift,
                deadline=str(deadline), terminal_observed_bar=str(first_terminal),
                last_observed_bar=str(last_seen), examined_scheduled_minutes=examined,
                complete_bar_favorable_r_to_terminal=favorable_max if math.isfinite(favorable_max) else np.nan,
                complete_bar_adverse_r_to_terminal=adverse_min if math.isfinite(adverse_min) else np.nan,
                actual_exit_at=t.actual_exit_at, actual_net_r=t.actual_net_r,
                actual_winner=t.actual_winner, source_version=t.source_version,
                quote_limitation='BID_OHLC_ONLY;not_tick_order;not_net_realized_payoff' if direction == 1 else
                'ASK_NOT_SAVED;constant_entry_spread_proxy' if shift else 'ASK_NOT_SAVED;zero_spread_optimistic_proxy')


def summaries(labels):
    rows = []
    groups = [('all', 'all', labels)]
    for col in ['entry_month', 'direction', 'actual_winner']:
        groups.extend((col, str(k), g) for k, g in labels.groupby(col))
    # Always retain cohort and price model separation; never pool old/current.
    for dim, val, frame in groups:
        for (cohort, model, rr), g in frame.groupby(['cohort', 'price_model', 'rr']):
            n = len(g)
            counts = g.status.value_counts()
            w, l, to, amb, cen = [int(counts.get(k, 0)) for k in ['CONFIRMED_WIN', 'CONFIRMED_LOSS', 'TIMEOUT', 'AMBIGUOUS', 'CENSORED']]
            assert w + l + to + amb + cen == n
            # Upper limit includes unresolved rows whose possible outcomes contain
            # TP, plus censor rows for which the unseen future may include TP.
            upper = w + sum('TP' in x or 'UNKNOWN' in x for x in g.loc[g.status.isin(['AMBIGUOUS', 'CENSORED']), 'possible_results'])
            rows.append(dict(cohort=cohort, price_model=model, rr=rr, dimension=dim, value=val,
                             n_candidates=n, n_confirmed_win=w, n_confirmed_loss=l, n_timeout=to,
                             n_ambiguous=amb, n_censored=cen,
                             win_probability_lower_all_candidates=w / n,
                             win_probability_upper_all_candidates=upper / n,
                             binary_breakeven_probability_before_costs=1 / (rr + 1),
                             disclaimer='probability_bounds_not_confidence_interval;timeout_payoff_not_binary;fees_swap_missing'))
    return pd.DataFrame(rows)


def self_tests():
    # Tiny deterministic fixtures exercise order/ambiguity/censoring semantics.
    t = pd.Series(dict(cohort='TEST', sample_id='test', run='test', setup_id='test', direction='LONG',
                       entry_month='2025-01', order_at='2025-01-01 00:00:00', fill_at='2025-01-01 00:00:00',
                       fill_msc=int(pd.Timestamp('2025-01-01 00:00:00.017').value // 1_000_000),
                       entry_price=100., initial_sl=99., risk_price=1., entry_spread_price=.1,
                       actual_exit_at='2025-01-01 00:01:00', actual_net_r=0., actual_winner=False,
                       source_version='TEST'))
    def fixture(values):
        return pd.DataFrame(values, columns=['open', 'high', 'low', 'close'],
                            index=pd.date_range('2025-01-01', periods=len(values), freq='min'))
    cases = [
        ([[100,100.2,99.8,100],[100,101.2,99.8,101]], 'CONFIRMED_WIN'),
        ([[100,100.2,99.8,100],[100,100.2,98.9,99]], 'CONFIRMED_LOSS'),
        ([[100,100.2,99.8,100],[100,101.2,98.9,100]], 'AMBIGUOUS'),
        ([[100,101.2,99.8,100],[100,100.2,98.9,99]], 'AMBIGUOUS'),
        ([[100,101.2,99.8,100],[100,101.2,99.8,101]], 'CONFIRMED_WIN'),
        ([[100,100.2,98.8,100],[100,100.2,98.9,99]], 'CONFIRMED_LOSS'),
        ([[100,100.2,99.8,100]], 'CENSORED'),
        ([[100,100.2,99.8,100],[102,102.1,98.9,100]], 'CONFIRMED_WIN'),
    ]
    for vals, status in cases:
        r = label(t, fixture(vals), 1, 'LONG_BID_OHLC')
        assert r['status'] == status, (vals, r)
    short = t.copy(); short['direction'] = 'SHORT'; short['initial_sl'] = 101.
    r = label(short, fixture([[100,100.2,99.8,100],[100,100.2,98.95,99]]), 1, 'SHORT_FIXED_ENTRY_SPREAD_PROXY')
    assert r['status'] == 'CENSORED'  # bid low touches 1R, ask proxy does not
    vals = fixture([[100,100.2,99.8,100]] * 1441)
    assert label(t, vals, 1, 'LONG_BID_OHLC')['status'] == 'TIMEOUT'
    return 10


def main():
    tests = self_tests()
    metadata, manifest = prepare()
    print(json.dumps({'metadata_ready': len(metadata), 'output': str(OUT / 'metadata.csv')}, ensure_ascii=False), flush=True)
    bars2025, overlap2025 = load_bars([ROOT / m['source']['lower_bars']['path'] for m in manifest.values()])
    bars2020, overlap2020 = load_bars([ANNUAL / 'lower_bars.csv'])
    frozen=json.loads((OUT.parent/'inventory/cohort_manifest.json').read_text())
    bars2324,overlap2324=load_bars([ROOT/frozen['source']['lower_bars']['path']])
    pools={'current_2025_v192':bars2025,'archive_2020_v180B':bars2020,'archive_2023_2024_v180B':bars2324}
    rows = []
    for _, t in metadata.iterrows():
        bars = pools[t.cohort]
        models = ['LONG_BID_OHLC'] if t.direction == 'LONG' else ['SHORT_FIXED_ENTRY_SPREAD_PROXY', 'SHORT_BID_ZERO_SPREAD_OPTIMISTIC']
        for model in models:
            rows.extend(label(t, bars, rr, model) for rr in [1, 2, 3])
    labels = pd.DataFrame(rows)
    labels.to_csv(OUT / 'barrier_labels.csv', index=False, encoding='utf-8-sig')
    summary = summaries(labels)
    summary.to_csv(OUT / 'summary.csv', index=False, encoding='utf-8-sig')
    # Exactly one primary diagnostic price model per entry/RR, with spread
    # optimism retained separately for SHORT sensitivity only.
    main_labels = labels.loc[labels.price_model != 'SHORT_BID_ZERO_SPREAD_OPTIMISTIC']
    assert len(main_labels) == 1127 * 3
    assert not main_labels.duplicated(['sample_id', 'rr']).any()
    meta_wide = metadata.copy().set_index('sample_id')
    for rr in [1, 2, 3]:
        rrrows = main_labels.loc[main_labels.rr == rr].set_index('sample_id')
        for c in ['status', 'possible_results', 'ambiguity_or_censor_reasons', 'terminal_observed_bar', 'quote_limitation']:
            meta_wide[f'rr{rr}_{c}'] = rrrows[c]
    meta_wide.reset_index().to_csv(OUT / 'labels_wide.csv', index=False, encoding='utf-8-sig')
    source_audit = dict(status='PASS', self_tests=tests, unique_entries=1127,
                        cohorts=metadata.groupby('cohort').size().to_dict(), primary_label_rows=len(main_labels),
                        saved_label_rows=len(labels), fixed_rr=[1,2,3], max_holding_hours=24,
                        data_ranges={'2025':[str(bars2025.index.min()),str(bars2025.index.max())],
                                     '2020':[str(bars2020.index.min()),str(bars2020.index.max())],
                                     '2023_2024':[str(bars2324.index.min()),str(bars2324.index.max())]},
                        overlap_ohlc_identical={'2025':overlap2025,'2020':overlap2020,'2023_2024':overlap2324},
                        input_hashes=INPUTS, native_tick_validation=False, short_ask_validation=False,
                        fee_swap_model=False, note='NO EA CHANGES; NO MT5 LAUNCH; OHLC INTERVAL DIAGNOSTIC ONLY')
    for path, digest in INPUTS.items():
        assert hash_file(ROOT / path) == digest
    (OUT / 'audit.json').write_text(json.dumps(source_audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(summary.loc[summary.dimension == 'all'].to_string(index=False), flush=True)


if __name__ == '__main__':
    main()
