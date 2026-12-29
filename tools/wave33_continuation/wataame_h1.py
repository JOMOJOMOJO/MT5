"""Read-only toward MT5. Collect a single completed inside-boundary test or audit saved trades."""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from both_one_r import COMMON, OUT, collect

if not __debug__:
    raise RuntimeError("Assertions are required")
TAG = "w33both_935a8e01"
RUN = OUT.parent / "wave33_wataame_h1_01"
OLD = OUT.parent / "wave33_maturity_20261229"
KEY = ["side", "origin", "signal"]


def read_trades(folder):
    ids = pd.read_csv(folder / "entry_changes.csv").dropna(subset=["setup_after"])
    ids = ids[KEY + ["setup_after"]].rename(columns={"setup_after": "setup"})
    p = pd.read_csv(folder / "both_positions.csv")
    raw = pd.read_csv(folder / (folder.name + "_raw_deals.csv"), sep=";")
    ins = raw[raw.entry == "DEAL_ENTRY_IN"].set_index("setup_id")
    assert ins.index.is_unique and len(p) == len(ins) == len(ids)
    money = raw.groupby("position_id")[["profit", "swap", "commission", "fee"]].sum()
    assert np.allclose(money.loc[p.pid].sum(axis=1), p.profit)
    p["charges"] = money.loc[p.pid, ["swap", "commission", "fee"]].sum(axis=1).to_numpy()
    p["fill"] = ins.loc[p.setup, "price"].to_numpy()
    p["lots"] = ins.loc[p.setup, "volume"].to_numpy()
    out = p.merge(ids, on=["setup","side"], validate="1:1")
    assert len(out) == len(p) and not out.duplicated(KEY).any()
    return out


def summarize(label, df):
    rng = np.random.default_rng(332526)
    months = pd.period_range("2023-12","2026-11",freq="M").astype(str)
    m = df.groupby(df["at"].str[:7]).net_r.agg(["sum","size"]).reindex(months,fill_value=0)
    s, n = m.to_numpy()[rng.integers(0,36,(10000,36))].sum(axis=1).T
    print(label, "95% month interval", np.quantile(s/n,[.025,.975]))
    for scope, g in [("all",df), *df.groupby("sample"), *df.groupby("side"),
                     *df.groupby(["sample","side"])]:
        p = g.profit
        yield dict(arm=label, scope=str(scope), count=len(g), wins=int((p>0).sum()),
                   win_pct=(p>0).mean()*100, tp=int(g.tp.sum()), net=p.sum(),
                   mean_r=g.net_r.mean(), total_r=g.net_r.sum(), charges=g.charges.sum(),
                   pf=p[p>0].sum()/-p[p<0].sum() if (p<0).any() else None)


def changes(before, after):
    d = before.merge(after, on=KEY, suffixes=("_old","_new"), how="outer",
                     validate="1:1",indicator=True)
    d["delta"] = d.profit_new.fillna(0)-d.profit_old.fillna(0)
    assert abs(d.delta.sum()-after.profit.sum()+before.profit.sum()) < .005
    return d


def extract_events():
    # Only retain decision-time fields, not the complete tester log.
    out = []
    with (COMMON / (TAG+"_events.csv")).open("rb") as f:
        fields = next(csv.reader([next(f).decode("utf-8-sig")],delimiter=";"))
        for line in f:
            if not any(k in line for k in (b"MATURITY_CHECK", b"H1_PREORDER",
                                            b"MATURITY_FINISH_REJECTED", b"INITIAL_MOVE_MISSED")):
                continue
            row = dict(zip(fields,next(csv.reader([line.decode("utf8")],delimiter=";"))))
            assert row["event_type"] != "MATURITY_FINISH_REJECTED"
            out.append({k:row[k] for k in ["setup_id","event_at","direction","event_type","reason",
                        "wave1_start_time","wave1_peak_known_at","wave2_extreme_time"]})
    pd.DataFrame(out).to_csv(RUN/"events.csv",index=False)


def audit(new):
    events = pd.read_csv(RUN/"events.csv")
    def table(kind):
        subset = events[events.event_type==kind].set_index("setup_id")
        assert subset.index.is_unique
        return subset.join(pd.DataFrame([dict(pair.split("=",1) for pair in msg.split())
                                        for msg in subset.reason],index=subset.index))
    chk, order = table("MATURITY_CHECK"), table("H1_PREORDER")
    ref = chk.loc[order.index]
    assert (ref.A=="0").all() and (ref.B==order.B).all()
    assert (ref.direction==order.direction).all() and (ref.last_known==order.last_known).all()
    assert (pd.to_datetime(ref.last_known.astype(int),unit="s") <=
            pd.to_datetime(ref.wave1_start_time,format="%Y.%m.%d %H:%M:%S")).all()
    assert (ref.wave1_peak_known_at<=ref.event_at).all() and (ref.event_at<=order.event_at).all()
    missing = order.location=="MISSING"
    assert (ref.h1_level[~missing]==order.level[~missing]).all()
    gap = (order.pre_order.astype(float)-pd.to_numeric(order.level,errors="coerce"))*np.where(order.side=="ASK",1,-1)
    assert (order.side==np.where(order.direction=="LONG","ASK","BID")).all()
    expected = np.select([missing,gap<0,gap>0],["MISSING","INSIDE","OUTSIDE"],default="EQUAL")
    assert (order.location==expected).all()
    skipped = (order.B=="1") & (order.location=="INSIDE")
    assert (skipped==(order.skip=="1")).all() and not set(new.setup)&set(order.index[skipped])
    sizes = pd.read_csv(RUN/TAG/(TAG+"_relative_cost_risk.csv"),sep=";")
    sizes = sizes[sizes.phase=="SIZE_READY"].set_index("setup_id")
    quotes = order.loc[new.setup,"pre_order"].astype(float).to_numpy()
    assert np.allclose(quotes,sizes.loc[new.setup,"entry_now"],rtol=0,atol=1e-8)
    new["pre_order"] = quotes
    print("A skips", (chk.A=="1").sum(), "inside skips", skipped.sum(), "missing",missing.sum())
    order.to_csv(RUN/"preorders.csv")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["check","collect","saved"])
    action=parser.parse_args().action
    a, ab = [read_trades(OLD/("w33both_7036354"+k)) for k in ("1","2")]
    assert changes(a,ab)._merge.value_counts().to_dict()==dict(both=457,left_only=114,right_only=2)
    arms={"A":a,"AB":ab}
    if action=="collect":
        job=json.loads((RUN/TAG/"job.json").read_text(encoding="utf8"))
        rt=Path(job["runtime"])
        launch=json.loads((rt/"launch.json").read_text(encoding="utf8"))
        assert launch["tag"]==TAG and launch["sha256"]==job["ex5_sha256"] and job["arm"]==3
        if not (rt/job["report"]).is_file():
            sys.exit("No final report. Never relaunch from this collector.")
        collect(TAG,RUN,0,True)
        extract_events()
        (RUN/TAG/"launch.json").write_text(json.dumps(launch,indent=2)+"\n",encoding="utf8")
    if action!="check":
        new=read_trades(RUN/TAG)
        audit(new)
        for key, old in arms.items():
            d=changes(old,new)
            print(key,d.groupby("_merge",observed=True).delta.agg(["size","sum"]))
            d.to_csv(RUN/(key+"_to_inside.csv"),index=False)
        arms["inside"]=new
    summary=pd.DataFrame([r for k,v in arms.items() for r in summarize(k,v)])
    print(summary[summary.scope=="all"].to_string(index=False))
    if action!="check":
        summary.to_csv(RUN/"comparison.csv",index=False)


if __name__=="__main__":
    main()
