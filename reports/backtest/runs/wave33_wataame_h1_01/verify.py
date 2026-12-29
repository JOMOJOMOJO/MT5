"""Read-only checks for the completed 935a8e01 run. No MT5 launch."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools/wave33_continuation"))
from wataame_h1 import KEY, OLD, RUN, TAG, read_trades
from both_one_r import COMMON, hourly
from native_ema import native, sha

if not __debug__:
    raise RuntimeError("Run with assertions enabled")

folders = {"A": OLD/"w33both_70363541", "AB": OLD/"w33both_70363542", "inside": RUN/TAG}


def log(key, suffix):
    f = folders[key]
    return pd.read_csv(f/(f.name+"_"+suffix+".csv"), sep=";")


def summarize_trades():
    # Identical month draws for all arms and for the paired differences.
    months = pd.period_range("2023-12", "2026-11", freq="M").astype(str)
    draws = np.random.default_rng(332526).integers(0, 36, (10000, 36))
    samples = {}
    for k, folder in folders.items():
        p = read_trades(folder)
        m = p.groupby(p["at"].str[:7]).net_r.agg(["sum", "size"]).loc[months]
        totals, counts = m.to_numpy()[draws].sum(axis=1).T
        samples[k] = totals/counts
        later = p[p["at"] >= "2024-06-24"]
        print(k, "from 2024-06-24", len(later), int(later.tp.sum()), round(later.profit.sum(), 2),
              round(later.net_r.mean(), 6), round(later.net_r.sum(), 6))
    for k in ("A", "AB"):
        samples["inside minus "+k] = samples["inside"] - samples[k]
    for k, rates in samples.items():
        print(k, "monthly bootstrap", np.quantile(rates, [.025, .975]))


def compare_orders():
    p = pd.read_csv(RUN/"preorders.csv").rename(columns={"side":"quote_side"})
    p["side"] = p.direction.map({"LONG":"buy", "SHORT":"sell"})
    p["origin"], p["signal"] = p.wave1_start_time, p.event_at
    a = pd.read_csv(RUN/"A_to_inside.csv").drop(columns="pre_order")
    d = p.merge(a, on=KEY, validate="1:1")
    assert len(d)==len(p)==len(a)==571 and (d.skip.eq(1)==d._merge.eq("left_only")).all()
    ref = pd.read_csv(OLD/"a_checks.csv").set_index("setup").decision.loc[d.setup_old]
    current = pd.read_csv(RUN/"events.csv")
    check = current[current.event_type=="MATURITY_CHECK"].set_index("setup_id")
    assert (check.loc[d.setup_id, "event_at"].to_numpy()==d.event_at).all()
    assert (ref.str.replace("arm=1 ", "arm=3 ", regex=False).to_numpy()==check.loc[d.setup_id,"reason"]).all()
    for key, frame, id_col in (("A", d, "setup_old"), ("inside", d[d.skip==0], "setup_new")):
        orders = log(key, "relative_cost_risk").query("phase=='SIZE_READY'").set_index("setup_id")
        rows = orders.loc[frame[id_col]]
        assert len(orders)==len(rows)==len(frame)
        assert (rows.observed_at.to_numpy()==frame.event_at).all()
        assert (rows.entry_now.to_numpy()==frame.pre_order).all()
        assert (rows.direction.to_numpy()==np.where(frame.side=="buy",1,-1)).all()
        print(key, "time and quote matched", len(rows))
    print("B by location at A prices and size")
    print(d[d.B==1].groupby(["location","sample_old"]).agg(
        n=("tp_old","size"), wins=("tp_old","sum"), usd=("profit_old","sum"), mean_r=("net_r_old","mean")))
    for k in ("A","AB"):
        diff = pd.read_csv(RUN/(k+"_to_inside.csv"))
        same = diff[diff._merge=="both"]
        for col in ("at","fill","tp"):
            assert (same[col+"_old"]==same[col+"_new"]).all()
        assert (same.loc[same.lots_old==same.lots_new,"delta"]==0).all()
        print(k, "common trades with different volume", (same.lots_old!=same.lots_new).sum())
        print(diff.groupby("_merge").delta.agg(["size","sum"]))
    print("invalidated before entry", (current.reason=="INITIAL_MOVE_MISSED").sum())
    print("pre-order and executed prices differ", (d.loc[d.skip==0,"pre_order"]!=d.loc[d.skip==0,"fill_new"]).sum())


def local_checks():
    # Needs the original private terminal report and the run's M1 file.
    f = RUN/TAG
    job = json.loads((f/"job.json").read_text(encoding="utf8"))
    report = Path(job["runtime"])/job["report"]
    info, deals = native(report)
    stored = json.loads((f/"native.json").read_text(encoding="utf8"))
    assert all(info[k]==stored[k] for k in info) and sha(report)==stored["html_sha256"]
    raw = log("inside","raw_deals")
    assert len(raw)==len(deals)==job["verified_deals"]
    for a, b in zip(raw.itertuples(), deals):
        assert a.deal_ticket==int(b["deal"])
        for col in ("volume","price","commission","profit","swap"):
            assert getattr(a,col)==float(b[col])
    print("HTML matched", len(raw), "balance", deals[-1]["balance"])
    h = hourly(COMMON/(TAG+"_lower_bars.csv"))
    p = pd.read_csv(RUN/"preorders.csv")
    cap = log("A","wave1_cap").query("phase=='ORDER_OFF'").set_index("setup_id")
    keys = pd.read_csv(RUN/"A_to_inside.csv").set_index(["side","origin","signal"])
    for row in p.itertuples():
        origin = pd.Timestamp(row.wave1_start_time.replace(".","-"))
        w = h[h.known_at<=origin].tail(24)
        assert len(w)==24 and w.known_at.max().value//10**9==row.last_known
        buy = row.direction=="LONG"
        level = w.high.max() if buy else w.low.min()
        assert level==row.level
        prev = w.close.shift()
        atr = (np.maximum(w.high,prev)-np.minimum(w.low,prev)).tail(14).mean()
        old = keys.loc[("buy" if buy else "sell",row.wave1_start_time,row.event_at),"setup_old"]
        edge = (cap.at[old,"peak_price"]-level)*(1 if buy else -1)/atr
        assert (edge>.25+1e-10)==bool(row.B)
    print("known H1 level, time and B classification matched",len(p))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--local",action="store_true")
    args=parser.parse_args()
    summarize_trades()
    compare_orders()
    if args.local:
        local_checks()
