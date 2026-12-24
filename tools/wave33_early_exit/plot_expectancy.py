from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

from net_expectancy import DEST


def main():
    local_font = Path('C:/Windows/Fonts/meiryo.ttc')
    if local_font.is_file():
        font_manager.fontManager.addfont(str(local_font))
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=str(local_font)).get_name()
    plt.rcParams['axes.unicode_minus'] = False
    year = pd.read_csv(DEST / 'baseline_economics.csv').set_index('window')
    room = pd.read_csv(DEST / 'tp_room_bands.csv').query('window=="all"').set_index('band')
    paths = pd.read_csv(DEST / 'rr_summary.csv')
    fig, (a,b) = plt.subplots(1,2,figsize=(12.6,5.4), layout='constrained')
    price = np.linspace(.22, 1.65, 100)
    a.plot(price,100/(1+price),color='#334661',linewidth=1.8,label='損益分岐')
    a.fill_between(price,100/(1+price),85,color='#e5f2ef')
    a.text(1.24,70,'平均損益がプラス',fontsize=10,color='#176451')
    for key, label, y in [('year2024h2','2024年後半',-20),('year2025','2025年',10)]:
        m=year.loc[key]
        a.scatter(m.effective_payoff,100*m.p,s=62,color='#072849',zorder=4)
        a.annotate(label,(m.effective_payoff,100*m.p),xytext=(4,y),textcoords='offset points',fontsize=9)
    for v,label,xy in [('below_0.5','予定TP < 0.5R',(4,5)),('1R','予定TP = 1R',(8,-5))]:
        m=room.loc[v]
        a.scatter(m.effective_payoff,100*m.p,s=68,color='#c25c30',marker='D',zorder=4)
        a.annotate(label,(m.effective_payoff,100*m.p),xytext=xy,textcoords='offset points',fontsize=9)
    a.scatter(1,55,marker='*',s=120,color='#0c7f78',zorder=5)
    a.annotate('実現1対1・55%',(1,55),xytext=(9,4),textcoords='offset points',fontsize=9)
    a.set(xlim=(.21,1.65),ylim=(35,82),xlabel='費用後の平均利益 ÷ 平均損失',ylabel='勝率（%）',title='現行の約定と損益分岐')
    a.legend(loc='lower left',frameon=False)
    levels=['R0_75','R1','R1_25','R1_5','R2','R3','R5']
    rewards=[.75,1,1.25,1.5,2,3,5]
    for w,label,color,marker in [('year2024h2','2024年後半','#bb582f','s'),('year2025','2025年','#116a78','o')]:
        series=paths[paths.window.eq(w)].set_index('target').loc[levels]
        b.plot(rewards,series.mean_r,marker=marker,color=color,label=label,lw=2)
    b.set_xticks(rewards,['0.75','1','1.25','1.5','2','3','5'])
    b.axhline(0,color='#344256',lw=1)
    b.set(xlabel='元のSL距離に対する固定TP（R）',ylabel='全入口1件あたりの費用後損益（R）',title='同じ入口でTP幅を変えた推計')
    b.legend(frameon=False)
    for ax in [a,b]:
        ax.grid(axis='y',color='#b8c4cb',alpha=.5,linewidth=.6)
        ax.spines[['top','right']].set_visible(False)
    fig.savefig(DEST / 'expectancy.png',dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    main()
