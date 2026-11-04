"""Separate vectorized barrier/cell checks and research graphics, offline."""
from pathlib import Path
import json,hashlib,math,re
from decimal import Decimal
import numpy as np
import pandas as pd
from scipy.stats import binomtest
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
OUT=BASE/'multiyear'
CHECK=[]

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()

def check(name,passed,detail=None):
 CHECK.append(dict(name=name,passed=bool(passed),detail=detail))

def barrier_array(t,rr,bars,spread):
 # Different implementation: reindex the24h grid and locate the first full
 # barrier/gap using arrays. Entry minute contributes possible prior outcomes.
 entry=pd.Timestamp(int(t.fill_msc),unit='ms');start=entry.floor('min');end=(entry+pd.Timedelta(hours=24)).floor('min')
 grid=pd.date_range(start,end,freq='min');x=bars.reindex(grid)
 d=1 if t.direction=='LONG' else -1
 target=float(t.entry_price)+d*rr*float(t.risk_price);stop=float(t.initial_sl)
 o=x.open.to_numpy()+spread;h=x.high.to_numpy()+spread;l=x.low.to_numpy()+spread
 fav=h if d==1 else l;adv=l if d==1 else h
 tp=d*(fav-target)>=-1e-9;sl=d*(adv-stop)<=1e-9
 possible=set();
 if np.isnan(o[0]):return 'UNKNOWN'
 if tp[0]:possible.add('TP')
 if sl[0]:possible.add('SL')
 full=(tp|sl|np.isnan(o));full[0]=False;full[-1]=True
 at=int(np.flatnonzero(full)[0])
 if np.isnan(o[at]):possible.add('UNKNOWN')
 elif at==len(grid)-1:
  if tp[at]:possible.add('TP')
  if sl[at]:possible.add('SL')
  possible.add('TIMEOUT')
 elif d*(o[at]-target)>=-1e-9:possible.add('TP')
 elif d*(o[at]-stop)<=1e-9:possible.add('SL')
 else:
  if tp[at]:possible.add('TP')
  if sl[at]:possible.add('SL')
 return '|'.join(sorted(possible))

def main():
 f=pd.read_csv(OUT/'features_with_labels.csv');b=pd.read_csv(OUT/'feature_bins.csv').set_index('sample_id')
 c=pd.read_csv(OUT/'all_year_feature_cells.csv');selected=pd.read_csv(OUT/'selected_on_2020_only.csv')
 metadata=pd.read_csv(BASE/'paths/metadata.csv').set_index('sample_id')
 pathlabels=pd.read_csv(BASE/'paths/barrier_labels.csv')
 check('1127_unique_IDs',len(f)==1127 and f.sample_id.is_unique and set(f.sample_id)==set(metadata.index)==set(b.index))
 check('year_cohort_counts',f.groupby('year').size().to_dict()=={2020:353,2023:301,2024:373,2025:100})
 # Recompute all14,328 cells directly from saved bins and primitive labels.
 for r in c.itertuples():
  ids=b.index[b[r.feature].astype(str)==str(r.level)];g=f.loc[(f.year==r.year)&f.sample_id.isin(ids)]
  if r.side!='ALL':g=g.loc[g.direction==r.side]
  w=int((g[f'rr{r.rr}_status']=='CONFIRMED_WIN').sum())
  check(f'cell:{r.Index}',len(g)==r.n and w==r.w and abs(float(g.actual_net_r.sum())-r.realized_sum_r)<1e-8)
  if r.n:
   ci=binomtest(r.w,r.n).proportion_ci(confidence_level=.95,method='wilson')
   check(f'wilson:{r.Index}',abs(ci.low-r.wilson_low)<1e-12 and abs(ci.high-r.wilson_high)<1e-12)
 # Verify cuts contain no validation input; equal ties deliberately retained.
 cuts=json.loads((OUT/'frozen_2020_cuts.json').read_text())
 for feature,item in cuts.items():
  if item['kind']!='2020_unlabelled_tertiles':continue
  q=f.loc[f.year==2020,feature].dropna().quantile([1/3,2/3]).to_numpy()
  check('train_cut:'+feature,np.allclose(q,[item['low'],item['high']],equal_nan=True))
 audit=json.loads((OUT/'audit.json').read_text())
 for rel,digest in audit['input_hashes'].items():check('feature_source:'+rel,sha(ROOT/rel)==digest)
 for rel,digest in json.loads((BASE/'paths/audit.json').read_text())['input_hashes'].items():check('label_source:'+rel,sha(ROOT/rel)==digest)
 preserved=json.loads((ROOT/'reports/qa/w33_h1eff_20261027/protected_before.json').read_text())
 for rel,digest in preserved.items():check('preserved:'+rel,sha(ROOT/rel)==digest)
 deployment=json.loads((ROOT/'reports/qa/w33_h1eff_20261027/deployment.json').read_text())['files_sha256']
 for rel,digest in deployment.items():check('deployment:'+rel,sha(ROOT/rel)==digest)
 # Decimal cash/R and event chronology, not a native-deal reconciliation.
 e=pd.read_csv(BASE/'inventory/v180_2023_2024_entry_events.csv',sep=';',dtype=str,keep_default_na=False)
 e['seq']=np.arange(len(e));orders,fills,exits=[e.loc[e.event_type==k].set_index('setup_id') for k in ['ORDER','FILL','EXIT']]
 for sid,x in exits.iterrows():
  o,t=orders.loc[sid],fills.loc[sid];money=Decimal(x.execution_initial_risk_money);cash=Decimal(x.execution_net_cash)
  check('annual_decimal:'+sid,money>0 and abs(cash/money-Decimal(x.realized_r))<Decimal('0.00000001') and o.seq<t.seq<x.seq and o.event_at<=t.event_at<=x.event_at)
 # Independent path algorithm, every entry/RR/quote-proxy model.
 frozen=json.loads((BASE/'inventory/cohort_manifest.json').read_text())
 manifests=json.loads((ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text())
 pools={
 'archive_2020_v180B':[ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv'],
 'archive_2023_2024_v180B':[ROOT/frozen['source']['lower_bars']['path']],
 'current_2025_v192':[ROOT/m['source']['lower_bars']['path'] for m in manifests.values()]}
 for cohort,paths in pools.items():
  pool=pd.concat([pd.read_csv(p,sep=';',usecols=['bar_time','open','high','low','close']) for p in paths])
  pool['bar_time']=pd.to_datetime(pool.bar_time,format='%Y.%m.%d %H:%M:%S');pool=pool.set_index('bar_time').sort_index()
  for r in pathlabels.loc[pathlabels.cohort==cohort].itertuples():
   t=metadata.loc[r.sample_id];spread=float(t.entry_spread_price) if r.price_model=='SHORT_FIXED_ENTRY_SPREAD_PROXY' else 0.
   got=barrier_array(t,r.rr,pool,spread)
   check(f'barrier_array:{r.Index}',got==r.possible_results,{'expected':r.possible_results,'actual':got} if got!=r.possible_results else None)
 print('integrity checks',len(CHECK),flush=True)
 # Reproduction of frozen discovery selection, no replacement after validation.
 disc=c.loc[(c.year==2020)&(c.side=='ALL')]
 for rr in [1,2,3]:
  top=disc.loc[(disc.rr==rr)&(disc.n>=30)&~disc.level.isin(['MISSING','UNSEEN'])].sort_values(['wilson_low','p_lower','n','feature','level'],ascending=[False,False,False,True,True]).head(3)
  actual=selected.loc[selected.rr==rr]
  check('selection:'+str(rr),list(zip(top.feature,top.level))==list(zip(actual.feature,actual.level)))
 # Explicitly inspect every fixed cell for crossyear consistency, not a rule.
 x=c.loc[(c.side=='ALL')&c.year.isin([2020,2023,2024])&(c.n>=30)&~c.level.isin(['MISSING','UNSEEN'])].copy()
 x['above']=x.p_lower>1/(x.rr+1)
 scan=x.groupby(['feature','level','rr']).agg(years=('year','nunique'),all_above=('above','all'),min_actual_mean_r=('realized_mean_r','min'))
 scan.reset_index().to_csv(OUT/'all_three_year_consistency.csv',index=False)
 check('none_all3_floor_above_BE',len(scan.loc[(scan.years==3)&scan.all_above])==0)
 fail=[x for x in CHECK if not x['passed']]
 result={'status':'PASS_WITH_MEASUREMENT_AND_EXPLORATORY_LIMITS' if not fail else 'FAIL','checks':len(CHECK),'failures':fail,
 'independent_vectorized_barrier_comparisons':len(pathlabels),'all_cell_recounts':len(c),'2023_2024_decimal_cash_r_rows':len(exits),
 'quote_basis':'Bid assumed; historical SYMBOL_CHART_MODE not logged. Ask and perminute spread not saved',
 'not_passed':['native_tick_execution','same_EX5_binary_identity','costed_counterfactual_EA','cleanOOS','profitability','live_readiness'],
 'no_EA_changes':True,'no_MT5_launch':True}
 (OUT/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 if fail:raise AssertionError(fail[:3])
 fonts={x.name for x in font_manager.fontManager.ttflist}
 for name in ['Yu Gothic','Meiryo','Noto Sans CJK JP']:
  if name in fonts:plt.rcParams['font.family']=name;break
 plt.rcParams['axes.unicode_minus']=False
 checks=pd.read_csv(OUT/'selected_frozen_year_checks.csv').query("side=='ALL'")
 fig,axes=plt.subplots(3,3,figsize=(15,11),sharey=True)
 names={'m15_range_atr24':'M15の24本レンジ/ATR：大','m1_body_fraction':'M1実体比率：大','m1_body_signed':'M1売買方向実体：大','m15_ema_gap_atr':'M15の方向別EMA20−50：低','h1_range_atr24':'H1の24本レンジ/ATR：大','h1_directional_position24':'H1レンジ内の進捗：低','h1_atr_pct':'H1のATR/価格：高','source_hour6':'source時刻12〜18','h4_atr_pct':'H4のATR/価格：高'}
 for r in selected.itertuples():
  ax=axes[r.rr-1,int(r.selection_rank)-1]
  g=checks.loc[(checks.feature==r.feature)&(checks.level==r.level)&(checks.rr==r.rr)].sort_values('year')
  xx=np.arange(len(g));low=g.p_lower.to_numpy()*100;up=g.p_upper.to_numpy()*100
  ax.bar(xx,low,color=['#4a6fa5','#dc8c42','#dc8c42','#8c8c8c'],width=.55)
  ax.vlines(xx,low,up,color='black',lw=2,label='観測不明を含む範囲')
  ax.scatter(xx,up,c='black',s=10)
  ax.axhline(100/(r.rr+1),c='firebrick',ls='--',lw=1)
  for i,rrr in enumerate(g.itertuples()):
   if rrr.n:ax.text(i,min(90,rrr.p_upper*100+3),f'{rrr.w}/{rrr.n}',ha='center',fontsize=8)
   else:ax.text(i,5,'n=0',ha='center',fontsize=8)
  ax.set_xticks(xx,[str(int(y)) for y in g.year]);ax.set_ylim(0,100);ax.set_title(f'{r.rr}R候補{int(r.selection_rank)}：'+names.get(r.feature,r.feature),fontsize=10)
  ax.grid(axis='y',alpha=.2);ax.set_ylabel('元SLより先にTPへ届いた割合 (%)')
 fig.suptitle('2020年だけで選んだ条件を、そのまま別年へ適用\n青=探索、橙=同版表記の別年、灰=現行別版の補助。線は欠損等の観測範囲で信頼区間ではない',fontsize=13)
 fig.text(.5,.008,'OHLC診断・SHORTは固定spread proxy。費用/約定差を含むEA成績ではない。赤破線は費用前の二値損益分岐。',ha='center',fontsize=10)
 fig.tight_layout(rect=[0,.025,1,.94]);fig.savefig(OUT/'frozen_candidates.png',dpi=150);plt.close(fig)
 print(json.dumps(result))

if __name__=='__main__':main()
