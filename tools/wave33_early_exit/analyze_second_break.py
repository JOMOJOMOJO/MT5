"""Analyze one frozen secondary-break condition using archived M1 and fills."""
import csv
import json

import numpy as np
import pandas as pd

from observe import batch, fmt, hash_file, out


def ms(series):
    return pd.to_datetime(series, format=fmt).to_numpy(dtype='datetime64[ms]').astype('int64')


def warning_and_confirmation(known, close, low, high, p, direction, level):
    # A second-resolution recognition must lie strictly within the live
    # holding window. Two observations known in the same second do not count.
    start = known.searchsorted(p.entry_msc, side='right')
    stop = known.searchsorted(p.exit_msc - 999, side='left')
    warn = next((i for i in range(start, stop) if direction * (close[i] - level) < 0), None)
    if warn is None:
        return None, None, None
    extreme = low[warn] if direction == 1 else high[warn]
    second = next((i for i in range(warn + 1, stop)
                   if known[i] > known[warn] and direction * (close[i] - extreme) < 0), None)
    return warn, second, extreme


def check_rules():
    from types import SimpleNamespace

    known = np.array([1000, 2000, 2000, 3000, 4000])
    close = np.array([11, 9, 7, 8, 7])
    low = np.array([10, 8, 6, 7, 6])
    high = np.array([12, 10, 8, 9, 8])
    p = SimpleNamespace(entry_msc=1000, exit_msc=5100)
    assert warning_and_confirmation(known, close, low, high, p, 1, 10) == (1, 4, 8)
    assert warning_and_confirmation(known, -close, -high, -low, p, -1, -10) == (1, 4, -8)
    p.exit_msc = 4500
    assert warning_and_confirmation(known, close, low, high, p, 1, 10) == (1, None, 8)


def evaluate(window):
    directory = batch / window
    manifest = json.loads((directory / 'source_manifest.json').read_text(encoding='utf-8'))
    source = {k: next((directory / 'off/source').glob(f'*_{k}.csv')) for k in ['events', 'lower_bars', 'cost_contract']}
    for p in source.values():
        assert hash_file(p) == manifest[p.relative_to(directory).as_posix()], p
    with source['cost_contract'].open(encoding='utf-8-sig', newline='') as handle:
        initial = next(csv.DictReader(handle, delimiter=';'))
    contract = dict(item.split('=', 1) for item in initial['payload'].split('|') if '=' in item)
    point = float(contract['point'])
    multiplier = float(contract['contract_size'])
    assert contract['currency_profit'] == contract['account_currency'] == 'USD' and multiplier == 100 and point == .01
    signals, spreads = {}, {}
    with source['events'].open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f, delimiter=';'):
            if row['event_type'] == 'SIGNAL':
                signals[row['setup_id']] = float(row['trigger_line_price'])
            elif row['event_type'] == 'ORDER':
                spreads.setdefault(row['setup_id'], float(row['spread_points']) * point)

    bars = pd.read_csv(source['lower_bars'], sep=';', usecols=['bar_time', 'known_at', 'open', 'low', 'high', 'close'])
    known = ms(bars.known_at)
    opens = ms(bars.bar_time)
    open_bid, low, high, close = (bars[k].to_numpy() for k in ['open', 'low', 'high', 'close'])
    assert (known[1:] >= known[:-1]).all() and (opens[1:] > opens[:-1]).all()
    positions = pd.read_csv(directory / 'off_positions.csv')
    assert positions.setup_id.is_unique
    assert np.allclose(positions.price_profit + positions.commission + positions.swap + positions.fee, positions.net_cash)
    directions = np.where(positions.direction.eq('LONG'), 1, -1)
    assert np.allclose(directions * (positions.exit_price - positions.entry_price) * multiplier * positions.volume,
                       positions.price_profit, atol=.011)
    for p in positions.itertuples():
        direction = 1 if p.direction == 'LONG' else -1
        level, spread = signals[p.setup_id], spreads[p.setup_id]
        assert level > 0 and spread >= 0 and p.risk_money > 0
        warn, second, threshold = warning_and_confirmation(known, close, low, high, p, direction, level)
        record = dict(window=window, setup_id=p.setup_id, direction=p.direction, trigger_price=level,
                      entry_msc=p.entry_msc, exit_msc=p.exit_msc, entry_price=p.entry_price,
                      risk_money=p.risk_money, original_net_cash=p.net_cash, original_net_r=p.net_r,
                      warning_at=bars.known_at.iloc[warn] if warn is not None else '', warning_extreme=threshold,
                      confirmed_at=bars.known_at.iloc[second] if second is not None else '',
                      confirmation_delay_minutes=(known[second] - p.entry_msc) / 60000 if second is not None else None,
                      short_spread_proxy=spread if direction < 0 else 0)
        prices = {'next_open': (None, ''), 'confirm_close': (None, '')}
        if second is not None:
            assert p.entry_msc < known[warn] < known[second] <= p.exit_msc - 1000
            assert direction * (close[second] - threshold) < 0
            prices['confirm_close'] = (close[second], bars.known_at.iloc[second])
            next_bar = opens.searchsorted(known[second], side='right')
            if next_bar < len(opens) and opens[next_bar] + 999 < p.exit_msc:
                prices['next_open'] = (open_bid[next_bar], bars.bar_time.iloc[next_bar])
        for scenario, (bid, at) in prices.items():
            price = None if bid is None else bid + record['short_spread_proxy']
            trigger = price is not None and direction * (price - p.entry_price) < -1e-9
            new_cash = (round(direction * (price - p.entry_price) * multiplier * p.volume, 2)
                        + p.commission + p.swap + p.fee) if trigger else p.net_cash
            if trigger:
                assert second is not None
            record.update({f'{scenario}_price': price, f'{scenario}_price_time': at,
                           f'{scenario}_trigger': trigger, f'{scenario}_net_cash': new_cash,
                           f'{scenario}_net_r': new_cash / p.risk_money})
        yield record


def summary_for(frame, scenario):
    exited = frame.loc[frame[f'{scenario}_trigger']].copy()
    delta = exited[f'{scenario}_net_cash'] - exited.original_net_cash
    was_win = exited.original_net_cash.gt(0)
    was_loss = exited.original_net_cash.lt(0)
    old_price, new_price = frame.original_net_cash, frame[f'{scenario}_net_cash']
    original_r, new_r = frame.original_net_r, frame[f'{scenario}_net_r']
    assert abs((new_price - old_price).sum() - delta.sum()) < 1e-8
    return dict(early_exits=len(exited), original_wins=int(was_win.sum()), original_losses=int(was_loss.sum()),
                improved_losses=int((was_loss & delta.gt(.005)).sum()),
                worsened_losses=int((was_loss & delta.lt(-.005)).sum()),
                converted_wins_to_losses=int((was_win & exited[f'{scenario}_net_cash'].lt(0)).sum()),
                sum_delta_original_winners=round(delta[was_win].sum(), 2),
                sum_delta_original_losers=round(delta[was_loss].sum(), 2),
                old_net_cash=round(old_price.sum(), 2), new_proxy_net_cash=round(new_price.sum(), 2),
                delta_cash=round(delta.sum(), 2), old_r=original_r.sum(), new_proxy_r=new_r.sum(),
                old_win_count=int(old_price.gt(0).sum()), proxy_win_count=int(new_price.gt(0).sum()),
                old_average_loss_r=-original_r[old_price.lt(0)].mean(),
                proxy_average_loss_r=-new_r[new_price.lt(0)].mean())


def main():
    check_rules()
    rows = pd.DataFrame(row for window in ['year2025', 'year2024h2'] for row in evaluate(window))
    assert len(rows) == 535
    results = {}
    for window, frame in rows.groupby('window'):
        warning = frame.warning_at.ne('')
        confirmed = frame.confirmed_at.ne('')
        unavailable = confirmed & frame.next_open_price.isna()
        results[window] = dict(n=len(frame), warning=int(warning.sum()), confirmed=int(confirmed.sum()),
                               confirmed_original_wins=int((confirmed & frame.original_net_cash.gt(0)).sum()),
                               confirmed_original_losses=int((confirmed & frame.original_net_cash.lt(0)).sum()),
                               median_confirmation_minutes=frame.confirmation_delay_minutes.median(),
                               no_next_open_before_original_exit=int(unavailable.sum()),
                               next_open=summary_for(frame, 'next_open'), confirm_close=summary_for(frame, 'confirm_close'))
    for key, n in [('year2024h2', 129), ('year2025', 256)]:
        assert results[key]['warning'] == n, 'First adverse-close counts must match archived diagnostic'
    rows.to_csv(out / 'second_break_positions.csv', index=False)
    (out / 'second_break_summary.json').write_text(json.dumps(results, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
