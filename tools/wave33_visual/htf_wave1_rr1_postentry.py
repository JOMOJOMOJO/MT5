"""Descriptive post-fill interactions with entry-frozen H1/H4 obstacles.

Full fixed 1R labels only. This is a retrospective path description, never an
entry-eligible feature, exit proposal, native execution simulation, or filter.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from htf_wave1_relation_features import fingerprint, load_m1, source_paths

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "reports/backtest/analysis/wave33_htf_wave1_rr1_20261028"
OUT = STUDY / "postentry"
PATHS = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/paths"
MODELS = ["LONG_BID_OHLC", "SHORT_FIXED_ENTRY_SPREAD_PROXY"]
FLAGS = ["favorable_close_cross", "favorable_then_later_adverse_cross",
         "contact_then_later_entry_side_close", "favorable_cross_without_recross_to_last_observable",
         "terminal_overlap_unknown"]


def timestamp(value):
    return int(pd.Timestamp(value).timestamp())


def stamp(value):
    return pd.Timestamp(int(value), unit="s").strftime("%Y.%m.%d %H:%M:%S")


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def line_value(line, epoch):
    first, second = timestamp(line.a_at), timestamp(line.b_at)
    p1, p2 = float(line.geometry1_price), float(line.geometry2_price)
    return p1 if first == second else p1 + (p2 - p1) * (epoch - first) / (second - first)


def overlap(line, bar):
    a, b = line_value(line, int(bar.t)), line_value(line, int(bar.closed))
    return float(bar.low) <= max(a, b) and float(bar.high) >= min(a, b)


def state(observed, coverage_complete):
    # Presence in the observed prefix remains a fact when later coverage is
    # censored. Absence becomes UNKNOWN if the prefix cannot be fully checked.
    return "TRUE" if observed else ("FALSE" if coverage_complete else "UNKNOWN")


def interaction(line, trade, label, frame):
    direction = 1 if line.direction == "LONG" else -1
    risk = float(line.planned_risk)
    fill_msc = int(trade.fill_msc)
    fill = fill_msc / 1000
    terminal = timestamp(label.terminal_observed_bar)
    # First bar whose entire range follows the accepted fill. The entry-
    # containing partial minute is never itself a cross/contact test.
    first_full = ((fill_msc + 59999) // 60000) * 60
    assert terminal >= fill_msc // 60000 * 60
    assert timestamp(line.line_available_at) <= timestamp(line.order_at) <= fill
    expected_times = list(range(first_full, terminal, 60))
    positions = frame.index.get_indexer(expected_times)
    observed = []
    missing, late, incomplete_previous = [], [], []
    favorable, adverse, contact, returns = [], [], [], []
    for opened, index in zip(expected_times, positions):
        if index < 0:
            missing.append(opened)
            continue
        bar = frame.iloc[index]
        assert int(bar.t) == opened and int(bar.closed) <= terminal
        if int(bar.known) > terminal:
            late.append(opened)
            continue
        # Previous M1 close may be the excluded entry-minute close; it is a
        # baseline only, available before the tested full bar closes. Actual
        # fill Ask/Bid is never the previous close used to manufacture a cross.
        previous_index = frame.index.get_indexer([opened - 60])[0]
        previous = frame.iloc[previous_index] if previous_index >= 0 else None
        previous_ok = previous is not None and int(previous.closed) == opened and int(previous.known) <= terminal
        close = float(bar.close)
        at = int(bar.closed)
        level = line_value(line, at)
        side = direction * (close - level) / risk
        item = dict(bar_time=stamp(opened), closed_at=stamp(at), known_at=stamp(int(bar.known)),
                    open=float(bar.open), high=float(bar.high), low=float(bar.low), close=close,
                    line_at_open=line_value(line, opened), line_at_close=level, side_r=side,
                    full_postfill_bar=True, previous_close_available=bool(previous_ok))
        if previous_ok:
            previous_price = float(previous.close)
            previous_level = line_value(line, opened)
            old_side = direction * (previous_price - previous_level) / risk
            price_change = direction * (close - previous_price) / risk
            line_change = direction * (level - previous_level) / risk
            item.update(previous_close=previous_price, previous_line=previous_level,
                        previous_side_r=old_side, price_change_trade_r=price_change,
                        line_change_trade_r=line_change,
                        relative_side_change_r=price_change - line_change,
                        previous_was_entry_partial_bar=bool(int(previous.t) < fill < int(previous.closed)))
            assert abs((side - old_side) - (price_change - line_change)) < 1e-8
            if old_side <= 0 < side:
                event = dict(item, line_motion_dominated=bool(-line_change > max(price_change, 0)))
                favorable.append(event)
            elif old_side >= 0 > side:
                event = dict(item, line_motion_dominated=bool(line_change > max(-price_change, 0)))
                adverse.append(event)
        else:
            incomplete_previous.append(opened)
        if overlap(line, bar):
            contact.append(dict(item, envelope_candidate_only=True))
        # A later close is required: contact and close-back inside the SAME
        # candle cannot prove either ordering or a reaction to this line.
        prior_contact = [value for value in contact if timestamp(value["closed_at"]) < at]
        if side < 0 and prior_contact:
            returns.append(dict(item, first_prior_contact_at=prior_contact[0]["closed_at"]))
        observed.append(item)

    window_complete = bool(expected_times and not missing and not late and not incomplete_previous)
    outcome_censored = label.status in ["CENSORED", "AMBIGUOUS", "TIMEOUT"]
    coverage_complete = window_complete and not outcome_censored
    after_favorable_adverse = [a for a in adverse if any(timestamp(f["closed_at"]) < timestamp(a["closed_at"]) for f in favorable)]
    last_side = observed[-1]["side_r"] if observed else None
    held = bool(favorable and not after_favorable_adverse and last_side is not None and last_side > 0)

    terminal_index = frame.index.get_indexer([terminal])[0]
    terminal_bar = frame.iloc[terminal_index] if terminal_index >= 0 else None
    terminal_envelope = bool(overlap(line, terminal_bar)) if terminal_bar is not None else None
    terminal_only = bool(terminal_envelope and not contact) if terminal_bar is not None else None
    partial_open = fill_msc // 60000 * 60
    partial_index = frame.index.get_indexer([partial_open])[0]
    partial = frame.iloc[partial_index] if partial_index >= 0 and partial_open < fill else None

    record = line._asdict()
    record.update(fill_at=str(trade.fill_at), fill_msc=fill_msc,
        fill_timestamp_precision=str(trade.fill_timestamp_precision), actual_entry=float(trade.entry_price),
        actual_initial_sl=float(trade.initial_sl), actual_risk=float(trade.risk_price),
        price_model=str(label.price_model), rr1_status=str(label.status),
        possible_results=str(label.possible_results), rr1_target=float(label.target_price),
        deadline=str(label.deadline), terminal_observed_bar=str(label.terminal_observed_bar),
        terminal_cutoff_at=stamp(terminal), outcome_censor_reason=str(label.ambiguity_or_censor_reasons),
        first_full_postfill_bar_at=stamp(first_full), expected_full_bars=len(expected_times),
        observed_full_bars=len(observed), missing_full_bars=len(missing), late_known_full_bars=len(late),
        missing_previous_close_tests=len(incomplete_previous),
        last_observable_close_at=observed[-1]["closed_at"] if observed else "",
        max_observed_known_at=max((value["known_at"] for value in observed), default=""),
        path_window_complete=window_complete, outcome_censored=outcome_censored,
        coverage_complete_for_absence=coverage_complete,
        coverage_status=("NO_FULL_PRETERMINAL_BAR" if not expected_times else
                         "M1_OBSERVATION_GAP_OR_LATE_KNOWN" if not window_complete else
                         "CENSORED_OUTCOME_PREFIX_ONLY" if outcome_censored else
                         "COMPLETE_TO_PRETERMINAL_CUTOFF"),
        entry_partial_range_excluded=bool(partial is not None),
        entry_partial_envelope_overlap_excluded=bool(overlap(line, partial)) if partial is not None else "",
        terminal_bar_available=bool(terminal_bar is not None),
        terminal_bar_envelope_overlap_candidate=terminal_envelope if terminal_envelope is not None else "",
        terminal_bar_excluded_from_events=True,
        favorable_close_cross_observed=bool(favorable),
        favorable_close_cross_state=state(bool(favorable), coverage_complete),
        favorable_then_later_adverse_cross_observed=bool(after_favorable_adverse),
        favorable_then_later_adverse_cross_state=state(bool(after_favorable_adverse), coverage_complete),
        contact_then_later_entry_side_close_observed=bool(returns),
        contact_then_later_entry_side_close_state=state(bool(returns), coverage_complete),
        favorable_cross_without_recross_to_last_observable_observed=held,
        favorable_cross_without_recross_to_last_observable_state=state(held, coverage_complete),
        terminal_overlap_unknown_observed=terminal_only if terminal_only is not None else "",
        terminal_overlap_unknown_state="UNKNOWN" if terminal_only is None else ("TRUE" if terminal_only else "FALSE"),
        favorable_cross_n=len(favorable), adverse_cross_n=len(adverse),
        later_adverse_after_favorable_n=len(after_favorable_adverse), contact_candidate_n=len(contact),
        later_entry_side_close_after_contact_n=len(returns),
        favorable_line_motion_dominated_n=sum(event["line_motion_dominated"] for event in favorable),
        adverse_line_motion_dominated_n=sum(event["line_motion_dominated"] for event in adverse),
        first_favorable_cross_at=favorable[0]["closed_at"] if favorable else "",
        first_later_adverse_cross_at=after_favorable_adverse[0]["closed_at"] if after_favorable_adverse else "",
        first_contact_candidate_at=contact[0]["closed_at"] if contact else "",
        first_later_entry_side_close_at=returns[0]["closed_at"] if returns else "",
        last_relative_side_r=last_side if last_side is not None else "",
        favorable_crosses_json=json_text(favorable), adverse_crosses_json=json_text(adverse),
        contact_candidates_json=json_text(contact), later_entry_side_closes_json=json_text(returns),
        missing_open_times_json=json_text([stamp(value) for value in missing]),
        late_known_open_times_json=json_text([stamp(value) for value in late]),
        interpretation="POSTENTRY_DESCRIPTIVE_PREFIX_ONLY;NOT_ENTRY_INFORMATION;NOT_TICK_TOUCH_OR_CAUSAL_REACTION")
    return record


def summary(frame):
    rows = []
    for (year, tf), part in frame.groupby(["year", "source_tf"], sort=True):
        groups = [("ALL_ELIGIBLE_ORDER_OBSTACLES", "ALL", part)]
        for flag in FLAGS:
            for value in ["TRUE", "FALSE", "UNKNOWN"]:
                groups.append((flag, value, part.loc[part[flag + "_state"].eq(value)]))
        for value, subset in part.groupby("coverage_status", sort=True):
            groups.append(("COVERAGE", value, subset))
        for name, value, group in groups:
            assert group.sample_id.is_unique
            counts = group.rr1_status.value_counts()
            n, win, loss = len(group), int(counts.get("CONFIRMED_WIN", 0)), int(counts.get("CONFIRMED_LOSS", 0))
            censored = int(counts.get("CENSORED", 0))
            ambiguous, timeout = int(counts.get("AMBIGUOUS", 0)), int(counts.get("TIMEOUT", 0))
            possible_tp = int((group.rr1_status.isin(["CENSORED", "AMBIGUOUS"])
                              & group.possible_results.str.contains("TP|UNKNOWN", regex=True)).sum())
            rows.append(dict(year=int(year), source_tf=tf, interaction=name, value=value,
                n=n, confirmed_tp=win, confirmed_sl=loss, outcome_censored=censored,
                outcome_ambiguous=ambiguous, timeout=timeout,
                tp_rate_lower_all=win / n if n else math.nan,
                tp_rate_upper_all=(win + possible_tp) / n if n else math.nan,
                tp_rate_confirmed_only=win / (win + loss) if win + loss else math.nan,
                favorable_line_motion_dominated_n=int(group.favorable_line_motion_dominated_n.sum()),
                terminal_only_overlap_unknown_n=int(group.terminal_overlap_unknown_state.eq("TRUE").sum()),
                no_full_preterminal_bar_n=int(group.coverage_status.eq("NO_FULL_PRETERMINAL_BAR").sum()),
                role="POSTENTRY_ASSOCIATION_ONLY;NO_ENTRY_FILTER_OR_STRATEGY_PERFORMANCE;NO_P_VALUE"))
    return pd.DataFrame(rows)


def focused_checks():
    from types import SimpleNamespace
    line = SimpleNamespace(a_at="2020.01.01 00:00:00", b_at="2020.01.01 01:00:00",
                           geometry1_price=100.0, geometry2_price=101.0)
    assert abs(line_value(line, timestamp("2020-01-01 00:30:00")) - 100.5) < 1e-12
    horizontal = SimpleNamespace(a_at=line.a_at, b_at=line.a_at, geometry1_price=100.0, geometry2_price=100.0)
    assert line_value(horizontal, timestamp("2020-01-01 05:00:00")) == 100
    assert state(False, False) == "UNKNOWN" and state(True, False) == "TRUE"
    assert state(False, True) == "FALSE"
    return 4


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    definitions = dict(method="ORDER_FROZEN_NEAREST_AHEAD_LINE_POSTENTRY_FULL_M1_PREFIX",
        selection="Per accepted trade and H1/H4: unique geometry, is_nearest_ahead, 0<planned_ORDER_distance_R<=1. No later line refresh or alias vote.",
        outcome="Existing PRIMARY fixed FULL1R labels: LONG_BID_OHLC or SHORT_FIXED_ENTRY_SPREAD_PROXY; no native realised PnL, partial, trail, opposite exit; path retained up to24h.",
        observation="Only full M1 bars opening>=actual fill and closing/known_at<=fixed1R terminal minute OPEN. Terminal minute never supplies a crossing/contact/reaction event.",
        entry_partial="Entry-containing partial minute cannot be a tested cross/contact bar. Its later available close may only baseline the next full M1. Actual fill Ask/Bid is not used as previous cross close.",
        crossing="Direction-normalized previous/current Bid close minus frozen moving-line value at respective close times. Previous<=0,current>0 favorable; previous>=0,current<0 adverse.",
        gap_policy="No crossing across missing previous minute. Missing/late-known full bars and censored outcomes keep absence UNKNOWN; events observed in prefix remain recorded TRUE.",
        contact="Full-bar OHLC envelope intersects min/max frozen line value over the minute. Candidate only: no touch timing or tick order is known.",
        rejection_candidate="A contact envelope candidate followed by a STRICTLY LATER full-bar close on entry side. Same-minute range and close do not establish rejection.",
        held="At least one observed favorable full-M1 crossing, no later adverse crossing after first favorable crossing, last observable close on favorable side. Only through last observable preterminal close.",
        terminal_overlap_unknown="No preceding full-bar contact candidate, but excluded terminal minute OHLC envelope overlaps line. The terminal minute may contact after TP/SL; reaction/order unknown. Missing terminal bar yields UNKNOWN.",
        price_line_motion="Cross-side change = directional price change minus directional line change. Favorable line-motion dominated if -linechange>max(pricechange,0); adverse if linechange>max(-pricechange,0). Diagnostic only.",
        inference="Descriptive path/outcome association. Post-entry categories cannot be treated as entry-selected strategy performance, causal proof, or prospective signals. No p values or new nomination.",
        target_alignment="Entry features/line distances use ORDER planned R; fixed1R labels use accepted actual fill/originalSL. Both values retained separately.")
    (OUT / "definitions.json").write_text(json.dumps(definitions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sources = source_paths()
    files = [STUDY / "entry_features.csv", STUDY / "line_features.csv", STUDY / "selection_2020.json",
             STUDY / "validation.json", PATHS / "metadata.csv", PATHS / "barrier_labels.csv",
             Path(__file__), ROOT / "tools/wave33_visual/htf_wave1_relation_features.py",
             *[value["lower_bars"] for value in sources.values()]]
    before = {path.relative_to(ROOT).as_posix(): fingerprint(path) for path in files}
    lines = pd.read_csv(STUDY / "line_features.csv", keep_default_na=False)
    chosen = lines.loc[lines.unique_geometry.astype(str).str.lower().eq("true")
        & lines.is_nearest_ahead.astype(str).str.lower().eq("true")
        & lines.distance_r.gt(0) & lines.distance_r.le(1)].copy()
    assert not chosen.duplicated(["sample_id", "source_tf"]).any()
    features = pd.read_csv(STUDY / "entry_features.csv", keep_default_na=False)
    for tf, prefix in [("PERIOD_H1", "h1"), ("PERIOD_H4", "h4")]:
        expected_ids = set(features.loc[features[prefix + "_obstacle_within_1r"].astype(str).str.lower().eq("true"), "sample_id"])
        assert set(chosen.loc[chosen.source_tf.eq(tf), "sample_id"]) == expected_ids
    meta = pd.read_csv(PATHS / "metadata.csv", keep_default_na=False).set_index("sample_id", drop=False)
    labels = pd.read_csv(PATHS / "barrier_labels.csv", keep_default_na=False)
    labels = labels.loc[labels.rr.eq(1) & labels.price_model.isin(MODELS)].set_index("sample_id", drop=False)
    assert labels.index.is_unique and meta.index.is_unique
    records, source_coverage = [], []
    for source_id, paths in sources.items():
        subset = chosen.loc[chosen.run.eq(source_id)] if source_id.startswith("native_") else chosen.loc[chosen.cohort.eq(source_id)]
        frame = load_m1(paths["lower_bars"]).set_index("t", drop=False)
        source_coverage.append(dict(source_id=source_id, source_m1_rows=len(frame), selected_trade_tf_lines=len(subset)))
        for line in subset.itertuples(index=False):
            records.append(interaction(line, meta.loc[line.sample_id], labels.loc[line.sample_id], frame))
    output = pd.DataFrame(records)
    assert len(output) == len(chosen) and not output.duplicated(["sample_id", "source_tf"]).any()
    output.to_csv(OUT / "line_interactions.csv", index=False)
    summary(output).to_csv(OUT / "summary.csv", index=False)
    after = {path.relative_to(ROOT).as_posix(): fingerprint(path) for path in files}
    assert before == after, "Source or frozen primary files changed during post-entry diagnostic"
    assert output.terminal_bar_excluded_from_events.all()
    audit = dict(status="PASS_OFFLINE_DESCRIPTIVE", focused_checks=focused_checks(),
        n_trade_tf_lines=len(output), unique_original_trades=output.sample_id.nunique(),
        per_year_tf=output.groupby(["year", "source_tf"]).size().reset_index(name="n").to_dict("records"),
        rr1_outcomes_trade_tf=output.rr1_status.value_counts().to_dict(),
        coverage_status=output.coverage_status.value_counts().to_dict(),
        terminal_overlap_unknown_n=int(output.terminal_overlap_unknown_state.eq("TRUE").sum()),
        no_terminal_bar_events=True, no_entry_partial_bar_tests=True, no_actual_fill_cross_anchor=True,
        source_coverage=source_coverage, source_before=before, source_after=after,
        sources_unchanged=True, primary_nomination_unchanged=True,
        no_partial_outcomes=True, no_ea_changes=True, no_mt5_launch=True,
        outcome_model="FULL_FIXED1R_ORIGINAL_RISK_24H;SHORT_CONSTANT_ENTRY_SPREAD_PROXY",
        inference="retrospective_descriptive_only;not_entry_feature_or_strategy_return;no_p_value",
        limitations=["OHLC envelope cannot establish tick contact/order or causal reflection",
                     "terminal minute excluded;absence before it cannot establish no interaction in final minute",
                     "favorable side changes can result from line motion rather than price acceleration",
                     "censored/gap prefixes cannot prove full-path absence or persistence",
                     "accepted fills from differing historical EA versions;not all original candidates",
                     "no fees/swap/gap/slippage simulation;fixed entryspread shortAsk proxy",
                     "source H1/H4 primary geometry is strict complete-M1 reconstruction, native sensitivity separate"])
    (OUT / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in audit.items() if key not in ["source_before", "source_after"]}, ensure_ascii=False, indent=2))
    print(summary(output).loc[lambda frame: frame.interaction.isin(FLAGS[:4]) & frame.value.eq("TRUE"),
          ["year", "source_tf", "interaction", "n", "confirmed_tp", "confirmed_sl", "outcome_censored", "tp_rate_lower_all", "tp_rate_upper_all"]].to_string(index=False))


if __name__ == "__main__":
    main()
