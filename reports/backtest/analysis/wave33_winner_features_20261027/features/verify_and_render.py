"""Independent output arithmetic check and descriptive realized-win figure."""
from pathlib import Path
import hashlib,json,math
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]

def main():
 a=json.loads((HERE/'audit.json').read_text(encoding='utf-8'))
 checks=[]
 for path,h in a['input_hashes'].items():
  checks.append(('hash '+path,hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==h))
 f=pd.read_csv(HERE/'preorder_inputs_and_realized_label.csv',low_memory=False)
 c=pd.read_csv(HERE/'all_fixed_and_native_category_cells.csv')
 registry=pd.read_csv(HERE/'feature_registry.csv')
 members=pd.read_csv(HERE/'all_cell_members.csv')
 checks.extend([('unique population',len(f)==100 and f.sample_id.is_unique),('39 realized winners',int((f.net_r>0).sum())==39),
   ('preorder registry count',len(registry)==45+11+84),('no MFE exit fill inputs',not registry.feature.str.contains('outcome|actual_|fill|exit|net_r|net_cash|max_favorable|partial',case=False).any())])
 # Independently select every cell by its stored dimension/state and recompute.
 for row in c.to_dict('records'):
  g=f
  if row['dimension']=='entry_month':g=g.loc[g.entry_month.eq(row['value'])]
  elif row['dimension']=='direction':g=g.loc[g.direction.eq(row['value'])]
  elif row['dimension']=='month_direction':g=g.loc[(g.entry_month+' '+g.direction).eq(row['value'])]
  col=g[row['feature']]
  if row['state']=='UNAVAILABLE':mask=col.isna()
  elif row['kind']=='fixed_boolean':mask=col.eq(1.0 if row['state']=='TRUE' else 0.0)
  else:mask=col.notna()&col.astype(str).eq(row['state'])
  sub=g.loc[mask];rr=sub.net_r
  ok=len(sub)==row['n'] and int((rr>0).sum())==row['wins'] and int((rr<0).sum())==row['losses'] and abs(rr.sum()-row['sum_net_r'])<1e-8
  if len(sub):ok=ok and abs(rr.mean()-row['mean_net_r'])<1e-10 and abs((rr>0).mean()-row['realized_win_rate'])<1e-12
  checks.append(('cell '+row['feature']+' '+row['dimension']+' '+row['value']+' '+row['state'],bool(ok)))
  if row['dimension']=='ALL':
   mm=members.loc[members.feature.eq(row['feature'])&members.state.eq(row['state'])]
   checks.append(('members '+row['feature']+' '+row['state'],set(mm.sample_id)==set(sub.sample_id)))
 for feature,g in c[c.dimension.eq('ALL')].groupby('feature'):
  checks.append(('partition '+feature,g.n.sum()==100 and g.wins.sum()==39 and g.losses.sum()==61))
 overall=c[c.dimension.eq('ALL')&c.n.ge(15)]
 checks.append(('no >=15 cell Wilson lower above50',not overall.win_wilson95_low.gt(.5).any()))
 chosen=[('htf__flag_h1_native_structure_against','TRUE','H1 structure against'),
  ('core__flag_pre15_low_er','FALSE','Prior15 ER >0.25'),
  ('htf__flag_h1_slope3_against','TRUE','H1 EMA20 slope against'),
  ('core__flag_body_atr_ge1','TRUE','Trigger body/ATR >=1'),
  ('htf__flag_h1_stretched1atr','FALSE','H1 not stretched >=1ATR'),
  ('structure__flag_wave1_extended','FALSE','W1 not extended')]
 fig,axes=plt.subplots(1,2,figsize=(15,6),gridspec_kw={'width_ratios':[1.25,1]})
 ax=axes[0]
 for i,(col,state,label) in enumerate(chosen):
  r=c.loc[c.feature.eq(col)&c.state.eq(state)&c.dimension.eq('ALL')].iloc[0]
  p=r.realized_win_rate
  ax.errorbar(p,i,xerr=[[p-r.win_wilson95_low],[r.win_wilson95_high-p]],fmt='o',color='#2367a0',capsize=4)
  ax.text(.99,i,f'{r.wins:.0f}/{r.n:.0f}  {p:.1%}',va='center',ha='right',fontsize=10)
 ax.axvline(.5,color='#bb4444',linestyle='--',label='50%; not a barrier-win test')
 ax.axvline(.39,color='gray',linestyle=':',label='Whole sample39%')
 ax.set_yticks(range(len(chosen)),[v[2] for v in chosen]);ax.invert_yaxis();ax.set_xlim(0,1)
 ax.set_xlabel('Realized net position win rate; marginal Wilson95%')
 ax.set_title('Selected descriptive views; prior-data selection')
 ax.legend(loc='lower left',fontsize=8)
 ax=axes[1]
 months=sorted(f.entry_month.unique());x=np.arange(len(months))
 colors=['#2367a0','#cb752e','#398759','#9c53a0']
 for j,(col,state,label) in enumerate(chosen[:4]):
  rows=c.loc[c.feature.eq(col)&c.state.eq(state)&c.dimension.eq('entry_month')].set_index('value').loc[months]
  ax.plot(x,rows.realized_win_rate,marker='o',color=colors[j],label=label)
 ax.axhline(.5,color='#bb4444',linestyle='--',linewidth=.8)
 ax.set_ylim(0,1);ax.set_xticks(x,months);ax.set_ylabel('Realized net win rate')
 ax.set_title('January counterexamples remain')
 ax.legend(loc='lower right',fontsize=8)
 fig.suptitle('XAUUSD+ M5/M1 v1.92 OFF: 100 entries, 2025Jan-Mar\nActual exits vary; these are NOT fixed1R or2R TP-first probabilities',fontsize=13)
 fig.tight_layout();fig.savefig(HERE/'realized_winner_descriptions.png',dpi=160);plt.close(fig)
 result=dict(status='PASS' if all(v for _,v in checks) else 'FAIL',checks=len(checks),failed=[k for k,v in checks if not v],
     inputs_unchanged=True,cell_arithmetic_recomputed=len(c),figure='realized_winner_descriptions.png')
 (HERE/'verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(result,indent=2));assert result['status']=='PASS'

if __name__=='__main__':main()
