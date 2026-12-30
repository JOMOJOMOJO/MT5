"""Cross-check the published event extracts without any external logs (Python 3.11+)."""
from collections import Counter
import csv
from decimal import Decimal
from datetime import datetime
from statistics import median

from inputs import OUT, SAME, TAGS, require


def rows(name):
    with (OUT/(name+".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    inputs=rows("inputs")
    require({r["arm"]:r["tag"] for r in inputs}==TAGS,"runs")
    for col in ("lower_bars","upper_bars","events"):
        require(len({r[col] for r in inputs})==(4 if col=="events" else 1),col)
    require(not rows("issues"),"review issues first")
    data=rows("keys")
    keys={r["key"]:r for r in data}
    require(len(data)==len(keys)==4245,"coverage")
    for col in ("origin","level_time","seen"):
        require(len({(r["side"],r[col]) for r in data})==len(data),col)
    skips=rows("competition")
    blocked={(r["arm"],r["key"]):r for r in skips}
    require(len(skips)==len(blocked)==838,"duplicate")
    require(set(blocked)=={(a,k) for k,v in keys.items() for a in TAGS if v[a]==SAME},"skip list")
    for (arm,k),r in blocked.items():
        o=keys[r["owner"]]
        require(o["side"]==r["side"]==keys[k]["side"] and o[arm]==r["owner_result"],k)
        require(o["seen"]==r["owner_start"]<r["start"]==keys[k]["seen"]<=r["release_at"],k)
        require(int(r["break_row"])<int(r["skip_row"])<int(r["release_row"]),k)
        held=r["stage"]=="position"
        require(r["held_at_break"]==(r["owner_sid"] if held else ""),k)
        if held:
            require(o[arm]=="TRADE" and r["owner_signal"]<r["start"],k)
    for f in rows("frequency"):
        a=f["arm"]
        sub=[r for r in skips if r["arm"]==a and
             (f["year"]=="all" or (f["year"],f["side"])==(r["year"],r["side"]))]
        owners=Counter(r["owner"] for r in sub)
        require(len(sub)==int(f["same"]) and len(owners)==int(f["owners"]),f)
        require(sum(n>1 for n in owners.values())==int(f["repeated_owners"]),f)
        for s in ("position","pre_peak","line_known","extending","waiting"):
            require(sum(r["stage"]==s for r in sub)==int(f[s]),f)
    for p in rows("population"):
        a=p["arm"]
        require(int(p["order"])==sum(r[a]=="TRADE" for r in data),a)
        require(int(p["released"])+int(p["order"])==int(p["signals"]),a)
    changes=rows("changes")
    indirect=rows("indirect")
    require([r for r in changes if r["delta"]!="0" and r["path"]!="policy"]==indirect,"subset")
    require(len(indirect)==8 and len({r["key"] for r in indirect})==5,"indirect")
    for p in rows("comparisons"):
        a,b=p["pair"].split("_")
        removed={k for k,v in keys.items() if v[a]=="TRADE" and v[b]!="TRADE"}
        added={k for k,v in keys.items() if v[a]!="TRADE" and v[b]=="TRADE"}
        common=sum(v[a]==v[b]=="TRADE" for v in data)
        require((common,len(removed),len(added))==tuple(int(p[n]) for n in ("common","removed","added")),p)
        sub=[r for r in changes if r["pair"]==p["pair"]]
        require(Counter(r["key"] for r in sub)==Counter(k for k,v in keys.items() if v[a]!=v[b]),p)
        for r in sub:
            k=r["key"]
            require((keys[k][a],keys[k][b])==(r["old"],r["new"]),k)
            require(int(r["delta"])==int(k in added)-int(k in removed),k)
    evidence=rows("evidence")
    for r in indirect:
        a,b=r["pair"].split("_")
        chain=r["chain"].split(">")
        sub=[e for e in evidence if (e["pair"],e["subject"])==(r["pair"],r["key"])]
        require(any(e["key"]==chain[0] and e["event"]=="SKIP" and
                    e["at"]==r["first_branch"] for e in sub),chain)
        if len(chain)>1:
            arm=a if keys[chain[1]][a]==SAME else b
            owner=blocked[arm,chain[1]]
            require(owner["owner"]==chain[0] and owner["stage"]=="position",chain)
            if len(chain)==3:
                ends=[e for e in sub if e["arm"]!=arm and e["key"] in chain[1:] and e["event"]=="INVALIDATE"]
                require(len(ends)==2 and ends[0]["peer"]==ends[1]["sid"] and
                        ends[1]["peer"]==ends[0]["sid"] and ends[0]["at"]==ends[1]["at"],chain)
    for r in rows("minimum"):
        require((Decimal(r["budget"])<Decimal(r["min_budget"]))==(r["phase"]=="SIZE_REJECT"),r)
    for a in TAGS:
        tie=[r for r in rows("boundary") if r["arm"]==a]
        require([r["event"] for r in tie]==["WAVE1_BREAK","SKIP","SIGNAL","SKIP","COMPLETED"]
                and all(r["subject"]=="K2639" for r in tie),a)
    cur=[r for r in skips if r["arm"]=="inside"]
    watch=[r for r in cur if r["stage"]!="position"]
    distinct={r["owner"]:r for r in watch}
    require(len(watch)==175 and len(distinct)==159,"watch")
    require(all(blocked[a,r["key"]]["owner"]==r["owner"] and
                blocked[a,r["key"]]["stage"]!="position" for r in watch for a in TAGS),"owner change")
    print("Current skips / watch / position:",len(cur),len(watch),len(cur)-len(watch))
    print("Watch owners / eventual signal / eventual trade:",len(distinct),
          sum(bool(r["owner_signal"]) for r in distinct.values()),sum(r["owner_result"]=="TRADE" for r in distinct.values()))
    def elapsed(r):
        return (datetime.fromisoformat(r["release_at"].replace(".","-"))-
                datetime.fromisoformat(r["start"].replace(".","-"))).total_seconds()

    print("Watch by side / median seconds to release / no later signal:",
          Counter(r["side"] for r in watch),median(map(elapsed,watch)),sum(not r["owner_signal"] for r in watch))
    repeats=Counter(r["owner"] for r in watch)
    print("Watch-only multiplicity / later results of repeat owners:",Counter(repeats.values()),
          Counter(distinct[k]["owner_result"] for k,n in repeats.items() if n>1))
    print("Same skip but different owner:",[k for k in keys if
          len({blocked[a,k]["owner"] for a in TAGS if (a,k) in blocked})>1])
    print("Later equal price with different pivot:",[(r["key"],v["key"]) for r in cur for v in data
          if r["side"]==v["side"] and keys[r["key"]]["level"]==v["level"] and r["start"]<v["seen"]])
    print("PASS: published tables only")


if __name__=="__main__":
    main()
