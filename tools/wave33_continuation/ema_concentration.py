"""Attribute native returns to exit policies. Outlier deletions do not resize later trades."""
from datetime import datetime, timezone
from native_ema import OUT, rows, src

batch = OUT.parent / "wave33_ema5r_20261228"


def summary(group, period, policy, trades):
    cash = sorted((int(t["net_cents"]) for t in trades), reverse=True)
    winners = [n for n in cash if n > 0]
    gross_loss = -sum(n for n in cash if n < 0)
    months = {}
    for t in trades:
        month = str(src.date(int(t["entry_ms"])))[:7]
        months[month] = months.get(month, 0) + int(t["net_cents"])
    return dict(group=group, period=period, policy=policy, n=len(cash), wins=len(winners),
                net_usd=sum(cash)/100, net_r=round(sum(float(t["net_r"]) for t in trades), 4),
                pf=round(sum(winners)/gross_loss, 4) if gross_loss else None,
                tp5=sum(t["kind"]=="TP" and t["runner"]=="1" for t in trades),
                active_months=len(months), positive_months=sum(v>0 for v in months.values()),
                **{f"without_top_{k}":(sum(cash)-sum(winners[:k]))/100 for k in [1,3,5,10]})


def main():
    result=[]
    inputs=[("earlier",OUT/"w33er_lock_239934ac",2020,1),
            ("current",batch/"w33er_lock_dcc26a6d",2023,12)]
    inputs += [("short_only",p.parent,2023,12) for p in batch.glob("w33er_only_*/trades.csv")]
    for group,folder,year,month in inputs:
        data=list(rows(folder/"trades.csv"))
        for t in data:
            d=datetime.fromtimestamp(int(t["entry_ms"])/1000,timezone.utc)
            t["period"]=(12*(d.year-year)+d.month-month)//12
            assert 0<=t["period"]<3
        for k in [None,0,1,2]:
            period="all" if k is None else f"{year+k}-{month:02d}"
            for policy in ("all","runner","fixed","long","fixed_short"):
                def matches(t):
                    return {"all":True,"runner":t["runner"]=="1","fixed":t["runner"]=="0",
                            "long":t["side"]=="long",
                            "fixed_short":t["side"]=="short" and t["runner"]=="0"}[policy]
                subset=[t for t in data if (k is None or t["period"]==k) and matches(t)]
                if subset:
                    result.append(summary(group,period,policy,subset))
    src.write_table(batch/"concentration.csv",result)


if __name__=="__main__":
    main()
