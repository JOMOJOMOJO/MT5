"""Analyze the fixed four-pass native risk allocation comparison; no new tests."""
from pathlib import Path
import importlib.util
import json
import os
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
if os.name=='nt' and not str(ROOT).startswith('\\\\?\\'):ROOT=Path('\\\\?\\'+str(ROOT))
BATCH=ROOT/'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
OUT=BATCH/'analysis';OUT.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('relative_native_reader',ROOT/'tools/wave33_visual/analyze_h1_wait_native.py')
reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
reader.EVENTS+=['FIXED_RR_TP_CONFIRMED']
ns={'s':'urn:schemas-microsoft-com:office:spreadsheet'}
summary={};position_frames=[];pair_frames=[];month_frames=[];side_frames=[];policy_frames=[];hashes={};repairs=[]
for window,start,end in [('year2025','2025-01-01','2025-12-31'),('year2024h2','2024-07-01','2024-12-31')]:
    reader.BATCH=BATCH/window;reader.OUT=OUT
    report=next((BATCH/window/'native').glob('*.xml'))
    hashes[report.relative_to(ROOT).as_posix()]=reader.sha(report)
    tree=ET.parse(report).getroot()
    values=[[(''.join(c.itertext())).strip() for c in row.findall('s:Cell/s:Data',ns)] for row in tree.findall('.//s:Table/s:Row',ns)]
    records=[dict(zip(values[0],row)) for row in values[1:]];assert len(records)==2
    native={('on' if r['InpReduceHighRelativeCostRisk'].lower() in ['true','1'] else 'off'):r for r in records}
    assert set(native)=={'off','on'}
    reader.native_html=lambda arm:{'Total Net Profit:':native[arm]['Profit'],'Total Trades:':native[arm]['Trades'],'Profit Factor:':native[arm]['Profit Factor']}
    positions={};events={};signals={};waits={};info={}
    for mode in ['off','on']:
        for suffix in ['events','raw_deals','h1_breakout_wait','relative_cost_risk','cost_contract']:
            path=reader.source(mode,suffix);hashes[path.relative_to(ROOT).as_posix()]=reader.sha(path)
        p,e,sig,w,metrics,fixed,raw=reader.extract(mode)
        metrics.pop('native_html');metrics['native_optimization_row']=native[mode]
        metrics['native_equity_dd_percent']=float(native[mode]['Equity DD %'])
        cash_curve=np.r_[0,p.sort_values(['exit_msc','position_id']).net_cash.cumsum().to_numpy()]
        metrics['closed_cash_dd']=float(np.max(np.maximum.accumulate(cash_curve)-cash_curve))
        risk=pd.read_csv(reader.source(mode,'relative_cost_risk'),sep=';')
        size=risk.loc[risk.phase.eq('SIZE_READY') & risk.setup_id.isin(p.setup_id)].copy()
        assert len(size)==len(p) and size.setup_id.is_unique
        p=p.merge(size[['setup_id','ratio','scale','base_budget','effective_budget','raw_lots','volume','one_lot_loss']],on='setup_id',suffixes=('','_request'),validate='one_to_one')
        p['high_relative_cost']=p.ratio.gt(.0305)
        metrics['high_relative_cost_positions']=int(p.high_relative_cost.sum())
        metrics['budget_reduced_positions']=int(p.scale.eq(.5).sum())
        metrics['sizing_rejection_rows']=int(risk.phase.eq('SIZE_REJECT').sum())
        metrics['costs']={col:float(p[col].sum()) for col in ['price_profit','commission','swap','fee']}
        p['window']=window
        for high,g in p.groupby('high_relative_cost'):
            policy_frames.append(dict(window=window,mode=mode,high_relative_cost=bool(high),**reader.stats(g)))
        position_frames.append(p)
        for month,g in p.groupby('entry_month'):
            month_frames.append(dict(window=window,mode=mode,entry_month=month,**reader.stats(g)))
        for direction,g in p.groupby('direction'):
            side_frames.append(dict(window=window,mode=mode,direction=direction,**reader.stats(g)))
        positions[mode],events[mode],signals[mode],waits[mode],info[mode]=p,e,sig,w,metrics
        p.to_csv(OUT/f'positions_{window}_{mode}.csv',index=False)
        repairs+=fixed
        print(json.dumps(dict(window=window,mode=mode,**{k:metrics[k] for k in ['n','wins','losses','net_cash','net_r','pf_cash','max_loss_streak','native_equity_dd_percent','budget_reduced_positions']})),flush=True)
    paired=reader.pair(positions['off'],positions['on'],signals,waits)
    paired['window']=window
    assert abs(paired.delta_cash.sum()-(info['on']['net_cash']-info['off']['net_cash']))<1e-7
    assert abs(paired.delta_r.sum()-(info['on']['net_r']-info['off']['net_r']))<1e-8
    matched=positions['off'].merge(positions['on'],on='candidate_key',suffixes=('_off','_on'),validate='one_to_one')
    changes={}
    for col in ['entry_msc','entry_price','initial_sl','request_tp','exit_msc','exit_price','exit_reason','volume']:
        changes[col]=int(matched[col+'_off'].ne(matched[col+'_on']).sum())
    categories=[]
    for cat,g in paired.groupby('category'):
        categories.append(dict(category=cat,n=len(g),delta_cash=float(g.delta_cash.sum()),delta_own_r=float(g.delta_r.sum())))
    comp=dict(delta_cash=float(paired.delta_cash.sum()),delta_own_r=float(paired.delta_r.sum()),matched=len(matched),changes=changes,
              attribution=categories,wins_to_losses=int((paired.off_winner.eq(True)&paired.on_winner.eq(False)).sum()),
              losses_to_wins=int((paired.off_winner.eq(False)&paired.on_winner.eq(True)).sum()),
              removed=int(paired.category.eq('REMOVED_OFF_POSITION').sum()),added=int(paired.category.eq('ADDED_ON_POSITION').sum()),
              sum_off_anchor_r_on=float((matched.net_cash_on/matched.risk_money_off).sum()),
              sum_off_anchor_r_off=float((matched.net_cash_off/matched.risk_money_off).sum()))
    paired['week']=pd.to_datetime(paired.original_signal_at,format=reader.FMT).dt.strftime('%G-W%V')
    weeks=pd.date_range(start,end,freq='D').strftime('%G-W%V').unique()
    weekly=paired.groupby('week').agg(delta_cash=('delta_cash','sum'),n=('off_setup_id',lambda x:x.ne('').sum())).reindex(weeks,fill_value=0)
    rng=np.random.default_rng(2042025 if window=='year2025' else 2042024)
    ix=rng.integers(0,len(weekly),size=(20000,len(weekly)))
    den=weekly.n.to_numpy()[ix].sum(axis=1);num=weekly.delta_cash.to_numpy()[ix].sum(axis=1)
    comp['weekly_bootstrap_95_delta_cash_per_original_position']=np.quantile(num[den>0]/den[den>0],[.025,.975]).tolist()
    comp['weekly_clusters']=len(weeks)
    comp['inference']='DESCRIPTIVE_ALREADY_VIEWED_WINDOWS_NOT_UNTOUCHED_OOS'
    weekly.to_csv(OUT/f'weekly_deltas_{window}.csv')
    summary[window]=dict(off=info['off'],on=info['on'],comparison=comp)
    pair_frames.append(paired)

all_positions=pd.concat(position_frames,ignore_index=True)
all_pairs=pd.concat(pair_frames,ignore_index=True)
all_positions.to_csv(OUT/'positions_all.csv',index=False)
all_pairs.to_csv(OUT/'paired_trades.csv',index=False)
pd.DataFrame(month_frames).to_csv(OUT/'monthly.csv',index=False)
pd.DataFrame(side_frames).to_csv(OUT/'sides.csv',index=False)
pd.DataFrame(policy_frames).to_csv(OUT/'policy_groups.csv',index=False)
for name,h in hashes.items():assert reader.sha(ROOT/name)==h,name
(OUT/'source_input_hashes.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
(OUT/'csv_repairs.json').write_text(json.dumps(repairs,indent=2)+'\n',encoding='utf-8')
summary['limits']=['2025 and2024 were already viewed; no untouched OOS','Observed common stable specification and flat fee profile do not prove historical cost fidelity',
                   'Both jobs start with5000 independently; do not sum windows as one compounded portfolio','Native risk allocation can preserve own-risk R while changing cash and drawdown',
                   'Cache availability is not pure real-tick coverage certification; native journals and parent dataset limitations apply']
(OUT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')

fig,axes=plt.subplots(1,2,figsize=(12.5,4.8),constrained_layout=True)
for ax,window in zip(axes,['year2025','year2024h2']):
    for mode,label,color in [('off','Normal risk','#697583'),('on','High ratio: half risk','#198a73')]:
        p=all_positions.loc[all_positions.window.eq(window)&all_positions.arm.eq(mode)].sort_values(['exit_msc','position_id'])
        ax.plot(pd.to_datetime(p.exit_msc,unit='ms'),5000+p.net_cash.cumsum(),label=label,color=color)
    ax.axhline(5000,color='#777',lw=.7);ax.grid(axis='y',alpha=.2);ax.legend();ax.set_ylabel('USD')
    ax.set_title(window+' | closed-position cash balance');ax.tick_params(axis='x',rotation=30)
fig.suptitle('Fixed SL/TP | spread/original-SL >3.05%: budget x0.5\nNative costs recorded; each window starts at5000; viewed periods, not live validation',fontsize=12)
fig.savefig(OUT/'comparison.png',dpi=160);plt.close(fig)
print(json.dumps({w:summary[w]['comparison'] for w in ['year2025','year2024h2']}),flush=True)
