"""Causal broad features with frozen 2020 quantile cuts; offline only."""
from pathlib import Path
import json,hashlib,shutil
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
OUT=BASE/'multiyear'
FMT='%Y.%m.%d %H:%M:%S'

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()

def freeze():
 m=json.loads((BASE/'inventory/v180_2023_2024_freeze.json').read_text(encoding='utf-8'))
 target=BASE/'inventory/frozen_v180_2023_2024';target.mkdir(exist_ok=True)
 result={}
 for k in ['config','events','lower_bars','upper_bars']:
  src=Path(m['source'][k]['path']);dst=target/(k+'.csv')
  assert sha(src)==m['source'][k]['sha256'],k
  if not dst.exists():shutil.copyfile(src,dst)
  assert sha(dst)==m['source'][k]['sha256'],k
  result[k]={'path':dst.relative_to(ROOT).as_posix(),'sha256':sha(dst)}
 (BASE/'inventory/cohort_manifest.json').write_text(json.dumps({'cohort':'archive_2023_2024_v180B','source':result,'code_identity':'unverified_contemporaneous_EX5','config_strategy_match_2020':True},indent=2),encoding='utf-8')
 return result

def ema_sma_seed(s,n):
 out=pd.Series(np.nan,index=s.index)
 if len(s)>=n:
  tmp=s.iloc[n-1:].copy();tmp.iloc[0]=s.iloc[:n].mean()
  out.iloc[n-1:]=tmp.ewm(alpha=2/(n+1),adjust=False).mean()
 return out

def bars(p):
 f=pd.read_csv(p,sep=';')
 for c in ['bar_time','closed_at','known_at']:f[c]=pd.to_datetime(f[c],format=FMT)
 assert f.bar_time.is_unique and f.bar_time.is_monotonic_increasing
 assert ((f.closed_at-f.bar_time)==pd.Timedelta(minutes=1)).all()
 assert (f.known_at>=f.closed_at).all()
 assert (f.high>=f[['open','close','low']].max(axis=1)).all()
 assert (f.low<=f[['open','close','high']].min(axis=1)).all()
 return f.set_index('bar_time')

def aggregate(b,n):
 if n==1:return b.copy(),0
 x=b.copy();x['bin']=x.index.floor(f'{n}min')
 g=x.groupby('bin',sort=True)
 a=g.agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),known_at=('known_at','max'),count=('close','size'))
 rejected=int((a['count']!=n).sum());a=a.loc[a['count']==n].drop(columns='count')
 a['closed_at']=a.index+pd.Timedelta(minutes=n)
 return a,rejected

def indicators(b):
 x=b.copy();c=x.close;delta=c.diff();width=x.high-x.low
 tr=pd.concat([width,(x.high-c.shift()).abs(),(x.low-c.shift()).abs()],axis=1).max(axis=1)
 atr=tr.rolling(14).mean();a100=tr.rolling(100).mean()
 x['ema20']=ema_sma_seed(c,20);x['ema50']=ema_sma_seed(c,50)
 x['atr14']=atr;x['atr14_to_100']=atr/a100
 x['atr_pct']=100*atr/c
 rv=np.log(c).diff();x['rv20_to_100']=rv.rolling(20).std()/rv.rolling(100).std()
 x['ema_gap_atr']=(x.ema20-x.ema50)/atr
 x['slope3_atr']=(x.ema20-x.ema20.shift(3))/atr
 x['momentum3_atr']=(c-c.shift(3))/atr
 x['er12']=(c-c.shift(12)).abs()/delta.abs().rolling(12).sum().replace(0,np.nan)
 gains=delta.clip(lower=0).rolling(14).mean();loss=(-delta.clip(upper=0)).rolling(14).mean()
 x['rsi14_centered']=(gains-loss)/(gains+loss).replace(0,np.nan)
 x['body_signed']=(c-x.open)/width.replace(0,np.nan)
 x['body_fraction']=(c-x.open).abs()/width.replace(0,np.nan)
 x['upper_wick']=(x.high-pd.concat([x.open,c],axis=1).max(axis=1))/width.replace(0,np.nan)
 x['lower_wick']=(pd.concat([x.open,c],axis=1).min(axis=1)-x.low)/width.replace(0,np.nan)
 x['range_low24']=x.low.rolling(24).min();x['range_high24']=x.high.rolling(24).max()
 x['range_atr24']=(x.range_high24-x.range_low24)/atr
 x['history_max_known']=x.known_at.cummax()
 return x.replace([np.inf,-np.inf],np.nan)

def num(o,k):
 try:return float(o.get(k,np.nan))
 except (ValueError,TypeError):return np.nan

def main():
 OUT.mkdir(parents=True,exist_ok=True);extra=freeze()
 # ORDER is the predictive snapshot, never the final EXIT anchors.
 meta=pd.read_csv(BASE/'paths/metadata.csv',keep_default_na=False)
 manifest=json.loads((ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text())
 old=ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both'
 eventfiles={'archive_2020_v180B':old/'events.csv','archive_2023_2024_v180B':ROOT/extra['events']['path']}
 barfiles={'archive_2020_v180B':[old/'lower_bars.csv'],'archive_2023_2024_v180B':[ROOT/extra['lower_bars']['path']]}
 barfiles['current_2025_v192']=[ROOT/m['source']['lower_bars']['path'] for m in manifest.values()]
 orders={}
 needed=['event_at','event_type','setup_id','signal_at','entry_price','sl_price','wave1_start_time','wave1_start_price','wave1_peak_time','wave1_peak_price','wave1_peak_known_at','wave2_extreme_time','wave2_extreme_known_at','wave2_extreme_price','wave1_revision','retracement_ratio','spread_points','risk_points','candle_body_ratio','candle_body_atr','h1_direction','lower_entry_stage','lower_recognition','trigger_type','obstacle_distance_r','wave1_start_known_at','lower_structure_known_at','trigger_known_at']
 source_hashes={}
 for cohort,p in eventfiles.items():
  ev=pd.read_csv(p,sep=';',usecols=lambda k:k in needed,dtype=str,keep_default_na=False)
  o=ev.loc[ev.event_type=='ORDER'].copy();assert o.setup_id.is_unique
  orders[cohort]=o.set_index('setup_id');source_hashes[p.relative_to(ROOT).as_posix()]=sha(p)
 current=[]
 for m in manifest.values():
  p=ROOT/m['source']['events']['path'];ev=pd.read_csv(p,sep=';',usecols=lambda k:k in needed,dtype=str,keep_default_na=False)
  current.append(ev.loc[ev.event_type=='ORDER']);source_hashes[p.relative_to(ROOT).as_posix()]=sha(p)
 orders['current_2025_v192']=pd.concat(current).set_index('setup_id');assert orders['current_2025_v192'].index.is_unique
 rows=[];audits=[];rejects={};registry={};prefix_tests=[]
 def add(r,name,value,definition):r[name]=value;registry[name]=definition
 for cohort,paths in barfiles.items():
  chunks=[]
  for p in paths:
   chunks.append(bars(p));source_hashes[p.relative_to(ROOT).as_posix()]=sha(p)
  raw=pd.concat(chunks).sort_index();assert raw.index.is_unique
  series={};rejects[cohort]={}
  for tf,n in [('m1',1),('m5',5),('m15',15),('h1',60),('h4',240)]:
   agg,rejected=aggregate(raw,n);series[tf]=indicators(agg);rejects[cohort][tf]=rejected
  for _,t in meta.loc[meta.cohort==cohort].iterrows():
   o=orders[cohort].loc[t.setup_id];decision=pd.to_datetime(o.event_at,format=FMT)
   signal=pd.to_datetime(o.signal_at,format=FMT);cut=min(decision,signal)
   d=1 if t.direction=='LONG' else -1;entry=num(o,'entry_price');risk=abs(entry-num(o,'sl_price'))
   assert risk>0
   r={'sample_id':t.sample_id,'cohort':cohort,'year':decision.year,'direction':t.direction,'order_at':str(decision),'entry_day':str(decision.date()),'actual_net_r':float(t.actual_net_r)}
   for tf,s in series.items():
    at=min(int(s.closed_at.searchsorted(cut,side='right')),int(s.history_max_known.searchsorted(decision,side='right')))-1
    if at<0:continue
    z=s.iloc[at];assert z.closed_at<=cut and z.history_max_known<=decision
    r[tf+'_last_closed_at']=str(z.closed_at);r[tf+'_history_known_at']=str(z.history_max_known)
    for f in ['atr14_to_100','atr_pct','rv20_to_100','er12','body_fraction','range_atr24']:
     add(r,tf+'_'+f,z[f],f'{tf}: causal complete observed bars; '+f)
    for f in ['ema_gap_atr','slope3_atr','momentum3_atr','rsi14_centered','body_signed']:
     add(r,tf+'_'+f,d*z[f],f'{tf}: entry-direction sign multiplied; '+f)
    add(r,tf+'_entry_ema20_atr',d*(entry-z.ema20)/z.atr14,f'{tf}: direction*(ORDER entry-EMA20)/SMA(TR,14)')
    add(r,tf+'_risk_atr',risk/z.atr14,f'{tf}: ORDER initial SL width / SMA(TR,14)')
    pos=(entry-z.range_low24)/(z.range_high24-z.range_low24) if z.range_high24>z.range_low24 else np.nan
    add(r,tf+'_directional_position24',pos if d==1 else 1-pos,f'{tf}: ORDER entry position in last24 observed range, reversed for short; outside allowed')
    add(r,tf+'_facing_wick',z.upper_wick if d==1 else z.lower_wick,f'{tf}: lastbar entry-facing wick fraction')
    add(r,tf+'_age_hours',(decision-z.closed_at).total_seconds()/3600,f'{tf}: elapsed sourceclock since latest available close')
    # Forward-prefix invariance: truncated raw input must produce same current state.
    if len(prefix_tests)<15 and tf=='h1' and len(prefix_tests)//5==list(barfiles).index(cohort):
     past=raw.loc[(raw.closed_at<=cut)&(raw.known_at<=decision)]
     pa,_=aggregate(past,60);pp=indicators(pa)
     assert pp.index[-1]==s.index[at]
     err=float(abs(pp.iloc[-1].ema20-z.ema20)) if np.isfinite(z.ema20) else 0.
     assert err<1e-8
     prefix_tests.append({'sample_id':t.sample_id,'ema20_abs_error':err,'passed':True})
   origin=num(o,'wave1_start_price');peak=num(o,'wave1_peak_price');span=abs(peak-origin)
   add(r,'wave1_span_r',span/risk,'ORDER W1 span / risk')
   add(r,'wave1_room_r',d*(peak-entry)/risk,'ORDER remaining distance to W1 endpoint / risk')
   add(r,'wave1_entry_progress',d*(entry-origin)/span if span else np.nan,'ORDER progress within W1')
   add(r,'wave1_revision',num(o,'wave1_revision'),'ORDER revision; no postorder extension')
   add(r,'wave2_depth',num(o,'retracement_ratio'),'ORDER W2 wick depth')
   add(r,'trigger_body_ratio',num(o,'candle_body_ratio'),'ORDER trigger body/range')
   add(r,'trigger_body_atr',num(o,'candle_body_atr'),'ORDER native trigger body/ATR')
   add(r,'spread_risk',num(o,'spread_points')/num(o,'risk_points'),'ORDER spread/risk points')
   for name,k1,k2 in [('wave1_duration_min','wave1_peak_time','wave1_start_time'),('wave1_peak_age_min','event_at','wave1_peak_time'),('wave1_peak_confirmation_min','wave1_peak_known_at','wave1_peak_time'),('wave2_extreme_age_min','event_at','wave2_extreme_time'),('lower_structure_age_min','event_at','lower_structure_known_at')]:
    a,b=[pd.to_datetime(o.get(k,''),format=FMT,errors='coerce') for k in [k1,k2]]
    add(r,name,(a-b).total_seconds()/60 if pd.notna(a) and pd.notna(b) else np.nan,'ORDER source/known time difference: '+k1+' - '+k2)
   for name,col in [('native_h1_direction','h1_direction'),('lower_stage','lower_entry_stage'),('lower_recognition','lower_recognition'),('trigger_type','trigger_type')]:r[name]=o.get(col,'')
   r['source_hour6']=str(decision.hour//6*6);r['source_weekday']=str(decision.weekday());r['side']=t.direction
   for key in ['wave1_start_known_at','wave1_peak_known_at','wave2_extreme_known_at','lower_structure_known_at','trigger_known_at']:
    val=pd.to_datetime(o.get(key,''),format=FMT,errors='coerce')
    assert pd.isna(val) or val<=decision,(t.sample_id,key,val,decision)
   rows.append(r);audits.append({'sample_id':t.sample_id,'predictors_closed_before_signal':True,'history_known_before_order':True,'anchors_known_before_order':True})
  print(cohort,len([r for r in rows if r['cohort']==cohort]),flush=True)
 frame=pd.DataFrame(rows);assert len(frame)==len(meta) and frame.sample_id.is_unique
 frame.to_csv(OUT/'features.csv',index=False,encoding='utf-8-sig')
 pd.DataFrame([{'feature':k,'definition':v,'type':'continuous'} for k,v in registry.items()]).to_csv(OUT/'registry.csv',index=False)
 pd.DataFrame(audits).to_csv(OUT/'availability_audit.csv',index=False)
 (OUT/'audit.json').write_text(json.dumps({'status':'PASS','entries':len(frame),'counts':frame.groupby(['cohort','year']).size().to_dict().__str__(),'continuous_features':len(registry),'input_hashes':source_hashes,'incomplete_bins_rejected':rejects,'prefix_tests':prefix_tests,'causal_audit_rows':len(audits),'native_indicator_equivalence':False,'mt5_started':False},indent=2),encoding='utf-8')

if __name__=='__main__':main()
