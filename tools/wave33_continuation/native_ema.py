"""Audit Wave33EmaRunner native MT5 trades. No terminal launch, no live orders."""
import argparse
import csv
from collections import defaultdict, Counter
from datetime import datetime, timezone
from decimal import Decimal
import html
import json
import re
import shutil
from pathlib import Path
from hashlib import file_digest

import apex_after_one_r as src

OUT = src.ROOT / "reports/backtest/runs/wave33_ema5r_20261226"
FILES = ["raw_deals", "runner", "daytrade", "relative_cost_risk", "wave1_cap", "config"]


def sha(p):
    with p.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, delimiter=";")


def ts(v):
    return int(datetime.fromisoformat(v.replace(".", "-")).replace(tzinfo=timezone.utc).timestamp())


def get_bars(source, positions):
    # Stream every M1 close independently. Retain only the audit points used by orders.
    needed = {int(p["ema_bar"]) for p in positions if p["event"]=="FILL"}
    ema = []
    result = []
    last = 0
    for n, b in enumerate(rows(source), 1):
        t = ts(b["bar_time"])
        assert t > last
        last = t
        close = float(b["close"])
        ema.append(close if not ema else ema[-1] + (close-ema[-1]) * 2 / 21)
        if len(ema)>4:
            ema.pop(0)
        if t in needed:
            result.append(dict(bar=t, known=ts(b["known_at"]), ema20=ema[-1], lag3=ema[0]))
    assert len(result)==len(needed)
    return result, n


def native(path):
    # Extract only the tester result and execution lines. Never persist account details.
    page = path.read_text(encoding="utf-16")
    def clean(v):
        return html.unescape(re.sub("<[^>]+>", "", v)).strip().replace("\xa0"," ")
    table = [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.I|re.S)]
             for tr in re.findall(r"<tr\b.*?</tr>", page, re.I|re.S)]
    start = next(i for i,v in enumerate(table) if len(v)==6 and v[1].isdigit() and
                 v[3].isdigit() and int(v[3])>10000 and v[-1]=="1")
    data = table[start:]
    result = dict(quality=table[start-1][1], bars=int(data[0][1]), ticks=int(data[0][3]),
                  net_usd=float(data[1][1].replace(" ","")), balance_dd=data[2][3], equity_dd=data[2][5],
                  relative_balance_dd=data[3][3], relative_equity_dd=data[3][5], pf=data[5][1],
                  count=int(data[10][1]), deals=int(data[11][1]), html_sha256=sha(path))
    deals = [dict(deal=v[1], side=v[3], action=v[4], volume=v[5], price=v[6], order=v[7],
                  commission=v[8], swap=v[9], profit=v[10], balance=v[11].replace(" ",""))
             for v in data if len(v)==13 and v[2]=="XAUUSD+" and v[4] in ("in","out")]
    assert len(deals)==result["deals"]
    return result, deals


def collect(folder, runtime):
    tag = folder.name
    job = json.loads((folder/"job.json").read_text(encoding="utf-8"))
    report = runtime/(tag+".htm")
    info, deals = native(report)
    expert = "Wave33EmaShortOnly.ex5" if job["arm"]=="only" else "Wave33EmaRunner.ex5"
    assert f"Expert={expert}" in (folder/"tester_public.ini").read_text(encoding="utf-8").splitlines()
    assert sha(runtime/"MQL5/Experts"/expert)==job["ex5_sha256"]
    assert sha(runtime/"MQL5/Profiles/Tester"/(tag+".set"))==job["preset_sha256"]
    for key in FILES:
        shutil.copyfile(src.COMMON/(tag+"_"+key+".csv"), folder/(key+".csv"))
    source = src.COMMON/(tag+"_lower_bars.csv")
    all_bars, total = get_bars(source, rows(folder/"runner.csv"))
    src.write_table(folder/"ema_checks.csv", all_bars)
    src.write_table(folder/"native_deals.csv", deals)
    info.update(lower_rows=total, lower_sha256=sha(source))
    save(folder/"native.json",info)


def audit(folder):
    job = json.loads((folder/"job.json").read_text(encoding="utf-8"))
    arm = job["arm"]
    meta = json.loads((folder/"native.json").read_text(encoding="utf-8"))
    def read(k):
        return rows(folder/(k+".csv"))
    config = {x["parameter"]:x["value"] for x in read("config")}
    assert config["ea_version"]==("2.09" if arm=="only" else "2.08")
    if arm=="only":
        assert config["runner_only"]=="true"
    assert config["symbol"]=="XAUUSD+" and config["lower_tf"]=="PERIOD_M1" and config["upper_tf"]=="PERIOD_M5"
    assert config["daytrade_mode"]==("FULL_FIXED_RR_ORIGINAL_SL_24H" if arm=="fixed" else "SHORT_EMA20_LAG3_5R_ONCE_24H")
    assert float(config["lock_r"])==(0 if arm=="be" else 0.15)
    events = defaultdict(dict)
    counts = Counter()
    for x in read("runner"):
        counts[x["event"]]+=1
        assert x["event"] not in events[x["position"]]
        events[x["position"]][x["event"]]=x
    checks = {x["bar"]:x for x in read("ema_checks")}
    caps = {x["position_id"]:x for x in read("wave1_cap") if x["phase"]=="FILL_OFF"}
    sizes = {x["position_id"]:x for x in read("relative_cost_risk") if x["phase"]=="FILL"}
    book = defaultdict(list)
    native_deals = {x["deal"]:x for x in read("native_deals")}
    cash = 500000
    for d in read("raw_deals"):
        nd = native_deals.pop(d["deal_ticket"])
        assert nd["order"]==d["order_ticket"] and nd["action"]==d["entry"].split("_")[-1].lower()
        assert nd["side"]==d["type"].split("_")[-1].lower()
        for k in ("volume","price","profit","swap","commission"):
            assert Decimal(d[k])==Decimal(nd[k].replace(" ",""))
        d["net"]=sum(src.cents(d[k]) for k in ("profit","commission","swap","fee"))
        cash+=d["net"]
        assert src.cents(nd["balance"])==cash
        book[d["position_id"]].append(d)
    assert not native_deals and len(book)==meta["count"] and set(book)==set(events)==set(caps)==set(sizes)
    assert cash-500000==src.cents(meta["net_usd"])
    # The aborted runs had extra, non-trading observers. Compare the completed prefix byte for byte.
    prefix={}
    for previous in OUT.glob("w33er_"+arm+"_*"):
        raw=previous/"raw_deals_prefix.csv"
        if not raw.exists():
            continue
        frozen=raw.read_bytes().splitlines()
        assert (folder/"raw_deals.csv").read_bytes().splitlines()[:len(frozen)]==frozen
        prefix[previous.name]=len(frozen)-1
    results = []
    for pid,(a,b) in book.items():
        e=events[pid]
        f=e["FILL"]
        short=a["type"]=="DEAL_TYPE_SELL"
        sign=-1 if short else 1
        ms=int(a["time_msc"])
        assert a["setup_id"]==b["setup_id"]==f["setup_id"] and a["volume"]==b["volume"]
        assert a["entry"]=="DEAL_ENTRY_IN" and b["entry"]=="DEAL_ENTRY_OUT"
        ck=checks[f["ema_bar"]]
        assert int(ck["bar"])+60<=int(ck["known"])<=ms//1000
        assert all(abs(float(ck[k])-float(f[k]))<1e-8 for k in ["ema20","lag3"])
        eligible=short and float(ck["ema20"])<float(ck["lag3"])
        if arm=="only":
            assert eligible
        runner=eligible and arm!="fixed"
        assert int(f["runner"])==runner
        entry=src.cents(a["price"])
        risk=sign*(entry-src.cents(f["initial_sl"]))
        risk_money=risk*src.cents(a["volume"])
        size=sizes[pid]
        assert risk>0 and risk_money==src.cents(size["initial_risk_money"])
        assert risk_money<=src.cents(size["effective_budget"])+1
        assert float(size["scale"])==(0.5 if float(size["ratio"])>0.0305 else 1.0)
        assert sign*(src.cents(caps[pid]["peak_price"])-entry)>=risk
        assert src.cents(f["initial_sl"])==src.cents(f["broker_sl"])
        tp=entry+sign*risk*(5 if runner else 1)
        assert tp==src.cents(f["broker_tp"])==src.cents(caps[pid]["selected_tp"])
        hit="ONE_R" in e
        assert hit==("LOCK_CONFIRMED" in e)
        if runner:
            ar=e["ARMED"]
            lock=entry-(risk*15//100 if arm in ("lock","only") else 0)
            assert src.cents(ar["trigger"])==entry-risk and src.cents(ar["lock"])==lock
            if hit:
                h=e["ONE_R"]
                c=e["LOCK_CONFIRMED"]
                assert ms<=int(h["ms"])<=int(c["ms"])<=int(b["time_msc"])
                assert src.cents(h["ask"])<=entry-risk and src.cents(c["broker_sl"])==lock
                assert src.cents(c["broker_tp"])==tp
        else:
            assert not hit and "ARMED" not in e
        net=a["net"]+b["net"]
        kind=b["reason"].removeprefix("DEAL_REASON_")
        elapsed=int(b["time_msc"])-ms
        if kind=="EXPERT" and b["comment"].startswith("W33_DT_TIME"):
            assert elapsed>=src.DAY
            kind="TIME"
        assert kind in ("TP","SL","TIME")
        results.append(dict(arm=arm,pid=pid,setup=a["setup_id"],entry_ms=ms,exit_ms=b["time_msc"],
                            year=src.date(ms).year,side="short" if short else "long",eligible=int(eligible),
                            runner=int(runner),hit=int(hit),entry=entry,risk=risk,volume=a["volume"],
                            exit_price=src.cents(b["price"]),kind=kind,net_cents=net,net_r=net/risk_money))
    src.write_table(folder/"trades.csv",results)
    job.update(status="RECONCILED",events=counts,verified_deals=2*len(results),matched_prefix_deals=prefix,
               hashes={f.name:sha(f) for f in folder.glob("*") if f.is_file() and f.name!="job.json"})
    save(folder/"job.json",job)
    return results


def metrics(arm,label,group):
    amounts=[int(v["net_cents"]) for v in group]
    loss=-sum(min(0,x) for x in amounts)
    profit=sum(max(0,x) for x in amounts)
    best=streak=0
    for m in amounts:
        streak=streak+1 if m<0 else 0
        best=max(best,streak)
    return dict(arm=arm,period=label,n=len(group),net_usd=sum(amounts)/100,wins=sum(v>0 for v in amounts),
                pct=round(100*sum(v>0 for v in amounts)/len(group),2),pf=round(profit/loss,4) if loss else None,
                net_r=round(sum(float(t["net_r"]) for t in group),3),loss_streak=best,
                eligible=sum(int(t["eligible"]) for t in group),hit=sum(int(t["hit"]) for t in group),
                red_after_hit=sum(int(t["hit"]) and int(t["net_cents"])<0 for t in group),
                tp5=sum(int(t["runner"]) and t["kind"]=="TP" for t in group),
                timeout=sum(t["kind"]=="TIME" for t in group))


def compare():
    portfolios={}
    summary=[]
    for folder in sorted(OUT.glob("w33er_*")):
        if not (folder/"native.json").exists():
            continue
        trades=audit(folder)
        arm=trades[0]["arm"]
        assert arm not in portfolios
        portfolios[arm]={t["setup"]:t for t in trades}
        assert len(portfolios[arm])==len(trades)
        for label in ["all",*sorted({t["year"] for t in trades}),"long","short"]:
            group=[t for t in trades if label in ("all",t["year"],t["side"])]
            if group:
                summary.append(metrics(arm,label,group))
    if summary:
        src.write_table(OUT/"comparison.csv",summary)
    if len(portfolios)>1:
        assert len({json.loads((f/"native.json").read_text(encoding="utf-8"))["lower_sha256"]
                    for f in OUT.glob("w33er_*") if (f/"native.json").exists()})==1
    for primary,other in [("lock","fixed"),("lock","be"),("only","lock")]:
        if not {primary,other}<=set(portfolios):
            continue
        left,right=portfolios[other],portfolios[primary]
        pairs=[]
        for key in sorted(left.keys() | right.keys()):
            a,b=left.get(key),right.get(key)
            common=bool(a and b)
            if common:
                assert all(a[k]==b[k] for k in ("entry_ms","entry","risk","eligible"))
            delta=(b["net_cents"] if b else 0)-(a["net_cents"] if a else 0)
            pairs.append(dict(setup=key,common=common,reference=a["pid"] if a else "",**{primary:b["pid"] if b else ""},
                              delta_usd=delta/100,volume_changed=common and a["volume"]!=b["volume"],
                              exit_changed=common and a["exit_ms"]!=b["exit_ms"]))
        src.write_table(OUT/(primary+"_vs_"+other+".csv"),pairs)
    for s in summary:
        if s["period"]=="all":
            print(s)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--batch",default=OUT.name)
    parser.add_argument("--collect",nargs=2,metavar=("TAG","RUNTIME"))
    args=parser.parse_args()
    if not re.fullmatch(r"wave33_ema5r_\d{8}(?:_prior)?", args.batch):
        parser.error("Expected wave33_ema5r_YYYYMMDD with optional _prior suffix")
    OUT=OUT.parent/args.batch
    if args.collect:
        collect(OUT/args.collect[0],Path(args.collect[1]))
    compare()
