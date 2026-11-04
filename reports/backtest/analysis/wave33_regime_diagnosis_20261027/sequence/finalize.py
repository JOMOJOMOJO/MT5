"""Complete descriptive audit artifacts from the frozen sequence calculations."""
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT=Path(__file__).resolve().parent
REPO=Path.cwd()
D=pd.read_csv(OUT/'entries_execution.csv')
N=pd.read_csv(OUT/'sequence_nulls.csv')
S=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
REPS=20000
RNG=np.random.default_rng(3320261028)


def holm(p):
    a=np.asarray(p,float); order=np.argsort(a); out=np.empty(len(a)); previous=0
    for rank,idx in enumerate(order):
        previous=max(previous,min(1,a[idx]*(len(a)-rank)))
        out[idx]=previous
    return out


N['holm_all120']=holm(N.p_one_sided)
N['holm_primary8']=np.nan
primary=(N.scope.isin(['native_jan','native_febmar']))&(N['order']=='exit_msc')&(N['null']=='shuffle_month_direction')
assert primary.sum()==8 and len(N)==120
N.loc[primary,'holm_primary8']=holm(N.loc[primary,'p_one_sided'])
N.to_csv(OUT/'sequence_nulls_adjusted.csv',index=False,encoding='utf-8-sig')

# Every predefined clock cell receives the same complement contrast, including counterexamples.
contrasts=[]
for feature,levels in [('source_hour_6h',['00-06','06-12','12-18','18-24']),
                       ('weekday',['Monday','Tuesday','Wednesday','Thursday','Friday'])]:
    for level in levels:
        flag=D[feature]==level
        daily=D.assign(selected=flag).groupby(['entry_day','selected']).net_r.agg(['sum','count']).unstack(fill_value=0)
        sums=np.column_stack([daily['sum'].get(False,pd.Series(0,index=daily.index)),daily['sum'].get(True,pd.Series(0,index=daily.index))])
        counts=np.column_stack([daily['count'].get(False,pd.Series(0,index=daily.index)),daily['count'].get(True,pd.Series(0,index=daily.index))])
        sample=RNG.integers(0,len(daily),(REPS,len(daily)))
        bs=sums[sample].sum(axis=1);bc=counts[sample].sum(axis=1)
        valid=np.all(bc>0,axis=1)
        delta=bs[valid,1]/bc[valid,1]-bs[valid,0]/bc[valid,0]
        lodo=[]
        for day in D.entry_day.unique():
            f=D[D.entry_day!=day];ff=f[feature]==level
            if ff.any() and (~ff).any():lodo.append(f.loc[ff,'net_r'].mean()-f.loc[~ff,'net_r'].mean())
        row=dict(feature=feature,level=level,n_selected=sum(flag),n_other=sum(~flag),
                 selected_mean_r=D.loc[flag,'net_r'].mean(),other_mean_r=D.loc[~flag,'net_r'].mean(),
                 selected_minus_other_r=D.loc[flag,'net_r'].mean()-D.loc[~flag,'net_r'].mean(),
                 cluster_low95=np.quantile(delta,.025),cluster_high95=np.quantile(delta,.975),
                 lodo_delta_min=min(lodo),lodo_delta_max=max(lodo),
                 caution='exploratory9 clockcontrasts; marginalCI unadjusted; no UTC/session mapping or causal clock effect')
        # FWL coefficient: month/direction fixed intercepts, one selected-level indicator.
        y=D.net_r-D.groupby(['entry_month','direction']).net_r.transform('mean')
        x=flag.astype(float)-flag.astype(float).groupby([D.entry_month,D.direction]).transform('mean')
        row['month_side_adjusted_linear_delta']=np.dot(x,y)/np.dot(x,x) if np.dot(x,x)>0 else np.nan
        for month in ['2025-01','2025-02','2025-03']:
            f=D[D.entry_month==month];ff=f[feature]==level
            row[month+'_delta']=f.loc[ff,'net_r'].mean()-f.loc[~ff,'net_r'].mean() if ff.any() and (~ff).any() else np.nan
        contrasts.append(row)
pd.DataFrame(contrasts).to_csv(OUT/'clock_contrasts.csv',index=False,encoding='utf-8-sig')

swap=D[D.swap!=0].copy()
swap[['sample_id','fill_at','exit_at','direction','gross_price_r','commission_r','swap_r','net_r','net_cash','max_favorable_r_logged']].to_csv(OUT/'rollover_cases.csv',index=False,encoding='utf-8-sig')
D[(D.net_r<0)&D.reached_1r][['sample_id','fill_at','direction','net_r','max_favorable_r_logged','partial','hold_minutes']].to_csv(OUT/'losses_after_1r.csv',index=False,encoding='utf-8-sig')

plt.rcParams['font.family']='Meiryo'
fig,axs=plt.subplots(2,2,figsize=(13,9),constrained_layout=True)
for name,g in D.groupby('run',sort=False):
    g=g.sort_values('exit_msc')
    axs[0,0].plot(pd.to_datetime(g.exit_at,format='%Y.%m.%d %H:%M:%S'),g.net_r.cumsum(),label='1月' if name=='native_jan' else '2〜3月')
axs[0,0].axhline(0,color='gray',lw=.8);axs[0,0].set_ylabel('累積R（口座リセットごと）');axs[0,0].legend()
axs[0,0].tick_params(axis='x',rotation=20)
basics=pd.read_csv(OUT/'monthly_direction.csv')
months=['2025-01','2025-02','2025-03'];x=np.arange(3)
for i,side in enumerate(['LONG','SHORT']):
    vals=basics[(basics.direction==side)&basics.month.isin(months)].set_index('month').loc[months]
    axs[0,1].bar(x+(i-.5)*.34,vals.mean_r,width=.34,label=side)
    for j,val in enumerate(vals.itertuples()):axs[0,1].text(j+(i-.5)*.34,val.mean_r,f'n={val.n}',ha='center',va='bottom' if val.mean_r>=0 else 'top',fontsize=8)
axs[0,1].axhline(0,color='gray',lw=.8);axs[0,1].set_xticks(x,months);axs[0,1].set_ylabel('月・方向別 1件平均R');axs[0,1].legend()
loss=D.net_r<0
axs[1,0].hist(D.loc[loss,'max_favorable_r_logged'],bins=[0,.25,.5,.75,1,1.25,1.5,2],color='#d55757',edgecolor='white')
axs[1,0].axvline(1,color='black',ls='--');axs[1,0].set_xlabel('負け61件の最大含み益R（事後情報）');axs[1,0].set_ylabel('件数')
axs[1,0].set_title('57件は1R未到達、残る4件は約−0.03R')
primarymax=N[primary&(N.metric=='max_loss_run')]
xx=np.arange(2);axs[1,1].errorbar(xx,primarymax.null_median,yerr=[primarymax.null_median-primarymax.low95,primarymax.high95-primarymax.null_median],fmt='o',capsize=5,label='順序入替の中央値・95%範囲')
axs[1,1].scatter(xx,primarymax.observed,color='red',marker='x',s=80,label='実際の最大連敗')
axs[1,1].set_xticks(xx,['1月 8連敗','2〜3月 5連敗']);axs[1,1].set_ylabel('最大連敗数');axs[1,1].legend(fontsize=8)
fig.suptitle('金・M5×M1 v1.92 OFF100件：連敗・時期・執行の診断（探索的）',fontsize=15)
fig.savefig(OUT/'sequence_execution.png',dpi=150);plt.close(fig)

text='''# 連敗・月間損失・時刻・執行の診断

主分析はXAUUSD+・M5×M1・v1.92のOFF100件だけ。2025年1月29件、2月28件、3月43件。1月と2〜3月は別口座で開始しており、足し合わせた現金損益を連続口座の残高やDDとは呼ばない。ON・古い版・2020年は独立標本へ混ぜていない。追加MT5実行・EA変更・閾値探索はしていない。

## 確認できたこと

100件は39勝61敗、合計−18.490R、1件平均−0.185R。平均勝ち+1.055R・平均負け−0.978Rで、今回の損益幅を固定した損益分岐勝率は48.10%、実際は39%。これは「RRを上げても勝率が維持する」という予測ではなく、現在の損益の会計的な説明。

61敗のうち57件は1R未到達。部分利確後の4敗はそれぞれ−0.0286〜−0.0398Rで、合計約−0.129Rにとどまる。したがって損失の中心を「部分利確が勝ちを負けへ変えた」とする説明は、この標本では合わない。93件がSL名義で終了したが、うち32件は純利益であり、SL件数を負け件数としない。

![連敗と執行診断](sequence_execution.png)

| 月 | LONG：件数／勝ち／平均R | SHORT：件数／勝ち／平均R |
|---|---:|---:|
| 1月 | 13／5／−0.212 | 16／3／−0.582 |
| 2月 | 13／8／+0.160 | 15／4／−0.393 |
| 3月 | 18／8／−0.115 | 25／11／−0.021 |

ショート全56件は平均−0.281R、ロング44件は−0.063R。ただしショートの弱さも月で変わり、ロングも全体では負。方向だけを止める採用判断にはしない。エントリー日クラスタbootstrap20,000回の平均R95%区間は全体[−0.374,+0.018]、ロング[−0.391,+0.287]、ショート[−0.535,−0.014]。多数の探索比較を含む未補正の周辺区間で、確証的検定ではない。

## 連敗が特別に集中したという証拠は弱い

1月の最大8連敗は1/14〜1/20、5エントリー日にまたがる。月×方向ごとの勝敗数を固定して順序だけを20,000回入れ替えると、8連敗以上は43.65%。2〜3月の最大5連敗以上は88.84%。日内の順序を保った日ブロック入替でも、最大連敗は珍しくない。勝率が低いこと自体でかなり長い連敗が発生しうる。

これは相場環境が存在しないこと、取引が独立であること、連敗を予測できないことの証明ではない。少なくとも「8連敗を見たから特殊な悪相場が続いた」とまではこのデータから言えない。乱数seedは3320261027、20,000回。実際の別口座境界をつないだ仮の連敗は作っていない。

主系列2本×4統計の8比較と、補助120比較のHolm補正も別ファイルへ残した。全ての生p値は0.1より大きく、有意な集中とする結果はない。入替モデルは交換可能性という仮定を置く記述的な基準分布。

既知の直前決済が負けだった後は60件・37敗（61.67%）、勝ちだった後は38件・23敗（60.53%）。平均Rはそれぞれ−0.140Rと−0.264Rで、「負けの後ほど必ず悪くなる」は全体には出ていない。1月には弱さが出るが3月は逆転する。同日初回53件の平均−0.338Rに対し、同日2回目以降47件は−0.012Rであり、「何度も入り直すことが主因」という仮説にも反例がある。2月だけは2回目以降の方が悪く、月次安定性はない。CSVのprevious_closed_same_dayは、その直前決済取引の「エントリー日も今回と同じか」を表す（決済日の一致ではない）。

## 月間赤字も、平均が負なら自然に増える

全100件の観測した損益分布を同じ確率で独立抽出する記述的シミュレーションでは、現行の月別件数で3か月とも負になる割合は約59%。方向ごとの分布と各月のLONG/SHORT件数を維持しても約59%。月平均の差を方向内入替で比べたp値は0.367。

この計算は今回の負の分布を前提とした同一標本の説明であり、本来プラスの戦略が偶然負けた確率ではない。別期間予測でもない。赤字月があることと、回避できる悪相場を事前に特定できることは区別する。

## 時刻・曜日

時刻は全てブローカー／ソース時刻。UTC/JST対応が未確認なので東京・ロンドン・NYの名称は付けない。事前に固定した6時間区分だけを使い、最良の時間境界を探していない。

| source時刻 | 件数 | 1月平均R | 2月平均R | 3月平均R |
|---|---:|---:|---:|---:|
| 00〜06 | 18 | 該当0 | +0.450 | −0.619 |
| 06〜12 | 25 | −0.690 | −0.048 | +0.614 |
| 12〜18 | 29 | −0.367 | −0.241 | −0.246 |
| 18〜24 | 28 | −0.252 | −0.668 | +0.076 |

12〜18は3か月とも負だが、各月9〜11件で方向・相場構成も違う。06〜12の全体平均は+0.011Rに見える一方、同群の現金損益は−2.61USDで、月で符号が反転する。これらを根拠に良時間を確定しない。

曜日では水曜25件の平均−0.535Rが目立つ（各月−0.685、−0.670、−0.278R）。他曜日との差−0.467R、日クラスタ95%区間[−0.878,−0.064]、月×方向の線形調整差−0.402R、1日ずつ外した差[−0.546,−0.369]。他曜日との全比較・月×方向の全セルを保存した。少数標本と多数の探索比較を含む未補正の結果で、水曜禁止を追加していない。ニュース・経済イベントとの因果はイベントデータ未照合で不明。

さらに[annual_clock_cells.csv](annual_clock_cells.csv)で2020年の全10実行・全曜日/6時間区分・月×方向を別々に照合した。M5×M1の水曜はv1.70が83件平均−0.046R（年間−0.099より良い）、v1.80は79件+0.023R、v1.85部分利確OFFは72件+0.020R、部分利確ONは72件−0.051R（年間−0.124より良い）だった。2020年の異なる出口・生成ティックなので現行2025年v1.92への厳密な反証ではないが、時代を問わず水曜が悪いという単純な説明には反例となる。重複した年と取引を独立した確認回数として数えない。

## 費用・約定・ロット

元ポジションへ部分決済もまとめた100件の現金合計は−826.58USD、価格損益−687.83USD、手数料−112.68USD、swap−26.07USD。Rでは価格−15.469R、明示的費用−3.021R、純−18.490R。明示的費用を外しても損失が残る。価格損益にはスプレッドと実際の約定が入っており、これは摩擦ゼロの仮想バックテストではない。

注文時から約定価格へのドリフトは100件すべて0で、記録秒単位の注文→約定遅延も0。ただし記録精度を超える遅延や他口座の約定性能を保証しない。注文時spreadは中央値0.0292R、最大0.0628R。93件の最終SL約定のうち77件は記載stopより不利に約定し、実際の決済数量で初期Rへ換算した差の合計は−1.190R。この差は既に価格損益に含まれているため二重に差し引かない。stop通りに必ず約定する反実仮想の成績とも呼ばない。

実リスク／注文時予算は中央値95.05%、最小73.13%、最大99.73%。全100件が予算以下で、半分決済可能な偶数stepへ切り下げられ、銘柄contract計算とも一致。最小半分可能量0.02lotに張り付いたポジションは0件。minlotでリスクが過大に強制されたという説明は今回にはない。切り下げは現金損益を変えるが、固定Rが負であることの主原因にはならない。

swapが付いたのは4件で、LONG2件−67.02USD、SHORT2件+40.95USD。3/19 23:47LONGは価格+50.70USDにもかかわらずswap−45.70USD・手数料−1.20USDで純+3.80USD（+0.083R）に縮小した。部分利確時に16回のMarket closed拒否があったが、全てこの1ポジション・31秒間の同一事象で、01:01に半分決済成立、01:06にSL更新、01:19に終了。16件の負け・16ポジションの拒否ではない。3/18LONGはswapで約−0.467R追加され純−1.516R。ロールオーバーの個別影響は大きいが、全損失の説明にはならない。

全ポジションの最大保有は285分。24時間期限に達したポジションはなく、期間中の月次赤字を24時間決済が引き起こしたという証拠はない。保有時間やMFE、部分利確済みかどうかは入口後の結果であり、入口時点の説明変数へ混ぜない。

## 既存の年間データ

旧年間ログは2020年で、2025年ではない。[annual_inventory.csv](annual_inventory.csv)にv1.70・v1.80・v1.85のA/B・部分利確ON/OFF・旧高安フィルタON/OFFを別行で記録した。重複する取引・同一市場年・異なる出口を共有するので、行数を独立標本として足さない。v1.85priorOFFはscaleOFFの完全再現である。

v1.70/1.80でも最大連敗はA6/B8で入替分布から珍しくなく、全体期待値は負。v1.85の旧高安フィルタはBの平均Rを−0.097から−0.047へ改善したものの依然赤字、最大連敗8は不変。部分利確はAで改善、Bで悪化した。これらは「回避条件や出口だけで基礎的な平均損失を解決できた」という説明への反例になる一方、現行1R半分+stepSL+24hの効果を同定する比較ではない。2020年は全期間生成ティックであり、実ティック執行の証明にも使わない。

## ファイルと再現

- [monthly_direction.csv](monthly_direction.csv)：月×方向、全件、勝敗、損益分岐勝率。
- [fixed_groups.csv](fixed_groups.csv)：時刻・曜日・繰り返し・費用・保有・MFEなどの全セル。0件も残す。
- [entries_execution.csv](entries_execution.csv)：100件の観測値、実際のrisk・spread・stop差・既知直前結果。
- [sequence_nulls_adjusted.csv](sequence_nulls_adjusted.csv)：120入替比較と主8比較の補正。
- [monthly_sampling.csv](monthly_sampling.csv)、[day_cluster_intervals.csv](day_cluster_intervals.csv)：標本変動と不確実性。
- [clock_contrasts.csv](clock_contrasts.csv)：全9時刻/曜日対比、日クラスタbootstrap、LODO、月×方向調整。
- [annual_clock_cells.csv](annual_clock_cells.csv)：旧2020年の全10実行を別々に集計した4,290セル。現行100件へ混ぜない。
- [rollover_cases.csv](rollover_cases.csv)、[losses_after_1r.csv](losses_after_1r.csv)、[stop_fill_deviation.csv](stop_fill_deviation.csv)：具体的な例外・執行の根拠。
- [event_census.csv](event_census.csv)、[rejected_requests.csv](rejected_requests.csv)：実発注/部分利確/拒否の監査。
- [audit.json](audit.json)、[annual_inventory_audit.json](annual_inventory_audit.json)：原本ハッシュ・照合。元CSVの未引用セミコロンはtyped列位置を保って修復して読む。

再現はrepo直下から`python reports/backtest/analysis/wave33_regime_diagnosis_20261027/sequence/analyze.py`、`annual_inventory.py`、`annual_clock_counterevidence.py`、`finalize.py`の順（各scriptは同じsequenceフォルダ）。乱数seed固定。既存EA・レポート原本は変更しない。

今回の結論は、入口を左右する相場状態の同定とは別に、低い基礎勝率と普通の標本変動でも連敗・赤字月が生じうること、主損失が1R到達前に起きていること。特定の相場要因が原因だとは、この担当だけでは確定していない。
'''
(OUT/'README.md').write_text(text,encoding='utf-8')
audit=dict(status='PASS',entries=len(D),source_analysis_checks=json.loads((OUT/'audit.json').read_text())['checks'],
           all120_tests_raw_p_above_point1=bool((N.p_one_sided>.1).all()),primary_family_size=8,
           no_mt5_started=True,no_threshold_search=True,
           files_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name!='final_audit.json'})
(OUT/'final_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
print(json.dumps(dict(status='PASS',entries=len(D),clock_contrasts=len(contrasts),primary8=len(N[primary]),
                     minimum_raw_sequence_p=N.p_one_sided.min(),source_checks=audit['source_analysis_checks']),indent=2))
