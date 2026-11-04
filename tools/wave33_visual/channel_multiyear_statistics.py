"""Fixed H1-channel-inside exclusion audit on saved accepted fills; offline only.

The 2025 discovery cohort is never pooled with historical replication years.
Native realised returns retain their original exit policy. Saved 1R/2R path
labels instead describe touch order, with ambiguity/censoring kept visible.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, t as student_t

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/backtest/analysis/wave33_htf_channel_validation_20261028'
PATHS = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/paths'
DISCOVERY = ROOT / 'reports/backtest/analysis/wave33_htf_channels_20261028/reconstructed_features.csv'
REGIONS = ['inside', 'favorableoutside', 'adverseoutside', 'unavailable']
SEED = 20261028
BOOTSTRAPS = 2000


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def wilson(k, n):
    if not n:
        return (math.nan, math.nan)
    z = 1.959963984540054
    p, d = k / n, 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - r, c + r


def masks(g):
    c = g.h1_channel_region
    return {'all': np.ones(len(g), dtype=bool),
            **{k: c.eq(k).to_numpy() for k in REGIONS},
            'noninside_available': c.isin(['favorableoutside', 'adverseoutside']).to_numpy(),
            'retained_exclude_inside': c.ne('inside').to_numpy()}


def actual_summary(g):
    r = g.actual_net_r.to_numpy(dtype=float)
    n = len(r)
    wins, losses, flat = int((r > 0).sum()), int((r < 0).sum()), int((r == 0).sum())
    positive, negative = float(r[r > 0].sum()), float(-r[r < 0].sum())
    ci = wilson(wins, n)
    return dict(n=n, wins=wins, losses=losses, breakeven=flat,
                win_rate=wins / n if n else math.nan, win_ci_low=ci[0], win_ci_high=ci[1],
                sum_r=float(r.sum()), mean_r=float(r.mean()) if n else math.nan,
                pf_r=positive / negative if negative > 0 else math.nan,
                payoff_ratio=(positive / wins) / (negative / losses) if wins and losses else math.nan,
                mean_win_r=positive / wins if wins else math.nan,
                mean_loss_r=-negative / losses if losses else math.nan,
                entry_days=g.entry_day.nunique(),
                source_version='|'.join(sorted(g.source_version.astype(str).unique())),
                source_exit='|'.join(sorted(g.source_exit.unique())))


def cluster_difference(g, value, rng):
    """Outside-minus-inside; day-cluster CR1 and day-cluster bootstrap.

    Only channel-available entries participate. No model fitting or cutoff scan.
    The p-value is for the one predeclared actual-return contrast within year;
    it does not prove causation or fresh OOS discovery.
    """
    g = g.loc[g.h1_channel_region.ne('unavailable')].copy()
    x = g.h1_channel_region.eq('inside').to_numpy(dtype=float)
    y = g[value].to_numpy(dtype=float)
    day, levels = pd.factorize(g.entry_day, sort=True)
    n, clusters = len(g), len(levels)
    ni, no = int(x.sum()), int((1 - x).sum())
    result = dict(n_inside=ni, n_noninside_available=no, day_clusters=clusters,
                  estimate_noninside_minus_inside=math.nan,
                  cluster_cr1_se=math.nan, cluster_cr1_ci_low=math.nan,
                  cluster_cr1_ci_high=math.nan, cluster_cr1_p_two_sided=math.nan,
                  cluster_bootstrap_low=math.nan, cluster_bootstrap_high=math.nan,
                  valid_bootstraps=0)
    if not ni or not no or clusters < 2 or n <= 2:
        return result
    X = np.column_stack([np.ones(n), x])
    inv = np.linalg.inv(X.T @ X)
    beta = inv @ X.T @ y
    residual = y - X @ beta
    score = np.zeros((clusters, 2))
    np.add.at(score, day, X * residual[:, None])
    covariance = inv @ (score.T @ score) @ inv
    covariance *= clusters / (clusters - 1) * (n - 1) / (n - 2)
    effect = float(-beta[1])
    se = math.sqrt(max(0.0, covariance[1, 1]))
    critical = float(student_t.ppf(.975, clusters - 1))
    result.update(estimate_noninside_minus_inside=effect, cluster_cr1_se=se,
                  cluster_cr1_ci_low=effect - critical * se,
                  cluster_cr1_ci_high=effect + critical * se,
                  cluster_cr1_p_two_sided=float(2 * student_t.sf(abs(effect / se), clusters - 1)) if se else math.nan)
    totals = np.zeros((clusters, 4))
    np.add.at(totals, day, np.column_stack([x, 1 - x, y * x, y * (1 - x)]))
    selected = rng.integers(0, clusters, size=(BOOTSTRAPS, clusters))
    sums = totals[selected].sum(axis=1)
    ok = (sums[:, 0] > 0) & (sums[:, 1] > 0)
    differences = sums[ok, 3] / sums[ok, 1] - sums[ok, 2] / sums[ok, 0]
    if len(differences):
        result.update(cluster_bootstrap_low=float(np.quantile(differences, .025)),
                      cluster_bootstrap_high=float(np.quantile(differences, .975)),
                      valid_bootstraps=len(differences))
    return result


def labels_summary(g, rr):
    n = len(g)
    counts = g.status.value_counts()
    w, l, timeout, ambiguous, censored = [int(counts.get(k, 0)) for k in
            ['CONFIRMED_WIN', 'CONFIRMED_LOSS', 'TIMEOUT', 'AMBIGUOUS', 'CENSORED']]
    assert w + l + timeout + ambiguous + censored == n
    possible_win = g.status.isin(['AMBIGUOUS', 'CENSORED']) & g.possible_results.str.contains('TP|UNKNOWN', regex=True)
    upper_count = w + int(possible_win.sum())
    low_ci, _ = wilson(w, n)
    _, upper_ci = wilson(upper_count, n)
    decisive = w + l
    ci = wilson(w, decisive)
    # This is explicitly idealised +/-barrier arithmetic. A timeout is not
    # assigned either payoff; gap overshoot and friction are not represented.
    ideal_low = ideal_high = math.nan
    if n and not timeout:
        ideal_low = ((rr + 1) * w - n) / n
        ideal_high = ((rr + 1) * upper_count - n) / n
    return dict(n=n, confirmed_win=w, confirmed_loss=l, timeout=timeout,
                ambiguous=ambiguous, censored=censored, decisive_n=decisive,
                tp_rate_lower_all=w / n if n else math.nan,
                tp_rate_upper_all=upper_count / n if n else math.nan,
                tp_rate_confirmed_only=w / decisive if decisive else math.nan,
                tp_rate_confirmed_only_wilson_low=ci[0], tp_rate_confirmed_only_wilson_high=ci[1],
                wilson_expanded_identification_low=low_ci,
                wilson_expanded_identification_high=upper_ci,
                ideal_binary_mean_r_lower_if_no_timeout=ideal_low,
                ideal_binary_mean_r_upper_if_no_timeout=ideal_high,
                ideal_binary_breakeven_probability_before_cost=1 / (1 + rr),
                payoff_model='ideal_fixed_barriers_only;no_fees_swap_gap_slippage;timeouts_not_binary',
                quote_limitation='|'.join(sorted(g.quote_limitation.dropna().unique())))


def barrier_actual_crosswalk(labels):
    """Keep labels that disagree with native exits, without inferring why.

    A TP touch can occur after the native trade was already closed. Native exit
    before the start of the terminal minute establishes this timing mismatch;
    an exit inside that minute cannot establish the intraminute touch order.
    """
    main = labels.loc[labels.rr.eq(1) & labels.price_model.ne('SHORT_BID_ZERO_SPREAD_OPTIMISTIC')].copy()
    main['native_exit_second'] = pd.to_datetime(main.actual_exit_at.str[:19], format='%Y.%m.%d %H:%M:%S')
    main['resolution_bar'] = pd.to_datetime(main.terminal_observed_bar, format='mixed')
    main['native_exit_before_resolution_bar'] = main.native_exit_second < main.resolution_bar
    main['native_exit_after_resolution_bar_end'] = main.native_exit_second >= main.resolution_bar + pd.Timedelta(minutes=1)
    rows = []
    for (year, cohort, region), part in main.groupby(['year', 'cohort', 'h1_channel_region'], sort=True):
        for status in ['CONFIRMED_WIN', 'CONFIRMED_LOSS', 'TIMEOUT', 'AMBIGUOUS', 'CENSORED']:
            g = part.loc[part.status.eq(status)]
            before = int(g.native_exit_before_resolution_bar.sum())
            after = int(g.native_exit_after_resolution_bar_end.sum())
            rows.append(dict(year=int(year), cohort=cohort, category=region,
                rr1_status=status, n=len(g), actual_win_n=int(g.actual_net_r.gt(0).sum()),
                actual_loss_n=int(g.actual_net_r.lt(0).sum()), actual_flat_n=int(g.actual_net_r.eq(0).sum()),
                actual_sum_r=float(g.actual_net_r.sum()), actual_mean_r=float(g.actual_net_r.mean()) if len(g) else math.nan,
                native_exit_before_resolution_bar_n=before,
                native_exit_after_resolution_bar_end_n=after,
                native_exit_within_resolution_minute_n=len(g) - before - after,
                actual_loss_exit_before_resolution_bar_n=int((g.actual_net_r.lt(0) & g.native_exit_before_resolution_bar).sum()),
                actual_loss_exit_after_resolution_bar_end_n=int((g.actual_net_r.lt(0) & g.native_exit_after_resolution_bar_end).sum()),
                possible_results='|'.join(sorted(g.possible_results.unique())),
                interpretation='crosswalk_only;barriertouch_not_native_exit;intraminute_order_unavailable'))
    return pd.DataFrame(rows)


def load():
    meta = pd.read_csv(PATHS / 'metadata.csv', keep_default_na=False)
    f = pd.read_csv(OUT / 'entry_features.csv', keep_default_na=False)
    required = ['sample_id', 'h1_channel_region']
    assert all(c in f for c in required) and len(f) == 1027 and f.sample_id.is_unique
    assert set(f.h1_channel_region) <= set(REGIONS)
    assert set(f.sample_id) == set(meta.loc[meta.cohort.ne('current_2025_v192'), 'sample_id'])
    archive = meta.loc[meta.sample_id.isin(f.sample_id)].merge(f[required], on='sample_id', validate='one_to_one')
    d = pd.read_csv(DISCOVERY)
    d['h1_channel_region'] = np.select(
        [d.h1_channel_inside.eq(True), d.h1_channel_trade_side_outside.eq(True),
         d.h1_channel_wrong_side_outside.eq(True)], REGIONS[:3], default='unavailable')
    discovery = meta.loc[meta.cohort.eq('current_2025_v192')].merge(d[required], on='sample_id', validate='one_to_one')
    assert len(discovery) == 100
    combined = pd.concat([archive, discovery], ignore_index=True)
    combined['year'] = combined.fill_at.str[:4].astype(int)
    combined['entry_day'] = combined.fill_at.str[:10].str.replace('.', '-', regex=False)
    combined['source_role'] = np.where(combined.year.eq(2025), 'discovery_reused', 'historical_temporal_replication')
    labels = pd.read_csv(PATHS / 'barrier_labels.csv', keep_default_na=False)
    labels = labels.loc[labels.rr.isin([1, 2])].merge(
        combined[['sample_id', 'year', 'entry_day', 'h1_channel_region', 'source_role']], on='sample_id', validate='many_to_one')
    assert len(combined) == 1127 and combined.sample_id.is_unique
    return combined, labels


def main():
    frame, labels = load()
    groups, attribution, slices, confidence, barriers = [], [], [], [], []
    rng = np.random.default_rng(SEED)
    # Calendar coverage derived from saved bar ranges in paths/audit.json.
    calendar_days = {2020: 366, 2023: 365, 2024: 365, 2025: 90}
    for year, g in frame.groupby('year', sort=True):
        common = dict(year=int(year), cohort='|'.join(sorted(g.cohort.unique())), source_role=g.source_role.iloc[0])
        for category, mask in masks(g).items():
            s = actual_summary(g.loc[mask])
            s.update(common, category=category, source_calendar_days=calendar_days[year],
                     trades_per_source_calendar_day=s['n'] / calendar_days[year])
            groups.append(s)
        removed, retained = g.loc[g.h1_channel_region.eq('inside')], g.loc[g.h1_channel_region.ne('inside')]
        rs, ks, bs = actual_summary(removed), actual_summary(retained), actual_summary(g)
        assert len(removed) + len(retained) == len(g)
        assert abs(rs['sum_r'] + ks['sum_r'] - bs['sum_r']) < 1e-8
        attribution.append(dict(**common, baseline_n=len(g), baseline_wins=bs['wins'], baseline_losses=bs['losses'],
            baseline_net_r=bs['sum_r'], baseline_mean_r=bs['mean_r'],
            removed_n=len(removed), removed_wins=rs['wins'], removed_losses=rs['losses'], removed_net_r=rs['sum_r'],
            retained_n=len(retained), retained_wins=ks['wins'], retained_losses=ks['losses'],
            retained_net_r=ks['sum_r'], retained_mean_r=ks['mean_r'],
            mean_r_change=ks['mean_r'] - bs['mean_r'], total_r_change=ks['sum_r'] - bs['sum_r'],
            keep_fraction=len(retained) / len(g), retained_unavailable_n=int(retained.h1_channel_region.eq('unavailable').sum()),
            new_trades_n=0, execution_counterfactual='static_entry_fixed_attribution;not_rerun;capital_and_reentry_feedback_unmodelled'))
        infer = cluster_difference(g, 'actual_net_r', rng)
        inside = g.loc[g.h1_channel_region.eq('inside')]
        outside = g.loc[g.h1_channel_region.isin(['favorableoutside', 'adverseoutside'])]
        table = [[int((inside.actual_net_r > 0).sum()), int((inside.actual_net_r <= 0).sum())],
                 [int((outside.actual_net_r > 0).sum()), int((outside.actual_net_r <= 0).sum())]]
        infer.update(common, metric='actual_net_r', primary=True,
                     fisher_winrate_p_descriptive=float(fisher_exact(table).pvalue) if len(inside) and len(outside) else math.nan)
        confidence.append(infer)
        for dim in ['entry_month', 'direction']:
            for value, part in g.groupby(dim, sort=True):
                for category, mask in masks(part).items():
                    slices.append(dict(**common, dimension=dim, value=str(value), category=category, **actual_summary(part.loc[mask])))
        # Also retain the fixed month x direction cells; no best-cell selection.
        for (month, direction), part in g.groupby(['entry_month', 'direction'], sort=True):
            for category, mask in masks(part).items():
                slices.append(dict(**common, dimension='entry_month_x_direction', value=f'{month}|{direction}',
                                   category=category, **actual_summary(part.loc[mask])))
        for rr in [1, 2]:
            rrlabels = labels.loc[labels.year.eq(year) & labels.rr.eq(rr)]
            primary = rrlabels.loc[rrlabels.price_model.ne('SHORT_BID_ZERO_SPREAD_OPTIMISTIC')]
            assert len(primary) == len(g) and primary.sample_id.is_unique
            for price_group, part in [('PRIMARY_LONG_BID_SHORT_FIXED_ENTRY_SPREAD', primary),
                ('SENSITIVITY_SHORT_BID_ZERO_SPREAD', rrlabels.loc[rrlabels.price_model.eq('SHORT_BID_ZERO_SPREAD_OPTIMISTIC')])]:
                for category, mask in masks(part).items():
                    barriers.append(dict(**common, rr=rr, price_group=price_group, category=category, **labels_summary(part.loc[mask], rr)))
            # Identification bounds for difference preserve ambiguous/censored
            # labels. This is not a confidence interval or binary net return.
            a = labels_summary(primary.loc[primary.h1_channel_region.eq('inside')], rr)
            b = labels_summary(primary.loc[primary.h1_channel_region.isin(['favorableoutside', 'adverseoutside'])], rr)
            confidence.append(dict(**common, metric=f'rr{rr}_tp_before_sl', primary=False,
                n_inside=a['n'], n_noninside_available=b['n'],
                identification_difference_lower=b['tp_rate_lower_all'] - a['tp_rate_upper_all'],
                identification_difference_upper=b['tp_rate_upper_all'] - a['tp_rate_lower_all'],
                note='all-candidate probability identification bounds;no_p_value;not_confidence_interval'))
    pd.DataFrame(groups).to_csv(OUT / 'group_summary.csv', index=False)
    pd.DataFrame(attribution).to_csv(OUT / 'attribution.csv', index=False)
    pd.DataFrame(slices).to_csv(OUT / 'month_direction_summary.csv', index=False)
    pd.DataFrame(barriers).to_csv(OUT / 'barrier_summary.csv', index=False)
    pd.DataFrame(confidence).to_csv(OUT / 'confidence.csv', index=False)
    barrier_actual_crosswalk(labels).to_csv(OUT / 'barrier_actual_crosswalk.csv', index=False)
    atr = pd.DataFrame(attribution)
    historical = atr.loc[atr.year.ne(2025)]
    manifest = dict(status='PASS', input_hashes={str(p.relative_to(ROOT)).replace('\\', '/'): digest(p)
        for p in [OUT / 'entry_features.csv', PATHS / 'metadata.csv', PATHS / 'barrier_labels.csv',
                  PATHS / 'labels_wide.csv', PATHS / 'audit.json', DISCOVERY, Path(__file__)]},
        n_archival_entries=1027, n_reused_discovery_entries=100,
        primary_hypothesis='H1 inside weaker than noninside available;operational exclusion inside retains unavailable',
        fixed_replication_gate='all_2020_2023_2024_must_improve_same_exclusion_direction_with_coverage',
        historical_all_mean_r_changes_positive=bool(historical.mean_r_change.gt(0).all()),
        historical_all_total_r_changes_positive=bool(historical.total_r_change.gt(0).all()),
        archive_exits='v180_fixedRR1_extended_toward_W1_oppositeprofit',
        discovery_exits='v192_half1R_stepSL_24h',
        cohorts_never_pooled=True, bootstraps=BOOTSTRAPS, bootstrap_seed=SEED,
        confidence='Wilson win fractions;day-cluster CR1 t and percentile bootstrap actual-return contrast;not_causal',
        p_values='one actual-return H1inside contrast per retrospective year;secondary Fisher descriptive;no filter promotion by p',
        label_bounds='TP lower confirmedwins/all;upper includesTP-possible ambiguous andunknown-censored/all;timeout separate',
        price_cost_limits='longBidOHLC;shortconstantentryspreadAskproxy;labels excludecommission_swap_gap_slippage;nativeactualNetRretainsoriginalaccounting',
        limitations=['accepted fills only;unfilled or otherwise skipped candidates unavailable',
            'historical cohorts previously examined;not untouched prospective OOS',
            '2020 generatedticks;2023/24EX5identityandtickqualityunverified',
            'source-calendar coverage includesweekends;trade_dayscountsentrydaysonly',
            'static removal attribution doesnotreconstructcapitalornewentryfeedback',
            'actualvs1Rcrosswalkdoesnotidentifyanexitmechanism;pathlabelsignoresnativeexit'],
        no_mt5_launch=True, no_ea_changes=True)
    (OUT / 'statistics.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(pd.DataFrame(groups).loc[lambda f: f.category.isin(['inside', 'noninside_available', 'unavailable'])]
          [['year', 'category', 'n', 'wins', 'losses', 'mean_r', 'sum_r']].to_string(index=False))
    print(atr[['year', 'removed_n', 'removed_wins', 'removed_losses', 'removed_net_r', 'retained_mean_r', 'mean_r_change']].to_string(index=False))


if __name__ == '__main__':
    main()
