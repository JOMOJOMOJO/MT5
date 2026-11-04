"""Render declared illustrative native cases and complete-study diagnostics."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030'
RUN=ROOT/'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
FMT='%Y.%m.%d %H:%M:%S'
plt.rcParams.update({'font.family':['Meiryo','Yu Gothic','DejaVu Sans'],'font.size':10,'axes.unicode_minus':False})


def main():
    out=BASE/'cases';out.mkdir(exist_ok=True)
    allf=pd.read_csv(BASE/'structure/features.csv',keep_default_na=False)
    f=allf.loc[allf.dataset.eq('native_v198_2025')].copy()
    l=pd.read_csv(BASE/'lifecycle/features.csv',keep_default_na=False)
    p=pd.read_csv(RUN/'analysis/positions.csv',keep_default_na=False).query("arm=='off'").set_index('setup_id')
    f=f.merge(l[['setup_id','first_peak_time','first_peak_price','first_peak_known_at','final_w2_time','final_w2_price','width_multiple','w2_beyond_first_peak']],on='setup_id',validate='one_to_one')
    near=f.retest_prior_outer.astype(str).str.lower().eq('true')
    absorbed=f.w2_beyond_first_peak.astype(str).str.lower().eq('true')
    selected=[]
    for title,group in [('前の高値・安値へ再到達して負けた例',f.loc[near&f.net_r.lt(0)].sort_values('order_at')),
                        ('同じ再到達形でも勝った反例',f.loc[near&f.net_r.gt(0)].sort_values('order_at')),
                        ('最初の①が延長後の大きな波へ取り込まれた例',f.loc[absorbed&f.direction.eq('LONG')&f.net_r.lt(0)].sort_values('order_at')),
                        ('幅の拡大が最大でも勝った反例',f.loc[f.extended&f.net_r.gt(0)].sort_values(['width_multiple','order_at'],ascending=[False,True]))]:
        used={v[1].setup_id for v in selected};group=group.loc[~group.setup_id.isin(used)]
        if len(group):selected.append((title,group.iloc[0]))
    bars=pd.read_csv(RUN/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_lower_bars.csv',sep=';',usecols=['bar_time','closed_at','high','low','close'])
    bars['t']=pd.to_datetime(bars.bar_time,format=FMT);bars['end']=pd.to_datetime(bars.closed_at,format=FMT)
    records=[]
    for i,(title,r) in enumerate(selected,1):
        trade=p.loc[r.setup_id];pre=json.loads(r.pre_history_json)
        first=min([pd.Timestamp(v['time'].replace('.','-',2)) for v in pre]+[pd.Timestamp(r.start_at.replace('.','-',2))])-pd.Timedelta(minutes=10)
        entry=pd.Timestamp(trade.entry_msc,unit='ms');exit=pd.Timestamp(trade.exit_msc,unit='ms')
        last=exit+pd.Timedelta(minutes=10)
        g=bars.loc[bars.t.ge(first)&bars.t.le(last)].copy();price=g.close.copy();price.loc[g.t.diff().ne(pd.Timedelta(minutes=1))]=np.nan
        fig,ax=plt.subplots(figsize=(15.5,8));fig.subplots_adjust(left=.065,right=.98,top=.85,bottom=.34)
        ax.plot(g.end,price,color='#53666d',lw=.85,label='保存M1終値（Bid参考）')
        ax.fill_between(g.end,g.low,g.high,color='#9caeb6',alpha=.16,linewidth=0)
        if pre:ax.plot([pd.Timestamp(v['time'].replace('.','-',2)) for v in pre],[v['price'] for v in pre],color='#8a9499',ls='--',marker='o',ms=3,lw=1,label=f'①より前の既知M5山谷{len(pre)}点'+('（8点不足）' if len(pre)<8 else ''))
        start=pd.Timestamp(r.start_at.replace('.','-',2));peak=pd.Timestamp(r.peak_at.replace('.','-',2));fp=pd.Timestamp(r.first_peak_time.replace('.','-',2));w2=pd.Timestamp(r.final_w2_time.replace('.','-',2))
        ax.plot([start,fp],[r.start_price,r.first_peak_price],color='#41afb4',ls='--',lw=2,label='初回固定の①')
        ax.plot([start,peak],[r.start_price,r.peak_price],color='#1685be',lw=2,label='注文時の最終①')
        ax.plot([peak,w2],[r.peak_price,r.final_w2_price],color='#d49721',lw=2,label='最終②')
        if r.prior_same_price!='':
            ax.hlines(float(r.prior_same_price),pd.Timestamp(r.prior_same_time.replace('.','-',2)),last,color='#b477a5',lw=1.2,ls=':',label='①の前の方向側外縁')
        ax.scatter([entry],[trade.entry_price],s=100,marker='^' if r.direction=='LONG' else 'v',color='#218d68',zorder=6,label='実約定')
        ax.scatter([exit],[trade.exit_price],s=80,marker='x',color='#9c4f4a' if r.net_r<0 else '#218d68',zorder=6,label='実決済')
        ax.hlines(trade.initial_sl,entry,last,color='#c56b62',ls='--',lw=1,label='元SL')
        ax.hlines(trade.request_tp,entry,last,color='#3d967f',ls='--',lw=1,label='全数量1R TP')
        ax.axvspan(entry,last,color='#bcc7ce',alpha=.1)
        ax.set_xlim(first,last);ax.margins(y=.16);ax.grid(alpha=.13)
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%m/%d\n%H:%M'));ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4,maxticks=9))
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.18),ncol=4,frameon=False,fontsize=8)
        fig.suptitle(f'{i:02d}｜{title}\n{r.order_at} {r.direction} / 実現 {r.net_r:+.3f}R / 延長revision {r.revision}',fontsize=13)
        text=[f'① 起点 {r.start_price:.2f} → 初回頂点 {r.first_peak_price:.2f} → 最終頂点 {r.peak_price:.2f}｜幅 {r.width_multiple:.3f}倍｜最終② {r.final_w2_price:.2f}',
            f'入口 {trade.entry_price:.2f} / 元SL {trade.initial_sl:.2f} / 1R TP {trade.request_tp:.2f}｜①終点まで {r.w1_room_r:.3f}R｜①期間 {r.w1_minutes:.0f}分',
            f'前史は初回候補 {r.first_candidate_at} までに既知の点だけ。最終①と過去外縁の差÷①幅={float(r.peak_outer_fraction):+.3f}' if r.peak_outer_fraction!='' else '前史8点は計測不可。',
            '各説明分類の最初の例、または勝ちの最大幅拡大例を機械的に採用。統計は全件使用。再到達形は完成ダブルトップ／ボトムの認定ではない。',
            '保存足・実約定の再描画。灰色領域は約定後の説明用。ヒゲの足内時刻・Ask経路・足内の先着順はM1足だけでは再現できない。']
        fig.text(.065,.022,'\n'.join(text),fontsize=8.5,va='bottom',linespacing=1.5)
        filename=f'{i:02d}_{r.direction}_{"loss" if r.net_r<0 else "win"}.png';fig.savefig(out/filename,dpi=140);plt.close(fig)
        records.append(dict(case=i,title=title,setup_id=r.setup_id,order_at=r.order_at,net_r=r.net_r,width_multiple=r.width_multiple,file=filename))
    pd.DataFrame(records).to_csv(out/'index.csv',index=False)
    # All six native diagnostic contrasts, with every year shown separately.
    d=pd.read_csv(BASE/'structure/fixed_contrasts.csv')
    names=['過去外縁と同水準','過去外縁を明確更新','先行高安2回同方向更新','①幅が直前脚の2倍以上','①起点が過去レンジ内部','①期間4h以上']
    flags=['retest_prior_outer','breaks_prior_outer','prior_mature','w1_twice_prior_leg','origin_inside_prior_range','w1_ge4h']
    fig,axes=plt.subplots(2,2,figsize=(15,9),sharex=True);fig.subplots_adjust(left=.20,right=.97,bottom=.13,top=.88,hspace=.38,wspace=.42)
    for ax,year in zip(axes.ravel(),[2020,2023,2024,2025]):
        g=d.loc[d.year.eq(year)].set_index('feature').loc[flags]
        y=np.arange(6);mid=g.delta_mean_r.to_numpy();lo=g.week_cluster_95_low.to_numpy();hi=g.week_cluster_95_high.to_numpy()
        ax.errorbar(mid,y,xerr=np.vstack([mid-lo,hi-mid]),fmt='o',capsize=3,color='#28788c')
        ax.axvline(0,color='#89969d',lw=1);ax.set_yticks(y,names);ax.invert_yaxis();ax.grid(axis='x',alpha=.16)
        ax.set_title(f'{year}｜'+('旧v1.80・別出口の実現R' if year!=2025 else 'v1.98・固定1Rのnative純R'),loc='left',fontsize=11)
        ax.set_xlabel('該当群 − 非該当群：平均純R差 / 週cluster 95%参考区間')
    fig.suptitle('①の前史6特徴：関連の向きは年をまたいで安定していない\n各年を別集団で計算。欠測は分母から消さず別セル保存。①は初回認定時に既知の前史で分類。',fontsize=13)
    fig.text(.06,.035,'固定した6特徴の記述診断。これらは以前から調べた期間で、未見OOSではありません。区間は因果効果・将来の不変性を証明しません。\n旧版の実現出口は新固定1Rと異なります。RR1先着proxyは別表。6特徴を考慮した参考99.167%区間と全月/方向セルも保存。',fontsize=9)
    fig.savefig(BASE/'structure/six_feature_comparison.png',dpi=140);plt.close(fig)
    print(json.dumps({'cases':len(records),'native_or_tester_started':False,'plot':'six_feature_comparison.png'},ensure_ascii=False))


if __name__=='__main__':main()
