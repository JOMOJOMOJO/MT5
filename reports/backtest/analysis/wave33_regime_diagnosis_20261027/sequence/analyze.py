"""Fixed descriptive sequence, time, and execution audit. Never starts MT5."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path.cwd()
BASE = REPO / 'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
OUT = BASE / 'sequence'
REPS = 20000
SEED = 3320261027
AUDIT = []


def check(name, passed, detail=None):
    AUDIT.append(dict(name=name, passed=bool(passed), detail=detail))
    if not passed:
        raise AssertionError((name, detail))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path, tail=None):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        raw = csv.reader(f, delimiter=';')
        header = next(raw)
        for row in raw:
            if header == ['parameter', 'value'] and len(row) > 2:
                # Existing config free-text values can contain unquoted semicolons.
                row = [row[0], ';'.join(row[1:])]
            if tail is not None:
                row = row[:4] + [';'.join(row[4:len(row)-tail])] + row[-tail:]
            check('rectangular_' + Path(path).name, len(row) == len(header))
            yield dict(zip(header, row))


def write(name, rows):
    if not isinstance(rows, pd.DataFrame):
        rows = pd.DataFrame(rows)
    rows.to_csv(OUT/name, index=False, encoding='utf-8-sig')


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [clean(v) for v in o]
    if isinstance(o, (np.bool_,)): return bool(o)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating, float)):
        return float(o) if math.isfinite(o) else None
    return o


def stats(frame):
    r = frame.net_r.to_numpy(float)
    cash = frame.net_cash.to_numpy(float)
    win, loss = r[r > 0], r[r < 0]
    return dict(n=len(r), wins=len(win), losses=len(loss), flats=int(sum(r == 0)),
                sum_r=sum(r), mean_r=np.mean(r) if len(r) else None,
                median_r=np.median(r) if len(r) else None,
                win_rate=len(win)/len(r) if len(r) else None,
                mean_win_r=np.mean(win) if len(win) else None,
                mean_loss_r=np.mean(loss) if len(loss) else None,
                breakeven_winrate=-np.mean(loss)/(np.mean(win)-np.mean(loss)) if len(win) and len(loss) else None,
                pf_r=sum(win)/-sum(loss) if len(loss) else None,
                net_cash=sum(cash),
                pf_cash=sum(cash[cash > 0])/-sum(cash[cash < 0]) if any(cash < 0) else None,
                active_days=frame.entry_day.nunique())


def max_run(signs, target=-1):
    current = best = 0
    for sign in signs:
        current = current + 1 if sign == target else 0
        best = max(best, current)
    return best


def num_runs(signs):
    a = np.asarray(signs)
    return int(1 + sum(a[1:] != a[:-1])) if len(a) else 0


def transition(signs):
    a = np.asarray(signs)
    if len(a) < 2: return np.nan
    prev, now = a[:-1], a[1:]
    if not any(prev < 0) or not any(prev > 0): return np.nan
    return float(np.mean(now[prev < 0] < 0) - np.mean(now[prev > 0] < 0))


def group_table(frame, variables):
    output = []
    # Includes empty cells for all months and both sides.
    months = ['ALL', '2025-01', '2025-02', '2025-03']
    sides = ['ALL', 'LONG', 'SHORT']
    for variable, values in variables.items():
        for month in months:
            for side in sides:
                sub = frame
                if month != 'ALL': sub = sub[sub.entry_month == month]
                if side != 'ALL': sub = sub[sub.direction == side]
                for value in values:
                    group = sub[sub[variable].astype(str) == str(value)]
                    output.append(dict(feature=variable, value=value, month=month, direction=side, **stats(group)))
    return output


def bootstrap(frame, rng):
    output = []
    for month in ['ALL', '2025-01', '2025-02', '2025-03']:
        for side in ['ALL', 'LONG', 'SHORT']:
            sub = frame
            if month != 'ALL': sub = sub[sub.entry_month == month]
            if side != 'ALL': sub = sub[sub.direction == side]
            if len(sub) == 0: continue
            daily = sub.groupby('entry_day').net_r.agg(['sum', 'count'])
            samples = rng.integers(0, len(daily), size=(REPS, len(daily)))
            means = daily['sum'].to_numpy()[samples].sum(axis=1)/daily['count'].to_numpy()[samples].sum(axis=1)
            # Pooled entry-day bootstrap; days are the sampling unit, not individual positions.
            output.append(dict(month=month, direction=side, n=len(sub), days=len(daily),
                               mean_r=sub.net_r.mean(), low95=np.quantile(means, .025), high95=np.quantile(means, .975),
                               method='entry_day_cluster_bootstrap', repetitions=REPS,
                               caution='exploratory marginal interval; not adjusted for the wider feature search'))
    return output


def sequence_tests(frame, rng):
    rows_out, episodes = [], []
    scopes = [(run, frame[frame.run == run]) for run in frame.run.unique()]
    scopes += [(m, frame[frame.entry_month == m]) for m in sorted(frame.entry_month.unique())]
    for scope, sub in scopes:
        for order in ['fill_msc', 'exit_msc']:
            sub = sub.sort_values([order, 'sample_id']).reset_index(drop=True)
            signs = np.sign(sub.net_r.to_numpy()).astype(int)
            observed = dict(max_loss_run=max_run(signs), max_win_run=max_run(signs, 1),
                            sign_runs=num_runs(signs), transition_loss_minus_win=transition(signs))
            if order == 'exit_msc':
                begin = 0
                for i in range(1, len(signs)+1):
                    if i == len(signs) or signs[i] != signs[begin]:
                        piece = sub.iloc[begin:i]
                        episodes.append(dict(scope=scope, sign=signs[begin], length=i-begin,
                                             first_entry=piece.fill_at.min(), last_exit=piece.exit_at.max(),
                                             net_r=piece.net_r.sum(), setup_ids='|'.join(piece.setup_id),
                                             entry_days=piece.entry_day.nunique(), directions='|'.join(piece.direction)))
                        begin = i
            for model in ['shuffle_all', 'shuffle_month_direction', 'shuffle_day_blocks_within_month']:
                distributions = {key: [] for key in observed}
                strata = list(sub.groupby(['entry_month', 'direction']).indices.values())
                month_days = []
                for month in sub.entry_month.unique():
                    month_frame = sub[sub.entry_month == month]
                    # pandas group indices of a subset are positional to that subset, so use original indices explicitly.
                    blocks = [signs[g.index.to_numpy()] for _, g in month_frame.groupby('entry_day', sort=False)]
                    month_days.append(blocks)
                for _ in range(REPS):
                    if model == 'shuffle_all':
                        perm = rng.permutation(signs)
                    elif model == 'shuffle_month_direction':
                        perm = signs.copy()
                        for idx in strata:
                            perm[idx] = rng.permutation(signs[idx])
                    else:
                        perm = np.concatenate([np.concatenate([blocks[j] for j in rng.permutation(len(blocks))]) for blocks in month_days])
                    distributions['max_loss_run'].append(max_run(perm))
                    distributions['max_win_run'].append(max_run(perm, 1))
                    distributions['sign_runs'].append(num_runs(perm))
                    distributions['transition_loss_minus_win'].append(transition(perm))
                for key, value in observed.items():
                    a = np.asarray(distributions[key], float)
                    finite = a[np.isfinite(a)]
                    # Clustering is high max run/transition or unusually few sign runs.
                    exceed = finite <= value if key == 'sign_runs' else finite >= value
                    rows_out.append(dict(scope=scope, order=order, null=model, metric=key, n=len(sub),
                                         wins=int(sum(signs > 0)), losses=int(sum(signs < 0)), observed=value,
                                         null_median=np.median(finite), low95=np.quantile(finite, .025), high95=np.quantile(finite, .975),
                                         p_one_sided=(1+sum(exceed))/(1+len(finite)), repetitions=len(finite),
                                         caution='descriptive exchangeability diagnostic; no causal independence claim'))
    return rows_out, episodes


def monthly_sampling(frame, rng):
    result = []
    months = sorted(frame.entry_month.unique())
    totals = []
    for model in ['iid_pooled', 'iid_direction_conditioned']:
        month_samples = []
        for month in months:
            sub = frame[frame.entry_month == month]
            if model == 'iid_pooled':
                values = frame.net_r.to_numpy()
                samples = values[rng.integers(0, len(values), (REPS, len(sub)))].sum(axis=1)
            else:
                samples = np.zeros(REPS)
                for side in ['LONG', 'SHORT']:
                    values = frame[frame.direction == side].net_r.to_numpy()
                    n = sum(sub.direction == side)
                    samples += values[rng.integers(0, len(values), (REPS, n))].sum(axis=1)
            month_samples.append(samples)
            result.append(dict(model=model, month=month, n=len(sub), observed_sum_r=sub.net_r.sum(),
                               expected_sum_r=samples.mean(), low95=np.quantile(samples, .025), high95=np.quantile(samples, .975),
                               probability_negative=np.mean(samples < 0),
                               p_at_least_as_bad=(1+sum(samples <= sub.net_r.sum()))/(1+REPS),
                               caution='same-sample empirical bootstrap null; negative pooled expectancy assumed; not an OOS forecast'))
        totals.append(dict(model=model, all_three_months_negative_probability=np.mean(np.all(np.array(month_samples) < 0, axis=0)),
                           repetitions=REPS, caution='current empirical payoff distribution held fixed; not a positive-edge null'))
    # Are month means more heterogeneous than expected if direction-specific returns were exchangeable?
    observed_means = frame.groupby('entry_month').net_r.mean().to_numpy()
    ns = frame.groupby('entry_month').size().to_numpy()
    overall = frame.net_r.mean()
    observed = sum(ns*(observed_means-overall)**2)
    month_masks = [np.flatnonzero(frame.entry_month.to_numpy() == month) for month in months]
    side_masks = [np.flatnonzero(frame.direction.to_numpy() == side) for side in ['LONG', 'SHORT']]
    values = frame.net_r.to_numpy()
    null = []
    for _ in range(REPS):
        perm = values.copy()
        for idx in side_masks:
            perm[idx] = rng.permutation(values[idx])
        means = np.array([np.mean(perm[idx]) for idx in month_masks])
        null.append(sum(ns*(means-overall)**2))
    heterogeneity = dict(method='within_direction_return_permutation', statistic='sum n_month*(mean_month-mean_all)^2',
                         observed=observed, null_median=np.median(null), p_upper=(1+sum(np.array(null) >= observed))/(REPS+1),
                         repetitions=REPS, caution='not proof of no regimes; only three months with sparse dependent entries')
    return result, totals, heterogeneity


def main():
    OUT.mkdir(exist_ok=True)
    manifest = json.loads((BASE/'source_manifest.json').read_text(encoding='utf-8'))
    frame = pd.read_csv(BASE/'entries.csv')
    check('100_unique_off_entries', len(frame) == frame.sample_id.nunique() == 100 and set(frame.arm) == {'off'})
    frame['entry_ts'] = pd.to_datetime(frame.fill_at, format='%Y.%m.%d %H:%M:%S')
    frame['exit_ts'] = pd.to_datetime(frame.exit_at, format='%Y.%m.%d %H:%M:%S')
    frame['entry_day'] = frame.entry_ts.dt.strftime('%Y-%m-%d')
    frame['weekday'] = frame.entry_ts.dt.day_name()
    frame['source_hour_6h'] = frame.entry_ts.dt.hour.apply(lambda h: f'{h//6*6:02d}-{h//6*6+6:02d}')
    frame['hold_minutes'] = (frame.exit_msc-frame.fill_msc)/60000
    frame['hold_band'] = pd.cut(frame.hold_minutes, [-np.inf,5,30,120,480,1440,np.inf], right=False,
                               labels=['LT5m','5-30m','30-120m','2-8h','8-24h','GE24h']).astype(str)
    frame['gross_price_r'] = frame.price_profit/frame.initial_risk_money
    frame['commission_r'] = frame.commission/frame.initial_risk_money
    frame['swap_r'] = frame.swap/frame.initial_risk_money
    frame['fee_r'] = frame.fee/frame.initial_risk_money
    frame['explicit_cost_r'] = frame.commission_r+frame.swap_r+frame.fee_r
    frame['net_outcome'] = np.where(frame.net_r > 0, 'WIN', np.where(frame.net_r < 0, 'LOSS', 'FLAT'))
    frame['reached_1r'] = frame.max_favorable_r_logged >= 1-1e-10
    frame['reached_1_5r'] = frame.max_favorable_r_logged >= 1.5-1e-10
    frame['reached_2r'] = frame.max_favorable_r_logged >= 2-1e-10
    frame['reached_3r'] = frame.max_favorable_r_logged >= 3-1e-10
    frame['reached_5r'] = frame.max_favorable_r_logged >= 5-1e-10
    # Conditional descriptors use only the latest trade fully closed before this actual fill.
    for run, group in frame.groupby('run'):
        ordered = group.sort_values(['fill_msc', 'sample_id'])
        for idx, record in ordered.iterrows():
            prior_closed = group[group.exit_msc < record.fill_msc].sort_values(['exit_msc', 'sample_id'])
            prev = prior_closed.iloc[-1] if len(prior_closed) else None
            frame.at[idx, 'previous_closed_outcome'] = prev.net_outcome if prev is not None else 'NONE'
            frame.at[idx, 'previous_closed_same_day'] = str(bool(prev is not None and prev.entry_day == record.entry_day))
            earlier = ordered[(ordered.fill_msc < record.fill_msc) & (ordered.entry_day == record.entry_day)]
            frame.at[idx, 'entry_ordinal_day'] = len(earlier)+1
            frame.at[idx, 'is_repeat_day_entry'] = str(len(earlier) > 0)
            prior_same = earlier[earlier.direction == record.direction]
            frame.at[idx, 'is_repeat_day_same_direction'] = str(len(prior_same) > 0)
            frame.at[idx, 'minutes_since_prior_entry'] = (record.fill_msc-prior_same.fill_msc.max())/60000 if len(prior_same) else np.nan
    events_by_run, days_by_run, raw_by_run, event_census, rejects = {}, {}, {}, [], []
    sl_deals = []
    protected = {'entries.csv':sha(BASE/'entries.csv'), 'source_manifest.json':sha(BASE/'source_manifest.json')}
    for run, source in manifest.items():
        for kind in ['config', 'events', 'raw_deals', 'daytrade']:
            p = REPO/source['source'][kind]['path']
            check(run+'_'+kind+'_source_sha', sha(p) == source['source'][kind]['sha256'])
            protected[str(p.relative_to(REPO))] = sha(p)
        config = {r['parameter']:r['value'] for r in read(REPO/source['source']['config']['path'])}
        events = {}
        types = Counter()
        reason_groups = Counter()
        for e in read(REPO/source['source']['events']['path']):
            types[e['event_type']] += 1
            if e['event_type'] in ['ORDER','FILL','EXIT','SIGNAL']:
                events[(e['setup_id'], e['event_type'])] = e
            if any(x in e['event_type'] for x in ['REJECTED','FAILED','SKIP']):
                reason_groups[(e['event_type'], e['reason'] or e['skip_reason'])] += 1
                if e['event_type'] in ['DAY_PARTIAL_REJECTED','ORDER_FAILED','STEP_SL_REJECTED']:
                    rejects.append(dict(run=run, setup_id=e['setup_id'], event=e['event_type'], at=e['event_at'], reason=e['reason']))
        event_census += [dict(run=run, event=k, n=v) for k,v in types.items()]
        event_census += [dict(run=run, event=k[0], reason=k[1], n=v) for k,v in reason_groups.items()]
        raw = list(read(REPO/source['source']['raw_deals']['path']))
        day = list(read(REPO/source['source']['daytrade']['path'], tail=19))
        events_by_run[run], raw_by_run[run], days_by_run[run] = events, raw, day
        runframe = frame[frame.run == run]
        for idx, record in runframe.iterrows():
            order = events[(record.setup_id,'ORDER')]
            signal = events[(record.setup_id,'SIGNAL')]
            fill = events[(record.setup_id,'FILL')]
            sign = 1 if record.direction == 'LONG' else -1
            frame.at[idx,'spread_price_at_order'] = float(order['spread_points'])*float(config['point'])
            frame.at[idx,'spread_r_at_order'] = float(order['spread_points'])*float(config['point'])/record.original_risk_price
            frame.at[idx,'order_to_fill_adverse_price'] = sign*(record.entry_price-float(order['entry_price']))
            frame.at[idx,'order_to_fill_adverse_r'] = sign*(record.entry_price-float(order['entry_price']))/record.original_risk_price
            frame.at[idx,'signal_to_fill_seconds'] = (record.entry_ts-pd.to_datetime(signal['signal_at'],format='%Y.%m.%d %H:%M:%S')).total_seconds()
            frame.at[idx,'order_to_fill_seconds_logged'] = (record.entry_ts-pd.to_datetime(order['order_sent_at'],format='%Y.%m.%d %H:%M:%S')).total_seconds()
            budget = float(re.search(r'risk_budget=([\d.]+)',order['reason']).group(1))
            frame.at[idx,'order_risk_budget'] = budget
            frame.at[idx,'actual_to_budget_risk_ratio'] = record.initial_risk_money/budget
            frame.at[idx,'risk_cash_unused_by_rounding'] = budget-record.initial_risk_money
            frame.at[idx,'volume_steps'] = record.initial_volume/float(config['volume_step'])
            frame.at[idx,'is_minimum_halfable_volume'] = str(abs(record.initial_volume-2*float(config['volume_min'])) < 1e-8)
            check('risk_never_forced_above_budget_'+record.sample_id, record.initial_risk_money <= budget+.02)
            check('risk_contract_matches_'+record.sample_id, abs(record.initial_risk_money-record.initial_volume*record.original_risk_price*float(config['contract_size'])) < 1e-6)
            check('opening_exact_halfable_'+record.sample_id, abs(record.initial_volume/(2*float(config['volume_step']))-round(record.initial_volume/(2*float(config['volume_step'])))) < 1e-6)
            rd = [d for d in raw if d['setup_id'] == record.setup_id]
            frame.at[idx,'raw_deal_count'] = len(rd)
            frame.at[idx,'slippage_sl_r_actual_volume'] = 0.0
            for deal in rd:
                check('raw_cash_'+record.sample_id, all(math.isfinite(float(deal[k])) for k in ['profit','commission','swap','fee']))
                if deal['entry'] == 'DEAL_ENTRY_OUT' and deal['reason'] == 'DEAL_REASON_SL':
                    match = re.fullmatch(r'sl ([\d.]+)',deal['comment'])
                    if match:
                        target = float(match.group(1))
                        price = float(deal['price'])
                        signed = sign*(price-target)
                        contribution = signed/record.original_risk_price*float(deal['volume'])/record.initial_volume
                        frame.at[idx,'slippage_sl_r_actual_volume'] += contribution
                        sl_deals.append(dict(run=run, setup_id=record.setup_id, at_msc=deal['time_msc'], direction=record.direction,
                                             target=target, fill_price=price, volume=float(deal['volume']),
                                             price_vs_stop_favorable_signed=signed, original_r_contribution=contribution))
            local = [d for d in day if d['setup_id'] == record.setup_id]
            frame.at[idx,'step_sl_max_stage'] = max(int(d['stage']) for d in local)
            frame.at[idx,'daytrade_events'] = len(local)
            frozen = [d for d in local if d['event']=='DAYTRADE_RISK_FROZEN']
            check('one_frozen_initial_risk_'+record.sample_id, len(frozen)==1)
            frame.at[idx,'deadline_msc'] = int(frozen[0]['deadline_msc'])
        check(run+'_orders_equal_fills', types['ORDER'] == types['FILL'] == len(runframe))
        check(run+'_partial_fill_agrees_raw', types['DAY_PARTIAL_FILLED'] == sum(runframe.partial))
    frame['spread_band'] = np.where(frame.spread_r_at_order >= .05,'GE0.05R','LT0.05R')
    frame['risk_rounding_band'] = np.where(frame.actual_to_budget_risk_ratio < .8,'LT80pct','GE80pct')
    frame['mfe_band'] = pd.cut(frame.max_favorable_r_logged,[-np.inf,.25,1,1.5,2,3,5,np.inf],right=False,
                              labels=['LT0.25','0.25-1','1-1.5','1.5-2','2-3','3-5','GE5']).astype(str)
    frame['slippage_stop_band'] = np.where(frame.slippage_sl_r_actual_volume < -.01,'ADVERSE_GT0.01R','OTHER')
    check('price_to_net_identity', np.max(abs(frame.gross_price_r+frame.explicit_cost_r-frame.net_r)) < 1e-9)
    check('all_positions_under_24h', frame.hold_minutes.max() < 1440.1)
    check('all_price_r_positive_denominator', (frame.initial_risk_money > 0).all())
    # Actual fill order and final-exit order must agree if the engine truly uses one position at a time.
    overlaps = []
    for run, sub in frame.groupby('run'):
        s = sub.sort_values('fill_msc')
        for prior, current in zip(s.iloc[:-1].itertuples(),s.iloc[1:].itertuples()):
            if current.fill_msc < prior.exit_msc:
                overlaps.append(dict(run=run, prior=prior.setup_id, current=current.setup_id))
    check('no_overlapping_actual_positions', len(overlaps)==0, overlaps)
    variables = dict(weekday=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'],
                     source_hour_6h=['00-06','06-12','12-18','18-24'],
                     is_repeat_day_entry=['False','True'], is_repeat_day_same_direction=['False','True'],
                     previous_closed_outcome=['NONE','WIN','LOSS'], previous_closed_same_day=['False','True'],
                     spread_band=['LT0.05R','GE0.05R'], risk_rounding_band=['LT80pct','GE80pct'],
                     is_minimum_halfable_volume=['False','True'],
                     hold_band=['LT5m','5-30m','30-120m','2-8h','8-24h','GE24h'],
                     partial=[False,True], mfe_band=['LT0.25','0.25-1','1-1.5','1.5-2','2-3','3-5','GE5'],
                     slippage_stop_band=['ADVERSE_GT0.01R','OTHER'],
                     reached_1r=[False,True],reached_1_5r=[False,True],reached_2r=[False,True],reached_3r=[False,True],reached_5r=[False,True])
    write('fixed_groups.csv',group_table(frame,variables))
    basics, costs = [], []
    for month in ['ALL','2025-01','2025-02','2025-03']:
        for side in ['ALL','LONG','SHORT']:
            sub = frame
            if month != 'ALL': sub = sub[sub.entry_month == month]
            if side != 'ALL': sub = sub[sub.direction == side]
            basics.append(dict(month=month,direction=side,**stats(sub)))
            costs.append(dict(month=month,direction=side,n=len(sub),
                              **{col:sub[col].sum() for col in ['net_cash','price_profit','commission','swap','fee','net_r','gross_price_r','commission_r','swap_r','fee_r','slippage_sl_r_actual_volume']},
                              price_positive_net_negative=int(sum((sub.price_profit > 0)&(sub.net_cash < 0))),
                              spread_median_r=sub.spread_r_at_order.median(),spread_max_r=sub.spread_r_at_order.max(),
                              unused_budget_median=sub.risk_cash_unused_by_rounding.median(),
                              actual_budget_ratio_median=sub.actual_to_budget_risk_ratio.median(),
                              min_halfable_n=sum(sub.is_minimum_halfable_volume=='True'),
                              mean_entry_adverse_r=sub.order_to_fill_adverse_r.mean(),
                              max_entry_adverse_r=sub.order_to_fill_adverse_r.max()))
    write('monthly_direction.csv',basics)
    write('costs_and_risk.csv',costs)
    rng = np.random.default_rng(SEED)
    write('day_cluster_intervals.csv', bootstrap(frame,rng))
    sequences, episodes = sequence_tests(frame,rng)
    write('sequence_nulls.csv',sequences)
    write('episodes.csv',episodes)
    monthly, joint, heterogeneity = monthly_sampling(frame,rng)
    write('monthly_sampling.csv',monthly)
    write('event_census.csv',event_census)
    write('rejected_requests.csv',rejects)
    write('stop_fill_deviation.csv',sl_deals)
    daily=[]
    for (run,day),g in frame.groupby(['run','entry_day']):
        daily.append(dict(run=run,day=day,entries=len(g),longs=sum(g.direction=='LONG'),shorts=sum(g.direction=='SHORT'),
                          first_fill=g.fill_at.min(),last_exit=g.exit_at.max(),**stats(g)))
    write('daily.csv',daily)
    summary=dict(seed=SEED,repetitions=REPS,all=stats(frame),monthly_joint_null=joint,
                 monthly_direction_conditioned_heterogeneity=heterogeneity,
                 explicit_costs=dict(price_profit_cash=frame.price_profit.sum(),commission_cash=frame.commission.sum(),
                                     swap_cash=frame.swap.sum(),fee_cash=frame.fee.sum(),gross_price_r=frame.gross_price_r.sum(),
                                     explicit_cost_r=frame.explicit_cost_r.sum(),net_r=frame.net_r.sum(),
                                     price_positive_net_negative=int(sum((frame.price_profit>0)&(frame.net_cash<0)))),
                 stop_execution=dict(sl_deals=len(sl_deals),original_r_deviation=sum(d['original_r_contribution'] for d in sl_deals),
                                     adverse_n=sum(d['original_r_contribution'] < -1e-9 for d in sl_deals)),
                 entry_execution=dict(order_to_fill_adverse_nonzero=sum(abs(frame.order_to_fill_adverse_r)>1e-9),
                                      max_seconds=frame.order_to_fill_seconds_logged.max()),
                 risk=dict(max_actual_to_budget_ratio=frame.actual_to_budget_risk_ratio.max(),
                           min_actual_to_budget_ratio=frame.actual_to_budget_risk_ratio.min(),
                           median_actual_to_budget_ratio=frame.actual_to_budget_risk_ratio.median(),
                           min_halfable_volume_n=sum(frame.is_minimum_halfable_volume=='True')),
                 outcomes=dict(partial_n=sum(frame.partial),loss_n=sum(frame.net_r<0),
                               loss_never_1r=sum((frame.net_r<0)&~frame.reached_1r),
                               loss_after_1r=sum((frame.net_r<0)&frame.reached_1r),
                               final_sl_n=sum(frame.exit_reason=='DEAL_REASON_SL'),
                               final_sl_profitable_n=sum((frame.exit_reason=='DEAL_REASON_SL')&(frame.net_r>0))),
                 source_clock='BROKER_SOURCE_TIME_UNVERIFIED_UTC',
                 limitations=['January account restarts before February; no combined realized account PnL claim',
                              'Feb-Mar has20 substituted tick minutes; full tick tape unavailable',
                              '100 selected actual entries, only3 months, many descriptive comparisons',
                              'MFE, hold time, partial status and stop execution are post-entry outcomes, not allowed predictor inputs',
                              'Price-only profit still includes spread and fill execution; removing explicit fees is not a frictionless backtest',
                              'Monte Carlo uses observed outcomes; no claim of underlying independence or absence of regimes'])
    write('entries_execution.csv',frame.drop(columns=['entry_ts','exit_ts']))
    (OUT/'summary.json').write_text(json.dumps(clean(summary),indent=2,ensure_ascii=False),encoding='utf-8')
    check('sources_unchanged_after', all(sha(BASE/k if k in ['entries.csv','source_manifest.json'] else REPO/k)==value for k,value in protected.items()))
    (OUT/'audit.json').write_text(json.dumps(clean(dict(status='PASS',checks=len(AUDIT),failures=[a for a in AUDIT if not a['passed']],
                                                     source_hashes=protected,script_sha256=sha(__file__))),indent=2),encoding='utf-8')
    print(json.dumps(clean(summary),indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
