"""Compare recoveries and deepening reversals at the second-break decision."""
import csv
import json

import numpy as np
import pandas as pd

from analyze_second_break import ms, warning_and_confirmation
from observe import batch, fmt, hash_file, out


FEATURES = [
    'warning_delay_minutes', 'confirmation_delay_minutes', 'warning_to_confirmation_minutes',
    'adverse_depth_r', 'confirm_body_r', 'confirm_range_r', 'beyond_warning_r',
    'prior_progress_tp_fraction', 'reclaimed_before_confirmation', 'w2_room_r',
    'm5_aligned_move_r', 'm1_pre_range_r', 'h1_er', 'w1_revision', 'w2_retracement',
    'initial_tp_r', 'initial_spread_r', 'm1_had_favorable_close',
]
RULES = ['all_confirmations', 'w2_broken', 'no_reclaim', 'progress_below_half_tp', 'm5_adverse', 'depth_half_r']
SCENARIOS = ['next_open', 'confirm_close']


def audited_inputs(window):
    folder = batch / window
    manifest = json.loads((folder / 'source_manifest.json').read_text(encoding='utf-8'))
    files = {suffix: next((folder / 'off/source').glob(f'*_{suffix}.csv'))
             for suffix in ['events', 'lower_bars', 'upper_bars', 'h1_efficiency']}
    for p in files.values():
        assert hash_file(p) == manifest[p.relative_to(folder).as_posix()]
    positions = pd.read_csv(folder / 'off_positions.csv')
    bars = {suffix: pd.read_csv(files[suffix], sep=';', usecols=['bar_time', 'known_at', 'open', 'high', 'low', 'close'])
            for suffix in ['lower_bars', 'upper_bars']}
    with files['events'].open(encoding='utf-8-sig', newline='') as file:
        signals = {row['setup_id']: row for row in csv.DictReader(file, delimiter=';') if row['event_type'] == 'SIGNAL'}
    h1 = pd.read_csv(files['h1_efficiency'], sep=';').set_index('setup_id')
    assert h1.index.is_unique
    return positions, bars, signals, h1


def h1_er(h1, p):
    if p.setup_id not in h1.index:
        return np.nan
    stat = h1.loc[p.setup_id]
    if not stat.valid:
        return np.nan
    assert stat.last_close <= stat.decision_at <= p.entry_at
    close = list(map(float, stat.closes.split('|')))
    assert len(close) == 13
    path = np.abs(np.diff(close)).sum()
    assert path > 0 and abs(stat.er - abs(close[-1] - close[0]) / path) < 1e-9
    return stat.er


def feature_rows(window, previous):
    positions, frames, signals, h1 = audited_inputs(window)
    reference = previous.loc[previous.window.eq(window)].set_index('setup_id')
    assert reference.index.is_unique and set(reference.index) == set(positions.setup_id)
    bars, upper = frames['lower_bars'], frames['upper_bars']
    known, times = ms(bars.known_at), ms(bars.bar_time)
    upper_known, upper_times = ms(upper.known_at), ms(upper.bar_time)
    assert (known[1:] >= known[:-1]).all() and (upper_known[1:] >= upper_known[:-1]).all()
    bid, low, high, opens = (bars[k].to_numpy() for k in ['close', 'low', 'high', 'open'])
    records, indices = [], []
    for p in positions.itertuples():
        old = reference.loc[p.setup_id]
        sig = signals[p.setup_id]
        d = 1 if p.direction == 'LONG' else -1
        level, w2 = float(sig['trigger_line_price']), float(sig['wave2_extreme_price'])
        assert level == old.trigger_price and sig['wave2_extreme_known_at'] <= p.signal_known_at
        warn, confirm, extreme = warning_and_confirmation(known, bid, low, high, p, d, level)
        assert (bars.known_at.iloc[warn] if warn is not None else '') == old.warning_at
        assert (bars.known_at.iloc[confirm] if confirm is not None else '') == old.confirmed_at
        record = dict(window=window, setup_id=p.setup_id, direction=p.direction,
                      week=pd.Timestamp(p.entry_msc, unit='ms').to_period('W-SUN').start_time.strftime('%Y-%m-%d'),
                      session=['00–07', '08–15', '16–23'][pd.Timestamp(p.entry_msc, unit='ms').hour // 8],
                      old_win=p.net_cash > 0, old_net_r=p.net_r, old_net_cash=p.net_cash,
                      all_confirmations=confirm is not None, entry_price=p.entry_price, initial_sl=p.initial_sl,
                      tp_price=p.request_tp, trigger_price=level, warning_extreme=extreme,
                      w2_price=w2, warning_at=old.warning_at, confirmed_at=old.confirmed_at)
        for scenario in SCENARIOS:
            record.update({f'{scenario}_trigger': bool(old[f'{scenario}_trigger']),
                           f'{scenario}_delta_r': old[f'{scenario}_net_r'] - p.net_r,
                           f'{scenario}_delta_cash': old[f'{scenario}_net_cash'] - p.net_cash})
        record.update({rule: False for rule in RULES[1:]})
        if confirm is not None:
            start = known.searchsorted(p.entry_msc, side='right')
            before_confirm = known.searchsorted(known[confirm], side='left')
            assert start <= warn < before_confirm <= confirm and known[confirm] <= p.exit_msc - 1000
            past = bid[start:before_confirm] + old.short_spread_proxy
            favorable = max(0., float(np.max(d * (past - p.entry_price))))
            prior_reclaim = bool(np.any(d * (bid[warn + 1:before_confirm] - level) > 0))
            risk = p.risk_price
            tp_distance = abs(p.request_tp - p.entry_price)
            assert risk > 0 and tp_distance > 0
            adverse = -d * (bid[confirm] + old.short_spread_proxy - p.entry_price) / risk
            # If a backlog is delivered in one OnTick, a later M5 candle can
            # share the same known second. It still follows this M1 decision
            # in the feed, which orders closed_at first and M5 before M1 ties.
            latest = min(upper_known.searchsorted(known[confirm], side='right'),
                         upper_times.searchsorted(times[confirm] + 60000 - 300000, side='right')) - 1
            m5 = np.nan
            if latest >= 3 and np.all(np.diff(upper_times[latest-3:latest + 1]) == 300000):
                m5 = d * (upper.close.iloc[latest] - upper.close.iloc[latest - 3]) / risk
                assert upper_known[latest] <= known[confirm] and upper_times[latest] + 300000 <= known[confirm]
            before_entry = known.searchsorted(p.entry_msc - 999, side='left')
            pre_range = np.nan
            if before_entry >= 10 and np.all(np.diff(times[before_entry - 10:before_entry]) == 60000):
                pre_range = np.mean(high[before_entry - 10:before_entry] - low[before_entry - 10:before_entry]) / risk
            record.update(warning_delay_minutes=(known[warn] - p.entry_msc) / 60000,
                          confirmation_delay_minutes=(known[confirm] - p.entry_msc) / 60000,
                          warning_to_confirmation_minutes=(known[confirm] - known[warn]) / 60000,
                          adverse_depth_r=adverse, confirm_body_r=-d * (bid[confirm] - opens[confirm]) / risk,
                          confirm_range_r=(high[confirm] - low[confirm]) / risk,
                          beyond_warning_r=-d * (bid[confirm] - extreme) / risk,
                          prior_progress_tp_fraction=favorable / tp_distance, reclaimed_before_confirmation=int(prior_reclaim),
                          w2_room_r=d * (bid[confirm] - w2) / risk, m5_aligned_move_r=m5, m1_pre_range_r=pre_range,
                          h1_er=h1_er(h1, p), w1_revision=int(sig['wave1_revision']), w2_retracement=float(sig['retracement_ratio']),
                          initial_tp_r=tp_distance / risk, initial_spread_r=float(sig['spread_points']) * .01 / risk,
                          m1_had_favorable_close=int(favorable > 0))
            record.update(w2_broken=record['w2_room_r'] < -1e-9, no_reclaim=not prior_reclaim,
                          progress_below_half_tp=favorable < tp_distance * .5 - 1e-9,
                          m5_adverse=bool(m5 < 0), depth_half_r=adverse >= .5)
            # For a chart only, preserve the later path to the actual endpoint.
            end = times.searchsorted(p.exit_msc, side='right') - 1
            if end >= confirm:
                indices.append(dict(window=window, setup_id=p.setup_id, begin=start, warn=warn, confirm=confirm, end=end,
                                    exit_msc=p.exit_msc, exit_price=p.exit_price))
        records.append(record)
    return records, bars, indices


def auc_winner(frame, name):
    a = frame.loc[frame[name].notna(), [name, 'old_win']].copy()
    winners = a.old_win.sum()
    losses = len(a) - winners
    rank = a[name].rank(method='average')
    if not winners or not losses:
        return None
    return float((rank[a.old_win].sum() - winners * (winners + 1) / 2) / (winners * losses))


def describe(frame, window):
    confirmed = frame.loc[frame.all_confirmations]
    for feature in FEATURES:
        valid = confirmed.loc[confirmed[feature].notna()]
        yield dict(window=window, feature=feature, n=len(valid), n_wins=int(valid.old_win.sum()),
                   median_original_wins=valid.loc[valid.old_win, feature].median(),
                   median_original_losses=valid.loc[~valid.old_win, feature].median(),
                   auc_higher_indicates_win=auc_winner(confirmed, feature),
                   spearman_feature_vs_exit_benefit=valid[feature].rank().corr(valid.next_open_delta_r.rank())
                   if valid[feature].nunique() > 1 else np.nan)


def clustered_interval(frame, delta):
    weeks = frame.assign(delta=delta).groupby('week').delta.agg(['size', 'sum'])
    rng = np.random.default_rng(20261128)
    weights = rng.multinomial(len(weeks), np.full(len(weeks), 1 / len(weeks)), size=10000)
    draws = (weights @ weeks['sum'].to_numpy()) / (weights @ weeks['size'].to_numpy())
    return np.quantile(draws, [.025, .975])


def pf(pnl):
    return float(pnl[pnl > 0].sum() / -pnl[pnl < 0].sum())


def score(frame, rule, scenario):
    selected = frame[rule] & frame[f'{scenario}_trigger']
    change_r = frame[f'{scenario}_delta_r'].where(selected, 0)
    change_cash = frame[f'{scenario}_delta_cash'].where(selected, 0)
    new_cash = frame.old_net_cash + change_cash
    low, high = clustered_interval(frame, change_r)
    return dict(n=len(frame), confirmed=int(frame.all_confirmations.sum()), selected=int(selected.sum()),
                old_wins_selected=int((frame.old_win & selected).sum()), old_losses_selected=int((~frame.old_win & selected).sum()),
                delta_cash=change_cash.sum(), delta_r=change_r.sum(), delta_mean_r=change_r.mean(),
                lose_winner_r=change_r[frame.old_win].sum(), save_loser_r=change_r[~frame.old_win].sum(),
                ci95_low=low, ci95_high=high, original_pf=pf(frame.old_net_cash), proxy_pf=pf(new_cash))


def main():
    previous = pd.read_csv(out / 'second_break_positions.csv', keep_default_na=False)
    frames, charts = [], {}
    for window in ['year2025', 'year2024h2']:
        records, bars, indices = feature_rows(window, previous)
        frames.extend(records)
        charts[window] = (bars, pd.DataFrame(indices))
    all_data = pd.DataFrame(frames)
    assert len(all_data) == 535 and all_data.all_confirmations.sum() == 305
    desc, scores, subsets = [], [], []
    for window, g in all_data.groupby('window'):
        desc.extend(describe(g, window))
        for rule in RULES:
            for scenario in SCENARIOS:
                scores.append(dict(window=window, rule=rule, scenario=scenario, **score(g, rule, scenario)))
        for key in ['session', 'direction']:
            for label, small in g.groupby(key):
                subsets.append(dict(window=window, split=key, label=label, **score(small, 'all_confirmations', 'next_open')))
    base = json.loads((out / 'second_break_summary.json').read_text(encoding='utf-8'))
    for score_row in scores:
        if score_row['rule'] == 'all_confirmations':
            exact = base[score_row['window']][score_row['scenario']]
            assert round(score_row['delta_cash'], 2) == exact['delta_cash'] and score_row['selected'] == exact['early_exits']
    all_data.to_csv(out / 'feature_positions.csv', index=False)
    pd.DataFrame(desc).to_csv(out / 'feature_distributions.csv', index=False)
    pd.DataFrame(scores).to_csv(out / 'feature_fixed_rules.csv', index=False)
    pd.DataFrame(subsets).to_csv(out / 'feature_strata.csv', index=False)
    print(pd.DataFrame(scores).loc[lambda d: d.scenario.eq('next_open'),
          ['window','rule','selected','old_wins_selected','old_losses_selected','delta_cash','delta_r','ci95_low','ci95_high','proxy_pf']].to_string(index=False))
    draw_cases(all_data, charts)


def draw_cases(all_data, charts):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 7), layout='constrained')
    for panel, (window, group) in enumerate(all_data.groupby('window')):
        bars, indices = charts[window]
        sample = group.loc[group.next_open_trigger & group.direction.eq('LONG')].merge(indices, on=['window','setup_id'])
        sample = sample.loc[(sample.end - sample.confirm <= 40) & (sample.confirm - sample.begin <= 35)]
        metrics = ['adverse_depth_r', 'prior_progress_tp_fraction', 'confirmation_delay_minutes']
        standard = sample[metrics].std().replace(0, 1)
        win = sample.loc[sample.old_win]
        loss = sample.loc[~sample.old_win]
        distances = (win[metrics].to_numpy()[:, None] / standard.to_numpy() - loss[metrics].to_numpy()[None, :] / standard.to_numpy()) ** 2
        best = np.unravel_index(np.argmin(distances.sum(axis=2)), distances.shape[:2])
        for j, row in enumerate([win.iloc[best[0]], loss.iloc[best[1]]]):
            ax = axes[panel, j]
            segment = bars.iloc[max(0, row.begin - 4):row.end + 1]
            for ix, c in segment.iterrows():
                # The final M1 bar may extend beyond actual exit. Show only
                # the actual native exit price there, not the later OHLC.
                if ix == row.end:
                    ax.scatter(ix, row.exit_price, marker='x', color='#333333', zorder=4)
                    continue
                color = '#17856f' if c.close >= c.open else '#b25453'
                ax.vlines(ix, c.low, c.high, color=color, linewidth=.8)
                ax.vlines(ix, c.open, c.close, color=color, linewidth=3)
            ax.axvspan(row.confirm + .5, row.end + .5, color='#d7e3ea', alpha=.55, label='After decision')
            ax.axvline(row.confirm, color='#222222', linestyle=':', linewidth=1, label='Second break')
            ax.axvline(row.warn, color='#a76c2b', linestyle=':', linewidth=1, label='First warning')
            for px, title, color in [(row.trigger_price, 'Entry trigger', '#7c55a5'), (row.warning_extreme, 'Warning-bar low', '#a76c2b'),
                                     (row.initial_sl, 'Original SL', '#b25453'), (row.tp_price, 'Planned TP', '#17856f')]:
                ax.axhline(px, color=color, linewidth=.8, linestyle='--', label=title)
            count = np.unique(np.linspace(segment.index[0], segment.index[-1], 6, dtype=int))
            ax.set_xticks(count, pd.to_datetime(bars.bar_time.iloc[count], format=fmt).dt.strftime('%H:%M'))
            ax.set_xlabel('Broker time, M1 bar open')
            ax.set_title(f"{segment.bar_time.iloc[0][:10]} | LONG | Native result {row.old_net_r:+.2f}R", loc='left')
            ax.yaxis.get_major_formatter().set_useOffset(False)
            ax.legend(loc='best', fontsize=7, ncol=3)
    fig.savefig(out / 'feature_cases.png', dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    main()
