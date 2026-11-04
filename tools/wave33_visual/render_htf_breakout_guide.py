"""Illustrative synthetic chart, explicitly not an MT5 screenshot or trade evidence."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/qa/w33_htf_breakout_20261028'


def main():
    font=font_manager.FontProperties(fname='C:/Windows/Fonts/YuGothM.ttc')
    plt.rcParams.update({'font.family':font.get_name(),'font.size':11,'axes.unicode_minus':False})
    x=np.arange(25)
    close=np.array([100.18,100.27,100.16,100.29,100.25,100.33,100.31,100.39,100.43,100.47,
                    100.64,100.66,100.59,100.73,100.70,100.81,100.85,100.79,100.88,100.92,
                    100.84,100.97,101.02,100.99,101.08])
    opens=np.r_[100.21,close[:-1]]
    high=np.maximum(opens,close)+0.04;low=np.minimum(opens,close)-0.04
    trend=100.82-0.025*x
    fig,axes=plt.subplots(1,2,figsize=(16,7),sharex=True,sharey=True)
    fig.patch.set_facecolor('#12171e')
    for ax in axes:
        ax.set_facecolor('#070d13')
        ax.grid(color='#344455',linestyle=':',linewidth=.6,alpha=.65)
        for i in x:
            color='#43e089' if close[i]>=opens[i] else '#e96d80'
            ax.plot([i,i],[low[i],high[i]],color=color,lw=1)
            ax.add_patch(Rectangle((i-.23,min(opens[i],close[i])),.46,max(abs(opens[i]-close[i]),.006),facecolor=color,edgecolor=color))
        ax.tick_params(colors='#acbdce');ax.spines[:].set_color('#405365')
        ax.set_xlim(-1,26);ax.set_ylim(99.93,101.54)
        ax.set_xticks([0,5,10,15,20,24],['10:45','10:50','10:55','11:00','11:05','11:09'])
        ax.set_xlabel('M1チャートの時刻',color='#c7d3df',labelpad=10)
    before,after=axes
    before.set_title('従来：線はあるが、突破の印がない',color='white',pad=22)
    before.plot(x,trend,color='#c4a83e',lw=.8,ls='--',alpha=.6)
    before.plot(x,99.96+.007*x,color='#439bd4',lw=.8,ls=':',alpha=.5)
    before.plot(x,100.93-.008*x,color='#c4a83e',lw=.7,ls=':',alpha=.4)
    for level in [100.04,100.18,100.51,100.88]:
        before.axhline(level,color='#856daf',ls='--',lw=.6,alpha=.4)
    before.annotate('どの線を抜けた？',xy=(10,close[10]),xytext=(1.5,101.37),color='#ced9e6',
                    arrowprops={'arrowstyle':'->','color':'#a5b6c8'},fontsize=13)
    after.set_title('改善：対象線と2段階の突破を区別',color='white',pad=22)
    after.plot(x,trend,color='#f3c54c',lw=2,label='H1 高値TL')
    after.plot(x,99.96+.007*x,color='#479dd4',lw=1.8)
    after.annotate('H1 高値TL',xy=(24,trend[24]),xytext=(20,100.34),color='#f3c54c',ha='right',
                   bbox={'facecolor':'#070d13','edgecolor':'none','pad':2},
                   arrowprops={'arrowstyle':'-','color':'#f3c54c'})
    after.annotate('H4 安値TL',xy=(22,99.96+.007*22),xytext=(17,100.00),color='#66b8ef',ha='right',
                   bbox={'facecolor':'#070d13','edgecolor':'none','pad':2},
                   arrowprops={'arrowstyle':'-','color':'#66b8ef'})
    after.plot(x[3:17],trend[3:17],color='#29bcf1',lw=2.5,alpha=.9)
    after.annotate('M1↑ H1高値TL 未確定',xy=(10,close[10]),xytext=(.4,101.36),color='#57d6ff',
                   fontsize=12,bbox={'facecolor':'#0b2333','edgecolor':'#2786aa','pad':6},
                   arrowprops={'arrowstyle':'->','color':'#57d6ff','lw':1.5})
    after.scatter([10],[close[10]],marker='^',s=80,color='#57d6ff',zorder=8)
    after.annotate('H1↑確定 高値TL',xy=(15,close[15]),xytext=(13.7,101.17),color='#75f7a6',
                   fontsize=12,bbox={'facecolor':'#0e2a22','edgecolor':'#33a46a','pad':6},
                   arrowprops={'arrowstyle':'->','color':'#75f7a6','lw':1.7})
    after.scatter([15],[close[15]],marker='^',s=180,color='#75f7a6',zorder=8)
    fig.suptitle('表示の説明図：架空データ／MT5の実画面ではありません',color='white',fontsize=16,y=.99)
    fig.text(.51,.047,'水色の小さい印＝M1終値の突破のみ　緑の大きい印＝H1終値でも確認',color='#d0dce8',ha='center',fontsize=12)
    fig.text(.51,.012,'下抜けも対称に表示。突破印は発注・利益を意味しません。',color='#93a7bc',ha='center',fontsize=10)
    fig.tight_layout(rect=[.01,.09,.99,.94])
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/'display_guide_synthetic.png'
    fig.savefig(path,dpi=140,facecolor=fig.get_facecolor())
    print(path)


if __name__=='__main__':
    main()
