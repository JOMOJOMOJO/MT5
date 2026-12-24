"""Evaluate net payoffs and pre-entry probabilities on settled expanding windows."""
import json

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from observe import batch, fmt, hash_file, root


DEST = root / 'reports/backtest/analysis/wave33_expectancy_20261128'
FEATURES = ['plan_r', 'spread_r', 'minutes_w1', 'extended', 'retracement_ratio',
            'candle_body_ratio', 'candle_body_atr', 'h1_efficiency', 'long', 'hour_sin', 'hour_cos']


def read_cohort():
    output = []
    totals = json.loads((batch / 'analysis/summary.json').read_text(encoding='utf-8'))
    for window in ['year2024h2', 'year2025']:
        folder = batch / window
        manifest = json.loads((folder / 'source_manifest.json').read_text(encoding='utf-8'))
        pos = pd.read_csv(folder / 'off_positions.csv').set_index('setup_id')
        assert pos.index.is_unique
        ref = totals[window]['arms']['off']
        assert len(pos) == ref['n'] and abs(pos.net_cash.sum() - float(ref['native_html']['Total Net Profit:'])) < .001
        assert np.allclose(pos.net_cash, pos.price_profit + pos.commission + pos.swap + pos.fee)
        assert np.allclose(pos.net_r, pos.net_cash / pos.risk_money)

        def subset(suffix, columns, condition=None):
            source = next((folder / 'off/source').glob(f'*_{suffix}.csv'))
            assert hash_file(source) == manifest[source.relative_to(folder).as_posix()]
            data = pd.read_csv(source, sep=';', usecols=['setup_id', *columns])
            if condition:
                data = data.loc[data[condition[0]].eq(condition[1])]
            data = data.loc[data.setup_id.isin(pos.index)].set_index('setup_id')
            assert data.index.is_unique
            return data.reindex(pos.index)

        cap = subset('wave1_cap', ['phase', 'observed_at', 'entry', 'original_sl', 'selected_tp',
                                   'peak_known_at', 'applied'], ('phase', 'ORDER_FREEZE'))
        size = subset('relative_cost_risk', ['phase', 'observed_at', 'ratio', 'scale'], ('phase', 'ORDER_SEND'))
        signal = subset('events', ['event_type', 'signal_known_at', 'wave1_revision', 'retracement_ratio',
                                   'candle_body_ratio', 'candle_body_atr', 'wave1_start_time', 'wave1_peak_time',
                                   'wave1_peak_known_at', 'wave2_extreme_known_at'], ('event_type', 'SIGNAL'))
        h1 = subset('h1_efficiency', ['decision_at', 'last_close', 'er', 'valid'])
        assert (cap.observed_at <= pos.entry_at).all() and (cap.peak_known_at <= cap.observed_at).all()
        assert (size.observed_at <= pos.entry_at).all() and np.allclose(cap.selected_tp, pos.request_tp)
        assert (signal.signal_known_at <= size.observed_at).all() and (signal.wave1_peak_known_at <= signal.signal_known_at).all()
        assert (signal.wave2_extreme_known_at <= signal.signal_known_at).all()
        good_h1 = h1.valid.eq(True)
        assert (h1.last_close[good_h1] <= h1.decision_at[good_h1]).all() and (h1.decision_at[good_h1] <= size.observed_at[good_h1]).all()
        pos['plan_r'] = ((cap.selected_tp - cap.entry) / (cap.entry - cap.original_sl)).round(8)
        assert pos.plan_r.between(0, 1.00001, inclusive='right').all()
        pos['cap_applied'] = cap.applied
        pos['tp_band'] = pd.cut(pos.plan_r, [0, .5, .75, 1, np.inf], right=False,
                                labels=['below_0.5', '0.5_to_0.75', '0.75_to_1', '1R']).astype(str)
        pos['spread_r'] = size.ratio
        pos['size_scale'] = size.scale
        pos['minutes_w1'] = (pd.to_datetime(signal.wave1_peak_time, format=fmt) -
                             pd.to_datetime(signal.wave1_start_time, format=fmt)).dt.total_seconds() / 60
        pos['extended'] = (signal.wave1_revision > 0).astype(int)
        for field in ['retracement_ratio', 'candle_body_ratio', 'candle_body_atr']:
            pos[field] = signal[field]
        pos['h1_efficiency'] = h1.er.where(good_h1)
        pos['long'] = pos.direction.eq('LONG').astype(int)
        date = pd.to_datetime(size.observed_at, format=fmt)
        angle = 2 * np.pi * (date.dt.hour + date.dt.minute / 60) / 24
        pos['hour_cos'], pos['hour_sin'] = np.cos(angle), np.sin(angle)
        pos['week'] = date.dt.to_period('W-SUN').astype(str)
        pos['quarter'] = date.dt.to_period('Q').astype(str)
        pos['win'] = pos.net_r > 0
        assert (pos.net_r != 0).all()
        output.append(pos.reset_index())
    return pd.concat(output, ignore_index=True).sort_values('entry_msc').reset_index(drop=True)


def week_interval(frame, value):
    weekly = pd.DataFrame({'week': frame.week, 'v': value}).groupby('week').v.agg(['sum', 'size']).to_numpy()
    rng = np.random.default_rng(20261128)
    draw = rng.integers(len(weekly), size=(10000, len(weekly)))
    means = weekly[:, 0][draw].sum(axis=1) / weekly[:, 1][draw].sum(axis=1)
    return np.quantile(means, [.025, .975])


def economics(g):
    wins, losses = g.loc[g.win], g.loc[~g.win]
    w, l = wins.net_r.mean(), -losses.net_r.mean()
    p = g.win.mean()
    mean = g.net_r.mean()
    assert np.isclose(p*w - (1-p)*l, mean)
    ci = week_interval(g, g.net_r)
    return dict(n=len(g), wins=len(wins), losses=len(losses), p=p, mean_win_r=w, mean_loss_abs_r=l,
                effective_payoff=w/l, break_even_p=l/(w+l), expect_r=mean, r_at_55pct=.55*w-.45*l,
                win_needed_at_observed_p=(1-p)*l/p, loss_ceiling_at_observed_p=p*w/(1-p),
                ci_low=ci[0], ci_high=ci[1], sum_r=g.net_r.sum(), net_cash=g.net_cash.sum(),
                pf_cash=wins.net_cash.sum()/-losses.net_cash.sum(), pf_r=wins.net_r.sum()/-losses.net_r.sum(),
                price_execution_r=(g.price_profit/g.risk_money).mean(), commission_r=(g.commission/g.risk_money).mean(),
                swap_r=(g.swap/g.risk_money).mean(), fee_r=(g.fee/g.risk_money).mean(),
                nominal_target_r=g.plan_r.mean())


def loss_run(mask):
    win_locations = np.flatnonzero(~mask)
    return int(np.max(np.diff(np.r_[-1, win_locations, len(mask)]) - 1))


def evaluate_order(g):
    loss = ~g.sort_values(['exit_msc', 'entry_msc']).win.to_numpy()
    observed = loss_run(loss)
    rng = np.random.default_rng(243852)
    reference = np.array([loss_run(rng.permutation(loss)) for _ in range(10000)])
    return dict(n=len(g), max_observed=observed, median_random=np.median(reference),
                random_p_at_least_observed=np.mean(reference >= observed),
                random_p_at_least_eight=np.mean(reference >= 8), q95=np.quantile(reference, .95))


def predict(frame):
    result = []
    for quarter in sorted(frame.quarter.unique())[1:]:
        start = pd.Period(quarter).start_time.value // 1000000
        train = frame.loc[frame.exit_msc < start]
        test = frame.loc[frame.quarter.eq(quarter)].copy()
        assert train.entry_msc.max() < test.entry_msc.min() and train.exit_msc.max() < start
        model = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), LogisticRegression(C=.1, max_iter=1000))
        model.fit(train[FEATURES], train.win)
        test['prob'] = model.predict_proba(test[FEATURES])[:, 1]
        test['prior_p'] = train.win.mean()
        # Only historical settled trades estimate deviations from the nominal levels,
        # including gaps, explicit charges and any non-TP/SL exits.
        winners = train.loc[train.win]
        win_offset = (winners.net_r - winners.plan_r).mean()
        loss_abs = -train.loc[~train.win, 'net_r'].mean()
        win_projection = test.plan_r + win_offset
        test['p_needed'] = loss_abs / (loss_abs + win_projection.clip(lower=0))
        test['expected_r_model'] = test.prob * win_projection - (1 - test.prob) * loss_abs
        test['above_55'] = test.prob >= .55
        test['above_break_even'] = test.expected_r_model >= 0
        test['train_n'], test['last_train_exit_msc'] = len(train), train.exit_msc.max()
        result.append(test)
    return pd.concat(result, ignore_index=True)


def evaluate_policies(pred):
    rows, scores = [], []
    groups = [('all_scored', pred), *pred.groupby('quarter'), *pred.groupby('window')]
    for name, g in groups:
        scores.append(dict(period=name, n=len(g), auc=roc_auc_score(g.win, g.prob),
                           brier=brier_score_loss(g.win, g.prob), brier_prior=brier_score_loss(g.win, g.prior_p),
                           actual_p=g.win.mean(), predicted_p=g.prob.mean()))
        for policy in ['all', 'above_55', 'above_break_even']:
            take = pd.Series(True, index=g.index) if policy == 'all' else g[policy]
            a = g.loc[take]
            delta = g.net_r.where(take, 0) - g.net_r
            ci = week_interval(g, delta)
            rows.append(dict(period=name, policy=policy, n_total=len(g), n_kept=len(a), kept_win_p=a.win.mean(),
                             dropped_wins=int(g.loc[~take].win.sum()), dropped_losses=int((~g.loc[~take].win).sum()),
                             mean_r_kept=a.net_r.mean(), mean_r_per_original=a.net_r.sum()/len(g),
                             sum_r_kept=a.net_r.sum(), delta_r=delta.sum(), delta_mean_lo=ci[0], delta_mean_hi=ci[1],
                             frozen_cash=a.net_cash.sum(), frozen_cash_diff=a.net_cash.sum()-g.net_cash.sum()))
    return pd.DataFrame(rows), pd.DataFrame(scores)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    frame = read_cohort()
    periods = [('all', frame), *frame.groupby('window')]
    annual = []
    buckets = []
    for name, g in periods:
        annual.append(dict(window=name, **economics(g)))
        for band, sub in g.groupby('tp_band'):
            buckets.append(dict(window=name, band=band, **economics(sub)))
    annual = pd.DataFrame(annual).set_index('window')
    annual.to_csv(DEST / 'baseline_economics.csv')
    pd.DataFrame(buckets).to_csv(DEST / 'tp_room_bands.csv', index=False)
    first, second = annual.loc['year2024h2'], annual.loc['year2025']
    avg = (first + second) / 2
    diff = second - first
    contributions = dict(win_frequency=diff.p * (avg.mean_win_r + avg.mean_loss_abs_r),
                         mean_win_size=avg.p * diff.mean_win_r, mean_loss_size=-(1 - avg.p)*diff.mean_loss_abs_r)
    assert np.isclose(sum(contributions.values()), diff.expect_r)
    (DEST / 'period_attribution.json').write_text(json.dumps(contributions, indent=2) + '\n', encoding='utf-8')
    pd.DataFrame([dict(month=month, **economics(g)) for month, g in frame.groupby('entry_month')]).to_csv(
        DEST / 'baseline_months.csv', index=False)
    pd.DataFrame([dict(window=name, **evaluate_order(g)) for name, g in frame.groupby('window')]).to_csv(
        DEST / 'streak_permutations.csv', index=False)
    pred = predict(frame)
    policies, scores = evaluate_policies(pred)
    policies.to_csv(DEST / 'walkforward_policies.csv', index=False)
    scores.to_csv(DEST / 'walkforward_scores.csv', index=False)
    pred[['setup_id', 'window', 'quarter', 'train_n', 'last_train_exit_msc', 'entry_msc', *FEATURES, 'prob',
          'prior_p', 'p_needed', 'expected_r_model', 'above_55', 'above_break_even', 'win', 'net_r', 'net_cash'
          ]].to_csv(DEST / 'walkforward_predictions.csv', index=False)
    print(annual[['n', 'p', 'mean_win_r', 'mean_loss_abs_r', 'break_even_p', 'expect_r', 'net_cash']].round(4))
    print(scores.round(4).to_string(index=False))
    print(policies.loc[policies.period.isin(['all_scored','year2025','year2024h2']),
                       ['period', 'policy', 'n_kept', 'kept_win_p', 'sum_r_kept', 'delta_r']].round(3).to_string(index=False))


if __name__ == '__main__':
    main()
