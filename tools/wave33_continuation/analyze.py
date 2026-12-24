"""Summarize the frozen continuation ladder; never select/execute a new exit."""
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import ROOT, RUN, load, lp, sha, put

state = load(RUN / 'latest.json')
assert state['status'] in ['RESULTS_COLLECTED', 'ANALYSIS_COMPLETE_NO_EXIT_CHANGE']
BATCH = lp(state['output'])
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
LADDER = ['CURRENT_TP', 'R1', 'R1_25', 'R1_5', 'R2', 'R3', 'R5']
summary, ladder_rows, position_frames, parity_frames, input_hashes = {}, [], [], [], {}


def quantiles(series):
    return {str(q): float(series.quantile(q)) for q in [0, .25, .5, .75, .9, .95, 1]}


for job in state['jobs']:
    window = job['id']
    source = lp(job['output']) / 'source'
    files = {suffix: source / (job['tag'] + '_' + suffix + '.csv') for suffix in ['continuation', 'targets', 'summary', 'config']}
    files['cohort'] = lp(job['output']) / 'cohort.csv'
    for path in files.values():
        input_hashes[path.relative_to(ROOT).as_posix()] = sha(path)
    p = pd.read_csv(files['continuation'], sep=';')
    t = pd.read_csv(files['targets'], sep=';')
    cohort = pd.read_csv(files['cohort'], sep=';')
    assert len(p) == job['expected_rows'] and p.setup_id.is_unique
    assert set(p.setup_id) == set(cohort.setup_id)
    assert len(t) == len(p) * 7
    p['current_tp_hit'] = p.current_tp_hit_msc.notna()
    p['native_winner'] = p.native_net_cash.gt(0)
    p['current_tp_r'] = p.direction * (p.current_tp - p.entry_price) / (p.direction * (p.entry_price - p.original_sl))
    p['window'] = window
    p = p.sort_values(['entry_msc', 'setup_id'])
    reached = p.loc[p.current_tp_hit]
    parity = p[['setup_id', 'window', 'native_exit_reason', 'native_winner', 'current_tp_hit', 'path_outcome',
                'entry_msc', 'deadline_msc', 'native_exit_msc', 'native_net_cash', 'native_probe_status',
                'native_probe_lag_msc', 'native_probe_exit_price_residual']].copy()
    parity['native_hold_hours'] = (parity.native_exit_msc - parity.entry_msc) / 3600000
    parity_frames.append(parity)
    assert (p.activation_msc > p.entry_msc).all()
    assert (p.strict_last_msc <= p.deadline_msc).all()
    assert (p.native_probe_lag_msc == 0).all() and (p.native_probe_exit_price_residual == 0).all()
    info = {
        'n': len(p), 'native_wins': int(p.native_winner.sum()), 'native_losses': int((~p.native_winner).sum()),
        'current_tp_strict_hits': len(reached), 'native_win_without_strict_tp': int((p.native_winner & ~p.current_tp_hit).sum()),
        'native_loss_with_strict_tp': int((~p.native_winner & p.current_tp_hit).sum()),
        'censored': int(p.path_outcome.str.contains('CENSORED').sum()),
        'path_endpoints': p.path_outcome.value_counts().to_dict(),
        'native_quote_timestamp_price_exact': len(p), 'same_ms_probe_order_unresolved': int(p.native_probe_status.eq('SAME_TIMESTAMP_ORDER_UNRESOLVED').sum()),
        'same_fill_ms_quotes_excluded': int(p.same_fill_msc_quotes_excluded.sum()),
        'activation_lag_msc': quantiles(p.activation_lag_msc),
        'mfe_all_entries_price_r': quantiles(p.mfe_r),
        'current_tp_price_r': quantiles(p.current_tp_r),
        'after_current_tp_peak_absolute_price_r': quantiles(reached.post_tp_max_r),
        'after_current_tp_ordered_giveback_r': quantiles(reached.post_tp_max_ordered_giveback_r),
        'after_current_tp_extra_peak_over_frozen_tp_r': quantiles(reached.post_tp_max_r - reached.current_tp_r),
        'current_tp_then_original_sl': int(reached.path_outcome.eq('ORIGINAL_SL_QUOTE_REACHED').sum()),
        'current_tp_then_ever_at_or_below_entry': int(reached.post_tp_min_r.le(0).sum()),
        'current_tp_then_ever_above5r': int(reached.post_tp_max_r.gt(5).sum()),
        'native_winners_with_mfe_below1r': int((p.native_winner & p.mfe_r.lt(1)).sum()),
        'monetary_profit_simulated': False,
    }
    # These are conflicts among frozen entries, not an event-driven strategy
    # simulation. A longer actual holding can prevent subsequent original fills.
    blocked_original_ids = set()
    for r in reached.itertuples():
        endpoint = r.strict_last_msc if r.path_outcome == 'ORIGINAL_SL_QUOTE_REACHED' else r.deadline_msc
        future = p.loc[(p.entry_msc > r.native_exit_msc) & (p.entry_msc < endpoint), 'setup_id']
        blocked_original_ids.update(future)
    info['original_entries_inside_any_prior_tp_winners_unmanaged_extension'] = len(blocked_original_ids)
    indexed = p.set_index('setup_id')
    for name in LADDER:
        target = t.loc[t.target_name.eq(name)].set_index('setup_id').loc[p.setup_id]
        assert len(target) == len(p) and target.index.is_unique
        hit = target.target_status.eq('HIT_WITHIN_STRICT_HORIZON').to_numpy()
        native_win = p.native_winner.to_numpy()
        current = p.current_tp_hit.to_numpy()
        if hit.any():
            assert (target.loc[hit, 'first_hit_msc'].to_numpy() <= p.loc[hit, 'deadline_msc'].to_numpy()).all()
            assert (target.loc[hit, 'first_hit_msc'].to_numpy() > p.loc[hit, 'entry_msc'].to_numpy()).all()
        row = {
            'window': window, 'target': name, 'total_original_entries': len(p), 'native_wins': info['native_wins'],
            'current_tp_strict_hits': len(reached), 'target_hits': int(hit.sum()), 'hit_fraction_all_entries': float(hit.mean()),
            'current_tp_hits_also_reaching_target': int((hit & current).sum()),
            'fraction_current_tp_hits_reaching_target': float((hit & current).sum() / len(reached)),
            'current_tp_hits_not_reaching_target': int((~hit & current).sum()),
            'native_wins_reaching_target': int((hit & native_win).sum()),
            'native_wins_not_reaching_target': int((~hit & native_win).sum()),
            'native_losses_reaching_target': int((hit & ~native_win).sum()),
            'hit_time_hours_median': float(target.loc[hit, 'entry_to_hit_msc'].median() / 3600000) if hit.any() else None,
            'no_hit_original_sl': int((~hit & p.path_outcome.eq('ORIGINAL_SL_QUOTE_REACHED').to_numpy()).sum()),
            'no_hit_deadline': int((~hit & p.path_outcome.str.startswith('TIME_').to_numpy()).sum()),
            'no_hit_censored': int((~hit & p.path_outcome.str.contains('CENSORED').to_numpy()).sum()),
            'interpretation': 'QUOTE_LEVEL_REACHABILITY_NOT_NATIVE_TRADE_WIN_OR_PROFIT',
        }
        assert row['target_hits'] + row['no_hit_original_sl'] + row['no_hit_deadline'] + row['no_hit_censored'] == len(p)
        ladder_rows.append(row)
    summary[window] = info
    position_frames.append(p)

positions = pd.concat(position_frames, ignore_index=True)
ladder = pd.DataFrame(ladder_rows)
parity = pd.concat(parity_frames, ignore_index=True)
positions.to_csv(OUT / 'positions.csv', index=False)
ladder.to_csv(OUT / 'ladder.csv', index=False)
parity.to_csv(OUT / 'native_quote_parity.csv', index=False)
put(OUT / 'summary.json', summary)
put(OUT / 'input_hashes.json', input_hashes)
for name, digest in input_hashes.items():
    assert sha(ROOT / name) == digest

fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
colors = {'year2025': '#16877b', 'year2024h2': '#bd6a25'}
rr = [1, 1.25, 1.5, 2, 3, 5]
for window, label in [('year2025', '2025 (347 entries / 203 current TP hits)'), ('year2024h2', '2024 H2 (188 entries / 108 current TP hits)')]:
    rows = ladder.loc[ladder.window.eq(window) & ladder.target.ne('CURRENT_TP')]
    axes[0].plot(np.arange(len(rr)), rows.hit_fraction_all_entries * 100, marker='o', color=colors[window], label=label)
    group = positions.loc[positions.window.eq(window) & positions.current_tp_hit]
    x = np.sort(group.post_tp_max_r)
    axes[1].step(x, np.arange(1, len(x) + 1) / len(x) * 100, where='post', color=colors[window], label=label)
axes[0].set(xlabel='Fixed absolute target R from actual entry', ylabel='% of all original entries reaching target', title='Before original SL or strict 24h')
axes[0].set_xticks(np.arange(len(rr)), labels=[str(x) for x in rr])
axes[1].set(xlabel='Highest price R after current TP (log scale)', ylabel='% of current TP crossers at or below peak', title='Peak headroom, before original SL or strict 24h', xscale='log')
axes[1].set_xticks([.5, 1, 2, 3, 5, 10, 30], labels=['0.5', '1', '2', '3', '5', '10', '30'])
for ax in axes:
    ax.grid(alpha=.2);ax.legend(fontsize=8)
fig.suptitle('Fixed 535 entries | quote paths only; same-fill-ms quotes excluded\nNo new broker orders, changed-exit costs or portfolio simulation', fontsize=11)
fig.savefig(OUT / 'continuation.png', dpi=160)
plt.close(fig)
print(json.dumps({'windows': summary, 'ladder': ladder[['window', 'target', 'target_hits', 'native_wins_not_reaching_target']].to_dict('records')}))
