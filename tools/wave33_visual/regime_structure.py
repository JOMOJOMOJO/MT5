"""Causal, descriptive wave-structure research on the fixed 100 OFF entries.

Reads frozen CSV only. No EA launch, parameter search, or strategy mutation.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path('reports/backtest/analysis/wave33_regime_diagnosis_20261027')
OUT = BASE / 'structure'
FMT = '%Y.%m.%d %H:%M:%S'


def ts(x):
    return pd.to_datetime(x, format=FMT, errors='coerce')


def num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else np.nan
    except (ValueError, TypeError):
        return np.nan


def minutes(a, b):
    return (ts(a)-ts(b)).total_seconds()/60 if pd.notna(ts(a)) and pd.notna(ts(b)) else np.nan


def metrics(f):
    r = f.net_r.astype(float)
    cash = f.net_cash.astype(float)
    return dict(n=len(f), wins=int((r > 1e-9).sum()), losses=int((r < -1e-9).sum()),
                net_r=r.sum(), mean_r=r.mean(), net_cash=cash.sum(),
                pf_r=r[r > 0].sum()/-r[r < 0].sum() if (r < 0).any() else np.nan,
                pf_cash=cash[cash > 0].sum()/-cash[cash < 0].sum() if (cash < 0).any() else np.nan)


def normalize(frame, strict=False):
    """Known source-time order; H/L on the same bar is not assigned an order.

    For a full wave, an ambiguity invalidates the measurement. For prehistory,
    reset at the ambiguity; eight later clean pivots can establish new context.
    """
    out, ambiguities = [], 0
    ambiguous = set(frame.loc[frame.pt.duplicated(keep=False), 'pt'])
    for p in frame.sort_values(['pt', 'sequence']).itertuples(index=False):
        if p.pt in ambiguous:
            ambiguities += 1
            out = []
            if strict:
                return [], ambiguities
            continue
        point = dict(high=p.observed_pivot_label in ('H', 'HH', 'LH'),
                     price=num(p.observed_pivot_price), time=p.pt,
                     known=p.pk, sequence=p.sequence)
        if out and out[-1]['high'] == point['high']:
            if (point['high'] and point['price'] > out[-1]['price']) or (not point['high'] and point['price'] < out[-1]['price']):
                out[-1] = point
        else:
            out.append(point)
    return out, ambiguities


def measure_one(t, e, lower, chop):
    sid = t.setup_id
    own = e.loc[e.setup_id == sid]
    order = own.loc[own.event_type == 'ORDER']
    assert len(order) == 1
    o = order.iloc[0]
    cutoff = o.event_dt
    prior = e.loc[(e.sequence < o.sequence) & (e.event_dt <= cutoff)]
    own_prior = prior.loc[prior.setup_id == sid]
    candidate = own_prior.loc[own_prior.event_type == 'WAVE1_BREAK'].iloc[0]
    sign = 1 if o.direction == 'LONG' else -1
    origin, peak = ts(o.wave1_start_time), ts(o.wave1_peak_time)
    origin_price, peak_price = num(o.wave1_start_price), num(o.wave1_peak_price)
    span = sign*(peak_price-origin_price)
    assert span > 0 and ts(o.wave1_start_known_at) <= cutoff and ts(o.wave1_peak_known_at) <= cutoff
    duration = minutes(o.wave1_peak_time, o.wave1_start_time)
    pivots = prior.loc[prior.event_type == 'PIVOT_CONFIRMED'].copy()
    wp = pivots.loc[(pivots.observed_pivot_tf == 'PERIOD_M1') & (pivots.pt > origin) & (pivots.pt < peak) & (pivots.pk <= cutoff)]
    norm, amb = normalize(wp, strict=True)
    path = np.array([origin_price] + [p['price'] for p in norm] + [peak_price])
    adverse = np.maximum(0, -sign*np.diff(path)).sum()
    chop_value = adverse/span if amb == 0 and lower.bar_time.min() <= origin else np.nan
    native = chop.loc[(chop.setup_id == sid) & (chop.source_event == 'ORDER')]
    assert len(native) == 1 and ts(native.iloc[0].evaluation_at) == cutoff
    native = native.iloc[0]
    native_value = num(native.backtrack_ratio) if native.status != 'UNAVAILABLE' else np.nan
    assert (pd.isna(chop_value) and pd.isna(native_value)) or abs(chop_value-native_value) < 1e-9
    # Native logged path is an independent source of availability checks.
    native_known = [ts(v) for v in str(native.path_known_at).split('|') if v]
    assert all(p <= cutoff for p in native_known)
    pre = e.loc[(e.event_type == 'PIVOT_CONFIRMED') & (e.observed_pivot_tf == 'PERIOD_M5') &
                (e.pt < origin) & (e.pk <= candidate.event_dt) & (e.sequence < candidate.sequence)]
    pre_norm, pre_amb = normalize(pre)
    pre8 = pre_norm[-8:]
    complete = len(pre8) == 8
    highs = [p['price'] for p in pre8 if p['high']]
    lows = [p['price'] for p in pre8 if not p['high']]
    changes = [b-a for values in (highs, lows) for a, b in zip(values, values[1:])]
    agreement = np.mean([-sign*d > 0 for d in changes]) if complete else np.nan
    leg = np.median([abs(b['price']-a['price']) for a, b in zip(pre8, pre8[1:])]) if complete else np.nan
    outer = (max(highs) if sign > 0 else min(lows)) if complete else np.nan
    w2time = ts(o.wave2_extreme_time)
    depth = num(o.retracement_ratio)
    age_ratio = minutes(o.event_at, o.wave1_peak_time)/duration if duration > 0 else np.nan
    # All opposite/retry context uses ONLY already-observed candidate snapshots.
    candidates = prior.loc[(prior.event_type == 'WAVE1_BREAK') & (prior.setup_id != sid)]
    same_origin = candidates.loc[(candidates.wave1_start_time == o.wave1_start_time) &
                                 (pd.to_numeric(candidates.wave1_start_price)-origin_price).abs().lt(1e-8)]
    snapshots = prior.loc[prior.setup_id.isin(candidates.setup_id)].groupby('setup_id', sort=False).tail(1)
    opposite = snapshots.loc[snapshots.direction != o.direction]
    shared_a = (opposite.wave1_peak_time == o.wave1_start_time) & (pd.to_numeric(opposite.wave1_peak_price)-origin_price).abs().lt(1e-8)
    shared_b = (opposite.wave1_start_time == o.wave1_peak_time) & (pd.to_numeric(opposite.wave1_start_price)-peak_price).abs().lt(1e-8)
    shared = opposite.loc[shared_a | shared_b]
    previous_orders = prior.loc[(prior.event_type == 'ORDER') & (prior.direction == o.direction)]
    prior_entry = previous_orders.iloc[-1] if len(previous_orders) else None
    candidate_price = pd.to_numeric(candidates.upper_break_level, errors='coerce')
    inside = candidates.loc[candidate_price.between(min(origin_price, peak_price), max(origin_price, peak_price))]
    last_inside = inside.iloc[-1] if len(inside) else None
    earliest_peak = own_prior.loc[own_prior.event_type.isin(['WAVE1_PEAK_CONFIRMED', 'WAVE1_EXTENDED_CONFIRMED'])].iloc[0]
    latest_structure = own_prior.loc[own_prior.event_type == 'LOWER_STRUCTURE_CONFIRMED']
    assert len(latest_structure) > 0
    lower_times = [pd.Timestamp(int(v), unit='s') for v in str(o.lower_pivot_times).split('|') if v]
    assert all(pt <= cutoff for pt in lower_times)
    signal_close = ts(o.signal_at)
    close_cut = min(cutoff, signal_close) if pd.notna(signal_close) else cutoff
    available_bars = lower.loc[(lower.known_at <= cutoff) & (lower.closed_at <= close_cut)]
    w1_bars = available_bars.loc[(available_bars.bar_time >= origin) & (available_bars.bar_time < peak)]
    w2_bars = available_bars.loc[(available_bars.bar_time >= peak) & (available_bars.bar_time < cutoff)]
    # Availability independent of exit/fill data: ORDER snapshot and prior rows only.
    row = dict(sample_id=t.sample_id, setup_id=sid, run=t.run, entry_month=t.entry_month,
               direction=t.direction, net_r=t.net_r, net_cash=t.net_cash,
               order_at=str(cutoff), order_sequence=int(o.sequence),
               wave1_origin_at=str(origin), wave1_peak_at=str(peak),
               wave1_origin_price=origin_price, wave1_peak_price=peak_price,
               wave1_span=span, wave1_duration_min=duration,
               wave1_observed_m1_intervals=len(w1_bars), wave2_observed_m1_intervals=len(w2_bars),
               wave2_observed_intervals_over_wave1=len(w2_bars)/len(w1_bars) if len(w1_bars) else np.nan,
               wave1_peak_confirmation_lag_min=minutes(o.wave1_peak_known_at, o.wave1_peak_time),
               wave1_peak_known_to_order_min=minutes(o.event_at, o.wave1_peak_known_at),
               wave1_original_peak_at=earliest_peak.wave1_peak_time,
               wave1_original_peak_known_at=earliest_peak.wave1_peak_known_at,
               wave1_original_peak_price=num(earliest_peak.wave1_peak_price),
               wave1_span_growth_from_first_peak=span/(sign*(num(earliest_peak.wave1_peak_price)-origin_price))
                   if sign*(num(earliest_peak.wave1_peak_price)-origin_price) > 0 else np.nan,
               wave1_revision=num(o.wave1_revision),
               wave1_extension_events=int(own_prior.event_type.eq('WAVE1_EXTENDED_CONFIRMED').sum()),
               wave1_first_peak_to_final_peak_min=minutes(o.wave1_peak_time, earliest_peak.wave1_peak_time),
               wave1_backtrack=chop_value, wave1_raw_m1_pivots=len(wp),
               wave1_normalized_m1_pivots=len(norm) if not amb else np.nan,
               wave1_ambiguous_barriers=amb, wave1_native_chop_status=native.status,
               preorigin_pivots=len(pre8), preorigin_complete8=complete,
               preorigin_ambiguous_historical_rows=pre_amb,
               preorigin_countertrend_agreement=agreement,
               preorigin_leg_median=leg, wave1_over_preleg=span/leg if leg > 0 else np.nan,
               preorigin_outer=outer, wave1_outer_margin=(sign*(peak_price-outer)/span) if complete else np.nan,
               preorigin_source_times='|'.join(str(p['time']) for p in pre8),
               preorigin_known_times='|'.join(str(p['known']) for p in pre8),
               preorigin_source_prices='|'.join(str(p['price']) for p in pre8),
               preorigin_cutoff=str(candidate.event_dt),
               wave2_depth=depth, wave2_age_min=minutes(o.event_at, o.wave1_peak_time),
               wave2_age_over_wave1=age_ratio,
               wave2_extreme_to_order_min=minutes(o.event_at, o.wave2_extreme_time),
               wave2_known_to_order_min=minutes(o.event_at, o.wave2_extreme_known_at),
               wave2_deepest_closed_ratio_recorded=num(o.fib_close_ratio) if o.fib_close_at else np.nan,
               lower_stage=o.lower_entry_stage, lower_recognition=o.lower_recognition,
               lower_trigger=o.trigger_type,
               lower_structure_known_to_order_min=minutes(o.event_at, o.lower_structure_known_at),
               lower_structure_last_event_to_order_min=minutes(o.event_at, latest_structure.iloc[-1].event_at),
               lower_last_pivot_to_order_min=(cutoff-max(lower_times)).total_seconds()/60 if lower_times else np.nan,
               lower_extreme_to_last_pivot_min=(max(lower_times)-w2time).total_seconds()/60 if lower_times else np.nan,
               fib_touch_to_order_min=minutes(o.event_at, o.fib_touch_known_at),
               candidate_to_order_min=minutes(o.event_at, candidate.event_at),
               previous_same_origin_candidates=len(same_origin),
               previous_opposite_candidates=len(candidates.loc[candidates.direction != o.direction]),
               previous_opposite_shared_anchor=len(shared),
               previous_inside_wave1_break_candidates=len(inside),
               since_prior_inside_wave1_candidate_min=minutes(o.event_at, last_inside.event_at) if last_inside is not None else np.nan,
               prior_same_direction_entry_distance_over_wave1=abs(num(o.entry_price)-num(prior_entry.entry_price))/span if prior_entry is not None else np.nan,
               prior_same_direction_entry_age_min=minutes(o.event_at, prior_entry.event_at) if prior_entry is not None else np.nan)
    flags = {
        'flag_wave1_choppy': None if pd.isna(chop_value) else chop_value >= .5-1e-12,
        'flag_pre_countertrend_at_least_half': None if pd.isna(agreement) else agreement >= .5,
        'flag_wave1_larger_than_preleg': None if pd.isna(row['wave1_over_preleg']) else row['wave1_over_preleg'] > 1,
        'flag_wave1_breaks_pre8_outer': None if pd.isna(row['wave1_outer_margin']) else row['wave1_outer_margin'] > 0,
        'flag_wave1_extended': row['wave1_revision'] > 0,
        'flag_wave2_older_than_wave1': None if pd.isna(age_ratio) else age_ratio > 1,
        'flag_wave2_extreme_deeper_618': None if pd.isna(depth) else depth > .618+1e-12,
        'flag_previous_same_origin_candidate': row['previous_same_origin_candidates'] > 0,
        'flag_previous_opposite_shared_anchor': row['previous_opposite_shared_anchor'] > 0,
    }
    row.update(flags)
    audit = dict(sample_id=t.sample_id, order_sequence=int(o.sequence),
                 wave1_pivots=len(wp), wave1_ambiguity=amb, chop_native_match=True,
                 pre8_complete=complete, pre8_latest_known=str(max(p['known'] for p in pre8)) if pre8 else '',
                 pre8_known_before_candidate=all(p['known'] <= candidate.event_dt for p in pre8),
                 pre8_source_before_origin=all(p['time'] < origin for p in pre8),
                 all_wave_pivots_before_order=bool((wp.pk <= cutoff).all() and (wp.sequence < o.sequence).all()),
                 anchor_known_before_order=True, native_chop_path_known_before_order=True,
                 lower_pivot_sources_before_order=True, no_exit_snapshot_input=True)
    return row, audit


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((BASE/'source_manifest.json').read_text(encoding='utf-8'))
    entries = pd.read_csv(BASE/'entries.csv')
    rows, audits = [], []
    for run, trades in entries.groupby('run', sort=False):
        source = manifest[run]['source']
        e = pd.read_csv(source['events']['path'], sep=';', keep_default_na=False, low_memory=False)
        e['sequence'] = np.arange(len(e))
        e['event_dt'], e['pt'], e['pk'] = ts(e.event_at), ts(e.observed_pivot_time), ts(e.observed_pivot_known_at)
        lower = pd.read_csv(source['lower_bars']['path'], sep=';')
        for col in ['bar_time','known_at','closed_at']:
            lower[col] = ts(lower[col])
        chop = pd.read_csv(source['chop']['path'], sep=';', keep_default_na=False)
        for t in trades.itertuples(index=False):
            row, audit = measure_one(t, e, lower, chop)
            rows.append(row); audits.append(audit)
    frame = pd.DataFrame(rows)
    assert len(frame) == 100 and frame.sample_id.is_unique
    frame.to_csv(OUT/'features.csv', index=False, encoding='utf-8-sig')
    cells = []
    flags = [c for c in frame if c.startswith('flag_')]
    categories = ['lower_stage', 'lower_recognition', 'lower_trigger']
    for month in ['ALL']+sorted(frame.entry_month.unique()):
        fm = frame if month == 'ALL' else frame.loc[frame.entry_month == month]
        for direction in ['ALL', 'LONG', 'SHORT']:
            fd = fm if direction == 'ALL' else fm.loc[fm.direction == direction]
            for feature in flags+categories:
                labels = fd[feature].map(lambda v: 'UNAVAILABLE' if pd.isna(v) else str(v))
                universe = ['False','True','UNAVAILABLE'] if feature in flags else sorted(set(frame[feature].astype(str)))+['UNAVAILABLE']
                for label in universe:
                    sub = fd.loc[labels == label]
                    cells.append(dict(month=month, direction=direction, feature=feature, cell=label, **metrics(sub)))
    pd.DataFrame(cells).to_csv(OUT/'fixed_cells.csv', index=False, encoding='utf-8-sig')
    summaries = []
    continuous = [c for c in frame.select_dtypes(include='number') if c not in ['net_cash','net_r','order_sequence']]
    for month in ['ALL']+sorted(frame.entry_month.unique()):
        fm = frame if month == 'ALL' else frame.loc[frame.entry_month == month]
        for direction in ['ALL','LONG','SHORT']:
            fd = fm if direction == 'ALL' else fm.loc[fm.direction == direction]
            for feature in continuous:
                for outcome in ['ALL','WIN','LOSS']:
                    sub = fd if outcome == 'ALL' else fd.loc[(fd.net_r > 1e-9) if outcome == 'WIN' else (fd.net_r < -1e-9)]
                    v = sub[feature].dropna()
                    summaries.append(dict(month=month,direction=direction,outcome=outcome,feature=feature,
                                          n=len(v),missing=len(sub)-len(v),median=v.median(),mean=v.mean(),
                                          p25=v.quantile(.25),p75=v.quantile(.75),min=v.min(),max=v.max()))
    pd.DataFrame(summaries).to_csv(OUT/'continuous_summary.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(audits).to_csv(OUT/'availability_audit.csv',index=False,encoding='utf-8-sig')
    # Effect stability: all fixed flags, not a best-bin selection.
    stability = []
    frame['entry_day'] = pd.to_datetime(frame.order_at).dt.strftime('%Y-%m-%d')
    rng = np.random.default_rng(20261027)
    for feature in flags:
        valid = frame.loc[frame[feature].notna()].copy()
        if valid[feature].nunique() < 2:
            stability.append(dict(feature=feature, status='NO_VARIATION', valid_n=len(valid)))
            continue
        def contrast(sub):
            return sub.loc[sub[feature] == True,'net_r'].mean()-sub.loc[sub[feature] == False,'net_r'].mean()
        loo = np.array([contrast(valid.loc[valid.entry_day != day]) for day in valid.entry_day.unique()])
        loo = loo[np.isfinite(loo)]
        daygroups = [g for _,g in valid.groupby('entry_day')]
        ds = np.array([[g.loc[g[feature] == True,'net_r'].sum(),g.loc[g[feature] == False,'net_r'].sum(),
                        (g[feature] == True).sum(),(g[feature] == False).sum()] for g in daygroups],dtype=float)
        weights = rng.multinomial(len(ds),np.repeat(1/len(ds),len(ds)),size=4000)
        totals = weights@ds
        ok = (totals[:,2] > 0)&(totals[:,3] > 0)
        boot = totals[ok,0]/totals[ok,2]-totals[ok,1]/totals[ok,3]
        strata = []
        for _,group in valid.groupby(['entry_month','direction']):
            if group[feature].nunique() == 2:
                strata.append((len(group),contrast(group)))
        stability.append(dict(feature=feature,status='EXPLORATORY_DESCRIPTIVE',valid_n=len(valid),
                              true_minus_false_mean_r=contrast(valid),
                              leave_one_day_min=float(loo.min()),leave_one_day_max=float(loo.max()),
                              bootstrap_day_ci_low=np.quantile(boot,.025),bootstrap_day_ci_high=np.quantile(boot,.975),
                              month_direction_strata=len(strata),
                              month_direction_weighted_contrast=sum(n*d for n,d in strata)/sum(n for n,d in strata)))
    pd.DataFrame(stability).to_csv(OUT/'stability.csv',index=False,encoding='utf-8-sig')
    cases = []
    for month in sorted(frame.entry_month.unique()):
        for outcome in ['WIN','LOSS']:
            sub = frame.loc[(frame.entry_month == month) & (frame.wave1_revision > 0) &
                            ((frame.net_r > 0) if outcome == 'WIN' else (frame.net_r < 0))].sort_values('order_at')
            if len(sub):
                case = sub.iloc[0].to_dict()
                case['selection_rule'] = f'First {month} extended {outcome}; not best/worst selection'
                cases.append(case)
    for outcome in ['WIN','LOSS']:
        sub = frame.loc[(frame.direction == 'LONG') & (frame.wave1_revision == 0) &
                        ((frame.net_r > 0) if outcome == 'WIN' else (frame.net_r < 0))].sort_values('order_at')
        if len(sub):
            case = sub.iloc[0].to_dict()
            case['selection_rule'] = f'First nonextended LONG {outcome}; counterexample control'
            cases.append(case)
    pd.DataFrame(cases).to_csv(OUT/'representative_cases.csv',index=False,encoding='utf-8-sig')
    traces = []
    for run in sorted(set(c['run'] for c in cases)):
        e = pd.read_csv(manifest[run]['source']['events']['path'],sep=';',keep_default_na=False,low_memory=False)
        e['sequence'] = np.arange(len(e))
        for case in [c for c in cases if c['run'] == run]:
            sub = e.loc[(e.setup_id == case['setup_id']) & (e.sequence <= case['order_sequence']) &
                        (e.event_type.isin(['WAVE1_BREAK','WAVE1_PEAK_CONFIRMED','WAVE1_EXTENDED_CONFIRMED',
                                          'WAVE1_EXTENSION_STARTED','WAVE1_EXTENSION_LOCKED','FIB_TOUCH',
                                          'LOWER_STRUCTURE_CONFIRMED','LOWER_STRUCTURE_LOST','PIVOT_TRIGGER','SIGNAL','ORDER']))].copy()
            sub['sample_id'] = case['sample_id']
            sub['outcome_net_r'] = case['net_r']
            keep = ['sample_id','outcome_net_r','sequence','event_at','event_type','reason','wave1_start_time',
                    'wave1_start_price','wave1_peak_time','wave1_peak_price','wave1_peak_known_at','wave1_revision',
                    'wave2_extreme_time','wave2_extreme_price','retracement_ratio','lower_recognition','lower_entry_stage',
                    'lower_structure_known_at','trigger_type','trigger_known_at','entry_price','sl_price']
            traces.append(sub[keep])
    pd.concat(traces).to_csv(OUT/'representative_event_traces.csv',index=False,encoding='utf-8-sig')
    payload = dict(entries=len(frame), audits=len(audits), native_chop_matches=sum(a['chop_native_match'] for a in audits),
                   flag_features=flags, categorical_features=categories, continuous_features=continuous,
                   missing={c:int(frame[c].isna().sum()) for c in frame},
                   scope='Fixed-entry descriptive OFF-only research; no threshold scan, EA change, or tester run',
                   source_clock='Broker/source; UTC mapping unverified',
                   same_timestamp_control='PIVOT/CANDIDATE event sequence strictly precedes ORDER; known_at also checked',
                   preorigin_control='Preorigin context frozen as of initial candidate, before ORDER; source before final origin',
                   future_input_count=0)
    (OUT/'audit.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(pd.DataFrame(cells).query("month == 'ALL' and direction == 'ALL'").to_string(index=False))


if __name__ == '__main__':
    main()
