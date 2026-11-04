"""Entry-known H1/H4 line hypotheses against full fixed 1R path labels.

Offline accepted-fill study: no partial exits, native realised PnL, or tester
execution enters the outcome.  The discovery command freezes at most one
2020 definition before the validation command joins 2023/2024 outcomes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/backtest/analysis/wave33_htf_wave1_rr1_20261028"
PATHS = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/paths"
FEATURES = [f"{tf}_{name}" for tf in ["h1", "h4"] for name in [
    "obstacle_within_1r", "obstacle_near_w1_peak", "external_obstacle",
    "breakout_held_3", "favorable_then_adverse", "breakout_retest_candidate"]]
YEARS = [2020, 2023, 2024, 2025]
STATUSES = ["CONFIRMED_WIN", "CONFIRMED_LOSS", "TIMEOUT", "AMBIGUOUS", "CENSORED"]
MODELS = ["LONG_BID_OHLC", "SHORT_FIXED_ENTRY_SPREAD_PROXY"]
BOOTSTRAPS = 2000
SEED = 20261028


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def dump(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def clean(value):
    """Strict JSON without nonstandard NaN values."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def wilson(k: int, n: int):
    if not n:
        return math.nan, math.nan
    z = 1.959963984540054
    p, denominator = k / n, 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return center - radius, center + radius


def nullable_flag(series: pd.Series) -> pd.Series:
    values = series.astype(str).str.strip().str.lower()
    allowed = {"true", "false", "1", "0", "1.0", "0.0", "", "nan", "none", "<na>"}
    assert set(values) <= allowed, (series.name, sorted(set(values) - allowed))
    result = pd.Series(pd.NA, index=series.index, dtype="boolean")
    result.loc[values.isin(["true", "1", "1.0"])] = True
    result.loc[values.isin(["false", "0", "0.0"])] = False
    return result


def features():
    frame = pd.read_csv(OUT / "entry_features.csv", keep_default_na=False)
    assert len(frame) == 1127 and frame.sample_id.is_unique
    assert all(name in frame for name in FEATURES)
    for name in FEATURES:
        frame[name] = nullable_flag(frame[name])
    return frame


def labels_for_year(year: int):
    labels = pd.read_csv(PATHS / "barrier_labels.csv", keep_default_na=False)
    labels = labels.loc[labels.rr.eq(1) & labels.price_model.isin(MODELS)
                        & labels.fill_at.str[:4].eq(str(year))].copy()
    assert labels.sample_id.is_unique and set(labels.status) <= set(STATUSES)
    labels["year"] = year
    labels["entry_day"] = labels.fill_at.str[:10].str.replace(".", "-", regex=False)
    labels["source_role"] = {2020: "2020_discovery_only", 2023: "2023_temporal_replication_previously_seen_data",
                            2024: "2024_temporal_replication_previously_seen_data",
                            2025: "2025_reused_descriptive_only"}[year]
    # Drop native-exit labels: they cannot accidentally become target variables.
    return labels.drop(columns=["actual_net_r", "actual_winner", "actual_exit_at"])


def joined_year(frame, year):
    labels = labels_for_year(year)
    columns = ["sample_id"] + [name for name in frame if name != "sample_id" and name not in labels]
    joined = labels.merge(frame[columns], on="sample_id", validate="one_to_one")
    assert len(joined) == len(labels)
    return joined


def result_summary(frame):
    n = len(frame)
    counts = frame.status.value_counts()
    win, loss, timeout, ambiguous, censored = [int(counts.get(s, 0)) for s in STATUSES]
    assert sum([win, loss, timeout, ambiguous, censored]) == n
    maybe_tp = frame.status.isin(["AMBIGUOUS", "CENSORED"]) & frame.possible_results.str.contains("TP|UNKNOWN", regex=True)
    upper_n = win + int(maybe_tp.sum())
    decisive = win + loss
    ci = wilson(win, decisive)
    lower = win / n if n else math.nan
    upper = upper_n / n if n else math.nan
    # No invented binary payoff for timeouts.  With fixed barriers and no
    # timeout the unknown cases may be either +/-1, giving an interval only.
    low_r = 2 * lower - 1 if n and not timeout else math.nan
    high_r = 2 * upper - 1 if n and not timeout else math.nan
    return dict(n=n, confirmed_win=win, confirmed_loss=loss, timeout=timeout,
                ambiguous=ambiguous, censored=censored, possible_tp_unknown_n=upper_n - win,
                decisive_n=decisive, tp_rate_lower_all=lower, tp_rate_upper_all=upper,
                tp_rate_confirmed_only=win / decisive if decisive else math.nan,
                confirmed_only_wilson_low=ci[0], confirmed_only_wilson_high=ci[1],
                expanded_wilson_identification_low=wilson(win, n)[0],
                expanded_wilson_identification_high=wilson(upper_n, n)[1],
                ideal_full_rr1_mean_r_lower_if_no_timeout=low_r,
                ideal_full_rr1_mean_r_upper_if_no_timeout=high_r,
                entry_day_clusters=frame.entry_day.nunique(),
                payoff_model="ideal_fixed_full_1R;spread_proxy_in_price;no_partial_no_trail_no_opposite_exit;24h",
                cost_model="commission_swap_gap_slippage_not_observed")


def holm(values):
    """Twelve planned hypotheses remain the family, even for sparse cells."""
    adjusted = np.full(len(values), np.nan)
    valid = [(i, p) for i, p in enumerate(values) if np.isfinite(p)]
    running = 0.0
    for rank, (index, p) in enumerate(sorted(valid, key=lambda item: item[1])):
        running = max(running, min(1.0, (len(FEATURES) - rank) * p))
        adjusted[index] = running
    return adjusted


def day_cluster_bounds(frame, feature, rng):
    known = frame.loc[frame[feature].notna()].copy()
    if not len(known):
        return dict(day_cluster_bootstrap_low=math.nan, day_cluster_bootstrap_high=math.nan,
                    day_cluster_bootstrap_valid=0, day_cluster_n=0)
    day, levels = pd.factorize(known.entry_day, sort=True)
    x = known[feature].astype(bool).to_numpy()
    win = known.status.eq("CONFIRMED_WIN").to_numpy()
    maybe = (known.status.isin(["AMBIGUOUS", "CENSORED"])
             & known.possible_results.str.contains("TP|UNKNOWN", regex=True)).to_numpy()
    ncluster = len(levels)
    totals = np.zeros((ncluster, 6))
    np.add.at(totals, day, np.column_stack([x, ~x, x & win, (~x) & win, x & maybe, (~x) & maybe]))
    if ncluster < 2:
        return dict(day_cluster_bootstrap_low=math.nan, day_cluster_bootstrap_high=math.nan,
                    day_cluster_bootstrap_valid=0, day_cluster_n=ncluster)
    draws = rng.integers(0, ncluster, size=(BOOTSTRAPS, ncluster))
    sums = totals[draws].sum(axis=1)
    good = (sums[:, 0] > 0) & (sums[:, 1] > 0)
    sums = sums[good]
    if not len(sums):
        return dict(day_cluster_bootstrap_low=math.nan, day_cluster_bootstrap_high=math.nan,
                    day_cluster_bootstrap_valid=0, day_cluster_n=ncluster)
    low = sums[:, 2] / sums[:, 0] - (sums[:, 3] + sums[:, 5]) / sums[:, 1]
    high = (sums[:, 2] + sums[:, 4]) / sums[:, 0] - sums[:, 3] / sums[:, 1]
    return dict(day_cluster_bootstrap_low=float(np.quantile(low, .025)),
                day_cluster_bootstrap_high=float(np.quantile(high, .975)),
                day_cluster_bootstrap_valid=len(sums), day_cluster_n=ncluster)


def summarize_year(frame, rng):
    year = int(frame.year.iloc[0])
    groups, inference = [], []
    for feature in FEATURES:
        parts = {"TRUE": frame.loc[frame[feature].eq(True).fillna(False)],
                 "FALSE": frame.loc[frame[feature].eq(False).fillna(False)],
                 "UNKNOWN": frame.loc[frame[feature].isna()]}
        assert sum(len(part) for part in parts.values()) == len(frame)
        summaries = {value: result_summary(part) for value, part in parts.items()}
        for value, summary in summaries.items():
            groups.append(dict(year=year, feature=feature, tf=feature[:2].upper(), value=value,
                               source_role=frame.source_role.iloc[0], **summary))
        a, b = summaries["TRUE"], summaries["FALSE"]
        table = [[a["confirmed_win"], a["confirmed_loss"]], [b["confirmed_win"], b["confirmed_loss"]]]
        fisher = float(fisher_exact(table).pvalue) if a["decisive_n"] and b["decisive_n"] else math.nan
        inference.append(dict(year=year, feature=feature, true_n=a["n"], false_n=b["n"],
            unknown_n=summaries["UNKNOWN"]["n"], true_confirmed_tp_n=a["confirmed_win"],
            false_confirmed_tp_n=b["confirmed_win"], true_lower_all=a["tp_rate_lower_all"],
            true_upper_all=a["tp_rate_upper_all"], false_lower_all=b["tp_rate_lower_all"],
            false_upper_all=b["tp_rate_upper_all"],
            difference_identification_lower=a["tp_rate_lower_all"] - b["tp_rate_upper_all"],
            difference_identification_upper=a["tp_rate_upper_all"] - b["tp_rate_lower_all"],
            fisher_confirmed_only_p_two_sided=fisher,
            fisher_population="confirmed_W_or_L_only;unknowns_not_binary;selection_bias_possible",
            **day_cluster_bounds(frame, feature, rng)))
    adjusted = holm([item["fisher_confirmed_only_p_two_sided"] for item in inference])
    for item, p in zip(inference, adjusted):
        item["fisher_holm12_p"] = float(p)
        item["p_value_role"] = "discovery_12_hypotheses" if year == 2020 else "descriptive_replication_12_hypotheses"
    return groups, inference


def discovery():
    OUT.mkdir(parents=True, exist_ok=True)
    frame = features()
    year = joined_year(frame, 2020)
    groups, inference = summarize_year(year, np.random.default_rng(SEED))
    eligible = []
    records = []
    for feature in FEATURES:
        true = next(g for g in groups if g["feature"] == feature and g["value"] == "TRUE")
        false = next(g for g in groups if g["feature"] == feature and g["value"] == "FALSE")
        qualifies = true["n"] >= 30 and false["n"] >= 30 and true["tp_rate_lower_all"] > .515
        record = dict(feature=feature, true_n=true["n"], false_n=false["n"],
            true_confirmed_win=true["confirmed_win"], true_censored=true["censored"],
            true_tp_rate_lower_all=true["tp_rate_lower_all"],
            true_tp_rate_upper_all=true["tp_rate_upper_all"],
            worst_case_ideal_mean_r_after_003=true["ideal_full_rr1_mean_r_lower_if_no_timeout"] - .03,
            eligible=bool(qualifies))
        records.append(record)
        if qualifies:
            eligible.append(record)
    ranked = sorted(eligible, key=lambda item: (-item["worst_case_ideal_mean_r_after_003"], item["feature"]))
    nominee = ranked[0]["feature"] if ranked else None
    stable = dict(protocol="2020_discovery_then_frozen_nomination_before_2023_2024_feature_outcomes",
        primary_features=FEATURES, fixed_thresholds="12 flags defined in protocol;no_cutoff_scan",
        ranking="TRUE n>=30;FALSE n>=30;TRUE confirmedTP/all>.515;rank worstcaseideal_R_minus.03;lexicaltie;atmostone",
        nominated_feature=nominee, all_2020_records=records,
        input_hashes={str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in
            [OUT / "entry_features.csv", PATHS / "barrier_labels.csv", PATHS / "metadata.csv", Path(__file__)]},
        validation_gate="2023 AND2024 nTRUE>=30,nFALSE>=30;TRUE lowerall>.515;TRUEminusFALSE identification lower>0",
        not_untouched_oos="all source years examined in prior projects;frozen temporal replication only")
    path = OUT / "selection_2020.json"
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        assert previous["selection"] == clean(stable), "Frozen selection differs: do not silently overwrite"
    else:
        dump(path, dict(frozen_utc=datetime.now(timezone.utc).isoformat(), selection=clean(stable)))
    pd.DataFrame(groups).to_csv(OUT / "discovery_2020_feature_groups.csv", index=False)
    pd.DataFrame(inference).to_csv(OUT / "discovery_2020_inference.csv", index=False)
    print(json.dumps(dict(phase="DISCOVERY_FROZEN", selection_sha256=digest(path),
                          nominated_feature=nominee, candidates=clean(records)), ensure_ascii=False, indent=2))


def auxiliary_line_groups(combined):
    path = OUT / "line_features.csv"
    if not path.exists():
        return pd.DataFrame()
    lines = pd.read_csv(path, keep_default_na=False)
    family = next((name for name in ["line_family", "family", "kind"] if name in lines), None)
    tf = next((name for name in ["tf", "timeframe", "source_tf"] if name in lines), None)
    if family is None or tf is None:
        raise AssertionError(f"Auxiliary line schema unknown: {list(lines.columns)}")
    # One original trade vote per timeframe/family. Source lines can overlap
    # across families; the resulting cells are not independent samples.
    base_flags = [feature.removeprefix("h1_") for feature in FEATURES[:6]]
    assert all(name in lines for name in base_flags), list(lines)
    for name in base_flags:
        lines[name] = nullable_flag(lines[name])
    # Presence by source family remains meaningful for aliased geometries,
    # but a sample still has only one vote inside each family/condition cell.
    # Any eligible TRUE line makes the family TRUE. All known FALSE makes
    # FALSE; otherwise missing evidence leaves the family UNKNOWN.
    records = []
    for keys, part in lines.groupby(["sample_id", tf, family], sort=True):
        sample_id, source_tf, source_family = keys
        record = dict(sample_id=sample_id, source_tf=source_tf, line_family=source_family)
        for name in base_flags:
            value = part[name]
            record[name] = True if value.eq(True).fillna(False).any() else (pd.NA if value.isna().any() else False)
        records.append(record)
    distinct = pd.DataFrame(records)
    joined = distinct.merge(combined, on="sample_id", validate="many_to_one", suffixes=("_line", ""))
    rows = []
    for keys, part in joined.groupby(["year", "source_tf", "line_family"], sort=True):
        yr, source_tf, source_family = keys
        assert part.sample_id.is_unique
        common = dict(year=int(yr), tf=source_tf, family=source_family,
                      role="auxiliary_family;anyline_condition;overlappingtradegroups;no_promotion_no_p_value")
        rows.append(dict(**common, condition="PRESENT", value="ALL", **result_summary(part)))
        for name in base_flags:
            series = part[name]
            for value, mask in [("TRUE", series.eq(True).fillna(False)),
                                ("FALSE", series.eq(False).fillna(False)), ("UNKNOWN", series.isna())]:
                rows.append(dict(**common, condition=name, value=value, **result_summary(part.loc[mask])))
    return pd.DataFrame(rows)


def validation():
    selection_path = OUT / "selection_2020.json"
    assert selection_path.exists(), "Run discovery, inspect frozen selection/hash, then run validation"
    frozen = json.loads(selection_path.read_text(encoding="utf-8"))
    selection = frozen["selection"]
    expected = selection["input_hashes"]
    for rel, sha in expected.items():
        assert digest(ROOT / rel) == sha, (rel, "changed since discovery")
    frame = features()
    # This is the first join of 2023/2024 feature values with path outcomes.
    joined = [joined_year(frame, year) for year in YEARS]
    combined = pd.concat(joined, ignore_index=True)
    assert len(combined) == 1127 and combined.sample_id.is_unique
    groups, inference, year_rows = [], [], []
    rng = np.random.default_rng(SEED)
    for part in joined:
        g, i = summarize_year(part, rng)
        groups += g
        inference += i
        year_rows.append(dict(year=int(part.year.iloc[0]), source_role=part.source_role.iloc[0],
                              quote_models="|".join(sorted(part.price_model.unique())), **result_summary(part)))
    group_frame = pd.DataFrame(groups)
    infer_frame = pd.DataFrame(inference)
    costs = []
    for row in year_rows + groups:
        for cost in [0, .03, .05]:
            costs.append(dict(year=row["year"], feature=row.get("feature", "ALL"), value=row.get("value", "ALL"),
                n=row["n"], cost_r_scenario=cost, rr1_breakeven_tp_probability=(1 + cost) / 2,
                ideal_full_rr1_mean_r_lower=row["ideal_full_rr1_mean_r_lower_if_no_timeout"] - cost,
                ideal_full_rr1_mean_r_upper=row["ideal_full_rr1_mean_r_upper_if_no_timeout"] - cost,
                assumption="hypothetical_flat_cost_R;not_estimated_actual_fees;spread_proxy_already_in_barrier_price"))
    nominee = selection["nominated_feature"]
    checks = []
    if nominee:
        for yr in [2023, 2024]:
            row = next(r for r in inference if r["year"] == yr and r["feature"] == nominee)
            gate = row["true_n"] >= 30 and row["false_n"] >= 30 and row["true_lower_all"] > .515 and row["difference_identification_lower"] > 0
            checks.append(dict(year=yr, feature=nominee, pass_gate=bool(gate),
                true_n=row["true_n"], false_n=row["false_n"], true_tp_lower_all=row["true_lower_all"],
                difference_identification_lower=row["difference_identification_lower"]))
    passed = bool(nominee and checks and all(check["pass_gate"] for check in checks))
    group_frame.to_csv(OUT / "feature_groups.csv", index=False)
    pd.DataFrame(year_rows).to_csv(OUT / "year_summary.csv", index=False)
    infer_frame.to_csv(OUT / "inference.csv", index=False)
    pd.DataFrame(costs).to_csv(OUT / "cost_sensitivity.csv", index=False)
    auxiliary_line_groups(combined).to_csv(OUT / "line_family_groups.csv", index=False)
    combined.to_csv(OUT / "feature_outcomes.csv", index=False)
    result = dict(status="COMPLETE_OFFLINE_DIAGNOSTIC", selection_sha256=digest(selection_path),
        frozen_utc=frozen["frozen_utc"], nominated_feature=nominee,
        nominated_temporal_replication_pass=passed, validation_checks=checks,
        decision="NO_PROMOTION" if not passed else "RESEARCH_CANDIDATE_ONLY_NOT_EA_PROMOTION",
        primary_features=FEATURES, n_entries=len(combined), year_counts=combined.year.value_counts().sort_index().to_dict(),
        outcomes=combined.status.value_counts().to_dict(),
        payoff="FULL_FIXED1R_NO_PARTIAL_NO_TRAIL_NO_OPPOSITE_EXIT_24H_MAX;after_native_exit_path_retained",
        primary_quotes="long_bid_OHLC;short_fixed_entry_spread_Ask_proxy;not_native_tick_execution",
        inference="all-candidate identification intervals;separate confirmed-only Wilson/Fisher;Holm12;daycluster_outerbootstrap2000",
        unknown_policy="CENSORED/AMBIGUOUS kept in all denominators;TP-possible unknowns only added upper;timeouts never_binary",
        validation_role="temporal_replication_on_previously_examined_years;2025_reused_descriptive_only",
        costs="0/.03/.05R hypothetical scenarios;not measuredfees;constantentryspread alreadyinprice",
        limitations=["accepted fills only;not all original candidates;selection by original EA entry/position policy",
                     "2020 generated ticks;2023/24 EX5 identity and real tick quality unverified",
                     "closed-bar OHLC cannot establish withinminute ordering;gaps cause censored labels",
                     "M1 aggregate native H1/H4 partial-bar availability and source-clock limits remain",
                     "no native replay;execution friction/partialvolumes/native gap fills unmodelled",
                     "line/source event grouping is association not cause;thresholds were not retuned"],
        no_mt5_launch=True, no_ea_change=True,
        input_hashes={**expected, str(selection_path.relative_to(ROOT)).replace("\\", "/"): digest(selection_path)})
    dump(OUT / "validation.json", clean(result))
    print(json.dumps(clean(result), ensure_ascii=False, indent=2))
    print(group_frame.loc[group_frame.value.eq("TRUE"), ["year", "feature", "n", "confirmed_win", "confirmed_loss", "censored", "tp_rate_lower_all", "tp_rate_upper_all"]].to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["discovery", "validation"])
    args = parser.parse_args()
    discovery() if args.phase == "discovery" else validation()
