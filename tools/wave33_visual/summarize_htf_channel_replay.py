"""Fixed-entry HTF geometry/path diagnostics; offline, never executes MT5."""
from pathlib import Path
import json
import math
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/backtest/analysis/wave33_htf_channels_20261028'
REPLAY = OUT / 'reconstructed'
FMT = '%Y.%m.%d %H:%M:%S'
TF_SECONDS = {'PERIOD_H1':3600, 'PERIOD_H4':14400, 'H1':3600, 'H4':14400}


def wilson(wins, count):
    if not count:
        return np.nan, np.nan
    z=1.959963984540054; p=wins/count; den=1+z*z/count
    center=(p+z*z/(2*count))/den
    half=z*math.sqrt(p*(1-p)/count+z*z/(4*count*count))/den
    return center-half, center+half


def metrics(frame):
    r=frame.net_r.astype(float); wins=int((r>1e-9).sum()); losses=int((r< -1e-9).sum())
    lo,hi=wilson(wins,len(r)); gross_loss=-r[r<0].sum()
    return dict(n=len(r),wins=wins,losses=losses,breakeven=int(len(r)-wins-losses),
        win_rate=wins/len(r) if len(r) else np.nan,win_ci_low=lo,win_ci_high=hi,
        sum_r=float(r.sum()),mean_r=float(r.mean()) if len(r) else np.nan,
        pf_r=float(r[r>0].sum()/gross_loss) if gross_loss>0 else np.nan)


def epoch(stamps):
    # Pandas can preserve microsecond resolution. Normalize explicitly before
    # converting to epoch seconds; dividing a datetime64[us] integer by 1e9 is wrong.
    return stamps.to_numpy(dtype='datetime64[ns]').astype('int64')/1e9


def level(line, at):
    t1=float(line.t1); t2=float(line.t2); p1=float(line.p1); p2=float(line.p2)
    return p1 if t2==t1 else p1+(p2-p1)*(at-t1)/(t2-t1)


def path_stats(line, bars, fill, exit_at, direction, entry, risk, landmark):
    # Full bars only: entry-bar high/low may contain pre-fill prices.
    end=min(exit_at,landmark)
    mask=(bars.bar_time>=fill)&(bars.closed_at<=end)&(bars.known_at<=end)
    g=bars.loc[mask]; empty=dict(path_bars=len(g),cross_favorable=False,cross_adverse=False,
        recross=False,touch_envelope_candidate=False,first_cross_at='',first_cross_direction=0,
        first_recross_at='',first_cross_line_move_dominated=False,last_side_trade=np.nan)
    if not len(g):
        return empty
    close_level=level(line,epoch(g.closed_at)); open_level=level(line,epoch(g.bar_time))
    prev=bars.close.shift().loc[g.index].to_numpy()
    contiguous=(bars.closed_at.shift().loc[g.index].to_numpy()==g.bar_time.to_numpy())
    known_previous=(bars.known_at.shift().loc[g.index].to_numpy()<=g.closed_at.to_numpy())
    valid=contiguous&known_previous&np.isfinite(prev)
    up=valid&(prev<=open_level)&(g.close.to_numpy()>close_level)
    down=valid&(prev>=open_level)&(g.close.to_numpy()<close_level)
    crossed=np.where(up,1,np.where(down,-1,0)); indices=np.flatnonzero(crossed)
    empty['cross_favorable']=bool(np.any(crossed==direction))
    empty['cross_adverse']=bool(np.any(crossed== -direction))
    # Envelope is deliberately a candidate, not proof of intrabar contact.
    empty['touch_envelope_candidate']=bool(np.any((g.low.to_numpy()<=np.maximum(open_level,close_level))&
        (g.high.to_numpy()>=np.minimum(open_level,close_level))))
    empty['last_side_trade']=float(direction*(g.close.iloc[-1]-np.atleast_1d(close_level)[-1])/risk)
    if len(indices):
        first=int(indices[0]); first_direction=int(crossed[first]); row=g.iloc[first]
        empty['first_cross_at']=row.closed_at.strftime(FMT); empty['first_cross_direction']=first_direction
        # A moving diagonal can cross almost-stationary price; record it explicitly.
        open_values=np.broadcast_to(open_level,len(g)); close_values=np.broadcast_to(close_level,len(g))
        empty['first_cross_line_move_dominated']=bool(abs(close_values[first]-open_values[first])>=abs(row.close-prev[first]))
        reverse=indices[crossed[indices]== -first_direction]
        if len(reverse):
            empty['recross']=True; empty['first_recross_at']=g.iloc[int(reverse[0])].closed_at.strftime(FMT)
    return empty


def entry_features(trade, lines):
    d=1 if trade.direction=='LONG' else -1
    result={'sample_id':trade.sample_id,'run':trade.run,'setup_id':trade.setup_id,'direction':trade.direction,
        'entry_month':pd.Timestamp(int(trade.fill_msc),unit='ms').strftime('%Y-%m'),
        'entry_day':pd.Timestamp(int(trade.fill_msc),unit='ms').strftime('%Y-%m-%d'),
        'net_r':float(trade.net_r),'net_cash':float(trade.net_cash)}
    for tf,short in [('PERIOD_H1','h1'),('PERIOD_H4','h4')]:
        g=lines.loc[lines.source_tf.replace({'H1':'PERIOD_H1','H4':'PERIOD_H4'}).eq(tf)].copy()
        diagonal=g.loc[g.line_kind.isin(['TREND_HIGH','TREND_LOW','CHANNEL_BASE','CHANNEL_PARALLEL'])]
        # Same geometry in TL + CHANNEL_BASE must not inflate a trade count.
        result[short+'_lines']=len(g)
        if len(diagonal):
            rooms=diagonal.room_r.astype(float)
            ahead=rooms.loc[rooms>=0]; behind= -rooms.loc[rooms<=0]
            result[short+'_nearest_ahead_r']=float(ahead.min()) if len(ahead) else np.nan
            result[short+'_nearest_behind_r']=float(behind.min()) if len(behind) else np.nan
            result[short+'_ahead_near05']=bool(len(ahead) and ahead.min()<=.5)
            result[short+'_behind_near05']=bool(len(behind) and behind.min()<=.5)
        else:
            result[short+'_ahead_near05']=np.nan; result[short+'_behind_near05']=np.nan
            result[short+'_nearest_ahead_r']=np.nan; result[short+'_nearest_behind_r']=np.nan
        tl=g.loc[g.line_kind.isin(['TREND_HIGH','TREND_LOW'])]
        if len(tl):
            nearest=tl.iloc[int(np.argmin(np.abs(tl.room_r.astype(float).to_numpy())))]
            signed_slope=d*(float(nearest.p2)-float(nearest.p1))/(float(nearest.t2)-float(nearest.t1))
            result[short+'_tl_slope_aligned']=signed_slope>0
        else:
            result[short+'_tl_slope_aligned']=np.nan
        ch=g.loc[g.line_kind.isin(['CHANNEL_BASE','CHANNEL_PARALLEL'])]
        pair=set(ch.line_kind)=={'CHANNEL_BASE','CHANNEL_PARALLEL'} and len(ch)==2
        result[short+'_channel_available']=pair
        if pair:
            levels=ch.line_at_entry.astype(float); lo=levels.min(); hi=levels.max(); px=float(trade.entry_price)
            result[short+'_channel_inside']=lo<=px<=hi
            result[short+'_channel_trade_side_outside']=px>hi if d>0 else px<lo
            result[short+'_channel_wrong_side_outside']=px<lo if d>0 else px>hi
            result[short+'_channel_slope_aligned']=int(ch.iloc[0].channel_direction)*d>0
            result[short+'_channel_fraction_trade']=(px-lo)/(hi-lo) if d>0 else (hi-px)/(hi-lo)
        else:
            for key in ['channel_inside','channel_trade_side_outside','channel_wrong_side_outside','channel_slope_aligned','channel_fraction_trade']:
                result[short+'_'+key]=np.nan
    return result


def main():
    trades=pd.read_csv(REPLAY/'trade_ledger.csv',keep_default_na=False)
    lines=pd.read_csv(REPLAY/'entry_lines.csv',keep_default_na=False)
    assert len(trades)==100 and trades.sample_id.is_unique
    manifest=json.loads((ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text(encoding='utf-8'))
    cache={}
    for run in trades.run.unique():
        b=pd.read_csv(ROOT/manifest[run]['source']['lower_bars']['path'],sep=';')
        for c in ['bar_time','closed_at','known_at']:
            b[c]=pd.to_datetime(b[c],format=FMT)
        assert b.bar_time.is_monotonic_increasing and b.bar_time.is_unique
        assert ((b.closed_at-b.bar_time)==pd.Timedelta(minutes=1)).all()
        cache[run]=b
    features=[]; paths=[]
    for t in trades.itertuples(index=False):
        group=lines.loc[lines.sample_id.eq(t.sample_id)]
        row=entry_features(t,group); fill=pd.Timestamp(int(t.fill_msc),unit='ms'); exit_at=pd.Timestamp(int(t.exit_msc),unit='ms')
        landmark=fill+pd.Timedelta(minutes=30); b=cache[t.run]; d=1 if t.direction=='LONG' else -1
        row['hold_minutes']=(exit_at-fill).total_seconds()/60
        row['landmark30_survived']=exit_at>landmark
        scheduled_start=fill.ceil('min')
        expected=int((landmark.floor('min')-scheduled_start).total_seconds()/60)
        available=b.loc[(b.bar_time>=scheduled_start)&(b.closed_at<=landmark)&(b.known_at<=landmark)]
        row['landmark30_complete']=len(available)==expected and len(available)>0 and all(
            available.bar_time.to_numpy()==pd.date_range(scheduled_start,periods=expected,freq='min').to_numpy())
        row['landmark30_eligible']=row['landmark30_survived'] and row['landmark30_complete']
        row['landmark30_mark_r']=d*(available.close.iloc[-1]-float(t.entry_price))/float(t.original_risk_price) if len(available) else np.nan
        for tf,short in [('PERIOD_H1','h1'),('PERIOD_H4','h4')]:
            gg=group.loc[group.source_tf.replace({'H1':'PERIOD_H1','H4':'PERIOD_H4'}).eq(tf)]
            diag=gg.loc[gg.line_kind.isin(['TREND_HIGH','TREND_LOW','CHANNEL_BASE','CHANNEL_PARALLEL'])]
            nearest=diag.iloc[int(np.argmin(np.abs(diag.room_r.astype(float).to_numpy())))] if len(diag) else None
            near_key=nearest.line_id if nearest is not None else None
            for key in ['cross_adverse','cross_favorable','recross']:
                row[short+'_landmark30_'+key]=np.nan
                row[short+'_whole_'+key]=np.nan
            for line in diag.itertuples(index=False):
                whole=path_stats(line,b,fill,exit_at,d,float(t.entry_price),float(t.original_risk_price),exit_at)
                early=path_stats(line,b,fill,exit_at,d,float(t.entry_price),float(t.original_risk_price),landmark)
                rec={'sample_id':t.sample_id,'source_tf':tf,'line_kind':line.line_kind,'line_id':line.line_id,
                    'net_r':float(t.net_r),'nearest_entry_diagonal':line.line_id==near_key,
                    'landmark30_eligible':row['landmark30_eligible'],
                    **{'whole_'+k:v for k,v in whole.items()}, **{'first30_'+k:v for k,v in early.items()}}
                paths.append(rec)
                if line.line_id==near_key:
                    for key in ['cross_adverse','cross_favorable','recross']:
                        row[short+'_whole_'+key]=whole[key]
                        row[short+'_landmark30_'+key]=early[key] if row['landmark30_eligible'] else np.nan
        features.append(row)
    f=pd.DataFrame(features); p=pd.DataFrame(paths)
    f.to_csv(OUT/'reconstructed_features.csv',index=False,encoding='utf-8-sig')
    p.to_csv(OUT/'reconstructed_line_paths.csv',index=False,encoding='utf-8-sig')
    cells=[]; flags=[s+'_'+x for s in ['h1','h4'] for x in ['ahead_near05','behind_near05','tl_slope_aligned',
        'channel_inside','channel_trade_side_outside','channel_wrong_side_outside','channel_slope_aligned']]
    path_flags=[s+'_'+x for s in ['h1','h4'] for x in ['whole_cross_adverse','whole_cross_favorable','whole_recross',
        'landmark30_cross_adverse','landmark30_cross_favorable','landmark30_recross']]
    for flag in flags+path_flags:
        scope='ENTRY_KNOWN' if flag in flags else ('LANDMARK30_POSTENTRY' if 'landmark' in flag else 'WHOLE_TRADE_POSTOUTCOME')
        groups=[('ALL','ALL',f)]+[('MONTH',m,g) for m,g in f.groupby('entry_month')]
        for dimension,value,g in groups:
            for state in ['TRUE','FALSE','MISSING']:
                mask=g[flag].isna() if state=='MISSING' else g[flag].eq(state=='TRUE')
                cells.append(dict(feature=flag,scope=scope,dimension=dimension,value=value,state=state,**metrics(g.loc[mask])))
    pd.DataFrame(cells).to_csv(OUT/'reconstructed_fixed_cells.csv',index=False,encoding='utf-8-sig')
    # Control for the trivial fact that adverse movement both crosses lines and lowers P&L.
    controls=[]
    survivor=f.loc[f.landmark30_eligible].copy()
    survivor['mark_bucket']=pd.cut(survivor.landmark30_mark_r,[-np.inf,0,1,np.inf],labels=['BELOW_ENTRY','0_TO_1R','ABOVE_1R'])
    for short in ['h1','h4']:
        flag=short+'_landmark30_cross_adverse'
        for bucket,g in survivor.groupby('mark_bucket',observed=False):
            for state in [False,True]:
                controls.append(dict(source_tf=short,mark_bucket=bucket,adverse_cross=state,**metrics(g.loc[g[flag].eq(state)])))
    pd.DataFrame(controls).to_csv(OUT/'landmark30_price_control.csv',index=False,encoding='utf-8-sig')
    base=metrics(f); base['landmark30_survived']=int(f.landmark30_survived.sum())
    base['landmark30_complete']=int(f.landmark30_complete.sum());base['landmark30_eligible']=int(f.landmark30_eligible.sum())
    base['early_exits_at_or_before30']=int((~f.landmark30_survived).sum())
    base['entry_features']=len(flags);base['postentry_features']=len(path_flags)
    base['entry_feature_missing']={k:int(f[k].isna().sum()) for k in flags}
    base['native_runtime_executed']=False;base['cohort']='XAUUSD+ v192 M5->M1 Jan-Mar2025; reconstructed HTF, not native lines'
    base['inference']='exploratory associations; monthly splits are not independent validation; no filters adopted'
    (OUT/'reconstructed_summary.json').write_text(json.dumps(base,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(base,indent=2))


if __name__=='__main__':
    main()
