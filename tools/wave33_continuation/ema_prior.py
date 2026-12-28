"""Compare two locked v2.09 MT5 reports; keep the account histories separate."""
from collections import Counter
from datetime import datetime, timezone
import json
from statistics import mean, median
from apex_after_one_r import ROOT, cents, write_table
from native_ema import rows, sha

RECENT = ROOT / "reports/backtest/runs/wave33_ema5r_20261228"
OUT = RECENT.with_name(RECENT.name + "_prior")
SOURCES = {"prior": OUT/"w33er_only_1b313194", "recent": RECENT/"w33er_only_a69d81ad"}


def read(folder):
    job = json.loads((folder/"job.json").read_text(encoding="utf-8"))
    assert job["status"] == "RECONCILED"
    for file in ("trades.csv", "native.json", "raw_deals.csv", "relative_cost_risk.csv", "inputs.set"):
        assert sha(folder/file) == job["hashes"][file]
    native = json.loads((folder/"native.json").read_text(encoding="utf-8"))
    sizes = {r["position_id"]:r for r in rows(folder/"relative_cost_risk.csv") if r["phase"]=="FILL"}
    data = list(rows(folder/"trades.csv"))
    assert len(data) == native["count"] == len(sizes)
    assert sum(int(t["net_cents"]) for t in data) == cents(native["net_usd"])
    for t in data:
        dt = datetime.fromtimestamp(int(t["entry_ms"])/1000, timezone.utc)
        size = sizes[t["pid"]]
        assert t["side"]=="short" and t["runner"]=="1"
        t.update(month=dt.strftime("%Y-%m"), weekday="Mon Tue Wed Thu Fri Sat Sun".split()[dt.weekday()],
                 hour=f"{dt.hour:02d}", band=f"{dt.hour//6*6:02d}-{dt.hour//6*6+5:02d}",
                 scale=float(size["scale"]), spread_ratio=float(size["ratio"]),
                 result=t["kind"] if t["hit"]=="1" else "below_1R")
    return data


def metrics(label, dimension, key, data):
    net = [int(t["net_cents"]) for t in data]
    hits = sum(int(t["hit"]) for t in data)
    tps = sum(t["kind"]=="TP" for t in data)
    return dict(sample=label, by=dimension, group=key, n=len(net), wins=sum(v>0 for v in net),
                hit1=hits, tp5=tps, tp_per_hit_pct=round(100*tps/hits,2) if hits else "",
                usd=sum(net)/100, avg_usd=round(sum(net)/100/len(net),2),
                total_R=round(sum(float(t["net_r"]) for t in data),3),
                avg_R=round(mean(float(t["net_r"]) for t in data),5),
                ex_best_usd=(sum(net)-max(net))/100,
                median_elapsed_min=round(median((int(t["exit_ms"])-int(t["entry_ms"]))/60000 for t in data),2),
                median_spread_pct=round(median(t["spread_ratio"] for t in data)*100,2),
                half_size=sum(t["scale"]==0.5 for t in data))


def main():
    groups, months, totals = [], [], []
    stats = {}
    reference = SOURCES["recent"]
    for label, folder in SOURCES.items():
        def inputs(f):
            return [s for s in (f/"inputs.set").read_text().splitlines() if not s.startswith("InpRunTag=")]
        assert inputs(folder) == inputs(reference)
        job = json.loads((folder/"job.json").read_text(encoding="utf-8"))
        assert job["ex5_sha256"] == json.loads((reference/"job.json").read_text(encoding="utf-8"))["ex5_sha256"]
        data = read(folder)
        for dim in ["year","result","weekday","hour","band","scale","hit"]:
            for key in sorted({t[dim] for t in data}):
                groups.append(metrics(label, dim, key, [t for t in data if t[dim]==key]))
        if label == "prior":
            groups.append(metrics(label, "period", "2020-22", [t for t in data if t["year"]<"2023"]))
            groups.append(metrics(label, "period", "after_2020", [t for t in data if t["year"]>"2020"]))
        stats[label] = (mean(int(t["hit"]) for t in data),
                        mean(float(t["net_r"]) for t in data if t["hit"]=="1"),
                        mean(float(t["net_r"]) for t in data if t["hit"]=="0"))
        def month_idx(d):
            y,m,_ = map(int,d.split("."))
            return y*12 + m-1
        count = Counter()
        no_tp = 0
        for idx in range(month_idx(job["start"]), month_idx(job["end_exclusive"])):
            key = f"{idx//12}-{idx%12+1:02d}"
            sub = [t for t in data if t["month"]==key]
            amount = sum(int(t["net_cents"]) for t in sub)
            tp = sum(t["kind"]=="TP" for t in sub)
            state = "idle" if not sub else "green" if amount>0 else "red" if amount<0 else "flat"
            count[state] += 1
            if sub and not tp:
                count["no_tp"] += 1
                count["no_tp_red"] += (amount<0)
                no_tp += amount
            months.append(dict(sample=label, month=key, n=len(sub), tp5=tp, usd=amount/100, state=state))
        raw = list(rows(folder/"raw_deals.csv"))
        parts = {k:sum(cents(t[k]) for t in raw) for k in ("profit","commission","swap","fee")}
        net = sorted(int(t["net_cents"]) for t in data)
        assert sum(parts.values()) == sum(net)
        totals.append(dict(**metrics(label,"all","all",data),
                           **{k:count[k] for k in ("green","red","idle","flat","no_tp","no_tp_red")},
                           no_tp_usd=no_tp/100, ex_top5=sum(net[:-5])/100,
                           **{k:v/100 for k,v in parts.items()}))
    for name, records in (("cohorts",totals),("breakdown",groups),("monthly",months)):
        write_table(OUT/(name+".csv"),records)
    # Symmetric decomposition of E[R] = p * win + (1-p) * loss, where p=P(hit 1R).
    p, w, l = stats["prior"]
    q, v, m = stats["recent"]
    effects = dict(hit_rate=(q-p)*(w+v-l-m)/2, after_hit=(v-w)*(p+q)/2,
                   below_1R=(m-l)*(1-(p+q)/2))
    assert abs(sum(effects.values()) - (q*v+(1-q)*m-p*w-(1-p)*l)) < 1e-9
    write_table(OUT/"effects.csv", [dict(component=k, recent_minus_prior_R_per_trade=round(x,6))
                                    for k,x in effects.items()])


if __name__ == "__main__":
    main()
