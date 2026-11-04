"""Render fixed H1-location replication; no strategy or terminal interaction."""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/backtest/analysis/wave33_htf_channel_validation_20261028'
plt.rcParams.update({'font.family':['Meiryo','Yu Gothic','DejaVu Sans'],'font.size':10,'axes.unicode_minus':False})
YEARS=[2020,2023,2024,2025]


def main():
    g=pd.read_csv(OUT/'group_summary.csv');a=pd.read_csv(OUT/'attribution.csv');b=pd.read_csv(OUT/'barrier_summary.csv')
    x=np.arange(4);fig,axes=plt.subplots(2,2,figsize=(14,9),layout='constrained')
    ax=axes[0,0]
    for category,offset,label,color in [('inside',-.18,'H1チャネル内','#b66a4a'),('noninside_available',.18,'H1チャネル外（線あり）','#2d8779')]:
        h=g.loc[g.category.eq(category)].set_index('year').loc[YEARS]
        ax.bar(x+offset,h.mean_r,width=.34,label=label,color=color)
        for j,r in enumerate(h.itertuples()):
            ax.text(j+offset,r.mean_r+(.012 if r.mean_r>=0 else -.012),f'{r.mean_r:+.3f}\nn={r.n}',ha='center',
                va='bottom' if r.mean_r>=0 else 'top',fontsize=8)
    ax.axhline(0,color='#777',lw=.8);ax.set_ylim(-.58,.3);ax.set_ylabel('実際の出口による平均R');ax.set_title('内外の平均損益の差は、別年では小さくなる');ax.legend(fontsize=9)
    ax=axes[0,1]
    h=a.set_index('year').loc[YEARS]
    for offset,col,label,color in [(-.18,'baseline_mean_r','全件','#777f86'),(.18,'retained_mean_r','H1内を除外・未成立は残す','#31849c')]:
        ax.bar(x+offset,h[col],width=.34,label=label,color=color)
        for j,v in enumerate(h[col]):ax.text(j+offset,v+(.007 if v>=0 else -.007),f'{v:+.3f}',ha='center',va='bottom' if v>=0 else 'top',fontsize=9)
    ax.axhline(0,color='#777',lw=.8);ax.set_ylim(-.26,.1);ax.set_title('2023・2024年は残る取引の平均Rが悪化');ax.set_ylabel('1取引平均R');ax.legend(fontsize=9)
    for ax,rr in [(axes[1,0],1),(axes[1,1],2)]:
        for category,offset,label,color in [('inside',-.09,'チャネル内','#b66a4a'),('noninside_available',.09,'チャネル外（線あり）','#2d8779')]:
            h=b.loc[b.rr.eq(rr)&b.price_group.eq('PRIMARY_LONG_BID_SHORT_FIXED_ENTRY_SPREAD')&b.category.eq(category)].set_index('year').loc[YEARS]
            low=h.tp_rate_lower_all.to_numpy()*100;high=h.tp_rate_upper_all.to_numpy()*100;mid=(low+high)/2
            ax.errorbar(x+offset,mid,yerr=np.array([mid-low,high-mid]),fmt='o',capsize=5,color=color,label=label,lw=2)
            for j,(lo,hi) in enumerate(zip(low,high)):
                ax.annotate(f'{lo:.1f}–{hi:.1f}%',(j+offset,hi),xytext=(-4 if category=='inside' else 4,8),
                    textcoords='offset points',ha='right' if category=='inside' else 'left',fontsize=8,color=color)
        ax.axhline(100/(rr+1),color='#888',ls='--',lw=1,label='費用ゼロ・固定±Rの損益分岐')
        ax.set_title(f'SLより先に{rr}Rへ到達：24時間の固定経路');ax.set_ylabel('全候補に対するTP到達率の識別範囲 (%)')
        ax.set_ylim((20,75) if rr==1 else (10,65));ax.legend(fontsize=8,loc='lower left')
    for ax in axes.flat:
        ax.set_xticks(x,['2020','2023','2024','2025\n発見群']);ax.grid(axis='y',alpha=.17)
        ax.axvspan(2.55,3.45,color='#7a8391',alpha=.08)
    fig.suptitle('H1チャネル位置の定義を固定して、別年1,027取引を確認\n旧v1.80（2020/2023/2024）と現行v1.92の発見群は出口が異なるため、年をまとめて採用判定しない',fontsize=12)
    fig.supxlabel('下段の縦線は、不明・打切りを残した可能範囲であり信頼区間ではありません。Ask近似・費用・未使用OOS等の制約は本文を参照。',fontsize=9)
    fig.savefig(OUT/'comparison.png',dpi=150);plt.close(fig)
    print(OUT/'comparison.png')


if __name__=='__main__':main()
