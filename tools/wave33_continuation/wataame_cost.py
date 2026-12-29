"""Offline frozen exposure audit. No trading API or new price retrieval."""
import argparse
import ast
import csv
import hashlib
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "reports/backtest"
OUT = BASE / "analysis/wave33_wataame_cost_03"
H1 = BASE / "runs/wave33_wataame_h1_01"
OLD = BASE / "runs/wave33_maturity_20261229"
ARMS = {"A": OLD/"w33both_70363541", "AB": OLD/"w33both_70363542", "inside": H1/"w33both_935a8e01"}
MONTHS = pd.period_range("2023-12", "2026-11", freq="M").astype(str)
EXTRA = (0., .01, .02, .04, .08)
SYMBOLS = ("AUDUSD", "USDCAD", "USDCHF")
FILES = set()
if not __debug__:
    raise RuntimeError("Assertions required")


def source(path, **kwargs):
    FILES.add(path)
    return pd.read_csv(path, **kwargs)


def same(x, y):
    np.testing.assert_allclose(x, y, atol=1e-7, rtol=0, equal_nan=False)


def frozen(path):
    # The unquoted reason includes semicolons. Parse only the known frozen event.
    FILES.add(path)
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as fp:
        stream = csv.reader(fp, delimiter=";")
        fields = next(stream)
        for row in stream:
            if row[3] != "DAYTRADE_RISK_FROZEN":
                continue
            assert row[4:7] == ["actual weighted fill", " first fill deadline", " original SL and monetary R immutable"]
            rows.append(dict(zip(fields, row[:4]+[";".join(row[4:7])]+row[7:], strict=True)))
    return pd.DataFrame(rows).set_index("setup_id")


def load_arm(arm, folder):
    def log(key):
        return source(folder / f"{folder.name}_{key}.csv", sep=";")

    cfg = folder/(folder.name+"_config.csv")
    FILES.add(cfg)
    with cfg.open(encoding="utf-8-sig") as fp:
        lines = fp.read().splitlines()
        assert "point;0.01" in lines and "tick_size;0.01" in lines
    p = source(folder/"both_positions.csv").set_index("setup")
    p = p.rename(columns={"profit":"net_usd", "mode":"method"})
    assert len(p)=={"A":571,"AB":459,"inside":524}[arm]
    assert p.index.is_unique
    assert p.pid.is_unique and p["at"].str[:7].isin(MONTHS).all()
    assert p["at"].is_monotonic_increasing
    p["month"] = p["at"].str[:7]
    period = (p.month.str[:4].astype(int) - (p.month.str[5:] != "12").astype(int)).astype(str) + "-12"
    assert (period == p["sample"]).all() and ((p.delay <= 8) == p.early).all()
    p["timing"] = np.where(p.early == 1, "up_to_8m", "over_8m")
    p["arm"] = arm
    deals = log("raw_deals")
    assert len(deals) == 2*len(p) and deals.deal_ticket.is_unique
    sizes = log("relative_cost_risk")
    risk = frozen(folder / f"{folder.name}_daytrade.csv")
    assert risk.index.is_unique and set(risk.index) == set(p.index)
    risk = risk.loc[p.index]

    def align(group):
        rows = group.set_index("setup_id")
        assert rows.index.is_unique and set(rows.index) == set(p.index)
        return rows.loc[p.index]

    opening = align(deals[deals.entry == "DEAL_ENTRY_IN"])
    closing = align(deals[deals.entry == "DEAL_ENTRY_OUT"])
    order = align(sizes[sizes.phase == "SIZE_READY"])
    fill = align(sizes[sizes.phase == "FILL"])
    for rec in (opening, closing, risk, fill):
        same(rec.position_id.astype(int), p.pid)
    assert (closing.time_msc >= opening.time_msc).all()
    assert (pd.to_datetime(opening.time_msc, unit="ms") == pd.to_datetime(p["at"])).all()
    assert (closing.reason.eq("DEAL_REASON_TP") == p.tp).all()
    same(opening.volume, closing.volume)
    same(opening.volume, fill.filled_volume)
    same(opening.price, risk.entry.astype(float))
    same(order.original_sl, risk.original_sl.astype(float))
    same(fill.initial_risk_money, risk.initial_risk_money.astype(float))
    p["risk_usd"] = fill.initial_risk_money
    assert (p.risk_usd > 0).all()
    for col in ("profit","commission","swap","fee"):
        p[col] = opening[col] + closing[col]
    assert (p.delay>=0).all() and p.method.isin(["SIMPLE_REACTION_BREAK","NORMALIZED_COUNTERTREND"]).all()
    same(p.net_usd, p.profit+p.commission+p.swap+p.fee)
    same(p.net_r, p.net_usd/p.risk_usd)
    p["gross_r"] = p.profit/p.risk_usd
    p["cost_r"] = -(p.commission+p.swap+p.fee)/p.risk_usd
    same(p.net_r, p.gross_r-p.cost_r)
    d = np.where(p.side == "buy", 1, -1)
    same(order.direction, d)
    p["sl_pt"] = order.request_risk_points
    p["spread_pt"] = order.request_spread_points
    same(p.sl_pt, d*(order.entry_now-order.original_sl)*100)
    same(p.spread_pt / p.sl_pt, order.ratio)
    assert (p.sl_pt > 0).all() and (p.spread_pt >= 0).all()
    p["spread_ratio"] = order.ratio
    p["half"] = order.scale.eq(.5)
    same(order.scale, np.where(order.ratio > .0305, .5, 1.))
    p["entry_diff_pt"] = (d*(opening.price-order.entry_now)*100).round(6)
    target = risk.broker_tp.astype(float)
    same(target, opening.price*2-order.original_sl)
    expected = target.where(closing.reason.eq("DEAL_REASON_TP"), order.original_sl)
    mask = closing.reason.isin(["DEAL_REASON_TP", "DEAL_REASON_SL"])
    p["exit_diff_pt"] = (d*(closing.price-expected)*100).round(6).where(mask)
    p["exit_type"] = closing.reason.str.replace("DEAL_REASON_", "", regex=False)
    p["exit_diff_r"] = p.exit_diff_pt / (risk.fixed_risk_price.astype(float)*100)
    same(p.gross_r[mask], d[mask]*(closing.price-opening.price)[mask]/risk.fixed_risk_price.astype(float)[mask])
    return p.reset_index()


def pf(x):
    loss = -x[x < 0].sum()
    return x[x > 0].sum()/loss if loss else np.nan


@cache
def draws(n):
    return np.random.default_rng(332526).integers(0,n,(10000,n))


def resample(g, months):
    tab = g.groupby("month").net_r.agg(["sum", "size"]).reindex(months, fill_value=0)
    sums, sizes = tab.to_numpy()[draws(len(months))].sum(axis=1).T
    return sums[sizes > 0]/sizes[sizes > 0]


def splits(g):
    yield "all", "all", g
    for group in ["sample","side","method","timing","sample+side","sample+side+method","method+timing"]:
        for key, sub in g.groupby(group.split("+")):
            yield group, "/".join(key if isinstance(key,tuple) else [key]), sub


def stress(g, arm, group, key):
    n = len(g)
    months = MONTHS
    if group.startswith("sample"):
        m = MONTHS.get_loc(key.split("/")[0])
        months = MONTHS[m:m+12]
    boot = resample(g, months)
    lo, hi = np.quantile(boot,[.025,.975])
    for cost in EXTRA:
        r = g.net_r-cost
        usd = g.net_usd - cost*g.risk_usd
        same(usd/g.risk_usd, r)
        q05,q25,q50,q75,q95 = np.quantile(r,[.05,.25,.5,.75,.95])
        yield dict(arm=arm,group=group,scope=key,extra_r=cost,n=n,n_per_month=n/len(months),
                   wins=int((r>0).sum()),positive_pct=(r>0).mean()*100,mean_r=r.mean(),sum_r=r.sum(),
                   ci_low=lo-cost,ci_high=hi-cost,valid_draws=len(boot),pf_usd=pf(usd),pf_r=pf(r),
                   added_usd=cost*g.risk_usd.sum(),net_usd=usd.sum(),sd_r=r.std(),
                   q05=q05,q25=q25,median=q50,q75=q75,q95=q95)


def measured(g, arm, group, key):
    return dict(arm=arm,group=group,scope=key,n=len(g),profit_usd=g.profit.sum(),commission=g.commission.sum(),
                swap=g.swap.sum(),fee=g.fee.sum(),net_usd=g.net_usd.sum(),risk_usd=g.risk_usd.sum(),
                gross_mean_r=g.gross_r.mean(),commission_cost_r=(-g.commission/g.risk_usd).mean(),
                swap_cost_r=(-g.swap/g.risk_usd).mean(),fee_cost_r=(-g.fee/g.risk_usd).mean(),
                explicit_cost_r=g.cost_r.mean(),net_mean_r=g.net_r.mean(),
                zero_mean_extra_r=g.net_r.mean(),zero_usd_extra_r=g.net_usd.sum()/g.risk_usd.sum(),
                median_delay_min=g.delay.median(),median_spread_pt=g.spread_pt.median(),
                median_sl_pt=g.sl_pt.median(),median_spread_pct=g.spread_ratio.median()*100,
                p90_spread_pct=g.spread_ratio.quantile(.9)*100,half_n=int(g.half.sum()),
                half_pct=g.half.mean()*100,entry_diff_n=int(g.entry_diff_pt.ne(0).sum()),
                non_sl_tp_n=int(g.exit_diff_pt.isna().sum()))


def analyse():
    results, stats, monthly, execution, paired = [], [], [], [], {}
    ref = source(H1/"comparison.csv")
    for arm, folder in ARMS.items():
        p = load_arm(arm,folder)
        for group, key, g in splits(p):
            results.extend(stress(g, arm, group, key))
            stats.append(measured(g, arm, group, key))
        for k, g in p.groupby("exit_type"):
            execution.append(dict(arm=arm,exit=k,n=len(g),measured=g.exit_diff_pt.count(),
                                  worse=(g.exit_diff_pt<0).sum(),same=(g.exit_diff_pt==0).sum(),
                                  better=(g.exit_diff_pt>0).sum(),median_pt=g.exit_diff_pt.median(),
                                  mean_pt=g.exit_diff_pt.mean(),sum_signed_r=g.exit_diff_r.sum(min_count=1)))
        for m in MONTHS:
            g = p[p.month == m]
            monthly.append(dict(arm=arm,month=m,n=len(g),buy=g.side.eq("buy").sum(),
                                sell=g.side.eq("sell").sum(),risk_usd=g.risk_usd.sum(),
                                net_usd=g.net_usd.sum(),sum_r=g.net_r.sum(),mean_r=g.net_r.mean()))
        paired[arm] = resample(p, MONTHS)
        assert len(paired[arm]) == 10000
    table = pd.DataFrame(results)
    base = table[table.extra_r == 0]
    for row in ref.itertuples():
        label = "/".join(ast.literal_eval(row.scope)) if row.scope.startswith("(") else row.scope
        m = base[(base.arm==row.arm)&(base.scope==label)]
        assert len(m)==1
        same(m.iloc[0][["n","wins","net_usd","mean_r","sum_r","pf_usd"]].astype(float).values,
             [row.count,row.wins,row.net,row.mean_r,row.total_r,row.pf])
    for arm in ARMS:
        for cost in EXTRA:
            group = table[(table.arm==arm)&(table.extra_r==cost)]
            all_row = group[group.group=="all"].iloc[0]
            for axis, part in group.groupby("group"):
                same(part[["n","wins","sum_r","added_usd","net_usd"]].sum().values,
                     all_row[["n","wins","sum_r","added_usd","net_usd"]].astype(float).values)
            zero = base[(base.arm==arm)&(base.group=="all")].iloc[0]
            same(all_row.sum_r,zero.sum_r-cost*all_row.n)
            same(all_row.net_usd,zero.net_usd-all_row.added_usd)
    diffs = []
    for arm in ("A","AB"):
        lo, hi = np.quantile(paired["inside"]-paired[arm],[.025,.975])
        means = base[base.group=="all"].set_index("arm").mean_r
        diffs.append(dict(reference=arm,inside_minus_ref=means["inside"]-means[arm],ci_low=lo,ci_high=hi))
    return {"sensitivity":table, "measured":pd.DataFrame(stats), "months":pd.DataFrame(monthly),
            "execution":pd.DataFrame(execution), "paired":pd.DataFrame(diffs)}


def inventory(base, path):
    """One-time directory metadata snapshot. No TKC/HCC contents are opened."""
    rows = []
    for sym in SYMBOLS:
        for part, ext in (("ticks","tkc"),("history","hcc")):
            directory = base/part/sym
            if not directory.is_dir():
                raise FileNotFoundError(directory)
            for item in sorted(directory.glob("*."+ext)):
                if item.stem.isdigit():
                    rows.append((sym,ext,item.stem,item.stat().st_size))
    with path.open("x",encoding="utf8",newline="") as fp:
        out = csv.writer(fp, lineterminator="\n")
        out.writerow(["symbol","type","period","bytes"])
        out.writerows(rows)


def quality():
    audit = ROOT/"reports/research/multiasset_20261016/data"
    coverage = source(audit/"audit.csv")
    inv = source(OUT/"local_inventory.csv")
    assert set(inv.symbol)==set(SYMBOLS)
    rows = []
    for sym in SYMBOLS:
        cache = inv[(inv.symbol==sym)&(inv.type=="tkc")].sort_values("period")
        months = pd.to_datetime(cache.period.astype(str), format="%Y%m")
        missing = pd.date_range(months.min(),months.max(),freq="MS").difference(months)
        for tf in ("M1","M5"):
            info = coverage[(coverage.symbol==sym)&(coverage.timeframe==tf)].iloc[0]
            m = source(audit/sym/(tf+".coverage.csv"))
            gaps = source(audit/sym/(tf+".gaps.csv"))
            assert m.rows.sum() == info.development_rows and len(gaps)==info.noncontiguous_intervals
            assert (m.rows>0).sum()==info.months_with_data
            assert (gaps.next_time-gaps.previous_time==gaps.seconds).all()
            parquet = audit/sym/(tf+".parquet")
            # Only check byte identity. Do not load prices or other features.
            try:
                with parquet.open("rb") as fp:
                    status = "MATCH" if hashlib.file_digest(fp,"sha256").hexdigest()==info.sha256 else "NOT_MATCHED"
            except OSError:
                status = "UNVERIFIED"
            rows.append(dict(symbol=sym,tf=tf,source_file_hash=status,
                first=pd.Timestamp(info.first_development_time,unit="s"),
                last=pd.Timestamp(info.last_development_time,unit="s"),rows=info.development_rows,
                months=int((m.rows>0).sum()),zero_months="|".join(m.loc[m.rows==0,"month"]) or "none",
                gaps=len(gaps),up_to_1h=int((gaps.seconds<=3600).sum()),longest_s=int(gaps.seconds.max()),
                nonpositive_spread_rows=info.nonpositive_spread_rows,duplicates=info.duplicates,
                invalid_ohlc=info.invalid_ohlc,tkc_start=cache.period.min(),tkc_end=cache.period.max(),
                tkc_files=len(cache),tkc_missing="|".join(missing.strftime("%Y%m")) or "none",
                zero_bytes=(cache.bytes==0).sum(),tick_completeness="UNKNOWN"))
    tick = source(ROOT/"reports/analysis/tick_shock/technical_4m2m_real/collection_tick_quality.csv")
    tick = tick.loc[tick.symbol.isin(SYMBOLS),["month","symbol","collection_qa","fallback_status",
                                               "fallback_minutes","total_minute_bars","fraction"]].copy()
    assert len(tick)==18 and not tick.duplicated(["month","symbol"]).any()
    known = tick.fallback_status.eq("OBSERVED")
    assert tick.fallback_minutes[~known].isna().all()
    same(tick.fallback_minutes[known]/tick.total_minute_bars[known],tick.fraction[known])
    return {"fx_coverage":pd.DataFrame(rows), "fx_tick_quality":tick}


def outputs():
    data = {**analyse(), **quality()}
    for key, table in data.items():
        yield key+".csv",table.to_csv(index=False, float_format="%.10f", lineterminator="\n").encode()
    lines = []
    for file in sorted(FILES):
        contents = file.read_bytes().replace(b"\r\n", b"\n")
        lines.append(hashlib.sha256(contents).hexdigest()+"  "+file.relative_to(ROOT).as_posix())
    yield "inputs.sha256", ("\n".join(lines)+"\n").encode()


def main():
    cli = argparse.ArgumentParser()
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--snapshot",type=Path,help="Existing broker directory. Create metadata once.")
    action.add_argument("--verify",action="store_true")
    cli.add_argument("--out",type=Path,default=OUT)
    args = cli.parse_args()
    path = args.out
    if args.snapshot:
        inventory(args.snapshot,path/"local_inventory.csv")
        return
    if not args.verify:
        if path.resolve()!=OUT.resolve() and path.exists() and any(path.iterdir()):
            raise RuntimeError("Select an empty output directory")
        path.mkdir(exist_ok=True,parents=True)
    for name, blob in outputs():
        if args.verify:
            assert (path/name).read_bytes()==blob, name
        else:
            (path/name).write_bytes(blob)
    print("PASS: 3 frozen arms, 1554 round trips, 5 scenarios, 3 FX metadata audits.")


if __name__=="__main__":
    main()
