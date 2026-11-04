"""Join 100 unique entries, expose all 47 fixed flags, calibrate uncertainty.

This is retrospective exploration. Stratified permutation breaks day/holding
dependence; Holm here does not account for all earlier feature mining. Neither
the p-values nor fixed-entry subsets are a strategy profitability validation.
"""
from pathlib import Path
import json,math,hashlib
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
PERMS=20000
BOOTS=5000
SEED=332027

def boolnum(x):
 if pd.isna(x):return np.nan
 v=str(x).lower()
 return 1.0 if v in ['true','1','1.0'] else 0.0 if v in ['false','0','0.0'] else np.nan

def beta(x,y,strata,weights):
 """Weighted within-month/side coefficient with stratum intercepts."""
 w=np.atleast_2d(weights).astype(float);numerator=np.zeros(len(w));denominator=np.zeros(len(w))
 for key in np.unique(strata):
  ix=np.where(strata==key)[0];ww=w[:,ix];xx=x[ix];yy=y[ix]
  sw=ww.sum(axis=1);sx=ww@xx;sy=ww@yy
  sxsy=np.divide(sx*sy,sw,out=np.zeros_like(sw),where=sw>0)
  sxsx=np.divide(sx*sx,sw,out=np.zeros_like(sw),where=sw>0)
  numerator+=ww@(xx*yy)-sxsy
  denominator+=ww@(xx*xx)-sxsx
 return np.divide(numerator,denominator,out=np.full(len(w),np.nan),where=denominator>1e-10)

def metrics(f):
 r=f.net_r.astype(float);pos=r[r>0].sum();neg=-r[r<0].sum()
 return dict(n=len(f),wins=int((r>0).sum()),losses=int((r<0).sum()),net_r=float(r.sum()),mean_r=float(r.mean()) if len(f) else None,pf_r=float(pos/neg) if neg>0 else None)

def main():
 rng=np.random.default_rng(SEED)
 frame=pd.read_csv(BASE/'entries.csv');flags=[];inputhash={}
 for name in ['htf','structure','core']:
  p=BASE/name/'features.csv';df=pd.read_csv(p,low_memory=False)
  assert len(df)==100 and df.sample_id.is_unique and set(df.sample_id)==set(frame.sample_id)
  joined=frame[['sample_id','net_r']].merge(df[['sample_id','net_r']],on='sample_id',suffixes=('_native','_feature'))
  assert np.max(np.abs(joined.net_r_native-joined.net_r_feature))<1e-8
  f=[c for c in df if c.startswith('flag_')]
  df=df.rename(columns={c:name+'__'+c for c in df if c!='sample_id'})
  frame=frame.merge(df,on='sample_id',validate='one_to_one')
  flags.extend(name+'__'+c for c in f);inputhash[name]=hashlib.sha256(p.read_bytes()).hexdigest()
 assert len(flags)==47
 for flag in flags:frame[flag]=frame[flag].map(boolnum)
 frame=frame.copy();frame['entry_day']=frame.fill_at.str[:10]
 frame.to_csv(BASE/'all_features.csv',index=False,encoding='utf-8-sig')
 days=sorted(frame.entry_day.unique());dayindex={d:i for i,d in enumerate(days)}
 dayindices=frame.entry_day.map(dayindex).to_numpy()
 dayweights=rng.multinomial(len(days),np.repeat(1/len(days),len(days)),size=BOOTS)
 summaries=[];allcells=[];nullcache={};audit=[]
 for flag in flags:
  valid=frame[flag].notna().to_numpy();f=frame.loc[valid].copy();x=f[flag].to_numpy(float);y=f.net_r.to_numpy(float)
  strata=(f.entry_month+'|'+f.direction).to_numpy();n1=int((x==1).sum());n0=int((x==0).sum())
  row=dict(flag=flag,n_valid=len(f),n_true=n1,n_false=n0,n_missing=int((~valid).sum()),true_mean_r=float(y[x==1].mean()) if n1 else None,false_mean_r=float(y[x==0].mean()) if n0 else None,
   raw_gap_r=float(y[x==1].mean()-y[x==0].mean()) if n1 and n0 else None,
   test_status='INSUFFICIENT_OR_CONSTANT',stratified_beta=None,permutation_p=1.0,day_cluster_ci_low=None,day_cluster_ci_high=None,lodo_min=None,lodo_max=None)
  monthsign=[]
  for dimension,value,g in [('all','all',frame)]+[('month',v,g) for v,g in frame.groupby('entry_month')]+[('direction',v,g) for v,g in frame.groupby('direction')]+[('month_direction',str(m)+' '+d,g) for (m,d),g in frame.groupby(['entry_month','direction'])]:
   for state,mask in [('TRUE',g[flag].eq(1)),('FALSE',g[flag].eq(0)),('MISSING',g[flag].isna())]:
    allcells.append(dict(flag=flag,dimension=dimension,value=value,state=state,**metrics(g.loc[mask])))
   if dimension=='month':
    a=g.loc[g[flag].eq(1),'net_r'];b=g.loc[g[flag].eq(0),'net_r']
    if len(a) and len(b):monthsign.append(float(a.mean()-b.mean()))
  row['months_with_both_states']=len(monthsign);row['months_true_worse']=sum(v<0 for v in monthsign);row['months_true_better']=sum(v>0 for v in monthsign)
  if n1>=5 and n0>=5:
   observed=beta(x,y,strata,np.ones(len(f)))[0]
   if np.isfinite(observed):
    # Independent algebra check against a dummy-intercept least-squares fit.
    design=np.column_stack([np.array(strata==k,dtype=float) for k in np.unique(strata)]+[x])
    explicit=np.linalg.lstsq(design,y,rcond=None)[0][-1]
    assert abs(observed-explicit)<1e-9
    key=tuple(valid)
    if key not in nullcache:
     residual=y.copy();perm=np.zeros((PERMS,len(f)))
     for group in np.unique(strata):
      ix=np.where(strata==group)[0];values=y[ix]-y[ix].mean();residual[ix]=values
      order=np.argsort(rng.random((PERMS,len(ix))),axis=1)
      perm[:,ix]=values[order]
     nullcache[key]=(residual,perm)
    residual,perm=nullcache[key];xr=x.copy()
    for group in np.unique(strata):
     ix=np.where(strata==group)[0];xr[ix]-=xr[ix].mean()
    den=np.sum(xr*xr);nullbeta=perm@xr/den
    p=(np.sum(np.abs(nullbeta)>=abs(observed)-1e-12)+1)/(PERMS+1)
    bootstrap=beta(x,y,strata,dayweights[:,dayindices[valid]])
    bootstrap=bootstrap[np.isfinite(bootstrap)]
    lodo=[]
    for day in days:
     keep=f.entry_day.to_numpy()!=day
     v=beta(x[keep],y[keep],strata[keep],np.ones(keep.sum()))[0]
     if np.isfinite(v):lodo.append(float(v))
    row.update(test_status='EXPLORATORY_CONDITIONAL_CALIBRATION',stratified_beta=float(observed),permutation_p=float(p),day_cluster_ci_low=float(np.quantile(bootstrap,.025)),day_cluster_ci_high=float(np.quantile(bootstrap,.975)),lodo_min=min(lodo),lodo_max=max(lodo),bootstrap_valid=len(bootstrap))
    audit.append(dict(flag=flag,weighted_coefficient_vs_dummy_ols_pass=True,n_valid=len(f),null_draws=PERMS))
  summaries.append(row)
 results=pd.DataFrame(summaries).sort_values('permutation_p',kind='stable')
 # All47 remain in family, including constant/lowN; not a correction for prior research.
 results['holm47_p']=np.maximum.accumulate(np.minimum(1,results.permutation_p.to_numpy()*(47-np.arange(47))))
 results.to_csv(BASE/'all_fixed_contrasts.csv',index=False,encoding='utf-8-sig')
 pd.DataFrame(allcells).to_csv(BASE/'all_fixed_cells.csv',index=False,encoding='utf-8-sig')
 chosen=['htf__flag_h1_stretched1atr','structure__flag_wave1_extended','core__flag_body_atr_ge1']
 joint=[]
 for keys in [chosen[:2],chosen]:
  for values,g in frame.groupby(keys,dropna=False):
   joint.append(dict(flags='|'.join(keys),states='|'.join(str(v) for v in values),**metrics(g),interpretation='POST_SCREEN_OVERLAP_DIAGNOSTIC_NOT_A_FILTER_BACKTEST'))
 pd.DataFrame(joint).to_csv(BASE/'selected_overlap_cells.csv',index=False,encoding='utf-8-sig')
 selected=results.loc[results.flag.isin(chosen)].copy();selected.to_csv(BASE/'selected_diagnostic_contrasts.csv',index=False,encoding='utf-8-sig')
 auditobj=dict(entries=100,flag_count=47,columns=len(frame.columns),source_entry_days=len(days),source_hashes=inputhash,
  eligible_calibration_flags=len(audit),all_coefficient_checks_pass=True,permutations=PERMS,day_bootstraps=BOOTS,seed=SEED,
  assumptions=['withinmonth+sideR exchangeability breaks day/holding dependence','dayresampling does not preserve longerregime persistence','Holm47 covers currentfamily only, not prior featuremining or allcontinuousvisualexploration','postscreen jointcells are overlapping fixedentry descriptions; noEAbranching/resizing replay','No claims of causal effects or cleanOOS, no EA adoption'],audit=audit)
 (BASE/'consolidation_audit.json').write_text(json.dumps(auditobj,indent=2)+'\n',encoding='utf-8')
 print(results.loc[results.flag.isin(chosen),['flag','n_true','n_false','raw_gap_r','stratified_beta','permutation_p','holm47_p','day_cluster_ci_low','day_cluster_ci_high']].to_json(orient='records'))
if __name__=='__main__':main()
