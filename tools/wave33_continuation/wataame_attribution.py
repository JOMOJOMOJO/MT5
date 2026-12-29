"""Frozen Wave33 cost attribution. Read local records only. No terminal API."""
import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import wataame_cost as old

OUT = old.BASE/"analysis/wave33_wataame_cost_04"
PREV = old.OUT
KEY = ["side", "origin", "signal"]
CELLS = ["sample", "side", "method"]
COMP = ["commission_r", "swap_r", "fee_r", "cost_r", "gross_r", "net_r",
        "spread_ratio", "sl_pt", "hold_min", "date_changes", "risk_usd", "net_usd"]
DRAWS = old.draws(36)
same = old.same
read = old.source


def trades(arm, folder):
    p = old.load_arm(arm, folder).set_index("setup")
    ids = read(folder/"entry_changes.csv").dropna(subset=["setup_after"]).set_index("setup_after")
    assert ids.index.is_unique and set(ids.index) == set(p.index)
    ids = ids.loc[p.index]
    assert (p.side == ids.side).all() and (ids.at_after == p["at"]).all()
    p[["origin", "signal"]] = ids[["origin", "signal"]]
    assert not p.duplicated(KEY).any() and p[KEY].notna().all().all()

    def events(suffix, field, value):
        data = read(folder/(folder.name+"_"+suffix+".csv"), sep=";")
        g = data[data[field] == value].set_index("setup_id")
        assert g.index.is_unique and set(g.index) == set(p.index)
        return g.loc[p.index]

    sent = events("relative_cost_risk","phase","ORDER_SEND")
    opening = events("raw_deals","entry","DEAL_ENTRY_IN")
    closing = events("raw_deals","entry","DEAL_ENTRY_OUT")
    frozen = old.frozen(folder/(folder.name+"_daytrade.csv")).loc[p.index]
    same(frozen.first_fill_msc.astype("int64"), opening.time_msc)
    same(frozen.deadline_msc.astype("int64"), opening.time_msc+86400000)
    same(sent.initial_risk_money, p.risk_usd)
    same(sent.one_lot_loss*opening.volume, p.risk_usd)
    same(sent.volume, opening.volume)
    same(sent.scale, np.where(p.half, .5, 1))
    same(sent.effective_budget, sent.base_budget*sent.scale)
    same(sent.raw_lots, sent.effective_budget/sent.one_lot_loss)
    same(sent.volume_step, np.full(len(p),.01))
    same(sent.volume, np.floor(sent.raw_lots/sent.volume_step+1e-8)*sent.volume_step)
    same(sent.one_lot_loss, p.sl_pt)
    p["lots"] = opening.volume
    same(p.spread_pt,sent.request_spread_points)
    same(p.sl_pt,sent.request_risk_points)
    same(-p.commission/p.lots,np.full(len(p),6.0))
    p["entry_price"] = opening.price
    p["exit_price"] = closing.price
    p["original_sl"] = sent.original_sl
    p["base"] = sent.base_budget
    p["cut"] = sent.base_budget-sent.effective_budget
    p["budget"] = sent.effective_budget
    p["rounding"] = p.budget-p.risk_usd
    assert p.rounding.ge(-1e-7).all() and (p.rounding < sent.volume_step*sent.one_lot_loss+1e-7).all()
    p["used_pct"] = 100*p.risk_usd/p.base
    p["commission_lot"] = -p.commission/p.lots
    p["swap_lot"] = -p.swap/p.lots
    for c in ("commission","swap","fee"):
        p[c+"_r"] = -p[c]/p.risk_usd
    same(p.commission_r,p.commission_lot/p.sl_pt)
    same(p.cost_r,p.commission_r+p.swap_r+p.fee_r)
    same(p.gross_r, sent.direction*(closing.price-opening.price)*100/p.sl_pt)
    start = pd.to_datetime(opening.time_msc,unit="ms")
    end = pd.to_datetime(closing.time_msc,unit="ms")
    p["hold_min"] = (end-start).dt.total_seconds()/60
    # Compare the actual deadline, not just the number of calendar dates.
    assert p.hold_min.gt(1440).equals(closing.time_msc.gt(frozen.deadline_msc.astype("int64")))
    p["date_changes"] = (end.dt.normalize()-start.dt.normalize()).dt.days
    p["exit_at"] = end
    p["weekday"] = start.dt.dayofweek
    p["size_group"] = np.where(p.half,"half","normal")
    p["swap_group"] = np.select([p.swap<0,p.swap>0],["debit","credit"],"none")
    ref = read(PREV/"measured.csv")
    for axis,k,g in old.splits(p):
        check = ref[(ref.arm==arm)&(ref.group==axis)&(ref.scope==k)]
        assert len(check)==1
        for name,v in old.measured(g,arm,axis,k).items():
            if not isinstance(v,str):
                same(v,check.iloc[0][name])
    return p.reset_index()


def describe(g):
    row = {"n":len(g),"half_n":g.half.sum(),"swap_debit":(g.swap<0).sum(),
           "swap_credit":(g.swap>0).sum(),"cross_n":g.date_changes.gt(0).sum(),
           "min_commission_lot":g.commission_lot.min(),"max_commission_lot":g.commission_lot.max(),
           "exit_measured":g.exit_diff_r.count(),"sum_exit_diff_r":g.exit_diff_r.sum(min_count=1)}
    for name in COMP+["commission_lot","swap_lot","spread_pt","lots","used_pct","rounding",
                      "exit_diff_pt","exit_diff_r","delay"]:
        row["mean_"+name] = g[name].mean()
        row["median_"+name] = g[name].median()
    for name in ["base","cut","budget","rounding","risk_usd","profit","commission","swap","fee","net_usd"]:
        row["sum_"+name] = g[name].sum()
    return row


def groups(p):
    yield "all","all",p
    for axis in ["timing","sample","side","method","sample+side+method","sample+side+method+timing",
                 "sample+timing","side+timing","method+timing","size_group","size_group+timing",
                 "date_changes+timing","side+weekday+date_changes","swap_group+timing","exit_type+timing"]:
        for key,g in p.groupby(axis.split("+")):
            yield axis,"/".join(map(str,key if isinstance(key,tuple) else [key])),g


def counts():
    w = np.zeros((len(DRAWS),36),dtype=int)
    np.add.at(w,(np.arange(len(w))[:,None],DRAWS),1)
    return np.vstack([np.ones(36,dtype=int),w])


WEIGHTS = counts()


def means(p):
    m = p.groupby("month")
    n = m.size().reindex(old.MONTHS,fill_value=0).to_numpy()
    sums = m[COMP].sum().reindex(old.MONTHS,fill_value=0).to_numpy()
    size = WEIGHTS@n
    return (WEIGHTS@sums)/np.where(size==0,np.nan,size)[:,None]


def intervals(arm,scope,n1,n2,diff):
    valid = diff[1:][np.isfinite(diff[1:]).all(axis=1)]
    assert np.isfinite(diff[0]).all()
    bounds = np.quantile(valid,[.025,.975],axis=0) if len(valid) else np.full((2,len(COMP)),np.nan)
    for j,name in enumerate(COMP):
        yield dict(arm=arm,scope=scope,metric=name,n_left=n1,n_right=n2,
                   delta=diff[0,j],lo=bounds[0,j],hi=bounds[1,j],valid=len(valid))


def timing(arm,p):
    cells = []
    records = []
    for name,g in [("all",p)]+[(k+"="+v,g) for k in CELLS for v,g in p.groupby(k)]:
        e,l = g[g.early==1],g[g.early==0]
        records.extend(intervals(arm,name,len(e),len(l),means(e)-means(l)))
    pieces = []
    for key,g in p.groupby(CELLS):
        e,l = g[g.early==1],g[g.early==0]
        ok = bool(len(e) and len(l))
        cells.append(dict(arm=arm,**dict(zip(CELLS,key)),early=len(e),late=len(l),
                          weight_n=len(g) if ok else 0,paired=ok))
        if ok:
            pieces.append((len(e),len(l),means(e)-means(l)))
    n1,n2 = [sum(x[j] for x in pieces) for j in range(2)]
    for c in cells:
        c["weight"] = c["weight_n"]/(n1+n2)
    adj = sum((a+b)*d for a,b,d in pieces)/(n1+n2)
    records.extend(intervals(arm,"standardized",n1,n2,adj))
    # Cross-check standardization independently from the resampling arrays.
    direct = p.groupby(CELLS+["early"])[COMP].mean().unstack("early")
    delta = direct.xs(1,level="early",axis=1)-direct.xs(0,level="early",axis=1)
    weights = p.groupby(CELLS).size().loc[delta.dropna().index]
    same(adj[0],np.average(delta.dropna()[COMP],weights=weights,axis=0))
    return records,cells


def paired(label,p,q):
    m = p.merge(q,on=KEY,how="outer",indicator=True,validate="one_to_one",suffixes=("_i","_ref"))
    matched = m[m._merge=="both"]
    same(matched.entry_price_i,matched.entry_price_ref)
    assert (matched.at_i==matched.at_ref).all()
    left,right = [x.set_index(KEY).loc[matched.set_index(KEY).index].reset_index() for x in (p,q)]
    assert left[KEY].equals(right[KEY])
    same(left.gross_r,right.gross_r)
    same(left.commission_r,right.commission_r)
    same(left.net_r-right.net_r, right.swap_r-left.swap_r)
    records = list(intervals(label,"matched",len(left),len(right),means(left)-means(right)))
    delta = left.net_usd-right.net_usd
    d = dict(reference=label,common=len(left),only_inside=len(p)-len(left),only_ref=len(q)-len(right),
             changed_exit=((left.exit_at!=right.exit_at)|(left.exit_price!=right.exit_price)).sum(),
             changed_sl=(left.original_sl!=right.original_sl).sum(),changed_half=(left.half!=right.half).sum(),
             changed_lots=(left.lots!=right.lots).sum(),changed_risk=(left.risk_usd!=right.risk_usd).sum(),
             common_usd=delta.sum(),only_inside_usd=p.net_usd.sum()-left.net_usd.sum(),
             only_ref_usd=q.net_usd.sum()-right.net_usd.sum(),delta_usd=p.net_usd.sum()-q.net_usd.sum())
    same(d["delta_usd"],d["common_usd"]+d["only_inside_usd"]-d["only_ref_usd"])
    for name in ["commission","swap","fee","profit","risk_usd","rounding","cut"]:
        d[name+"_delta"] = (left[name]-right[name]).sum()
    return d,records


def files(base,dedicated):
    """Explicit roots end at bases/Bybit-Live. No terminal configuration or history decoding."""
    for source,root in (("terminal",base),("dedicated",dedicated)):
        if root.name!="Bybit-Live" or not root.is_dir():
            raise ValueError("Specify an existing Bybit-Live directory")
        for s in old.SYMBOLS:
            for kind,ext,periods in (("history","hcc",[2025]),("ticks","tkc",range(202501,202513))):
                for date in periods:
                    f=root/kind/s/f"{date}.{ext}"
                    try:
                        with f.open("rb") as fp:
                            before=f.stat()
                            digest=hashlib.file_digest(fp,"sha256").hexdigest()
                            after=f.stat()
                        assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
                        stamp=datetime.fromtimestamp(before.st_mtime,timezone.utc).isoformat()
                        details=("OK",before.st_size,stamp,digest)
                    except FileNotFoundError:
                        details=("ABSENT",None,None,None)
                    except OSError:
                        details=("UNREADABLE",None,None,None)
                    yield (source,root.name,s,ext,date,*details)


def snapshot(base,dedicated):
    meta=pd.DataFrame(files(base,dedicated),columns=[
        "source","server","symbol","type","period","status","bytes","modified_utc","sha256"])
    meta["bytes"]=meta["bytes"].astype("Int64")
    return meta.to_csv(index=False,lineterminator="\n").encode()


def fx():
    snap=read(OUT/"fx_files.csv",keep_default_na=False)
    keys=["symbol","type","period"]
    assert len(snap)==78 and not snap.duplicated(["source",*keys]).any()
    assert snap.server.eq("Bybit-Live").all()
    assert snap.loc[snap.status=="OK","sha256"].str.fullmatch("[0-9a-f]{64}").all()
    terminal=snap[snap.source=="terminal"].merge(read(PREV/"local_inventory.csv"),
                  on=keys,validate="one_to_one",suffixes=("","_prev"))
    assert len(terminal)==39
    audit=old.ROOT/"reports/research/multiasset_20261016/data"
    bars=read(audit/"audit.csv")
    oldticks=read(PREV/"fx_tick_quality.csv")
    tick=read(old.ROOT/"reports/analysis/tick_shock/technical_4m2m_real/collection_tick_quality.csv")
    root=old.BASE/"batches/tstech_real_202501_202506_20260910"
    fields=["symbol","digits","point","tick_size","contract_size","stops_level","freeze_level",
            "volume_min","volume_step","volume_max","commission_per_lot_round_turn","commission_source"]
    specs=[]
    for month in range(202501,202507):
        tab=read(root/str(month)/"symbol_specs.csv", usecols=fields)
        tab=tab[tab.symbol.isin(old.SYMBOLS)].copy()
        assert len(tab)==tab.symbol.nunique()==3
        tab["month"]=month
        specs.append(tab)
    specs=pd.concat(specs,ignore_index=True)
    rows=[]
    for s in old.SYMBOLS:
        prev=oldticks[oldticks.symbol==s]
        current=tick[tick.symbol==s]
        pd.testing.assert_frame_equal(prev.reset_index(drop=True),current[prev.columns].reset_index(drop=True),
                                      check_exact=False,atol=1e-9)
        assert current.commission.eq("NOT_OBSERVED_IN_COLLECTION").all()
        data=terminal[terminal.symbol==s]
        extra=snap[(snap.source=="dedicated") & (snap.symbol==s)]
        assert len(data)==len(extra)==13
        assert data.status.eq("OK").all() and extra.status.eq("ABSENT").all()
        assert set(data.period)==set(range(202501,202513))|{2025}
        assert pd.to_numeric(data.bytes).gt(0).all()
        # STOP is the frozen disposition of this snapshot, never a general acceptance test.
        row=dict(symbol=s,tkc_ok=((data.type=="tkc")&(data.status=="OK")).sum(),
                 hcc_ok=((data.type=="hcc")&(data.status=="OK")).sum(),
                 unchanged_size=(pd.to_numeric(data.bytes)==data.bytes_prev).sum(),
                 dedicated_ok=extra.status.eq("OK").sum(),dedicated_absent=extra.status.eq("ABSENT").sum(),
                 observed_fallback_months="|".join(prev.loc[prev.fallback_status=="OBSERVED","month"].astype(str)),
                 known_fallback_min=int(prev.fallback_minutes.sum()),full_year_tick_provenance="UNKNOWN",
                 quotes="UNKNOWN",sessions_calendar_dst="UNKNOWN",fees_swaps="UNKNOWN",
                 pnl_to_usd="USD_QUOTE" if s=="AUDUSD" else "UNVERIFIED",
                 margin_conversion="UNVERIFIED",gate="STOP")
        for tf in ("M1","M5"):
            info=bars[(bars.symbol==s)&(bars.timeframe==tf)].iloc[0]
            assert info.server=="Bybit-Live"
            assert "unverified" in info.clock_basis and "unavailable" in info.ask_history
            assert "no verified" in info.missing_slots_status
            gaps=read(audit/s/(tf+".gaps.csv"))
            coverage=read(audit/s/(tf+".coverage.csv"))
            yr=coverage[coverage.month.str.startswith("2025-")]
            assert yr.month.nunique()==len(yr)==12 and yr.rows.gt(0).all()
            assert len(gaps)==info.noncontiguous_intervals
            gaps=gaps[pd.to_datetime(gaps.next_time,unit="s").dt.year==2025]
            row[tf+"_rows"]=yr.rows.sum()
            row[tf+"_gaps"]=len(gaps)
            row[tf+"_up_to_hour"]=gaps.seconds.le(3600).sum()
        rows.append(row)
    return {"fx_gate":pd.DataFrame(rows),"fx_specs":specs}


def build():
    data={a:trades(a,path) for a,path in old.ARMS.items()}
    summary,contrasts,cells,common,cases=[],[],[],[],[]
    for a,p in data.items():
        assert (p.swap.ne(0)==p.date_changes.gt(0)).all()
        assert p.hold_min.gt(1440).sum()==4
        summary.extend(dict(arm=a,axis=k,scope=v,**describe(g)) for k,v,g in groups(p))
        records,weights=timing(a,p)
        contrasts.extend(records)
        cells.extend(weights)
        mask=p.date_changes.gt(0)|p.swap.ne(0)|(p.hold_min>1440)
        cases.append(p.loc[mask,["arm","pid","at","exit_at","weekday","date_changes","side",
                                  "timing","method","hold_min","exit_type","risk_usd","commission",
                                  "swap","swap_lot","swap_r","net_r"]])
        if a!="inside":
            row,records=paired(a,data["inside"],p)
            contrasts.extend(records)
            common.append(row)
    results={"components":pd.DataFrame(summary),"contrasts":pd.DataFrame(contrasts),
             "weights":pd.DataFrame(cells),"common":pd.DataFrame(common),
             "calendar":pd.concat(cases,ignore_index=True),**fx()}
    for key,df in results.items():
        yield key+".csv",df.to_csv(index=False,float_format="%.10f",lineterminator="\n").encode()
    hashes=[]
    for path in sorted(old.FILES):
        blob=path.read_bytes().replace(b"\r\n",b"\n")
        hashes.append(hashlib.sha256(blob).hexdigest()+"  "+path.relative_to(old.ROOT).as_posix())
    yield "sources.sha256",("\n".join(hashes)+"\n").encode()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot",type=Path,nargs=2,metavar=("BASE","DEDICATED"))
    mode.add_argument("--check-local",type=Path,nargs=2,metavar=("BASE","DEDICATED"))
    mode.add_argument("--out",type=Path)
    mode.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    if args.snapshot or args.check_local:
        result=snapshot(*(args.snapshot or args.check_local))
        if args.snapshot:
            with (OUT/"fx_files.csv").open("xb") as f:
                f.write(result)
        else:
            assert result==(OUT/"fx_files.csv").read_bytes()
        print("PASS local metadata")
    else:
        if args.out:
            args.out.mkdir(exist_ok=True,parents=True)
        for name,blob in build():
            if args.verify:
                assert (OUT/name).read_bytes()==blob,name
            else:
                with (args.out/name).open("xb") as f:
                    f.write(blob)
        print("PASS frozen attribution and FX quality checks")
