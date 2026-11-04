"""Frozen pre-W1 structure at first candidate; separate native and archive outcomes.

Offline descriptive study. No terminal, EA, tuning, or source mutation.
"""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030/structure'
RUN=ROOT/'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
OLD=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
FMT='%Y.%m.%d %H:%M:%S'
FLAGS=['retest_prior_outer','breaks_prior_outer','prior_mature','w1_twice_prior_leg','origin_inside_prior_range','w1_ge4h']
NAMES=['過去外縁と同水準','過去外縁を明確更新','先行高安2回連続同方向更新','直前同方向脚の2倍以上','①起点が過去レンジ内部','①の壁時計期間4h以上']


def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for b in iter(lambda:stream.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()


def stamp(v):return pd.to_datetime(v,format=FMT,errors='coerce')


def event_inputs(path,ids):
    needed=['event_at','event_type','setup_id','direction','wave1_start_time','wave1_start_price','wave1_start_known_at',
        'wave1_peak_time','wave1_peak_price','wave1_peak_known_at','wave2_extreme_time','wave2_extreme_price',
        'observed_pivot_time','observed_pivot_known_at','observed_pivot_price','observed_pivot_tf','observed_pivot_label',
        'wave1_revision','h1_direction','entry_price','sl_price','risk_points','signal_at','signal_known_at','wave1_room_r']
    chunks=[];offset=0
    for chunk in pd.read_csv(path,sep=';',dtype=str,keep_default_na=False,usecols=lambda c:c in needed,chunksize=50000):
        chunk['raw_event_row']=np.arange(offset,offset+len(chunk));offset+=len(chunk)
        keep=(chunk.event_type.eq('PIVOT_CONFIRMED')&chunk.observed_pivot_tf.eq('PERIOD_M5')) | (chunk.setup_id.isin(ids)&chunk.event_type.isin(['WAVE1_BREAK','ORDER']))
        chunks.append(chunk.loc[keep])
    e=pd.concat(chunks,ignore_index=True)
    for col in ['event_at','wave1_start_time','wave1_start_known_at','wave1_peak_time','wave1_peak_known_at','observed_pivot_time','observed_pivot_known_at']:
        e[col+'_dt']=stamp(e[col])
    p=e.loc[e.event_type.eq('PIVOT_CONFIRMED')].copy()
    p['p']=pd.to_numeric(p.observed_pivot_price,errors='coerce');p['high']=p.observed_pivot_label.isin(['H','HH','LH'])
    assert p.observed_pivot_label.isin(['H','HH','LH','L','HL','LL']).all()
    return e,p,offset


def history(p,start,first):
    f=p.loc[p.raw_event_row.lt(first.raw_event_row)&p.event_at_dt.le(first.event_at_dt)&
        p.observed_pivot_known_at_dt.le(first.event_at_dt)&p.observed_pivot_time_dt.lt(start)]
    f=f.sort_values(['observed_pivot_time_dt','raw_event_row'])
    ambiguous=set(f.loc[f.observed_pivot_time.duplicated(keep=False),'observed_pivot_time'])
    # Only the last eight alternating runs affect the prefix. Walk backwards
    # through complete same-side runs; equal prices retain the earlier point,
    # exactly matching chronological strict-extreme replacement.
    result=[];resets=int(f.observed_pivot_time.isin(ambiguous).sum())
    cols=['observed_pivot_time','observed_pivot_known_at','observed_pivot_price','event_at','raw_event_row','high','p']
    for v in f.loc[:,cols].iloc[::-1].itertuples(index=False):
        if v.observed_pivot_time in ambiguous:
            break
        point=dict(high=bool(v.high),price=float(v.p),time=v.observed_pivot_time,known=v.observed_pivot_known_at,
            observed=v.event_at,row=int(v.raw_event_row))
        if result and result[-1]['high']==point['high']:
            if (point['high'] and point['price']>=result[-1]['price']) or (not point['high'] and point['price']<=result[-1]['price']):result[-1]=point
        else:
            if len(result)==8:break
            result.append(point)
    return list(reversed(result)),resets


def one(meta,o,first,p,bars):
    sign=1 if meta.direction=='LONG' else -1
    start=o.wave1_start_time_dt;peak=o.wave1_peak_time_dt
    origin=float(o.wave1_start_price);top=float(o.wave1_peak_price);span=sign*(top-origin)
    assert span>0 and start<=peak<=o.event_at_dt and first.event_at_dt<=o.event_at_dt
    assert o.wave1_start_known_at_dt<=o.event_at_dt and o.wave1_peak_known_at_dt<=o.event_at_dt
    assert first.wave1_start_time==o.wave1_start_time and abs(float(first.wave1_start_price)-origin)<1e-7
    pre,resets=history(p,start,first)
    r=dict(meta._asdict(),first_candidate_at=first.event_at,first_candidate_row=int(first.raw_event_row),order_at=o.event_at,order_row=int(o.raw_event_row),
        start_at=o.wave1_start_time,start_known_at=o.wave1_start_known_at,start_price=origin,peak_at=o.wave1_peak_time,peak_known_at=o.wave1_peak_known_at,peak_price=top,
        w1_span=span,w1_minutes=(peak-start).total_seconds()/60,revision=int(float(o.wave1_revision)),extended=int(float(o.wave1_revision))>0,
        prehistory_status='AVAILABLE' if len(pre)==8 else 'INSUFFICIENT_OR_AMBIGUOUS',prehistory_count=len(pre),prehistory_ambiguity_resets=resets,
        pre_history_json=json.dumps(pre,separators=(',',':')),h1_direction=o.h1_direction,
        w1_room_r=sign*(top-float(meta.entry_price))/float(meta.risk_price),w1_ge4h=(peak-start).total_seconds()>=14400)
    observed=bars.loc[bars.bar_time.ge(start)&bars.bar_time.le(peak)&bars.known_at.le(o.event_at_dt)]
    r['w1_observed_m5_bars']=len(observed)
    r['prehistory_known_at_start_count']=sum(stamp(v['known'])<=start for v in pre)
    r['prehistory_max_known']=max((v['known'] for v in pre),default='')
    for k in ['retest_prior_outer','breaks_prior_outer','prior_mature','w1_twice_prior_leg','origin_inside_prior_range',
        'peak_outer_fraction','peak_prior_gap_price','peak_prior_gap_r','origin_location','prior_leg_span','w1_to_prior_leg','prior_same_price','prior_opposite_price','neck_price']:
        r[k]=np.nan
    r.update(prior_same_time='',prior_same_known='',prior_opposite_time='',prior_opposite_known='',peak_band='UNAVAILABLE',prior_leg_status='PREHISTORY_UNAVAILABLE')
    if len(pre)<8:return r
    highs=[v for v in pre if v['high']];lows=[v for v in pre if not v['high']]
    assert len(highs)==len(lows)==4
    same=(max(highs,key=lambda v:(v['price'],v['time'])) if sign==1 else min(lows,key=lambda v:(v['price'],-stamp(v['time']).value)))
    opposite=(min(lows,key=lambda v:(v['price'],-stamp(v['time']).value)) if sign==1 else max(highs,key=lambda v:(v['price'],v['time'])))
    pre_span=sign*(same['price']-opposite['price']);assert pre_span>0
    gap=sign*(top-same['price'])/span
    r.update(prior_same_price=same['price'],prior_same_time=same['time'],prior_same_known=same['known'],
        prior_opposite_price=opposite['price'],prior_opposite_time=opposite['time'],prior_opposite_known=opposite['known'],
        peak_outer_fraction=gap,peak_prior_gap_price=sign*(top-same['price']),peak_prior_gap_r=sign*(top-same['price'])/float(meta.risk_price),retest_prior_outer=abs(gap)<=.10,breaks_prior_outer=gap>.10,
        peak_band='NEAR_PRIOR_EXTREME' if abs(gap)<=.10 else ('BEYOND_PRIOR_EXTREME' if gap>.10 else 'BEFORE_PRIOR_EXTREME'),
        origin_location=sign*(origin-opposite['price'])/pre_span,
        origin_inside_prior_range=.25<sign*(origin-opposite['price'])/pre_span<1,
        prior_mature=all(sign*(x[-j]['price']-x[-j-1]['price'])>0 for x in [highs,lows] for j in [1,2]))
    legs=[sign*(b['price']-a['price']) for a,b in zip(pre,pre[1:]) if a['high']==(sign<0) and b['high']==(sign>0)]
    if legs and legs[-1]>0:
        r.update(prior_leg_status='AVAILABLE',prior_leg_span=legs[-1],w1_to_prior_leg=span/legs[-1],w1_twice_prior_leg=span>=2*legs[-1])
    else:r['prior_leg_status']='NONPOSITIVE_DIRECTIONAL_LEG_UNAVAILABLE'
    valleys=[v['price'] for v in pre if v['high']!=(sign>0) and v['time']>same['time']]+[origin]
    r['neck_price']=min(valleys) if sign>0 else max(valleys)
    return r


def metrics(g):
    n=len(g);v=g.net_r.to_numpy(float)
    result=dict(n=n,wins=int((v>1e-9).sum()),losses=int((v<-1e-9).sum()),net_r=float(v.sum()),mean_r=float(v.mean()) if n else np.nan,
        win_rate=float((v>1e-9).mean()) if n else np.nan,net_cash=float(g.net_cash.sum(min_count=1)),
        risk_price_median=g.risk_price.median(),w1_span_median=g.w1_span.median(),w1_minutes_median=g.w1_minutes.median(),
        w1_room_r_median=g.w1_room_r.median())
    lab=g.rr1_status
    w=int(lab.eq('CONFIRMED_WIN').sum());l=int(lab.eq('CONFIRMED_LOSS').sum())
    result.update(proxy_confirmed_win=w,proxy_confirmed_loss=l,proxy_unknown=n-w-l,
        rr1_proxy_lower=w/n if n and not lab.eq('NOT_PROXY_LABEL').any() else np.nan,
        rr1_proxy_upper=(n-l)/n if n and not lab.eq('NOT_PROXY_LABEL').any() else np.nan)
    return result


def summaries(f):
    cells=[];contrasts=[]
    for (dataset,year),g in f.groupby(['dataset','year']):
        groups=[('ALL','ALL',g),*[("DIRECTION",str(k),v) for k,v in g.groupby('direction')],*[("MONTH",str(k),v) for k,v in g.groupby('entry_month')]]
        for feature in FLAGS+['extended','peak_band']:
            for scope,value,x in groups:
                states=['BEFORE_PRIOR_EXTREME','NEAR_PRIOR_EXTREME','BEYOND_PRIOR_EXTREME','UNAVAILABLE'] if feature=='peak_band' else [False,True,'MISSING']
                for state in states:
                    mask=x[feature].eq(state) if state!='MISSING' else x[feature].isna()
                    cells.append(dict(dataset=dataset,year=year,feature=feature,scope=scope,scope_value=value,state=str(state),**metrics(x.loc[mask])))
        for feature in FLAGS:
            x=g.loc[g[feature].notna()].copy();x['flag']=x[feature].astype(bool)
            yes=x.loc[x.flag];no=x.loc[~x.flag]
            delta=yes.net_r.mean()-no.net_r.mean()
            blocks=pd.to_datetime(x.order_at,format=FMT).dt.to_period('W').astype(str)
            w=pd.DataFrame({'week':blocks,'ysum':x.net_r*x.flag,'yn':x.flag.astype(int),'nsum':x.net_r*(~x.flag),'nn':(~x.flag).astype(int)}).groupby('week').sum().to_numpy()
            rng=np.random.default_rng(10302026+FLAGS.index(feature));boots=[]
            for draw in np.array_split(rng.integers(0,len(w),(10000,len(w))),20):
                sums=w[draw].sum(axis=1);keep=(sums[:,1]>0)&(sums[:,3]>0)
                boots.extend((sums[keep,0]/sums[keep,1]-sums[keep,2]/sums[keep,3]).tolist())
            ci=np.quantile(boots,[.025,.975]) if boots else [np.nan,np.nan]
            family=np.quantile(boots,[.05/(2*len(FLAGS)),1-.05/(2*len(FLAGS))]) if boots else [np.nan,np.nan]
            weighted=[]
            for _,s in x.groupby(['entry_month','direction']):
                a=s.loc[s.flag];b=s.loc[~s.flag]
                if len(a) and len(b):weighted.append((a.net_r.mean()-b.net_r.mean(),min(len(a),len(b))))
            contrasts.append(dict(dataset=dataset,year=year,feature=feature,n_yes=len(yes),n_no=len(no),n_missing=int(g[feature].isna().sum()),
                yes_mean_r=yes.net_r.mean(),no_mean_r=no.net_r.mean(),delta_mean_r=delta,
                week_cluster_95_low=ci[0],week_cluster_95_high=ci[1],six_feature_reference_99_167_low=family[0],six_feature_reference_99_167_high=family[1],
                month_side_standardized_delta=np.average([d for d,n in weighted],weights=[n for d,n in weighted]) if weighted else np.nan,
                overlapping_month_side_cells=len(weighted),weekly_clusters=len(w),bootstrap_reps=10000))
    pd.DataFrame(cells).to_csv(OUT/'fixed_cells.csv',index=False)
    pd.DataFrame(contrasts).to_csv(OUT/'fixed_contrasts.csv',index=False)
    cross=[]
    for (dataset,year,extended),g in f.groupby(['dataset','year','extended']):
        for feature in FLAGS:
            for state in [False,True,'MISSING']:
                mask=g[feature].isna() if state=='MISSING' else g[feature].eq(state)
                cross.append(dict(dataset=dataset,year=year,extended=extended,feature=feature,state=str(state),**metrics(g.loc[mask])))
    pd.DataFrame(cross).to_csv(OUT/'extension_cross_cells.csv',index=False)


def target_geometry(f):
    """Post-hoc explanation of outcome semantics, not a seventh fixed filter."""
    rows=[]
    for (dataset,year),x in f.groupby(['dataset','year']):
        prior_room=pd.to_numeric(x.w1_room_r)-pd.to_numeric(x.peak_prior_gap_r,errors='coerce')
        for definition,values in [('TP_W1_ENDPOINT',pd.to_numeric(x.w1_room_r)),('TP_PRE_W1_OUTER_LEVEL',prior_room)]:
            for state,mask in [('TARGET_NO_FARTHER_THAN_LEVEL',values>=1-1e-9),('TARGET_BEYOND_LEVEL',values<1-1e-9),('MISSING',values.isna())]:
                rows.append(dict(dataset=dataset,year=year,analysis_stage='POSTHOC_MECHANISM_NOT_PRESPECIFIED_FILTER',definition=definition,state=state,**metrics(x.loc[mask])))
    pd.DataFrame(rows).to_csv(OUT/'posthoc_target_geometry.csv',index=False)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    inputs={str(p.relative_to(ROOT)):sha(p) for p in [RUN/'analysis/positions.csv',OLD/'paths/labels_wide.csv']};rows=[];audits=[]
    current=pd.read_csv(RUN/'analysis/positions.csv',keep_default_na=False).query("arm=='off'")
    assert len(current)==356 and current.setup_id.is_unique
    now=pd.DataFrame(dict(dataset='native_v198_2025',year=2025,sample_id=current.setup_id,setup_id=current.setup_id,direction=current.direction,
        entry_month=current.entry_month,entry_at=current.entry_at,entry_price=current.entry_price,risk_price=current.risk_price,
        net_r=current.net_r,net_cash=current.net_cash,rr1_status='NOT_PROXY_LABEL'))
    labels=pd.read_csv(OLD/'paths/labels_wide.csv',keep_default_na=False)
    archive=labels.loc[labels.cohort.isin(['archive_2020_v180B','archive_2023_2024_v180B'])].copy();assert len(archive)==1027
    archive['year']=pd.to_datetime(archive.order_at,format=FMT).dt.year
    old=pd.DataFrame(dict(dataset='archive_v180',year=archive.year,sample_id=archive.sample_id,setup_id=archive.setup_id,direction=archive.direction,
        entry_month=archive.entry_month,entry_at=archive.fill_at,entry_price=archive.entry_price,risk_price=archive.risk_price,
        net_r=archive.actual_net_r,net_cash=np.nan,rr1_status=archive.rr1_status))
    cohorts=[('native_v198_2025',now,RUN/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_events.csv',RUN/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_upper_bars.csv'),
        ('archive2020',old.loc[old.year.eq(2020)],ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/events.csv',ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/upper_bars.csv'),
        ('archive2023_2024',old.loc[old.year.isin([2023,2024])],OLD/'inventory/frozen_v180_2023_2024/events.csv',OLD/'inventory/frozen_v180_2023_2024/upper_bars.csv')]
    for key,meta,events,bars_path in cohorts:
        print(json.dumps({'stage':'cohort_start','cohort':key,'n':len(meta)}),flush=True)
        inputs[str(events.relative_to(ROOT))]=sha(events);inputs[str(bars_path.relative_to(ROOT))]=sha(bars_path)
        e,p,nraw=event_inputs(events,set(meta.setup_id))
        bars=pd.read_csv(bars_path,sep=';',keep_default_na=False)
        for col in ['bar_time','closed_at','known_at']:bars[col]=stamp(bars[col])
        assert bars.bar_time.is_unique
        for m in meta.itertuples(index=False):
            own=e.loc[e.setup_id.eq(m.setup_id)]
            o=own.loc[own.event_type.eq('ORDER')]
            first=own.loc[own.event_type.eq('WAVE1_BREAK')]
            assert len(o)==len(first)==1,(key,m.setup_id,len(o),len(first))
            row=one(m,o.iloc[0],first.iloc[0],p,bars);rows.append(row)
            pre=json.loads(row['pre_history_json'])
            assert all(v['row']<row['first_candidate_row']<row['order_row'] and stamp(v['known'])<=stamp(row['first_candidate_at']) and stamp(v['observed'])<=stamp(row['first_candidate_at']) and stamp(v['time'])<stamp(row['start_at']) for v in pre)
        audits.append(dict(cohort=key,n=len(meta),raw_events=nraw,m5_pivots=len(p),status='PASS_RAW_ORDER_KNOWN_PREFIX'))
        print(json.dumps({'stage':'cohort_complete','cohort':key,'n':len(meta)}),flush=True)
    f=pd.DataFrame(rows);assert len(f)==1383 and not f[['dataset','setup_id']].duplicated().any()
    f.to_csv(OUT/'features.csv',index=False)
    summaries(f)
    target_geometry(f)
    invariants=[]
    for i in f.index[::100]:
        v=f.loc[i];pre=json.loads(v.pre_history_json)
        if len(pre)!=8:continue
        same=float(v.prior_same_price);origin=float(v.start_price);peak=float(v.peak_price);span=float(v.w1_span);sign=1 if v.direction=='LONG' else -1
        assert abs(sign*((peak+100)-(same+100))/span-v.peak_outer_fraction)<1e-9
        assert abs((-sign)*((-peak)-(-same))/span-v.peak_outer_fraction)<1e-9
        invariants.append(dict(sample_id=v.sample_id,translation=True,long_short_mirror=True))
    for file,digest in inputs.items():assert sha(ROOT/file)==digest,file
    audit=dict(status='PASS_CAUSAL_PREFIX_AND_FIXED_FEATURES',n=len(f),cohorts=audits,features=FLAGS,
        source_hashes=inputs,sources_unchanged=True,native_or_tester_started=False,geometry_invariants=len(invariants),
        missing_by_dataset=f.groupby(['dataset','year']).prehistory_status.value_counts().to_dict().__str__(),
        limitations=['first-candidate-known prefix is not necessarily known at wave1 source start','same-bar high/low ambiguity resets prehistory','previously examined data; no untouched OOS','archive exits differ; proxy RR1 labels have uncertainty and fixed-Ask limitations','geometric near-level shape is not completed double top/bottom','six fixed diagnostic comparisons plus month/side/cross views are exploratory; no threshold tuning or promotion'])
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (OUT/'invariants.json').write_text(json.dumps(invariants,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':audit['status'],'n':len(f),'availability':f.groupby(['dataset','year']).prehistory_status.value_counts().to_dict().__str__(),'out':str(OUT)},ensure_ascii=False))


if __name__=='__main__':main()
