"""Frozen 2020 discovery bins, fixed 2023/24 checks; no trading actions."""
from pathlib import Path
import json,math,hashlib
import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
OUT=BASE/'multiyear'

def wilson(w,n):
 if not n:return np.nan,np.nan
 z=1.95996398454;p=w/n;den=1+z*z/n
 a=(p+z*z/(2*n))/den;b=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
 return a-b,a+b

def holm(p):
 p=np.array(p);ix=np.argsort(p);v=np.maximum.accumulate(p[ix]*(len(p)-np.arange(len(p))))
 out=np.empty(len(p));out[ix]=np.minimum(1,v);return out

def metrics(g,rr):
 n=len(g);s=g[f'rr{rr}_status']
 w=int((s=='CONFIRMED_WIN').sum());l=int((s=='CONFIRMED_LOSS').sum())
 u=g.loc[s.isin(['AMBIGUOUS','CENSORED']),f'rr{rr}_possible_results'].astype(str)
 uw=w+sum(('TP' in x) or ('UNKNOWN' in x) for x in u)
 lo,hi=wilson(w,n);r=g.actual_net_r.astype(float)
 return dict(n=n,w=w,l=l,ambiguous=int((s=='AMBIGUOUS').sum()),censored=int((s=='CENSORED').sum()),timeout=int((s=='TIMEOUT').sum()),
  p_lower=w/n if n else np.nan,p_upper=uw/n if n else np.nan,wilson_low=lo,wilson_high=hi,
  binary_touch_ev_low=(rr+1)*w/n-1 if n else np.nan,binary_touch_ev_high=(rr+1)*uw/n-1 if n else np.nan,
  realized_wins=int((r>0).sum()),realized_mean_r=r.mean() if n else np.nan,realized_sum_r=r.sum(),
  entry_days=g.entry_day.nunique(),binomial_iid_p=binomtest(w,n,1/(rr+1),alternative='greater').pvalue if n else 1.)

def main():
 features=pd.read_csv(OUT/'features.csv');labels=pd.read_csv(BASE/'paths/labels_wide.csv')
 assert len(features)==len(labels)==1127 and features.sample_id.is_unique and labels.sample_id.is_unique
 extra=[c for c in labels if c.startswith('rr')]
 f=features.merge(labels[['sample_id']+extra],on='sample_id',validate='one_to_one')
 registry=pd.read_csv(OUT/'registry.csv');continuous=list(registry.feature)
 cats=['native_h1_direction','lower_stage','lower_recognition','trigger_type','source_hour6','source_weekday','side']
 train=f.loc[f.year==2020];cuts={};states={};bins={}
 for col in continuous:
  v=train[col].dropna();q=v.quantile([1/3,2/3]).to_numpy() if len(v) else [np.nan,np.nan]
  cuts[col]={'kind':'2020_unlabelled_tertiles','low':float(q[0]),'high':float(q[1]),'train_available':len(v)}
  a=f[col];bins[col]=pd.Series(np.where(a.isna(),'MISSING',np.where(a<=q[0],'LOW',np.where(a<=q[1],'MID','HIGH'))),index=f.index)
  states[col]=['LOW','MID','HIGH','MISSING']
 for col in cats:
  known=sorted(str(x) for x in train[col].dropna().unique());cuts[col]={'kind':'native_categories','values':known}
  a=f[col].fillna('MISSING').astype(str);bins[col]=a.where(a.isin(known),'UNSEEN')
  states[col]=known+['UNSEEN']
 (OUT/'frozen_2020_cuts.json').write_text(json.dumps(cuts,indent=2,allow_nan=True),encoding='utf-8')
 binframe=pd.DataFrame(bins);binframe.insert(0,'sample_id',f.sample_id);binframe.to_csv(OUT/'feature_bins.csv',index=False)
 cells=[];base=[]
 for year,g in f.groupby('year'):
  for side in ['ALL','LONG','SHORT']:
   sub=g if side=='ALL' else g.loc[g.direction==side]
   for rr in [1,2,3]:base.append(dict(year=int(year),side=side,rr=rr,**metrics(sub,rr)))
  for feature,levels in states.items():
   for level in levels:
    sub=g.loc[bins[feature].loc[g.index]==level]
    for side in ['ALL','LONG','SHORT']:
     h=sub if side=='ALL' else sub.loc[sub.direction==side]
     for rr in [1,2,3]:
      cells.append(dict(year=int(year),feature=feature,level=level,side=side,rr=rr,**metrics(h,rr)))
 cells=pd.DataFrame(cells);baseline=pd.DataFrame(base)
 # Discovery family includes all side=ALL cells and all3RR, including empty/NA.
 disc=cells.loc[(cells.year==2020)&(cells.side=='ALL')].copy()
 disc['holm_discovery_family_p']=holm(disc.binomial_iid_p.to_numpy())
 cells=cells.merge(disc[['feature','level','rr','holm_discovery_family_p']],on=['feature','level','rr'],how='left')
 selected=[]
 for rr in [1,2,3]:
  eligible=disc.loc[(disc.rr==rr)&(disc.n>=30)&~disc.level.isin(['MISSING','UNSEEN'])]
  top=eligible.sort_values(['wilson_low','p_lower','n','feature','level'],ascending=[False,False,False,True,True]).head(3)
  selected.extend(top.to_dict('records'))
 selection=pd.DataFrame(selected);selection['selection_rank']=selection.groupby('rr').cumcount()+1
 selection.to_csv(OUT/'selected_on_2020_only.csv',index=False)
 selected_check=cells.merge(selection[['feature','level','rr','selection_rank']],on=['feature','level','rr'])
 selected_check['sufficient_validation_n']=selected_check.n>=20
 selected_check['point_floor_above_gross_breakeven']=selected_check.p_lower>1/(selected_check.rr+1)
 selected_check['iid_wilson_floor_above_gross_breakeven']=selected_check.wilson_low>1/(selected_check.rr+1)
 selected_check.to_csv(OUT/'selected_frozen_year_checks.csv',index=False)
 boot=[];rng=np.random.default_rng(332028)
 for row in selected_check.loc[selected_check.side=='ALL'].itertuples():
  g=f.loc[(f.year==row.year)&(bins[row.feature]==row.level)]
  day=g.groupby('entry_day')[f'rr{row.rr}_status'].agg(n='size',w=lambda x:int((x=='CONFIRMED_WIN').sum()))
  if len(day)<2:continue
  ix=rng.integers(0,len(day),size=(5000,len(day)));p=day.w.to_numpy()[ix].sum(axis=1)/day.n.to_numpy()[ix].sum(axis=1)
  boot.append(dict(feature=row.feature,level=row.level,rr=row.rr,year=row.year,n=len(g),days=len(day),
   lower_p_floor=np.quantile(p,.025),upper_p_floor=np.quantile(p,.975),repetitions=5000,
   limitation='pointwise_after_selection;unknowntreatednonwin;multiday_dependence_not_preserved'))
 pd.DataFrame(boot).to_csv(OUT/'selected_day_cluster_intervals.csv',index=False)
 cells.to_csv(OUT/'all_year_feature_cells.csv',index=False)
 baseline.to_csv(OUT/'year_baselines.csv',index=False)
 f.to_csv(OUT/'features_with_labels.csv',index=False)
 # All-cell validation multiplicity is also shown; selection remains 2020 only.
 valid=cells.loc[(cells.year.isin([2023,2024]))&(cells.side=='ALL')].copy()
 valid['holm_validation_allcells_p']=holm(valid.binomial_iid_p.to_numpy());valid.to_csv(OUT/'all_validation_calibration.csv',index=False)
 passed=[]
 for r in selection.itertuples():
  v=selected_check.loc[(selected_check.feature==r.feature)&(selected_check.level==r.level)&(selected_check.rr==r.rr)&(selected_check.side=='ALL')&selected_check.year.isin([2023,2024])]
  passed.append(dict(feature=r.feature,level=r.level,rr=r.rr,selection_rank=r.selection_rank,
   both_validation_years_present=len(v)==2,
   both_n_ge20=len(v)==2 and (v.n>=20).all(),
   both_point_floor_above_gross_be=len(v)==2 and (v.p_lower>1/(r.rr+1)).all(),
   both_iid_wilson_floor_above_gross_be=len(v)==2 and (v.wilson_low>1/(r.rr+1)).all()))
 pd.DataFrame(passed).to_csv(OUT/'candidate_decisions.csv',index=False)
 audit=dict(status='PASS_DIAGNOSTIC_NOT_ADOPTION',entries=len(f),continuous_features=len(continuous),categorical_features=len(cats),
  feature_cells=len(cells),discovery_family=len(disc),selected_cells=len(selection),validation_family=len(valid),
  train_year=2020,validation_years=[2023,2024],different_version_supplement_year=2025,
  selected_both_years_point_floor_above_BE=sum(p['both_point_floor_above_gross_be'] and p['both_n_ge20'] for p in passed),
  selected_both_years_iid_wilson_floor_above_BE=sum(p['both_iid_wilson_floor_above_gross_be'] and p['both_n_ge20'] for p in passed),
  discovery_holm_below005=int((disc.holm_discovery_family_p<.05).sum()),validation_allcells_holm_below005=int((valid.holm_validation_allcells_p<.05).sum()),
  source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [OUT/'features.csv',BASE/'paths/labels_wide.csv',OUT/'registry.csv']},
  restrictions=['OHLCdiagnostic;SHORTconstantspreadproxy','gross touch probability is not actual net profitability',
   'versionlabel_and_config_match_do_not_establish_historical_EX5_identity','past inspected archives,not pristineOOS',
   'no combined-filter EA replay','many correlated exploratoryfeatures;dayCIpointwise;noformalcausalclaim','noEAchanges_noMT5started'])
 (OUT/'screen_audit.json').write_text(json.dumps(audit,indent=2,default=lambda x:x.item()),encoding='utf-8')
 print(json.dumps(audit,default=lambda x:x.item()));print(selected_check.loc[selected_check.side=='ALL',['year','feature','level','rr','n','w','p_lower','p_upper','wilson_low','realized_mean_r']].to_string(index=False))

if __name__=='__main__':main()
