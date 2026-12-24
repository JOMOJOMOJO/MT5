"""Evaluate three frozen post-warning clocks on archived Wave33 positions."""
import numpy as np
import pandas as pd

from analyze_features import audited_inputs
from analyze_second_break import ms, warning_and_confirmation
from observe import out


DEST = out.parent / 'wave33_expectancy_20261128'
RULES = ('no_reclaim_5', 'no_reclaim_10', 'reclaim_then_fail_10')
SCENARIOS = ('next_open', 'decision_close')


def follow(start, known, times, signed_level, signed_extreme, exit_ms):
    decisions = {rule: None for rule in RULES}
    reached, reclaimed, gap = 0, False, False
    for step in range(1, 11):
        i = start + step
        if i >= len(known) or known[i] + 999 >= exit_ms:
            break
        if (times[i] - times[i - 1] != 60000 or known[i] <= known[i - 1]
                or not times[i] + 60000 <= known[i] < times[i] + 120000):
            gap = True
            break
        reached = step
        if signed_level[i] > 1e-8:
            reclaimed = True
        if signed_extreme[i] < -1e-8:
            if step in (5, 10) and not reclaimed:
                decisions[f'no_reclaim_{step}'] = i
            if reclaimed and decisions['reclaim_then_fail_10'] is None:
                decisions['reclaim_then_fail_10'] = i
    return decisions, reached, gap


def check_clock():
    times = np.arange(11) * 60000
    known = times + 61000
    low_series = np.full(11, -2.)
    assert follow(0, known, times, low_series, low_series + 1, 1000000)[0] == {
        'no_reclaim_5': 5, 'no_reclaim_10': 10, 'reclaim_then_fail_10': None}
    bounce = low_series.copy()
    bounce[4] = 1
    assert follow(0, known, times, bounce, bounce + 1, 1000000)[0] == {
        'no_reclaim_5': None, 'no_reclaim_10': None, 'reclaim_then_fail_10': 5}
    assert follow(0, known, times, bounce, bounce + 1, known[5] + 999)[1] == 4
    hole = times.copy()
    hole[5:] += 60000
    assert follow(0, hole + 61000, hole, bounce, bounce + 1, 1000000)[1:] == (4, True)


def evaluate(window, previous):
    positions, frames, signals, _ = audited_inputs(window)
    bars = frames['lower_bars']
    known, times = ms(bars.known_at), ms(bars.bar_time)
    bid, opens, lows, highs = (bars[k].to_numpy() for k in ['close', 'open', 'low', 'high'])
    assert np.all(np.diff(known) >= 0) and np.all(np.diff(times) > 0)
    refs = previous.loc[previous.window.eq(window)].set_index('setup_id')
    assert set(refs.index) == set(positions.setup_id) and refs.index.is_unique
    for p in positions.itertuples():
        r = refs.loc[p.setup_id]
        direction = 1 if p.direction == 'LONG' else -1
        level = float(signals[p.setup_id]['trigger_line_price'])
        assert level == r.trigger_price
        warn, start, extreme = warning_and_confirmation(known, bid, lows, highs, p, direction, level)
        assert (bars.known_at.iloc[start] if start is not None else '') == r.confirmed_at
        assert (bars.known_at.iloc[warn] if warn is not None else '') == r.warning_at
        assert abs(p.net_cash / p.risk_money - p.net_r) < 1e-9 and p.risk_money > 0
        assert abs(direction * (p.exit_price - p.entry_price) * 100 * p.volume - p.price_profit) <= .011
        assert abs(p.net_cash - (p.price_profit + p.commission + p.swap + p.fee)) < .001
        decisions = {rule: None for rule in RULES}
        reached, gap = 0, False
        if start is not None:
            # Slice to keep processing proportional to the holding clock.
            seg = slice(start, start + 11)
            decisions, reached, gap = follow(
                0, known[seg], times[seg], direction * (bid[seg] - level),
                direction * (bid[seg] - extreme), p.exit_msc)
            decisions = {rule: None if i is None else start + i for rule, i in decisions.items()}
        week = pd.Timestamp(p.entry_msc, unit='ms').to_period('W-SUN').start_time.strftime('%Y-%m-%d')
        for rule, i in decisions.items():
            prices = {scenario: (None, None) for scenario in SCENARIOS}
            if i is not None:
                assert known[start] < known[i] < p.exit_msc - 999
                prices['decision_close'] = (bid[i], known[i])
                j = int(times.searchsorted(known[i], side='right'))
                if j < len(times) and times[j] - known[i] <= 60000 and times[j] + 999 < p.exit_msc:
                    prices['next_open'] = opens[j], times[j]
            for scenario, (px, stamp) in prices.items():
                fill = None if px is None else float(px + r.short_spread_proxy)
                changed = fill is not None and direction * (fill - p.entry_price) < -1e-8
                cash = p.net_cash
                if changed:
                    cash = round(direction * (fill - p.entry_price) * 100 * p.volume, 2) + p.commission + p.swap + p.fee
                yield dict(window=window, setup_id=p.setup_id, rule=rule, scenario=scenario, week=week,
                           direction=p.direction, gross_loss_quote=changed, confirmed=start is not None,
                           bars_observed=reached, data_gap=gap, signal_at=bars.known_at.iloc[i] if i is not None else '',
                           proxy_price=fill, proxy_ms=stamp, risk_money=p.risk_money,
                           old_cash=p.net_cash, old_r=p.net_r, new_cash=cash, new_r=cash / p.risk_money)


def metrics(g):
    cut = g.gross_loss_quote
    delta_cash = g.new_cash - g.old_cash
    delta_r = (g.new_r - g.old_r).where(cut, 0)
    win, signal = g.old_cash.gt(0), g.signal_at.ne('')
    saved_per_loss = delta_r[cut & ~win].mean()
    sacrificed_per_win = -delta_r[cut & win].mean()
    assert (g.old_cash[~cut] == g.new_cash[~cut]).all()
    assert not g.old_cash.eq(0).any()
    week = delta_r.groupby(g.week).agg(['sum', 'size']).sort_index().to_numpy()
    draws = np.random.default_rng(192561).integers(0, len(week), (10000, len(week)))
    sample = week[draws].sum(axis=1)
    lo, hi = np.quantile(sample[:, 0] / sample[:, 1], [.025, .975])
    return pd.Series(dict(n=len(g), warnings_confirmed=int(g.confirmed.sum()), reached_five=int(g.bars_observed.ge(5).sum()),
                          reached_ten=int(g.bars_observed.ge(10).sum()), gaps=int(g.data_gap.sum()),
                          signaled=int(signal.sum()), no_quote=int((signal & g.proxy_price.isna()).sum()),
                          gross_recovered=int((signal & g.proxy_price.notna() & ~cut).sum()),
                          cuts=int(cut.sum()), cut_original_winners=int((cut & win).sum()), cut_original_losers=int((cut & ~win).sum()),
                          original_winners_retained=int((~cut & win).sum()), old_winrate=win.mean(), new_winrate=g.new_cash.gt(0).mean(),
                          orig_loser_delta_cash=delta_cash[~win].sum(), orig_winner_delta_cash=delta_cash[win].sum(),
                          orig_loser_delta_r=delta_r[~win].sum(), orig_winner_delta_r=delta_r[win].sum(),
                          saved_r_per_original_loss=saved_per_loss, sacrificed_r_per_original_win=sacrificed_per_win,
                          original_win_fraction_cut=win[cut].mean(),
                          break_even_original_win_fraction_cut=saved_per_loss / (saved_per_loss + sacrificed_per_win),
                          delta_r=delta_r.sum(), delta_cash=delta_cash.sum(), delta_r_per_trade=delta_r.mean(),
                          delta_r_per_trade_low95=lo, delta_r_per_trade_high95=hi, old_cash=g.old_cash.sum(), new_cash=g.new_cash.sum(),
                          old_r=g.old_r.sum(), new_r=g.new_r.sum()))


def main():
    check_clock()
    previous = pd.read_csv(out / 'second_break_positions.csv', keep_default_na=False)
    data = pd.DataFrame(row for win in ['year2024h2', 'year2025'] for row in evaluate(win, previous))
    assert len(data) == 535 * len(RULES) * len(SCENARIOS)
    assert not data.duplicated(['window', 'setup_id', 'rule', 'scenario']).any()
    keys = ['window', 'rule', 'scenario']
    summary = pd.DataFrame([dict(zip(keys, k), **metrics(g).to_dict()) for k, g in data.groupby(keys)])
    assert sorted(set(summary.n)) == [188, 347]
    assert sorted(set(summary.warnings_confirmed)) == [107, 198]
    DEST.mkdir(parents=True, exist_ok=True)
    data.to_csv(DEST / 'recovery_positions.csv', index=False)
    summary.to_csv(DEST / 'recovery_summary.csv', index=False)
    print(summary[['window', 'rule', 'scenario', 'signaled', 'cuts', 'cut_original_winners', 'cut_original_losers',
                   'delta_r', 'orig_loser_delta_r', 'orig_winner_delta_r', 'delta_cash',
                   'delta_r_per_trade_low95', 'delta_r_per_trade_high95']].to_string(index=False))


if __name__ == '__main__':
    main()
