"""Separate arithmetic/path reconstruction for saved-bar continuation labels."""
from pathlib import Path
import hashlib
import json
from collections import Counter
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030'
OUT=BASE/'continuation'
OLD=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
RUN=ROOT/'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
FMT='%Y.%m.%d %H:%M:%S'
FLAGS=['retest_prior_outer','breaks_prior_outer','prior_mature','w1_twice_prior_leg','origin_inside_prior_range','w1_ge4h','extended']


def normalized(v):return str(v) if str(v) in ['True','False'] else 'NA'


def replay(row,bars,fill_msc):
    if str(row.target_ahead)=='False':return 'ALREADY_BEYOND_AT_ENTRY','ALREADY_BEYOND'
    begin=pd.Timestamp(int(fill_msc),unit='ms').floor('min')
    schedule=pd.date_range(begin,periods=1441,freq='min')
    path=bars.reindex(schedule)
    sign=1 if row.direction=='LONG' else -1
    shift=float(row.assumed_ask_minus_bid);target=float(row.target_price);stop=float(row.initial_sl)
    possible=set()
    for i,(op,high,low) in enumerate(path.itertuples(index=False,name=None)):
        if not np.isfinite(op):possible.add('UNKNOWN');break
        op+=shift;high+=shift;low+=shift
        target_hit=sign*((high if sign>0 else low)-target)>=-1e-9
        stop_hit=sign*((low if sign>0 else high)-stop)<=1e-9
        if i in [0,1440]:
            if target_hit:possible.add('TP')
            if stop_hit:possible.add('SL')
            if i==1440:possible.add('TIMEOUT');break
            continue
        open_target=sign*(op-target)>=-1e-9;open_stop=sign*(op-stop)<=1e-9
        assert not(open_target and open_stop)
        if open_target or open_stop:possible.add('TP' if open_target else 'SL');break
        if target_hit or stop_hit:
            if target_hit:possible.add('TP')
            if stop_hit:possible.add('SL')
            break
    if 'UNKNOWN' in possible:status='CENSORED'
    elif len(possible)>1:status='AMBIGUOUS'
    else:status={'TP':'CONFIRMED_WIN','SL':'CONFIRMED_LOSS','TIMEOUT':'TIMEOUT'}[next(iter(possible))]
    return status,'|'.join(sorted(possible))


def main():
    f=pd.read_csv(BASE/'structure/features.csv',keep_default_na=False).set_index('sample_id')
    primary=pd.read_csv(OUT/'target_labels_primary.csv',keep_default_na=False)
    labels=pd.read_csv(OUT/'target_labels_all_models.csv',keep_default_na=False)
    cells=pd.read_csv(OUT/'target_summary_year_direction_flags.csv',keep_default_na=False)
    counts=Counter();errors=[]
    def check(ok,name):
        counts[name]+=1
        if not bool(ok):errors.append(name)
    check(len(f)==1383 and len(primary)==2766,'denominator')
    check(not primary.duplicated(['sample_id','target_name']).any(),'unique_target_pair')
    check(set(primary.sample_id)==set(f.index),'same_original_entries')
    for r in labels.itertuples(index=False):
        source=f.loc[r.sample_id];sign=1 if r.direction=='LONG' else -1
        target=float(source.peak_price)+(sign*.5*float(source.w1_span) if r.target_name=='W1_PLUS_HALF_SPAN' else 0)
        check(abs(float(r.target_price)-target)<1e-7,'target_formula')
        rr=sign*(target-float(source.entry_price))/float(source.risk_price)
        check(abs(float(r.target_rr)-rr)<1e-7,'target_r_formula')
        check(str(r.target_ahead)==str(sign*(target-float(source.entry_price))>1e-9),'ahead_flag')
        check(pd.Timestamp(r.w1_peak_known_at)<=pd.Timestamp(r.order_at),'target_known_before_order')
        for flag in FLAGS:check(normalized(getattr(source,flag))==str(getattr(r,flag)),'fixed_features_copied')
        if r.status=='ALREADY_BEYOND_AT_ENTRY':check(not bool(r.target_ahead),'already_not_new_win')
    mixed=primary.copy();mixed['price_model']='PRIMARY_LONG_BID_SHORT_FIXED_ENTRY_SPREAD_PROXY'
    allviews=pd.concat([labels,mixed],ignore_index=True)
    groups={k:g for k,g in allviews.groupby(['dataset','year','price_model','target_name'])}
    for c in cells.itertuples(index=False):
        g=groups[(c.dataset,c.year,c.price_model,c.target_name)]
        if c.direction!='ALL':g=g.loc[g.direction.eq(c.direction)]
        if c.feature!='ALL':g=g.loc[g[c.feature].astype(str).eq(c.group)]
        states=g.status.value_counts();n=len(g);ahead=g.target_ahead.astype(str).eq('True')
        known=dict(n_all=n,n_target_ahead=int(ahead.sum()),n_already_beyond=int(states.get('ALREADY_BEYOND_AT_ENTRY',0)),
            n_target_first=int(states.get('CONFIRMED_WIN',0)),n_sl_first=int(states.get('CONFIRMED_LOSS',0)),
            n_timeout=int(states.get('TIMEOUT',0)),n_ambiguous=int(states.get('AMBIGUOUS',0)),n_censored=int(states.get('CENSORED',0)))
        for name,value in known.items():check(int(getattr(c,name))==value,'summary_state_count')
        w=known['n_target_first'];unresolved=g.status.isin(['AMBIGUOUS','CENSORED'])
        may_hit=g.possible_results.astype(str).str.contains('TP|UNKNOWN',regex=True)
        upper=w+int((unresolved&may_hit).sum());n_ahead=known['n_target_ahead']
        for name,value in [('reach_lower_all',w/n if n else None),('reach_upper_all',upper/n if n else None),
            ('reach_lower_target_ahead',w/n_ahead if n_ahead else None),('reach_upper_target_ahead',upper/n_ahead if n_ahead else None)]:
            actual=getattr(c,name);check(actual=='' if value is None else abs(float(actual)-value)<1e-12,'summary_bounds')
        rr=g.loc[ahead,'target_rr'].astype(float)
        for name,value in [('target_rr_median',rr.median()),('target_rr_mean',rr.mean())]:
            actual=getattr(c,name);check(actual=='' if len(rr)==0 else abs(float(actual)-value)<1e-9,'summary_distance')
    archived_meta=pd.read_csv(OLD/'paths/metadata.csv',keep_default_na=False).set_index('sample_id')
    native=pd.read_csv(RUN/'analysis/positions.csv').query("arm=='off'").set_index('setup_id')
    replay_rows=[]
    sources=[('native_v198_2025',None,RUN/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_lower_bars.csv'),
        ('archive_v180',2020,ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv'),
        ('archive_v180',2023,OLD/'inventory/frozen_v180_2023_2024/lower_bars.csv')]
    for dataset,year,path in sources:
        g=labels.loc[labels.dataset.eq(dataset)]
        if year==2020:g=g.loc[g.year.eq(2020)]
        elif year==2023:g=g.loc[g.year.isin([2023,2024])]
        selected=set(g.iloc[np.linspace(0,len(g)-1,30,dtype=int)].index)
        for status in ['AMBIGUOUS','CENSORED','ALREADY_BEYOND_AT_ENTRY']:
            selected.update(g.loc[g.status.eq(status)].head(5).index)
        bars=pd.read_csv(path,sep=';',usecols=['bar_time','open','high','low'])
        bars.index=pd.to_datetime(bars.pop('bar_time'),format=FMT);bars=bars[['open','high','low']]
        for r in labels.loc[sorted(selected)].itertuples(index=False):
            msc=int(native.loc[r.setup_id].entry_msc) if dataset=='native_v198_2025' else int(archived_meta.loc[r.sample_id].fill_msc)
            status,possible=replay(r,bars,msc)
            check(status==r.status and possible==r.possible_results,'separate_raw_m1_path_replay')
            replay_rows.append(dict(sample_id=r.sample_id,target_name=r.target_name,model=r.price_model,status=status,possible_results=possible))
        del bars
    audit=json.loads((OUT/'audit.json').read_text(encoding='utf-8'))
    for relative,expected in audit['source_hashes'].items():
        p=ROOT/relative;h=hashlib.sha256()
        with p.open('rb') as stream:
            for b in iter(lambda:stream.read(4*1024*1024),b''):h.update(b)
        check(h.hexdigest()==expected,'source_hash_unchanged')
    result=dict(status='PASS_SEPARATE_CONTINUATION_RECONCILIATION' if not errors else 'FAIL',
        source_entries=1383,primary_labels=len(primary),all_models_labels=len(labels),checks=dict(counts),total_checks=sum(counts.values()),
        raw_path_replay_samples=len(replay_rows),differences=errors,native_or_tester_started=False,
        scope='All fixed target/feature copies, all summary state counts/bounds/distances; deterministic raw M1 replay subset',
        limitations=['Not native tick or Ask-path execution','Subset path replay is not all-path independent reproduction','Exploratory labels added after fixed-feature results; no causal or promotion claim'])
    (BASE/'continuation_reconciliation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    pd.DataFrame(replay_rows).to_csv(BASE/'continuation_replay_samples.csv',index=False)
    print(json.dumps({k:result[k] for k in ['status','total_checks','raw_path_replay_samples','differences']},ensure_ascii=False))
    assert not errors,errors[:10]


if __name__=='__main__':main()
