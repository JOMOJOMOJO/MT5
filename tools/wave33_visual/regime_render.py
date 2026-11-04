"""Readable frozen research plots and balanced case gallery; no MT5 launch."""
from pathlib import Path
import csv,json,html
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle
from january_higher_tf import ema

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
plt.rcParams['font.family']=['Meiryo','Yu Gothic','DejaVu Sans']
plt.rcParams['axes.unicode_minus']=False
FMT='%Y.%m.%d %H:%M:%S'

def finite(v):
 try:return np.isfinite(float(v))
 except (TypeError,ValueError):return False

def bars(path):
 b=pd.read_csv(path,sep=';')
 for key in ['bar_time','closed_at','known_at']:b[key]=pd.to_datetime(b[key],format=FMT)
 return b

def candles(ax,b,width):
 for r in b.itertuples():
  x=mdates.date2num(r.closed_at);color='#11856d' if r.close>=r.open else '#ae6557'
  ax.plot([x,x],[r.low,r.high],color=color,lw=.65)
  ax.add_patch(Rectangle((x-width/2,min(r.open,r.close)),width,max(abs(r.close-r.open),(r.high-r.low)*.025),facecolor=color,edgecolor=color,lw=.4))

def overview(frame):
 fig,axes=plt.subplots(2,2,figsize=(13,8),dpi=140,constrained_layout=True)
 for i,flag in enumerate(['htf__flag_h1_stretched1atr','structure__flag_wave1_extended']):
  ax=axes[0,i]
  names=['非該当','該当'];means=[];counts=[]
  for state in [0,1]:
   g=frame.loc[frame[flag].eq(state)];means.append(g.net_r.mean());counts.append(len(g))
  ax.bar(names,means,color=['#47758e','#bc6c48']);ax.axhline(0,color='#444',lw=.7)
  for j,(m,n) in enumerate(zip(means,counts)):ax.text(j,m-.035,f'{n}件\n{m:+.3f}R',ha='center',va='top',fontsize=10)
  ax.set_ylim(-.8,.12);ax.set_ylabel('1取引平均R')
  ax.set_title(['H1 EMA20から売買方向に1ATR以上離れた入口','①が延長された後の入口'][i],fontsize=11)
  ax.grid(axis='y',alpha=.18)
 for ax,flag,title in [(axes[1,0],'htf__flag_h1_stretched1atr','H1の離れ：月別'),(axes[1,1],'structure__flag_wave1_extended','①延長：月別')]:
  for state,label,color in [(0,'非該当','#47758e'),(1,'該当','#bc6c48')]:
   values=[frame.loc[frame.entry_month.eq(month)&frame[flag].eq(state),'net_r'].mean() for month in ['2025-01','2025-02','2025-03']]
   ax.plot(['1月','2月','3月'],values,marker='o',color=color,label=label)
  ax.set_title(title);ax.axhline(0,color='#444',lw=.7);ax.grid(alpha=.18);ax.legend()
 fig.suptitle('100取引の探索的診断：不利な傾向はあるが、原因・採用条件は未確定\nH1の離れは2件欠測。閾値探索なし。下段は同じ100件の月別内訳で独立検証ではない。',fontsize=12)
 fig.savefig(BASE/'diagnostic_overview.png');plt.close(fig)

def main():
 f=pd.read_csv(BASE/'all_features.csv',low_memory=False);overview(f)
 manifest=json.loads((BASE/'source_manifest.json').read_text());cache={};m5=[];orders={}
 for run,meta in manifest.items():
  cache[run]=bars(ROOT/meta['source']['lower_bars']['path']);u=bars(ROOT/meta['source']['upper_bars']['path']);m5.append(u)
  e=pd.read_csv(ROOT/meta['source']['events']['path'],sep=';',dtype=str,keep_default_na=False)
  for _,o in e.loc[e.event_type=='ORDER'].iterrows():orders[(run,o.setup_id)]=o
 upper=pd.concat(m5).sort_values(['bar_time','known_at']).drop_duplicates('bar_time').reset_index(drop=True)
 u=upper.set_index('bar_time')
 h=u.resample('h').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),count=('close','size'),known_at=('known_at','max'))
 h=h.loc[h['count']==12].dropna();h['closed_at']=h.index+pd.Timedelta(hours=1);h['ema20']=ema(h.close.tolist(),20)
 selected={}
 for (month,direction),g in f.groupby(['entry_month','direction']):
  for win in [True,False]:
   z=g.loc[(g.net_r>0).eq(win)].sort_values('fill_msc')
   if len(z):selected[z.iloc[0].sample_id]=f'{month} {direction} '+('最初の勝ち' if win else '最初の負け')
 for flag,label in [('htf__flag_h1_stretched1atr','H1の離れ'),('structure__flag_wave1_extended','①延長')]:
  for win in [True,False]:
   z=f.loc[f[flag].eq(1)&(f.net_r>0).eq(win)].sort_values('fill_msc')
   if len(z):selected.setdefault(z.iloc[0].sample_id,label+('の勝ち反例' if win else 'の負け例'))
 z=f.loc[f.setup_id=='W33_XAUUSD+_5_1_LONG_1742424600_196']
 if len(z):selected[z.iloc[0].sample_id]='ロールオーバーと部分利確拒否の個別例'
 gallery=BASE/'cases';gallery.mkdir(exist_ok=True);records=[]
 for i,(sample_id,selection) in enumerate(selected.items(),1):
  r=f.loc[f.sample_id==sample_id].iloc[0];o=orders[(r.run,r.setup_id)]
  at=pd.Timestamp(int(r.fill_msc),unit='ms');exit_at=pd.Timestamp(int(r.exit_msc),unit='ms')
  d=1 if r.direction=='LONG' else -1;entry=float(r.entry_price);sl=float(r.initial_sl);risk=float(r.original_risk_price)
  origin=pd.to_datetime(o.wave1_start_time,format=FMT);peak=pd.to_datetime(o.wave1_peak_time,format=FMT);w2=pd.to_datetime(o.wave2_extreme_time,format=FMT)
  before=h.loc[h.closed_at<=at].tail(36);hstart=before.index.min() if len(before) else at-pd.Timedelta(hours=12)
  hb=h.loc[(h.closed_at>=hstart)&(h.closed_at<=at+pd.Timedelta(hours=6))].copy();hb['bar_time']=hb.index
  start5=max(origin-pd.Timedelta(minutes=45),at-pd.Timedelta(hours=12));u5=upper.loc[(upper.closed_at>=start5)&(upper.closed_at<=at+pd.Timedelta(minutes=45))]
  lower=cache[r.run];mstart=at-pd.Timedelta(minutes=70);mend=min(at+pd.Timedelta(minutes=90),exit_at+pd.Timedelta(minutes=8));mend=max(mend,at+pd.Timedelta(minutes=20))
  l=lower.loc[(lower.closed_at>=mstart)&(lower.closed_at<=mend)]
  fig,axes=plt.subplots(3,1,figsize=(12,9),dpi=125,constrained_layout=True,gridspec_kw={'height_ratios':[1,1.2,1.3]})
  for ax,b,w,title in [(axes[0],hb,.65/24,'H1（完全なM5集約）'),(axes[1],u5,3.5/1440,'M5：注文時点で既知の①と②'),(axes[2],l,.65/1440,'M1：入口と元SL・＋1R水準')]:
   candles(ax,b,w)
   if len(b):
    left=b.closed_at.min()-pd.Timedelta(minutes=1);right=b.closed_at.max()+pd.Timedelta(minutes=1);ax.set_xlim(left,right)
    unfinished=b.loc[(b.bar_time<=at)&(b.closed_at>at)]
    gray_start=min(at,unfinished.bar_time.min()) if len(unfinished) else at
    ax.axvspan(gray_start,right,color='#aab1b8',alpha=.17)
   ax.axvline(at,color='#257c39',ls='--',lw=.9)
   ax.grid(alpha=.14);ax.set_title(title,loc='left',fontsize=10)
   ax.xaxis.set_major_formatter(mdates.DateFormatter('%m/%d %H:%M'));ax.tick_params(axis='x',labelsize=8)
  axes[0].plot(hb.closed_at,hb.ema20,color='#385db2',lw=1,label='EMA20（因果計算）');axes[0].legend(loc='upper left',fontsize=8)
  axes[1].plot([origin,peak],[float(o.wave1_start_price),float(o.wave1_peak_price)],color='#247eb2',lw=2,label='① 注文時の固定アンカー')
  axes[1].plot([peak,w2],[float(o.wave1_peak_price),float(o.wave2_extreme_price)],color='#da921b',lw=2,label='② 注文時の極値')
  oldprice=r.get('structure__wave1_original_peak_price',np.nan)
  oldtime=r.get('structure__wave1_original_peak_at','')
  if finite(oldprice) and isinstance(oldtime,str) and oldtime and float(r['structure__wave1_revision'])>0:
   axes[1].scatter([pd.to_datetime(oldtime)],[float(oldprice)],color='#247eb2',marker='x',s=40,label='延長前の①終点')
  axes[1].legend(loc='upper left',fontsize=8)
  axes[2].plot([at,mend],[entry,entry],color='#21823c',lw=1.2,label='ENTRY')
  axes[2].plot([at,mend],[sl,sl],color='#bc383b',lw=1.1,label='元SL')
  axes[2].plot([at,mend],[entry+d*risk,entry+d*risk],color='#67a56b',lw=.9,ls=':',label='＋1R（半分利確開始）')
  obstacle=r.get('htf__ea_nearest_obstacle_price',np.nan);known=r.get('htf__ea_nearest_obstacle_known_at','')
  if finite(obstacle) and isinstance(known,str) and known:
   kt=max(pd.to_datetime(known),l.closed_at.min())
   axes[2].plot([kt,mend],[float(obstacle),float(obstacle)],color='#9b559e',ls='--',lw=.8,label='EA最寄り候補（M5）')
  axes[2].legend(loc='upper left',fontsize=8,ncol=4)
  stretch=r['htf__h1_close_to_ema20_atr'];stext=f'{stretch:.2f}ATR' if finite(stretch) else '履歴不足'
  extension=int(r['structure__wave1_revision'])
  fig.suptitle(f'{i:02d} {r.fill_at} {r.direction} {r.net_r:+.3f}R｜{selection}\nH1 EMA20から売買方向の離れ {stext}／①延長 {extension}回／①終点が既知になった時刻 {o.wave1_peak_known_at}',fontsize=11)
  axes[2].set_xlabel('灰色は注文時に未確定の足・その後の結果。図は保存足とORDERからの再構成で、MT5実画面ではない。',fontsize=9)
  name=f'case_{i:02d}.png';fig.savefig(gallery/name);plt.close(fig)
  records.append(dict(case=i,file=name,sample_id=sample_id,selection=selection,fill_at=r.fill_at,direction=r.direction,net_r=float(r.net_r),stretch_atr=float(stretch) if finite(stretch) else None,extension_revisions=extension,peak_known_at=o.wave1_peak_known_at))
 pd.DataFrame(records).to_csv(gallery/'manifest.csv',index=False,encoding='utf-8-sig')
 cards=''.join(f'<article><h2>{v["case"]:02d} {html.escape(v["fill_at"])} {v["direction"]} {v["net_r"]:+.3f}R</h2><p>{html.escape(v["selection"])}</p><a href="{v["file"]}"><img loading="lazy" src="{v["file"]}"></a></article>' for v in records)
 page='''<!doctype html><html lang="ja"><meta charset="utf-8"><title>Wave33比較事例</title><style>body{font-family:Meiryo,sans-serif;max-width:1200px;margin:24px auto;background:#f3f5f7;color:#243039}article{background:white;padding:12px;margin:18px 0;border-radius:8px}h1{font-size:24px}h2{font-size:17px}img{width:100%;height:auto}</style><h1>2025年1〜3月：勝ち・負け・反例</h1><p>各月×方向の時系列最初の勝ち・負け、H1の離れ/延長の最初の勝ち反例・負け、個別費用事例。集計結論は図の選択ではなく全100件に基づく。灰色は注文時に未確定の足・その後の結果説明で、予測入力ではない。</p><p><a href="../README.md">分析本文</a> / <a href="manifest.csv">選定規則と時刻</a> / <a href="../all_features.csv">全100件</a></p>'''+cards+'</html>'
 (gallery/'index.html').write_text(page,encoding='utf-8')
 (BASE/'render_audit.json').write_text(json.dumps({'case_count':len(records),'primary_entries':100,'selection':'earliest win/loss eachmonth-direction plus fixed mechanismcounterexamples and swapcase','future_gray_separated':True,'not_native_screenshots':True,'files':[v['file'] for v in records]},indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'cases':len(records),'overview':'diagnostic_overview.png'}))
if __name__=='__main__':main()
