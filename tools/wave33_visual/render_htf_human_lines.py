"""Illustrate the independent archived-native-bar reference, not MT5 output."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as dates
from matplotlib.patches import Rectangle

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_htf_human_lines_20261029'
OUT=ROOT/'reports/charts/wave33_htf_human_lines_20261029'
SOURCE=ROOT/'reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_reference'
plt.rcParams.update({'font.family':['Meiryo','Yu Gothic','DejaVu Sans'],'font.size':9,'axes.unicode_minus':False})


def main():
    result=json.loads((QA/'independent_reference.json').read_text(encoding='utf-8'))
    OUT.mkdir(parents=True,exist_ok=True)
    captures=sorted({s['capture'] for s in result['snapshots']})
    for case,capture_text in enumerate(captures,1):
        capture=pd.Timestamp(capture_text.replace('.','-',2))
        fig,axes=plt.subplots(2,1,figsize=(15,10));fig.subplots_adjust(left=.06,right=.98,bottom=.12,top=.91,hspace=.43)
        for ax,tf in zip(axes,['H1','H4']):
            snapshot=next(s for s in result['snapshots'] if s['capture']==capture_text and s['timeframe']==tf)
            selected=snapshot['selected'];bars=pd.read_csv(SOURCE/f'current_2025_v192_PERIOD_{tf}.csv')
            bars['t']=pd.to_datetime(bars.bar_time,format='%Y.%m.%d %H:%M:%S')
            bars['end']=pd.to_datetime(bars.closed_at,format='%Y.%m.%d %H:%M:%S')
            known=bars.loc[bars.end.le(capture)].tail(256)
            first=min(pd.Timestamp(s['a_time'].replace('.','-',2)) for s in selected) if selected else known.t.iloc[-50]
            view=known.loc[known.t.ge(first-pd.Timedelta(hours=8 if tf=='H1' else 24))]
            seconds=3600 if tf=='H1' else 14400
            horizon=capture+pd.Timedelta(seconds=seconds*8)
            candle_width=seconds/86400*.60
            for b in view.itertuples():
                x=dates.date2num(b.t);ink='#268271' if b.close>=b.open else '#be6555'
                ax.vlines(x,b.low,b.high,color=ink,lw=.7)
                ax.add_patch(Rectangle((x-candle_width/2,min(b.open,b.close)),candle_width,max(abs(b.close-b.open),.03),facecolor=ink,alpha=.65,linewidth=0))
            channel=max(selected,key=lambda s:s['b_time']) if selected else None
            for n,s in enumerate(selected):
                a=pd.Timestamp(s['a_time'].replace('.','-',2));b=pd.Timestamp(s['b_time'].replace('.','-',2))
                rise=s['direction']>0;ink='#168278' if rise else '#b66b1c'
                state='突破済・旧線' if s['broken'] else ('3点確認' if s['touches']>=3 else '2点候補')
                style='--' if s['broken'] else '-'
                if s['broken']:ink='#8c959a'
                def value(t):return s['a_price']+(s['b_price']-s['a_price'])*(t-a).total_seconds()/(b-a).total_seconds()
                ax.plot([a,b],[s['a_price'],s['b_price']],color=ink,lw=1,ls=':')
                ax.plot([b,capture],[s['b_price'],value(capture)],color=ink,lw=.8,ls=':')
                label=('上昇支持' if rise else '下降抵抗')+' '+state
                ax.plot([capture,horizon],[value(capture),value(horizon)],color=ink,lw=2,ls=style,label=label)
                for tag,t,p in [('A',a,s['a_price']),('B',b,s['b_price'])]:
                    ax.scatter([t],[p],s=26,color=ink,zorder=4)
                    ax.annotate(f'{tag} {t:%m/%d %H:%M}\n{p:.2f}',(t,p),xytext=(4,12 if not rise else -28),textcoords='offset points',fontsize=7,color=ink)
                if s is channel and s['c_time']:
                    c=pd.Timestamp(s['c_time'].replace('.','-',2));shift=s['direction']*s['channel_width']
                    ax.plot([capture,horizon],[value(capture)+shift,value(horizon)+shift],color=ink,lw=1.4,ls=style,label='平行側（基線の状態を継承）')
                    ax.scatter([c],[s['c_price']],s=38,marker='D',color='#9162a8',zorder=4)
                    ax.annotate(f'C 幅の基準\n{c:%m/%d %H:%M} {s["c_price"]:.2f}',(c,s['c_price']),xytext=(18,-45 if rise else 45),textcoords='offset points',fontsize=7,color='#9162a8',arrowprops={'arrowstyle':'-','color':'#9162a8','lw':.6})
                if s['third_contact_time']:
                    d=pd.Timestamp(s['third_contact_time'].replace('.','-',2));ax.scatter([d],[value(d)],s=65,marker='*',color=ink,zorder=5)
                    ax.annotate('3点目（右2本確認済み）',(d,value(d)),xytext=(4,12),textcoords='offset points',fontsize=7,color=ink)
            ax.axvline(capture,color='#475768',ls='--',lw=1);ax.axvspan(capture,horizon,color='#e7c477',alpha=.12)
            ax.set_title(f'{tf}｜基準時点 {capture:%Y-%m-%d %H:%M}｜許容幅 {snapshot["tolerance"]:.3f}（tickと0.05×TR14平均の大きい方）',loc='left')
            ax.set_xlim(view.t.iloc[0]-pd.Timedelta(seconds=seconds),horizon);ax.margins(y=.17);ax.grid(alpha=.12)
            ax.xaxis.set_major_formatter(dates.DateFormatter('%m/%d\n%H:%M'));ax.xaxis.set_major_locator(dates.AutoDateLocator(minticks=4,maxticks=9))
            ax.legend(loc='upper left',fontsize=8,framealpha=.85)
        fig.suptitle('H1 / H4：外側トレンドラインと平行線の引き方\n保存済みnative足による独立参照モデル・説明図（v1.99のMT5画面ではありません）',fontsize=13)
        fig.text(.06,.025,'点線＝根拠A/Bからの延長。縦線以降＝その時点で固定する線の例。右の薄い領域に将来の値動きは描いていません。\nA/B/Cの時刻は上位足の開始時刻、価格はその足のヒゲ先。接触・突破状態は観測時点までの足だけで評価。\n採点幅と本数は実装上の仮定です。MQLの逐次Feed・known_at・突破記憶との完全一致や収益性を示す図ではありません。',fontsize=8,linespacing=1.5)
        fig.savefig(OUT/f'{case:02d}_{capture:%Y%m%d_%H%M}_H1_H4.png',dpi=135);plt.close(fig)
    print(json.dumps({'charts':len(captures),'path':str(OUT),'native_execution':False},ensure_ascii=False))


if __name__=='__main__':main()
