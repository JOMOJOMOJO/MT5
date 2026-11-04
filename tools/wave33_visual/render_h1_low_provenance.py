"""Plot the audited H1 source points from frozen M15 extracts, not an MT5 screenshot."""
from pathlib import Path
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib import font_manager

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_htf_wave_snapshot_20261028'


def main():
    font=font_manager.FontProperties(fname='C:/Windows/Fonts/YuGothM.ttc')
    plt.rcParams.update({'font.family':font.get_name(),'font.size':11,'axes.unicode_minus':False})
    with (QA/'provenance/h1_from_m15.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==10 and all(int(r['m15_count'])==4 for r in rows)
    fig,ax=plt.subplots(figsize=(13,6.8));fig.patch.set_facecolor('#101820');ax.set_facecolor('#080e14')
    for r in rows:
        hour=int(r['h1_open_at'][11:13]);o,h,l,c=[float(r[k]) for k in ('open','high','low','close')]
        ink='#48dd98' if c>=o else '#ef7785'
        ax.plot([hour,hour],[l,h],color=ink,lw=1.3)
        ax.add_patch(Rectangle((hour-.22,min(o,c)),.44,max(abs(c-o),.004),facecolor=ink,edgecolor=ink))
    def level(hour):return 156.911+(157.295-156.911)*(hour-15)/5
    ax.plot([15,20],[level(15),level(20)],color='#b4bbc4',ls='--',lw=1.7)
    ax.plot([20,23],[level(20),level(23)],color='#7d8792',ls=':',lw=1.3)
    ax.plot([23,24],[level(23),level(24)],color='#f2c94c',lw=3)
    ax.scatter([15,20],[156.911,157.295],s=90,edgecolors='#f2c94c',facecolors='#080e14',linewidths=2,zorder=5)
    style={'facecolor':'#152330','edgecolor':'#556b7c','pad':7}
    ax.annotate('A：15:00のH1足\n安値 156.911\n確定を知るのは18:00',xy=(15,156.911),xytext=(13.0,156.70),
                color='#f2d469',bbox=style,arrowprops={'arrowstyle':'->','color':'#f2d469'},fontsize=11)
    ax.annotate('B：20:00のH1足\n安値 157.295\n確定を知るのは23:00',xy=(20,157.295),xytext=(18.7,156.84),
                color='#f2d469',bbox=style,arrowprops={'arrowstyle':'->','color':'#f2d469'},fontsize=11)
    ax.annotate('画像の黄色線はこの延長部分\n23:00の線価格＝157.5254',xy=(23.38,level(23.38)),xytext=(19.7,157.83),
                color='#f2d469',bbox=style,arrowprops={'arrowstyle':'->','color':'#f2d469'},fontsize=11)
    ax.scatter([24],[157.447],marker='v',s=70,color='#ef7785',zorder=5)
    ax.annotate('翌00:00のH1終値 157.447\n線157.6022を下抜け',xy=(24,157.447),xytext=(23.0,157.05),
                color='#f4a0aa',ha='center',arrowprops={'arrowstyle':'->','color':'#ef7785'},fontsize=10)
    ax.axvline(23,color='#f2c94c',lw=.8,ls=':',alpha=.55)
    ax.set_xlim(12.5,25.5);ax.set_ylim(156.57,158.11)
    hours=list(range(13,25));ax.set_xticks(hours,[f'{h:02d}:00' if h<24 else '翌00:00' for h in hours])
    ax.tick_params(colors='#c6d3df');ax.spines[:].set_color('#455969');ax.grid(color='#354a5c',ls=':',alpha=.45)
    fig.suptitle('このH1安値TLを作った2点：A → B',color='white',fontsize=17,y=.985)
    fig.text(.5,.935,'USDJPY・2025年1月13日／M15ログを各4本ずつH1へ集計した照合図',ha='center',color='#bfccd8')
    ax.set_xlabel('ログのH1足開始時刻（MT5の実画面ではありません）',color='#bdcbd8',labelpad=12)
    fig.text(.5,.015,'灰色＝確認後に示す元2点の根拠　黄色＝2点がそろってから利用できた延長線。A/B時刻はM1の安値発生時刻ではありません。',
             color='#bdcbd8',ha='center',fontsize=9)
    fig.tight_layout(rect=[0,.05,1,.91])
    path=QA/'h1_low_source_case.png';fig.savefig(path,dpi=140,facecolor=fig.get_facecolor());print(path)


if __name__=='__main__':main()
