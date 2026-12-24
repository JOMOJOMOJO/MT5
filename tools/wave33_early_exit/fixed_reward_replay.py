"""Offline fixed-entry TP comparisons using both-sided tick-path summaries."""
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import json

import numpy as np
import pandas as pd

from observe import batch, hash_file, root

archive = root / 'reports/backtest/runs/wave33_continuation_2024h2_2025/20261106_102011_UTC_4ac30f07'
earlier = root / 'reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24/analysis'
output = root / 'reports/backtest/analysis/wave33_expectancy_20261128'
levels = ['CURRENT_TP', 'R0_75', 'R1', 'R1_25', 'R1_5', 'R2', 'R3', 'R5']
windows = ['year2024h2', 'year2025']


def cent(value):
    return float(Decimal(str(value)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def swap_for(p, end, contract):
    start = pd.Timestamp(p.entry_msc, unit='ms').date()
    stop = pd.Timestamp(end, unit='ms').date()
    rate = float(contract['swap_long' if p.direction == 'LONG' else 'swap_short'])
    weights = [float(contract['swap_' + d]) for d in
               ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']]
    units = sum(weights[(start.weekday() + i) % 7] for i in range((stop - start).days))
    return cent(units * rate * p.volume * float(contract['point']) * float(contract['contract_size']))


def sources(window):
    hashes = json.loads((archive / 'analysis/input_hashes.json').read_text())
    files = {}
    for name in ['targets', 'continuation']:
        path = next((archive / window / 'source').glob(f'*_{name}.csv'))
        assert hash_file(path) == hashes[path.relative_to(root).as_posix()]
        files[name] = pd.read_csv(path, sep=';')
    d = batch / window
    source = next((d / 'off/source').glob('*_cost_contract.csv'))
    assert hash_file(source) == json.loads((d / 'source_manifest.json').read_text())[source.relative_to(d).as_posix()]
    cost = pd.read_csv(source, sep=';')
    assert cost.fingerprint.nunique() == 1 and cost.fingerprint.iloc[0] == 'CEEDBCFEA9BBC11A'
    contract = dict(item.split('=', 1) for item in cost.payload.iloc[0].split('|') if '=' in item)
    assert contract['swap_mode'] == '1' and contract['currency_profit'] == contract['account_currency'] == 'USD'
    return files['targets'], files['continuation'], pd.read_csv(d / 'off_positions.csv'), contract


def replay(window):
    targets, paths, originals, contract = sources(window)
    archived_exits = None
    if window == 'year2025':
        # Early state-dependent setup sequence numbers can differ across EA versions.
        archived_exits = pd.read_csv(earlier / 'positions_rr1_0.csv').set_index('entry_msc')
        assert archived_exits.index.is_unique
        assert set(archived_exits.index) == set(originals.entry_msc)
    assert set(paths.setup_id) == set(originals.setup_id) == set(targets.setup_id)
    paths = paths.set_index('setup_id')
    assert paths.index.is_unique and originals.setup_id.is_unique
    for p in originals.itertuples():
        q = paths.loc[p.setup_id]
        side = 1 if p.direction == 'LONG' else -1
        assert q.direction == side and (q.entry_msc, q.native_exit_msc) == (p.entry_msc, p.exit_msc)
        assert (q.entry_price, q.original_sl, q.current_tp, q.native_exit_price) == (
            p.entry_price, p.initial_sl, p.request_tp, p.exit_price)
        assert abs(p.risk_money - p.risk_price * p.volume * 100) < 1e-6
        assert abs(swap_for(p, p.exit_msc, contract) - p.swap) < .011
        assert abs(p.commission - cent(-6 * p.volume)) < .001 and p.fee == 0
        assert q.path_outcome in ('ORIGINAL_SL_QUOTE_REACHED', 'TIME_BOUNDARY_NEXT_QUOTE_EXCLUDED', 'TIME_EXACT_QUOTE_24H')
        assert q.native_probe_exit_price_residual == 0 and q.native_probe_lag_msc == 0
        src = targets[targets.setup_id.eq(p.setup_id)].set_index('target_name')
        assert src.index.is_unique
        assert set(levels) - set(src.index) == {'R0_75'}
        risk = abs(Decimal(str(p.entry_price)) - Decimal(str(p.initial_sl)))
        cap_ratio = abs(p.request_tp - p.entry_price) / float(risk)
        for label in levels:
            if label == 'R0_75':
                # Positive distance, rounded outward to the next trade tick for both sides.
                ticks = (risk * Decimal('.75') / Decimal('.01')).to_integral_value(rounding=ROUND_CEILING)
                target_r = float(ticks * Decimal('.01') / risk)
                hit = q.mfe_r + 1e-10 >= target_r
                hit_r = target_r
                reached = src.dropna(subset=['first_hit_msc'])
                lower = reached.loc[reached.target_price_r <= target_r + 1e-10, 'first_hit_msc']
                upper = reached.loc[reached.target_price_r >= target_r - 1e-10, 'first_hit_msc']
                if hit:
                    first_possible = max(p.entry_msc, int(lower.max()) if len(lower) else p.entry_msc)
                    last_possible = min(int(q.mfe_msc), int(upper.min()) if len(upper) else int(q.mfe_msc))
                    assert first_possible <= last_possible
            else:
                t = src.loc[label]
                target_r, hit_r = t.target_price_r, t.first_hit_quote_r
                hit = pd.notna(t.first_hit_msc)
                assert hit == (q.mfe_r + 1e-10 >= target_r)
                if hit:
                    first_possible = last_possible = int(t.first_hit_msc)
            if hit:
                exit_kind = 'TP'
                price_r, strict_r, strict_msc = hit_r, hit_r, first_possible
                exit_earliest, exit_latest = first_possible, last_possible
            else:
                exit_kind = 'SL' if q.path_outcome == 'ORIGINAL_SL_QUOTE_REACHED' else 'TIME'
                strict_r, strict_msc = q.strict_last_r, int(q.strict_last_msc)
                price_r, exit_earliest = strict_r, strict_msc
                if exit_kind == 'TIME' and q.path_outcome == 'TIME_BOUNDARY_NEXT_QUOTE_EXCLUDED':
                    quote = q.first_after_deadline_bid if side > 0 else q.first_after_deadline_ask
                    price_r = side * (quote - p.entry_price) / float(risk)
                    exit_earliest = int(q.first_after_deadline_msc)
                exit_latest = exit_earliest
            # The recorded strict price just before the deadline is a mark, not an executable deadline fill.
            strict_cash = cent(strict_r * p.risk_money) + p.commission + p.fee + swap_for(p, strict_msc, contract)
            price_cash = cent(price_r * p.risk_money)
            swaps = [swap_for(p, stamp, contract) for stamp in [exit_earliest, exit_latest]]
            cash = price_cash + p.commission + p.fee + min(swaps)
            rec = dict(window=window, setup_id=p.setup_id, direction=p.direction, entry_msc=p.entry_msc,
                       entry_month=p.entry_month, target=label, cap_ratio=cap_ratio, original_r=p.net_r,
                       original_net_cash=p.net_cash, risk_money=p.risk_money,
                       target_r=target_r, strict_hit=hit, exit_kind=exit_kind, price_r=price_r,
                       exit_msc_min=exit_earliest, exit_msc_max=exit_latest, proxy_r=cash / p.risk_money,
                       proxy_cash=cash, strict_mark_net_r=strict_cash / p.risk_money,
                       swap_time_uncertainty_r=(max(swaps) - min(swaps)) / p.risk_money,
                       at_level_proxy_r=(cent(target_r * p.risk_money) - price_cash) / p.risk_money
                       + cash / p.risk_money if hit else cash / p.risk_money)
            if label == 'R1' and archived_exits is not None:
                historical = archived_exits.loc[p.entry_msc]
                assert (historical.entry_price, historical.initial_sl, historical.direction) == (
                    p.entry_price, p.initial_sl, p.direction)
                historical_price_r = side * (historical.exit_price - p.entry_price) / float(risk)
                historical_cash = cent(historical_price_r * p.risk_money) + p.commission + p.fee + swap_for(p, historical.exit_msc, contract)
                rec['archived_rr1_repriced_r'] = historical_cash / p.risk_money
                rec['archived_rr1_exit_match'] = (historical.exit_msc == exit_earliest
                                                   and abs(historical_price_r - price_r) < 1e-8)
            yield rec


def summarize(g):
    v = g.proxy_r
    return dict(n=len(g), hits=int(g.strict_hit.sum()), hit_rate=g.strict_hit.mean(), sl=int(g.exit_kind.eq('SL').sum()),
                time=int(g.exit_kind.eq('TIME').sum()), win_rate=v.gt(0).mean(), average_win=v[v > 0].mean(),
                average_loss=-v[v < 0].mean(), mean_r=v.mean(), total_r=v.sum(), proxy_cash=g.proxy_cash.sum(),
                at_target_price_mean_r=g.at_level_proxy_r.mean(), before_deadline_mark_mean_r=g.strict_mark_net_r.mean(),
                best_possible_swap_change_mean_r=g.swap_time_uncertainty_r.mean())


def symmetric_stop(window, replayed):
    _, paths, originals, contract = sources(window)
    paths = paths.set_index('setup_id')
    cap = replayed[(replayed.window == window) & (replayed.target == 'CURRENT_TP')].set_index('setup_id')
    assert cap.index.is_unique
    directory = batch / window
    file = next((directory / 'off/source').glob('*_relative_cost_risk.csv'))
    assert hash_file(file) == json.loads((directory / 'source_manifest.json').read_text())[file.relative_to(directory).as_posix()]
    quotes = pd.read_csv(file, sep=';').query("phase == 'SIZE_READY'").set_index('setup_id')
    quotes = quotes[~quotes.index.duplicated(keep='last')]
    for p in originals.itertuples():
        q, c, request = paths.loc[p.setup_id], cap.loc[p.setup_id], quotes.loc[p.setup_id]
        side = 1 if p.direction == 'LONG' else -1
        distance = abs(p.request_tp - p.entry_price)
        fraction = distance / p.risk_price
        symmetric_sl = round(p.entry_price - side * distance, 2)
        assert request.entry_now == p.entry_price
        request_close_side = request.entry_now - side * request.request_spread_points * float(contract['point'])
        min_gap = max(float(contract['stops_level']), float(contract['freeze_level'])) * float(contract['point'])
        request_ok = side * (request_close_side - symmetric_sl) >= min_gap - 1e-8
        tightened = fraction < 1 - 1e-8
        # The unrealized adverse extreme is through and including the first current TP,
        # or through the last tick <=24h / original SL if the TP was not hit.
        depth = q.through_first_current_tp_mae_r
        changed = tightened and depth + 1e-10 >= fraction
        lower, upper = c.proxy_r, c.proxy_r
        if changed:
            last = int(q.current_tp_hit_msc if pd.notna(q.current_tp_hit_msc) else q.strict_last_msc)
            if pd.notna(q.mae_msc):
                last = min(last, int(q.mae_msc))
            first_r = side * ((q.activation_bid if side == 1 else q.activation_ask) - p.entry_price) / p.risk_price
            if first_r <= -fraction + 1e-10:
                best_price = worst_price = first_r
                first = last = int(q.activation_msc)
            else:
                # The first crossing quote is no worse than the most adverse
                # observed quote and no better than the stop threshold.
                best_price, worst_price = -fraction, -max(depth, fraction)
                first = int(q.activation_msc)
            assert first <= last
            swaps = [swap_for(p, stamp, contract) for stamp in (first, last)]
            lower = (cent(worst_price * p.risk_money) + p.commission + p.fee + min(swaps)) / p.risk_money
            upper = (cent(best_price * p.risk_money) + p.commission + p.fee + max(swaps)) / p.risk_money
        assert lower <= upper + 1e-8
        yield dict(window=window, setup_id=p.setup_id, cap_ratio=fraction, tightened=tightened,
                   stop_first_in_horizon=changed, tp_preempted=bool(changed and c.strict_hit), request_gap_ok=request_ok,
                   symmetric_sl=symmetric_sl, price_r_units='original_stop_distance', original_net_r=p.net_r,
                   current_quote_net_r=c.proxy_r, low_original_r=lower, high_original_r=upper,
                   low_new_r=lower / fraction, high_new_r=upper / fraction,
                   gross_hit=c.strict_hit and not changed)


def save_symmetric(df):
    rows = pd.DataFrame([r for w in windows for r in symmetric_stop(w, df)])
    rows.to_csv(output / 'rr_symmetric_stop.csv', index=False)
    summary = []
    for w, g in rows.groupby('window'):
        for sample, sub in [('all_observed', g), ('order_quote_geometry_ok', g[g.request_gap_ok])]:
            summary.append(dict(window=w, sample=sample, n=len(sub), adjusted=int(sub.tightened.sum()),
                                geometry_fails=int((~sub.request_gap_ok).sum()), crossed=int(sub.stop_first_in_horizon.sum()),
                                original_tp_blocked=int(sub.tp_preempted.sum()), tp_hits=int(sub.gross_hit.sum()),
                                win_rate_lower=sub.low_original_r.gt(0).mean(), win_rate_upper=sub.high_original_r.gt(0).mean(),
                                native_original_r=sub.original_net_r.mean(), current_quote_r=sub.current_quote_net_r.mean(),
                                lower_old_r=sub.low_original_r.mean(), upper_old_r=sub.high_original_r.mean(),
                                lower_new_r=sub.low_new_r.mean(), upper_new_r=sub.high_new_r.mean()))
    pd.DataFrame(summary).to_csv(output / 'rr_symmetric_summary.csv', index=False)


def run():
    output.mkdir(exist_ok=True, parents=True)
    df = pd.DataFrame([r for window in windows for r in replay(window)])
    assert len(df) == 535 * len(levels)
    current = df[df.target == 'CURRENT_TP'].set_index('setup_id')
    assert current.index.is_unique
    df['delta_r'] = df.proxy_r - df.setup_id.map(current.proxy_r)
    df['trade_week'] = pd.to_datetime(df.entry_msc, unit='ms').dt.to_period('W').dt.start_time
    summaries, strata = [], []
    for (w, target), g in df.groupby(['window', 'target'], sort=False):
        s = summarize(g)
        weekly = g.groupby('trade_week').agg(d=('delta_r', 'sum'), n=('delta_r', 'size'))
        rng = np.random.default_rng(20261128)
        sampled = rng.integers(0, len(weekly), (10000, len(weekly)))
        boot = weekly.d.to_numpy()[sampled].sum(axis=1) / weekly.n.to_numpy()[sampled].sum(axis=1)
        s.update(window=w, target=target, delta_vs_cap_r=g.delta_r.sum(), delta_vs_cap_mean=g.delta_r.mean(),
                 delta_week_ci_low=np.quantile(boot, .025), delta_week_ci_high=np.quantile(boot, .975))
        summaries.append(s)
        # Groups rely only on the level selected with original entry/SL, inclusive full 1R after rounding.
        bands = pd.cut(g.cap_ratio.round(8), [-np.inf, .5, .75, 1, np.inf], right=False,
                       labels=['<0.5', '0.5-<0.75', '0.75-<1', '>=1'])
        for band, v in g.groupby(bands, observed=True):
            strata.append(dict(window=w, target=target, original_cap_band=band, **summarize(v),
                               group_delta_vs_cap_r=v.delta_r.sum()))
    sums = pd.DataFrame(summaries)
    df.to_csv(output / 'rr_paths.csv', index=False)
    sums.to_csv(output / 'rr_summary.csv', index=False)
    pd.DataFrame(strata).to_csv(output / 'rr_original_room.csv', index=False)
    save_symmetric(df)
    print(sums[['window','target','n','hits','time','win_rate','mean_r','total_r','delta_vs_cap_mean',
                'delta_week_ci_low','delta_week_ci_high']].round(4).to_string(index=False))


if __name__ == '__main__':
    run()
