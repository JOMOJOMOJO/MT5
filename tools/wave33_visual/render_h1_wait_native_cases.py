"""Illustrative actual matched paths; no new signal or performance selection."""
import html
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from analyze_h1_wait_native import BATCH,OUT,FMT,read_wait,source

plt.rcParams.update({'font.family':['Meiryo','Yu Gothic','DejaVu Sans'],'font.size':10,'axes.unicode_minus':False})


def dt(value):return pd.to_datetime(value,format=FMT)


def main():
    p=pd.read_csv(OUT/'positions.csv');pairs=pd.read_csv(OUT/'paired_attribution.csv',keep_default_na=False)
    off=p.loc[p.arm.eq('off')].set_index('candidate_key');on=p.loc[p.arm.eq('on')].set_index('candidate_key')
    waits,_=read_wait('on')
    off_win=pairs.off_winner.astype(str).str.lower().eq('true')
    on_win=pairs.on_winner.astype(str).str.lower().eq('true')
    selected=[]
    for direction in ['LONG','SHORT']:
        g=pairs.loc[pairs.category.eq('RETAINED_DELAYED_OR_CHANGED_ENTRY') & pairs.direction.eq(direction)
            & off_win & ~on_win].sort_values('original_signal_at')
        if len(g):selected.append((g.iloc[0],f'{direction}：元の入口はTP、遅延後はSL'))
    g=pairs.loc[pairs.category.eq('REMOVED_OFF_POSITION')].sort_values('original_signal_at')
    selected.append((g.iloc[0],'元条件の負けを待機で見送った例'))
    g=pairs.loc[pairs.category.eq('RETAINED_DELAYED_OR_CHANGED_ENTRY') & on_win].sort_values('original_signal_at')
    selected.append((g.iloc[0],'元条件・待機後ともTPになった例'))
    bars=pd.read_csv(source('on','lower_bars'),sep=';',usecols=['bar_time','closed_at','open','high','low','close'])
    bars['t']=pd.to_datetime(bars.bar_time,format=FMT);bars['closed']=pd.to_datetime(bars.closed_at,format=FMT)
    target=OUT/'cases';target.mkdir(exist_ok=True);records=[]
    for n,(pair,title) in enumerate(selected,1):
        old=off.loc[pair.candidate_key];new=on.loc[pair.candidate_key] if pair.candidate_key in on.index else None
        sid=pair.on_setup_id or waits.loc[waits.setup_id.eq(old.setup_id),'setup_id'].iloc[0]
        w=waits.loc[waits.setup_id.eq(sid)];arm=w.loc[w.event.eq('WAIT_ARM')].iloc[0]
        ending=w.loc[w.event.isin(['WAIT_CANCEL','WAIT_RELEASE'])].iloc[0]
        arm_at=dt(arm.observed_at);end_at=dt(ending.observed_at)
        start=dt(old.wave1_start_at);peak=dt(old.wave1_peak_at)
        last=max(pd.Timestamp(old.exit_msc,unit='ms'),pd.Timestamp(new.exit_msc,unit='ms') if new is not None else end_at)+pd.Timedelta(minutes=3)
        first=min(start,arm_at-pd.Timedelta(minutes=20))-pd.Timedelta(minutes=5)
        g=bars.loc[bars.t.ge(first)&bars.t.le(last)].copy();x=g.closed
        a,b=dt(arm.a_at),dt(arm.b_at);pa,pb=float(arm.geometry1_price),float(arm.geometry2_price)
        level=np.repeat(pa,len(x)) if a==b else pa+(pb-pa)*(x-a).dt.total_seconds()/(b-a).total_seconds()
        fig,ax=plt.subplots(figsize=(15.4,7.5));fig.subplots_adjust(left=.065,right=.98,top=.85,bottom=.35)
        price=g.close.copy();price.loc[g.t.diff().ne(pd.Timedelta(minutes=1))]=np.nan
        ax.plot(x,price,color='#475d66',lw=1,label='M1終値（Bid参考）')
        ax.fill_between(x,g.low,g.high,color='#9aa7ad',alpha=.18,linewidth=0)
        ax.plot([start,peak],[old.wave1_start_price,old.wave1_peak_price],color='#1684c1',lw=2.2,label='元の①')
        prior=x.lt(arm_at);after=~prior
        ax.plot(x.loc[prior],level[prior],color='#c08415',lw=1.2,ls=':')
        ax.plot(x.loc[after],level[after],color='#c08415',lw=2,label='待機開始時に固定したH1線')
        old_entry=pd.Timestamp(old.entry_msc,unit='ms');old_exit=pd.Timestamp(old.exit_msc,unit='ms')
        ax.hlines(old.initial_sl,old_entry,last,color='#bb504b',ls='--',lw=1.2,label='共通の元SL')
        ax.hlines(old.request_tp,old_entry,last,color='#78858b',ls='--',lw=1.3,label='OFFの1R TP')
        ax.scatter(old_entry,old.entry_price,marker='^' if old.direction=='LONG' else 'v',s=100,color='#697984',label='OFF約定',zorder=6)
        ax.scatter(old_exit,old.exit_price,marker='x',s=85,color='#697984',label='OFF決済',zorder=6)
        if new is not None:
            new_entry=pd.Timestamp(new.entry_msc,unit='ms');new_exit=pd.Timestamp(new.exit_msc,unit='ms')
            ax.hlines(new.request_tp,new_entry,last,color='#188a77',ls='--',lw=1.5,label='ONの再計算1R TP')
            ax.scatter(new_entry,new.entry_price,marker='^' if new.direction=='LONG' else 'v',s=115,color='#188a77',label='ON約定',zorder=6)
            ax.scatter(new_exit,new.exit_price,marker='x',s=100,color='#188a77',label='ON決済',zorder=6)
            ax.axvspan(arm_at,new_entry,color='#e6b64a',alpha=.15)
        else:ax.axvspan(arm_at,end_at,color='#e6b64a',alpha=.15,label='待機→注文なし')
        endpoints=[g.low.min(),g.high.max(),old.initial_sl,old.request_tp]
        if new is not None:endpoints.append(new.request_tp)
        lo,hi=min(endpoints),max(endpoints);pad=(hi-lo)*.12;ax.set_ylim(lo-pad,hi+pad)
        ax.set_xlim(first,last);ax.grid(alpha=.15)
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%m/%d\n%H:%M'));ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3,maxticks=9))
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.17),ncol=4,fontsize=8,frameon=False)
        fig.suptitle(f'{n:02d}｜{title}\n{old.signal_at} / XAUUSD+ / 固定1:1・元SLを維持',fontsize=13)
        text=[f'OFF {old.net_r:+.3f}R / 元の入口 {old.entry_price:.2f} / 元SL {old.initial_sl:.2f} / TP {old.request_tp:.2f}']
        if new is not None:
            text.append(f'ON {new.net_r:+.3f}R / 待機後入口 {new.entry_price:.2f} / TP {new.request_tp:.2f} / SL幅 {new.risk_price/old.risk_price:.3f}倍 / 待機 {new.wait_minutes:.1f}分')
        else:text.append(f'ONは注文なし / {ending.reason} / {ending.observed_at}')
        text += [f'H1 {arm.line_kind}｜A {arm.a_at} @ {float(arm.a_price):.3f} / B {arm.b_at} @ {float(arm.b_price):.3f} / 線known {arm.line_known_at}',
            '説明用に各分類の日時が早い例を採用。統計には全28待機・全13遅延・全15見送りを含む。',
            '保存足からの再描画。ショートのSL/TPはAskで執行され、Bid包絡との重なりだけでは正確な接触・足内順序を再現できない。']
        fig.text(.065,.025,'\n'.join(text),fontsize=9,va='bottom',linespacing=1.5)
        file=f'{n:02d}_{old.direction}_{"delayed" if new is not None else "cancelled"}.png'
        fig.savefig(target/file,dpi=150);plt.close(fig)
        records.append(dict(case=n,title=title,off_setup_id=old.setup_id,on_setup_id=sid,candidate_key=pair.candidate_key,
            off_r=float(old.net_r),on_r=float(new.net_r) if new is not None else 0.,file=file,
            selection='earliest_in_declared_illustrative_cell;not_statistical_selection'))
    pd.DataFrame(records).to_csv(target/'index.csv',index=False)
    body=''.join(f'<article><h2>{r["case"]:02d} {html.escape(r["title"])}</h2><a href="{r["file"]}"><img src="{r["file"]}"></a></article>' for r in records)
    (target/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>H1突破待ち・実際の入口差</title><style>body{font:16px sans-serif;margin:24px;background:#eef2f4;color:#263f4b}article{padding:16px;margin:24px 0;background:white}img{width:100%;height:auto}</style><h1>H1突破待ち・元入口と遅延入口</h1><p>これは保存された実際のOFF/ONの約定を同じM1経路に重ねた説明図です。好都合な少数例から成績を計算せず、集計は全件を使っています。</p>'+body,encoding='utf-8')
    print(json.dumps({'cases':len(records),'native_test_started':False,'kind':'SAVED_NATIVE_MATCHED_PATHS_NOT_MT5_SCREENSHOTS'},indent=2))


if __name__=='__main__':main()
