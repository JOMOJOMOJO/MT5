"""Causal entry geometry/scale diagnostics, fixed cuts; no EA or MT5 actions."""
from pathlib import Path
from datetime import datetime
import csv,json,math,hashlib
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
OUT=BASE/'core'
FMT='%Y.%m.%d %H:%M:%S'
DEFINITIONS={
 'flag_entry_progress_gt075':('order_entry_progress', 'gt', .75,'ORDER geometry: direction*(planned entry-W1origin)/W1span'),
 'flag_wave1_room_lt1r':('order_wave1_room_r','lt',1,'ORDER W1peak-to-entry / planned risk'),
 'flag_risk_atr_gt4':('planned_risk_over_m1_atr14','gt',4,'planned SL distance / mean last14 available M1 TR'),
 'flag_obstacle_inside1r':('order_obstacle_r','le',1,'existing nearest known obstacle; missing level stays NA'),
 'flag_body_ratio_lt05':('trigger_body_ratio','lt',.5,'EA trigger candle absolute body/range'),
 'flag_body_atr_ge1':('trigger_body_atr','ge',1,'EA trigger body/ATR observation, not a new order rule'),
 'flag_spread_risk_gt005':('order_spread_risk','gt',.05,'ORDER spread_points/risk_points'),
 'flag_pre15_low_er':('pre15_close_er','le',.25,'15 scheduled preentry minute slots, completed+known'),
 'flag_pre60_low_er':('pre60_close_er','le',.25,'60 scheduled preentry minute slots, completed+known'),
 'flag_pre15_momentum_against':('pre15_signed_momentum_atr','lt',0,'direction*(last-first close)/preentryATR'),
 'flag_risk_exceeds_pre60_range':('planned_risk_over_pre60_range','gt',1,'planned SL distance > available previous60min high-low'),
 'flag_wave1_smaller_pre60_range':('wave1_over_pre60_range','lt',1,'W1span / previous60min high-low'),
 'flag_signal_fill_latency_gt1s':('signal_to_fill_seconds','gt',1,'execution explanatory; unavailable before fill'),
 'flag_adverse_fill_slippage_gt005r':('actual_adverse_slippage_r','gt',.05,'execution explanatory: direction*(fill-planned)/plannedSLdistance'),
}
def read(p):
 return pd.read_csv(p,sep=';',dtype=str,keep_default_na=False)
def num(x):
 try:
  v=float(x);return v if math.isfinite(v) else np.nan
 except (TypeError,ValueError):return np.nan
def div(a,b):return a/b if math.isfinite(a) and math.isfinite(b) and b>0 else np.nan
def minutes(a,b):
 a=pd.to_datetime(a,format=FMT,errors='coerce');b=pd.to_datetime(b,format=FMT,errors='coerce')
 return (a-b).total_seconds()/60 if pd.notna(a) and pd.notna(b) else np.nan
def metrics(f):
 r=f.net_r.astype(float);pos=r[r>0].sum();neg=-r[r<0].sum()
 return dict(n=len(f),wins=int((r>0).sum()),losses=int((r<0).sum()),sum_r=float(r.sum()),mean_r=float(r.mean()) if len(f) else None,pf_r=float(pos/neg) if neg>0 else None)
def main():
 OUT.mkdir(exist_ok=True);manifest=json.loads((BASE/'source_manifest.json').read_text())
 entries=pd.read_csv(BASE/'entries.csv',keep_default_na=False)
 result=[];audits=[]
 for run,rec in manifest.items():
  e=read(ROOT/rec['source']['events']['path']);e['sequence']=np.arange(len(e))
  b=read(ROOT/rec['source']['lower_bars']['path'])
  for key in ['bar_time','closed_at','known_at']:b[key]=pd.to_datetime(b[key],format=FMT)
  for key in ['open','high','low','close']:b[key]=pd.to_numeric(b[key])
  assert b.bar_time.is_unique and b.bar_time.is_monotonic_increasing
  b['tr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1)
  for _,t in entries.loc[entries.run==run].iterrows():
   sid=t.setup_id;oo=e.loc[(e.setup_id==sid)&(e.event_type=='ORDER')];ff=e.loc[(e.setup_id==sid)&(e.event_type=='FILL')]
   assert len(oo)==len(ff)==1
   o=oo.iloc[0];f=ff.iloc[0];assert o.sequence<f.sequence
   decision=pd.to_datetime(o.event_at,format=FMT);signal=pd.to_datetime(o.signal_at,format=FMT,errors='coerce');cut=min(decision,signal) if pd.notna(signal) else decision
   avail=b.loc[(b.known_at<=decision)&(b.closed_at<=cut)]
   assert len(avail) and avail.known_at.max()<=decision and avail.closed_at.max()<=cut
   d=1 if t.direction=='LONG' else -1
   planned_entry=num(o.entry_price);planned_sl=num(o.sl_price);risk=abs(planned_entry-planned_sl)
   origin=num(o.wave1_start_price);peak=num(o.wave1_peak_price);span=d*(peak-origin)
   assert risk>0 and span>0
   atr=float(avail.tr.tail(14).mean()) if len(avail)>=14 else np.nan
   actualrisk=float(t.original_risk_price);mfe=float(t.max_favorable_r_logged)
   row=dict(sample_id=t.sample_id,setup_id=sid,run=run,entry_month=t.entry_month,direction=t.direction,net_r=float(t.net_r),
    order_at=str(decision),signal_at=str(signal),input_close_cutoff=str(cut),source_max_known_at=str(avail.known_at.max()),source_max_closed_at=str(avail.closed_at.max()),
    planned_entry=planned_entry,planned_sl=planned_sl,planned_risk_price=risk,actual_entry=float(t.entry_price),actual_risk_price=actualrisk,
    order_entry_progress=d*(planned_entry-origin)/span,order_wave1_room_r=d*(peak-planned_entry)/risk,
    wave1_span=span,order_risk_over_wave1=risk/span,
    trigger_body_ratio=num(o.candle_body_ratio),trigger_body_atr=num(o.candle_body_atr),
    order_spread_points=num(o.spread_points),order_risk_points=num(o.risk_points),order_spread_risk=div(num(o.spread_points),num(o.risk_points)),
    order_obstacle_r=num(o.obstacle_distance_r) if num(o.nearest_obstacle_price)>0 else np.nan,
    obstacle_tf=o.nearest_obstacle_tf,obstacle_source=o.nearest_obstacle_source,obstacle_known_at=o.nearest_obstacle_known_at,
    order_h1_direction=o.h1_direction,trigger_type=o.trigger_type,lower_entry_stage=o.lower_entry_stage,
    m1_atr14=atr,planned_risk_over_m1_atr14=div(risk,atr),wave1_span_over_m1_atr14=div(span,atr),
    wave1_origin=o.wave1_start_time,wave1_peak=o.wave1_peak_time,wave1_origin_known=o.wave1_start_known_at,wave1_peak_known=o.wave1_peak_known_at,
    peak_confirmation_delay_min=minutes(o.wave1_peak_known_at,o.wave1_peak_time),structure_known_to_order_min=minutes(o.event_at,o.lower_structure_known_at),
    actual_adverse_slippage_r=div(d*(float(t.entry_price)-planned_entry),risk),
    signal_to_fill_seconds=(pd.Timestamp(int(t.fill_msc),unit='ms')-signal).total_seconds() if pd.notna(signal) else np.nan,
    order_to_fill_seconds=(pd.Timestamp(int(t.fill_msc),unit='ms')-decision).total_seconds(),
    outcome_native_mfe_r=mfe,outcome_native_mfe_price=mfe*actualrisk,outcome_native_mfe_atr=div(mfe*actualrisk,atr),
    outcome_below1r=mfe<1,outcome_hold_minutes=(int(t.exit_msc)-int(t.fill_msc))/60000)
   for n in [15,60]:
    pre=avail.loc[avail.bar_time>=cut-pd.Timedelta(minutes=n)]
    expected=pd.date_range(cut-pd.Timedelta(minutes=n),cut-pd.Timedelta(minutes=1),freq='min')
    complete=len(pre)==n and list(pre.bar_time)==list(expected)
    row[f'pre{n}_bars']=len(pre);row[f'pre{n}_complete']=complete
    width=float(pre.high.max()-pre.low.min()) if complete else np.nan
    path=float(pre.close.diff().abs().sum()) if complete else np.nan
    row[f'pre{n}_range']=width;row[f'pre{n}_range_over_atr']=div(width,atr);row[f'pre{n}_close_er']=div(abs(float(pre.close.iloc[-1]-pre.close.iloc[0])),path) if complete else np.nan
    row[f'pre{n}_signed_momentum_atr']=div(d*float(pre.close.iloc[-1]-pre.close.iloc[0]),atr) if complete else np.nan
   row['planned_risk_over_pre60_range']=div(risk,row['pre60_range']);row['wave1_over_pre60_range']=div(span,row['pre60_range'])
   # Past geometry references must be known at decision, not discovered later.
   for key in ['wave1_start_known_at','wave1_peak_known_at','wave2_extreme_known_at','lower_structure_known_at','trigger_known_at']:
    if o[key]:assert pd.to_datetime(o[key],format=FMT)<=decision,(sid,key,o[key],decision)
   for flag,(source,op,val,definition) in DEFINITIONS.items():
    x=row[source];row[flag]=np.nan if not math.isfinite(x) else {'gt':lambda:x>val,'ge':lambda:x>=val,'lt':lambda:x<val,'le':lambda:x<=val}[op]()
   result.append(row);audits.append(dict(sample_id=t.sample_id,order_before_fill=True,closed_and_known_inputs=True,anchors_known_at_order=True,available_m1_bars=len(avail),atr14_ready=math.isfinite(atr)))
 data=pd.DataFrame(result);assert len(data)==100 and data.sample_id.is_unique
 data.to_csv(OUT/'features.csv',index=False,encoding='utf-8-sig')
 pd.DataFrame(audits).to_csv(OUT/'availability_audit.csv',index=False)
 cells=[]
 for flag in DEFINITIONS:
  for dimension,value,g in [('all','all',data)]+[('month',v,g) for v,g in data.groupby('entry_month')]+[('direction',v,g) for v,g in data.groupby('direction')]+[('month_direction',str(m)+' '+d,g) for (m,d),g in data.groupby(['entry_month','direction'])]:
   for state in ['TRUE','FALSE','MISSING']:
    mask=g[flag].isna() if state=='MISSING' else g[flag].eq(state=='TRUE')
    cells.append(dict(flag=flag,dimension=dimension,value=value,state=state,**metrics(g.loc[mask])))
 pd.DataFrame(cells).to_csv(OUT/'fixed_cells.csv',index=False,encoding='utf-8-sig')
 outcome=[]
 for (month,direction),g in data.groupby(['entry_month','direction']):
  for label,h in [('ALL',g),('WIN',g.loc[g.net_r>0]),('LOSS',g.loc[g.net_r<0])]:
   loss_under=h.loc[(h.net_r<0)&h.outcome_below1r]
   outcome.append(dict(month=month,direction=direction,outcome=label,**metrics(h),median_risk_atr=float(h.planned_risk_over_m1_atr14.median()),median_mfe_atr=float(h.outcome_native_mfe_atr.median()),under1r_losses=len(loss_under),under1r_but_moved2atr=int((loss_under.outcome_native_mfe_atr>=2).sum())))
 pd.DataFrame(outcome).to_csv(OUT/'scale_outcome_diagnostic.csv',index=False,encoding='utf-8-sig')
 (OUT/'definitions.json').write_text(json.dumps({'features':DEFINITIONS,'window':'exact scheduledM1slots; gaps missing; ATR last14 observed TR','postoutcome_columns':['outcome_*','actual_*','signal_to_fill_seconds','order_to_fill_seconds'],'classification':'exploratory, fixed cuts, not adoption'},indent=2)+'\n',encoding='utf-8')
 (OUT/'audit.json').write_text(json.dumps({'entries':100,'all_availability_checks_pass':all(r['closed_and_known_inputs'] and r['anchors_known_at_order'] for r in audits),'flags':len(DEFINITIONS),'atr_ready':int(data.m1_atr14.notna().sum()),'pre15_complete':int(data.pre15_complete.sum()),'pre60_complete':int(data.pre60_complete.sum()),'source_hashes':{r:{k:v['sha256'] for k,v in m['source'].items()} for r,m in manifest.items()}},indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'entries':len(data),'flags':len(DEFINITIONS),'cells':len(cells),'mfe_lt1r_losses':int(((data.net_r<0)&data.outcome_below1r).sum()),'of_those_moved2atr':int(((data.net_r<0)&data.outcome_below1r&(data.outcome_native_mfe_atr>=2)).sum())}))
if __name__=='__main__':main()
