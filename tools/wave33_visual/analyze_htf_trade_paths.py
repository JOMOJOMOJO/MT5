"""Fixed, descriptive native HTF geometry / actual-position outcome audit.

No terminal launch, strategy tuning, invented tick paths, or future line updates.
All files under --source are read-only; stable snapshots are preserved under --out.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import statistics

FORMAT = "%Y.%m.%d %H:%M:%S"
DIAGONALS = {"TREND_HIGH", "TREND_LOW", "CHANNEL_BASE", "CHANNEL_PARALLEL"}
TREND = {"TREND_HIGH", "TREND_LOW"}
LANDMARKS = (5, 15, 30, 60)
NEAR_R = 0.5  # frozen before examining results; no threshold search
CSV_REPAIRS = []


def stamp(value):
    return datetime.strptime(value, FORMAT) if value else None


def iso(value):
    return value.isoformat(sep=" ", timespec="milliseconds") if value else ""


def num(row, key):
    return float(row.get(key) or 0)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        header = next(reader)
        result = []
        for physical_row, cells in enumerate(reader, 2):
            if len(cells) != len(header):
                # Legacy loggers do not quote semicolons inside the free-text
                # reason/value. Preserve fixed prefix/suffix columns explicitly.
                suffix = path.stem.split("_")[-1]
                text_index = {"daytrade": 4, "partial": 3, "config": 1}.get(suffix)
                if text_index is None or len(cells) < len(header):
                    raise ValueError(f"Unexpected CSV width: {path}:{physical_row}")
                excess = len(cells)-len(header)
                CSV_REPAIRS.append(dict(file=path.name, physical_row=physical_row, expected_columns=len(header),
                    observed_columns=len(cells), merged_free_text_column=header[text_index], extra_delimiters=excess))
                cells = cells[:text_index]+[";".join(cells[text_index:text_index+excess+1])]+cells[text_index+excess+1:]
            result.append(dict(zip(header,cells)))
        return result


def save_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def capture(source, out):
    captures = {}
    frozen = out / "frozen_native"
    frozen.mkdir(parents=True, exist_ok=True)
    for suffix in ("config", "events", "raw_deals", "lower_bars", "upper_bars", "htf_structure", "htf_source_points", "partial", "daytrade"):
        src = source / f"wave33_htf_wave_snapshot_v195_{suffix}.csv"
        before = src.stat()
        data = src.read_bytes()
        after = src.stat()
        stable = before.st_size == after.st_size == len(data) and before.st_mtime_ns == after.st_mtime_ns
        if not stable:
            raise RuntimeError(f"Source changed during capture: {src}")
        digest = hashlib.sha256(data).hexdigest()
        target = frozen / src.name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Refusing to replace different frozen evidence: {target}")
        if not target.exists():
            target.write_bytes(data)
        captures[suffix] = dict(absolute_path=str(src), frozen_path=str(target), sha256=digest,
            captured_bytes=len(data), before_mtime_ns=before.st_mtime_ns, after_mtime_ns=after.st_mtime_ns,
            stable_during_capture=stable)
    return captures


def metrics(rows):
    rs = [r["net_r"] for r in rows if r.get("net_r") is not None and r.get("closed", True)]
    cash = [r["net_cash"] for r in rows if r.get("closed", True)]
    wins, losses = sum(x > 1e-9 for x in rs), sum(x < -1e-9 for x in rs)
    return dict(n=len(rows), closed_n=len(rs), wins=wins, losses=losses, flats=len(rs)-wins-losses,
        win_rate=wins/len(rs) if rs else None, net_cash=sum(cash), sum_r=sum(rs),
        mean_r=statistics.mean(rs) if rs else None, median_r=statistics.median(rs) if rs else None,
        sample_below_10=len(rs)<10, adoption_evidence=False)


def make_ledger(deals, day, events):
    groups, risk_rows, fills = defaultdict(list), {}, {}
    for row in deals:
        groups[row["position_id"]].append(row)
    for row in day:
        if row["event"] == "DAYTRADE_RISK_FROZEN":
            risk_rows[row["position_id"]] = row
    for row in events:
        if row["event_type"] == "FILL":
            fills[row["execution_position_id"]] = row
    ledger, accounting = [], []
    for position, rows in sorted(groups.items(), key=lambda pair: int(pair[0])):
        ins = [r for r in rows if r["entry"] == "DEAL_ENTRY_IN"]
        outs = [r for r in rows if r["entry"] == "DEAL_ENTRY_OUT"]
        if not ins:
            raise ValueError(f"No original entry for position {position}")
        if any(r["entry"] not in {"DEAL_ENTRY_IN", "DEAL_ENTRY_OUT"} for r in rows):
            raise ValueError("INOUT / OUT_BY require a different position reconstruction")
        initial_volume = sum(num(r, "volume") for r in ins)
        exit_volume = sum(num(r, "volume") for r in outs)
        direction = 1 if ins[0]["type"] == "DEAL_TYPE_BUY" else -1
        entry = sum(num(r,"price")*num(r,"volume") for r in ins)/initial_volume
        entry_msc = min(int(r["time_msc"]) for r in ins)
        final_msc = max((int(r["time_msc"]) for r in outs), default=entry_msc)
        frozen = risk_rows.get(position, {})
        fill = fills.get(position, {})
        risk_price, risk_cash = num(frozen,"fixed_risk_price"), num(frozen,"initial_risk_money")
        money = {key: sum((Decimal(r[key]) for r in rows), Decimal(0)) for key in ("profit","commission","swap","fee")}
        net = sum(money.values(), Decimal(0))
        closed = abs(initial_volume-exit_volume)<1e-8
        cash_per_price_lot = risk_cash/(risk_price*initial_volume) if risk_price>0 and initial_volume>0 else None
        predicted_profit = sum(direction*(num(r,"price")-entry)*num(r,"volume")*cash_per_price_lot for r in outs) if cash_per_price_lot is not None else None
        item = dict(position_id=position, setup_id=ins[0]["setup_id"], symbol=fill.get("symbol", "USDJPY"),
            direction=direction, entry_at=iso(datetime.fromtimestamp(entry_msc/1000, timezone.utc).replace(tzinfo=None)),
            exit_at=iso(datetime.fromtimestamp(final_msc/1000, timezone.utc).replace(tzinfo=None)) if closed else "",
            initial_volume=initial_volume, exit_volume=exit_volume, remaining_volume=initial_volume-exit_volume,
            entry_price=entry, original_sl=num(frozen,"original_sl"), initial_risk_price=risk_price,
            initial_risk_money=risk_cash, **{k:float(v) for k,v in money.items()}, net_cash=float(net),
            net_r=float(net)/risk_cash if risk_cash>0 else None, outcome="WIN" if net>0 else "LOSS" if net<0 else "FLAT",
            closed=closed, censored=not closed, manual=any(r["reason"] in {"DEAL_REASON_CLIENT","DEAL_REASON_MOBILE","DEAL_REASON_WEB"} for r in rows),
            exit_reasons="|".join(sorted({r["reason"] for r in outs})), n_exit_deals=len(outs), n_entry_deals=len(ins),
            month=datetime.fromtimestamp(entry_msc/1000, timezone.utc).strftime("%Y-%m"),
            frozen_entry_difference=entry-num(frozen,"entry"),
            frozen_risk_price_identity_error=abs(entry-num(frozen,"original_sl"))-risk_price,
            frozen_vs_event_risk_money_difference=risk_cash-num(fill,"execution_initial_risk_money"),
            effective_cash_per_price_per_lot=cash_per_price_lot,
            fixed_coefficient_profit_error=float(money["profit"])-predicted_profit if predicted_profit is not None else None)
        ledger.append(item)
        accounting.extend(dict(row, original_setup_id=item["setup_id"]) for row in rows)
    return ledger, accounting


def line_value(line, at):
    first, second = stamp(line["point1_at"]), stamp(line["point2_at"])
    a, b = num(line,"geometry1_price"), num(line,"geometry2_price")
    return a if first == second else a+(b-a)*(at-first).total_seconds()/(second-first).total_seconds()


def make_source_bars(bars, minutes):
    grouped = defaultdict(list)
    for row in bars:
        dt = row["_time"]
        bucket = dt.replace(hour=(dt.hour//(minutes//60))*(minutes//60), minute=0, second=0)
        grouped[bucket].append(row)
    result = []
    for start, group in sorted(grouped.items()):
        group.sort(key=lambda row:row["_time"])
        expected = [start+timedelta(minutes=5*i) for i in range(minutes//5)]
        if [r["_time"] for r in group] != expected:
            continue
        result.append(dict(_time=start,_close=start+timedelta(minutes=minutes),_known=max(r["_known"] for r in group),
            open=num(group[0],"open"), high=max(num(r,"high") for r in group), low=min(num(r,"low") for r in group),close=num(group[-1],"close")))
    return result


def relative_path(line, trade, bars, source_bars):
    entry = datetime.fromisoformat(trade["entry_at"])
    exit_at = datetime.fromisoformat(trade["exit_at"]) if trade["closed"] else datetime.max
    direction, risk = trade["direction"], trade["initial_risk_price"]
    def crossed(series):
        previous = direction*(trade["entry_price"]-line_value(line,entry))/risk
        previous_price, previous_at = trade["entry_price"], entry
        favorable, adverse, touched = [], [], []
        records = []
        for bar in series:
            # No close is attributed to a trade after its final exit; opening partial-bar range excluded.
            if not entry < bar["_close"] <= exit_at or not bar["_known"] <= exit_at:
                continue
            value = line_value(line,bar["_close"])
            current_price = num(bar,"close")
            current = direction*(current_price-value)/risk
            cross = ""
            if previous<=0<current:
                favorable.append(bar["_known"]); cross="FAVORABLE_SIDE_CHANGE"
            elif previous>=0>current:
                adverse.append(bar["_known"]); cross="ADVERSE_SIDE_CHANGE"
            full_bar = bar["_time"]>=entry
            # Envelope overlap is only a possible moving-line contact; no tick order is inferred.
            low_line, high_line = sorted((line_value(line,bar["_time"]),value))
            touch = full_bar and num(bar,"high")>=low_line and num(bar,"low")<=high_line
            if touch:
                touched.append(bar["_known"])
            if cross or touch:
                records.append(dict(position_id=trade["position_id"], setup_id=trade["setup_id"], source_tf=line["source_tf"],line_id=line["line_id"],
                    line_kind=line["line_kind"], evaluated_tf=bar.get("tf",line["source_tf"]),bar_time=iso(bar["_time"]),closed_at=iso(bar["_close"]),known_at=iso(bar["_known"]),
                    line_price=value,close_price=current_price,relative_side_r=current,cross=cross,touch_envelope_candidate=touch,full_postentry_bar=full_bar,
                    trade_direction_price_change_r=direction*(current_price-previous_price)/risk, previous_observation_at=iso(previous_at),
                    before_exit=True, outcome=trade["outcome"],net_r=trade["net_r"]))
            previous, previous_price, previous_at = current,current_price,bar["_close"]
        return favorable,adverse,touched,records
    fav,adv,touch,detail=crossed(bars)
    source_full=[r for r in source_bars if r["_time"]>=entry and r["_close"]<=exit_at and r["_known"]<=exit_at]
    sfav,sadv,stouch,sdetail=crossed(source_full)
    # Earliest cross then an opposite later cross, regardless of entry side.
    crossings=sorted([(t,"F") for t in fav]+[(t,"A") for t in adv])
    recross=next((t for t,kind in crossings[1:] if kind!=crossings[0][1]),None) if crossings else None
    stats=dict(position_id=trade["position_id"],setup_id=trade["setup_id"],source_tf=line["source_tf"],line_id=line["line_id"],line_kind=line["line_kind"],
        net_r=trade["net_r"],net_cash=trade["net_cash"],outcome=trade["outcome"],closed=trade["closed"],
        first_favorable_closed_at=iso(fav[0]) if fav else "",first_adverse_closed_at=iso(adv[0]) if adv else "",first_recross_at=iso(recross),
        first_touch_candidate_at=iso(touch[0]) if touch else "",favorable_side_changes=len(fav),adverse_side_changes=len(adv),touch_candidates=len(touch),
        source_first_favorable_at=iso(sfav[0]) if sfav else "",source_first_adverse_at=iso(sadv[0]) if sadv else "",source_full_bars=len(source_full))
    for minutes in LANDMARKS:
        landmark=entry+timedelta(minutes=minutes)
        at_risk=exit_at>landmark
        eligible=[r for r in bars if entry<r["_close"]<=landmark and r["_known"]<=landmark]
        prefix=f"m{minutes}_"
        stats[prefix+"status"]="SURVIVOR_OBSERVED" if at_risk and eligible else "SURVIVOR_NO_BAR" if at_risk else "EXIT_BEFORE_OR_AT_LANDMARK"
        stats[prefix+"adverse"] = any(t<=landmark for t in adv) if at_risk and eligible else None
        stats[prefix+"favorable"] = any(t<=landmark for t in fav) if at_risk and eligible else None
        stats[prefix+"recross"] = recross<=landmark if recross and at_risk and eligible else False if at_risk and eligible else None
        stats[prefix+"touch"] = any(t<=landmark for t in touch) if at_risk and eligible else None
        stats[prefix+"close_return_r"] = direction*(num(eligible[-1],"close")-trade["entry_price"])/risk if at_risk and eligible else None
        stats[prefix+"relative_side_r"] = direction*(num(eligible[-1],"close")-line_value(line,eligible[-1]["_close"]))/risk if at_risk and eligible else None
        stats[prefix+"last_close_at"]=iso(eligible[-1]["_close"]) if at_risk and eligible else ""
    return stats,detail+sdetail


def analyze(data, out):
    events,htf=data["events"],data["htf_structure"]
    ledger,accounting=make_ledger(data["raw_deals"],data["daytrade"],events)
    bars=data["lower_bars"]
    if set(r["tf"] for r in bars)!={"PERIOD_M5"}:
        raise ValueError("This frozen native audit expects M5 lower bars")
    for row in bars:
        row.update(_time=stamp(row["bar_time"]),_close=stamp(row["closed_at"]),_known=stamp(row["known_at"]))
    if len({r["bar_time"] for r in bars}) != len(bars):
        raise ValueError("Duplicate lower bar times")
    source_bars={"PERIOD_H1":make_source_bars(bars,60),"PERIOD_H4":make_source_bars(bars,240)}
    contexts=defaultdict(list)
    for row in htf:
        if row["event"]=="SIGNAL_LINE_CONTEXT":
            contexts[row["setup_id"]].append(row)
    entry_lines,entry_summary,paths,cross_rows=[],[],[],[]
    checks=[]
    for trade in ledger:
        entry=datetime.fromisoformat(trade["entry_at"])
        available=[r for r in contexts[trade["setup_id"]] if stamp(r["observed_at"])<=entry and stamp(r["line_available_at"])<=entry]
        snapshots=sorted({r["observed_at"] for r in available})
        if snapshots:
            available=[r for r in available if r["observed_at"]==snapshots[-1]]
        for line in available:
            for key in ("point1_known_at","point2_known_at","third_known_at"):
                if line[key] and stamp(line[key])>entry:
                    raise ValueError("Future source anchor entered analysis")
            at_entry=line_value(line,entry)
            slope=(num(line,"geometry2_price")-num(line,"geometry1_price"))/(stamp(line["point2_at"])-stamp(line["point1_at"])).total_seconds() if line["point1_at"]!=line["point2_at"] else 0
            item=dict(position_id=trade["position_id"],setup_id=trade["setup_id"],entry_at=trade["entry_at"],net_r=trade["net_r"],outcome=trade["outcome"],
                source_tf=line["source_tf"],line_id=line["line_id"],line_kind=line["line_kind"],snapshot_at=line["observed_at"],line_available_at=line["line_available_at"],
                point1_at=line["point1_at"],point2_at=line["point2_at"],geometry1_price=num(line,"geometry1_price"),geometry2_price=num(line,"geometry2_price"),
                line_at_entry=at_entry,room_r=trade["direction"]*(at_entry-trade["entry_price"])/trade["initial_risk_price"],
                slope_trade_r_per_hour=trade["direction"]*slope*3600/trade["initial_risk_price"],
                side_at_entry="ABOVE" if trade["entry_price"]>at_entry else "BELOW" if trade["entry_price"]<at_entry else "AT_LINE",
                source_role="HIGH_ANCHORS" if line["line_kind"].endswith("HIGH") else "LOW_ANCHORS" if line["line_kind"].endswith("LOW") else "CHANNEL_BOUNDARY",
                channel_direction=int(line["channel_direction"]))
            entry_lines.append(item)
            if line["line_kind"] in DIAGONALS:
                stat,detail=relative_path(line,trade,bars,source_bars[line["source_tf"]])
                stat["room_r"]=item["room_r"]
                paths.append(stat);cross_rows.extend(detail)
        for tf in ("PERIOD_H1","PERIOD_H4"):
            lines=[r for r in entry_lines if r["position_id"]==trade["position_id"] and r["source_tf"]==tf and r["line_kind"] in DIAGONALS]
            ahead=[r["room_r"] for r in lines if r["room_r"]>=0]
            behind=[-r["room_r"] for r in lines if r["room_r"]<0]
            trends=[r for r in lines if r["line_kind"] in TREND]
            nearest=min(trends,key=lambda r:abs(r["room_r"])) if trends else None
            channel=[r for r in lines if r["line_kind"].startswith("CHANNEL_")]
            fraction=None; channel_state="UNAVAILABLE";channel_align=None
            if len(channel)==2:
                lo,hi=sorted(r["line_at_entry"] for r in channel)
                fraction=(trade["entry_price"]-lo)/(hi-lo)
                channel_state="INSIDE" if 0<=fraction<=1 else "OUTSIDE_FAVORABLE" if (fraction>1)==(trade["direction"]>0) else "OUTSIDE_ADVERSE"
                channel_align=channel[0]["slope_trade_r_per_hour"]>0
            item=dict(**trade,source_tf=tf,available_diagonal_count=len(lines),available_trend_count=len(trends),
                nearest_ahead_r=min(ahead) if ahead else None,near_ahead_0_05r=min(ahead)<=NEAR_R if ahead else False if lines else None,
                nearest_behind_r=min(behind) if behind else None,near_behind_0_05r=min(behind)<=NEAR_R if behind else False if lines else None,
                nearest_tl_id=nearest["line_id"] if nearest else "",nearest_tl_slope_aligned=nearest["slope_trade_r_per_hour"]>0 if nearest else None,
                channel_state=channel_state,channel_fraction=fraction,channel_slope_aligned=channel_align)
            entry_summary.append(item)
            checks.append(dict(position_id=trade["position_id"],source_tf=tf,snapshot_count=len(snapshots),geometry_count=len(lines),
                context_quote_to_fill_price_difference=trade["entry_price"]-num(available[0],"evaluated_price") if available else None,
                snapshot_to_actual_entry_seconds=(entry-stamp(snapshots[-1])).total_seconds() if snapshots else None))
    entry_groups=[]
    for tf in ("PERIOD_H1","PERIOD_H4"):
        tfrows=[r for r in entry_summary if r["source_tf"]==tf]
        for feature in ("near_ahead_0_05r","near_behind_0_05r","channel_state","nearest_tl_slope_aligned","channel_slope_aligned"):
            for value in sorted({str(r[feature]) for r in tfrows}):
                group=[r for r in tfrows if str(r[feature])==value]
                entry_groups.append(dict(source_tf=tf,feature=feature,value=value,**metrics(group)))
    # Single H1/H4 agreement row per original position, never double-count TF rows.
    agreement=[]
    for trade in ledger:
        two=[r for r in entry_summary if r["position_id"]==trade["position_id"]]
        values=[r["nearest_tl_slope_aligned"] for r in two]
        group="BOTH_ALIGNED" if values==[True,True] else "BOTH_OPPOSED" if values==[False,False] else "MIXED" if all(v is not None for v in values) else "UNAVAILABLE"
        agreement.append(dict(**trade,h1_h4_alignment=group))
    for value in sorted({r["h1_h4_alignment"] for r in agreement}):
        entry_groups.append(dict(source_tf="H1_H4",feature="h1_h4_alignment",value=value,**metrics([r for r in agreement if r["h1_h4_alignment"]==value])))
    path_groups=[]
    # Summaries count positions once per source TF; CHANNEL_BASE/PARALLEL form one channel.
    path_position=[]
    for row in entry_summary:
        selected=[r for r in paths if r["position_id"]==row["position_id"] and r["source_tf"]==row["source_tf"]]
        for family in ("TREND","CHANNEL"):
            family_rows=[r for r in selected if r["line_kind"].startswith(family)]
            item=dict(position_id=row["position_id"],setup_id=row["setup_id"],source_tf=row["source_tf"],family=family,
                outcome=row["outcome"],net_r=row["net_r"],net_cash=row["net_cash"],closed=row["closed"],available=bool(family_rows))
            for minutes in LANDMARKS:
                prefix=f"m{minutes}_"
                statuses={r[prefix+"status"] for r in family_rows}
                item[prefix+"status"]=next(iter(statuses)) if len(statuses)==1 else "UNAVAILABLE"
                for feature in ("adverse","favorable","recross","touch"):
                    values=[r[prefix+feature] for r in family_rows if r[prefix+feature] is not None]
                    item[prefix+feature]=any(values) if values else None
            item["source_adverse"]=any(r["source_first_adverse_at"] for r in family_rows) if family_rows else None
            item["source_favorable"]=any(r["source_first_favorable_at"] for r in family_rows) if family_rows else None
            path_position.append(item)
    for tf in ("PERIOD_H1","PERIOD_H4"):
        for family in ("TREND","CHANNEL"):
            rows=[r for r in path_position if r["source_tf"]==tf and r["family"]==family]
            for feature in [f"m{m}_{f}" for m in LANDMARKS for f in ("status","adverse","favorable","recross","touch")]+["source_adverse","source_favorable"]:
                for value in sorted({str(r[feature]) for r in rows}):
                    group=[r for r in rows if str(r[feature])==value]
                    path_groups.append(dict(source_tf=tf,family=family,feature=feature,value=value,primary=feature.startswith("m30_"),**metrics(group)))
    monthly=[dict(month=month,**metrics([r for r in ledger if r["month"]==month])) for month in sorted({r["month"] for r in ledger})]
    for name,rows in (("trade_ledger",ledger),("raw_deal_accounting",accounting),("entry_lines",entry_lines),("entry_summary",entry_summary),("entry_hypothesis_summary",entry_groups),
        ("line_paths",paths),("line_path_events",cross_rows),("path_position",path_position),("path_summary",path_groups),("month_summary",monthly),("geometry_checks",checks),("h1_h4_agreement",agreement)):
        save_csv(out/f"{name}.csv",rows)
    summary=dict(cohort="native_v195_USDJPY_M15_M5", **metrics(ledger), manual_n=sum(r["manual"] for r in ledger),censored_n=sum(r["censored"] for r in ledger),
        first_entry=min(r["entry_at"] for r in ledger), last_entry=max(r["entry_at"] for r in ledger),
        run_first=events[0]["event_at"],run_last=events[-1]["event_at"],test_end_present=events[-1]["event_type"]=="TEST_END",
        lower_bar_tf="PERIOD_M5",chart_tf="PERIOD_M1",chart_tf_is_not_lower_path_resolution=True,
        actual_original_positions=len(ledger),n_partial_positions=sum(r["n_exit_deals"]>1 for r in ledger),
        signal_context_lines=len(entry_lines),diagonal_paths=len(paths),line_path_events=len(cross_rows),
        near_cut_r=NEAR_R,primary_landmark_minutes=30,secondary_landmarks_minutes=[5,15,60],
        max_frozen_entry_difference=max(abs(r["frozen_entry_difference"]) for r in ledger),
        max_frozen_risk_price_identity_error=max(abs(r["frozen_risk_price_identity_error"]) for r in ledger),
        max_frozen_vs_event_risk_money_difference=max(abs(r["frozen_vs_event_risk_money_difference"]) for r in ledger),
        max_fixed_coefficient_profit_error=max(abs(r["fixed_coefficient_profit_error"]) for r in ledger),
        effective_cash_per_price_lot_values=sorted({round(r["effective_cash_per_price_per_lot"],6) for r in ledger}),
        expected_full_source_bars={tf:len(rows) for tf,rows in source_bars.items()},
        future_anchor_violations=0,entry_geometry_updated_with_future_pivots=False,validation="DESCRIPTIVE_IN_SAMPLE_NOT_PROMOTION",months=monthly)
    save_json(out/"summary.json",summary)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=Path(r"C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\Common\Files"))
    parser.add_argument("--out",type=Path,default=Path("reports/backtest/analysis/wave33_htf_channels_20261028"))
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    captures=capture(args.source,args.out)
    data={key:read(Path(record["frozen_path"])) for key,record in captures.items()}
    save_csv(args.out/"legacy_csv_repairs.csv",CSV_REPAIRS)
    inventory=dict(captured_utc=datetime.now(timezone.utc).isoformat(),sources=captures,row_counts={key:len(rows) for key,rows in data.items()},
        preregistered_features=["0<=nearest diagonal ahead distance<=0.5R","0<nearest diagonal behind distance<=0.5R","channel inside/favorable outside/adverse outside","nearest trend slope aligned/opposed","channel slope aligned/opposed","H1/H4 nearest trend agreement"],
        primary_postentry_landmark_minutes=30,secondary_postentry_landmark_minutes=[5,15,60],input_files_read_only=True)
    save_json(args.out/"inventory.json",inventory)
    summary=analyze(data,args.out)
    # End-of-analysis source recheck detects changed originals, even if individual reads were stable.
    for suffix,record in captures.items():
        src=Path(record["absolute_path"])
        digest=hashlib.sha256(src.read_bytes()).hexdigest()
        if digest!=record["sha256"]:
            raise RuntimeError(f"Original changed after freeze: {src}")
    notes="""# Native HTF path data limits\n\n- The cohort is USDJPY M15→M5, January–March 27 2025, 17 actual original positions. The M1 chart setting is display only; observed price paths are M5. This is not a yearly or M1 study.\n- Native raw-deal profit + commission + swap + fee is summed by original position, including partial exits. Closed/manual/censored flags are retained. Monetary R uses the native immutable DAYTRADE_RISK_FROZEN denominator. It is cross-checked against FILL risk and native original SL/weighted entry. No external FX conversion is invented. The effective price×volume coefficient is an internal consistency check, not independent broker-contract validation.\n- Latest SIGNAL_LINE_CONTEXT known no later than actual first fill is frozen once. Every anchor known_at is checked. CHANNEL_PARALLEL uses geometry1/2_price, not unshifted original source A/B prices. Elapsed clock seconds determine L(t), including weekends. Future pivots never replace entry geometry.\n- Entry features use actual weighted fill and immutable risk price. Long/short normalization is direction × (line(t) − entry) / initial risk. A line sourced from highs can lie behind the trade; source high/low does not determine current support/resistance role.\n- Fixed six entry hypotheses and fixed 0.5R threshold are descriptive, with all groups saved; no threshold search or entry filter is introduced. Missing geometry stays unavailable. Each channel is one pair; group summaries count each position once per source timeframe/family. H1/H4 combined agreement counts each position once.\n- Postentry line side changes are observed on M5 closes before final actual exit. A sloping line can overtake price, so these are relative-side changes, not necessarily price-driven breaks. Price change direction is recorded separately. The entry-containing candle close can be observed, but its full OHLC range is excluded from contact tests. The exit-containing candle close normally occurs after exit and is excluded. This omits some pre-exit intrabar interactions.\n- OHLC and a moving-line envelope overlap only identifies a possible contact. No tick ordering, definitive rejection, or TP/SL first-touch is inferred. Bars lack bid/ask spread; chart contacts are not executable short exit prices.\n- Source-timeframe confirmation uses complete H1/H4 buckets reconstructed from native M5 bars, requiring every expected M5 bar. Only full source bars starting after entry are used for postentry confirmation. Source H1/H4 and M5 changes remain separate.\n- Primary postentry landmark is 30 minutes. Trades exiting at/before the landmark are a distinct early-exit group; survivors without an observable close are missing, not negatives. 5/15/60 minutes are secondary. No postentry feature is usable at entry. All paths stop at actual final exit, so movements after SL do not become explanations of that trade.\n- Sample size is very small, dependencies/repeated hypotheses exist, and no out-of-sample, statistical-significance, profitable-filter, or causal market-support claim is made. No EA or tester was launched.\n"""
    (args.out/"data_notes.md").write_text(notes,encoding="utf-8")
    dictionary={"trade_ledger":"One row per original native position, partial exits aggregated; monetary accounting and all status flags.",
        "entry_lines":"One row per entry-known HTF line, including horizontal lines for traceability; geometry uses offset channel coordinates.",
        "entry_summary":"One position × source TF; fixed entry features only. near_ahead_0_05r / near_behind_0_05r mean 0 to 0.5R (historic field spelling).",
        "entry_hypothesis_summary":"All fixed entry feature groups; count positions once per TF, H1/H4 once overall.",
        "line_paths":"One diagonal line × position; before-exit events and primary/secondary landmark statuses.",
        "line_path_events":"Only side-change/contact rows, evaluated_tf separates M5 from complete reconstructed H1/H4.",
        "path_position":"Position × TF × TREND/CHANNEL, any boundary event across family; channel counts once.",
        "path_summary":"All postentry groups; m30_* is primary descriptive landmark, early exits explicitly separate.",
        "geometry_checks":"Signal as-of age and fill slippage; future anchors are fail-fast checks.",
        "raw_deal_accounting":"Original raw rows with original position ID; traceable cash components.",
        "month_summary":"Original positions grouped by entry month; no double-counting partial exits."}
    save_json(args.out/"data_dictionary.json",dictionary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
