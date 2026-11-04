"""Standalone research charts from frozen-entry geometry; not MT5 screenshots."""
from pathlib import Path
import hashlib
import html
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/backtest/analysis/wave33_htf_channels_20261028'
plt.rcParams.update({'font.family':['Meiryo','Yu Gothic','DejaVu Sans'],'font.size':10,'axes.unicode_minus':False})
INK={'PERIOD_H1':'#ad7608','PERIOD_H4':'#167fa7'}


def overview(f,cells):
    fig,axes=plt.subplots(1,3,figsize=(15,5.4),layout='constrained')
    groups=[('H1チャネル内',f.h1_channel_inside.eq(True)),('H1売買方向側の外',f.h1_channel_trade_side_outside.eq(True)),
        ('H1反対側の外',f.h1_channel_wrong_side_outside.eq(True)),('H1チャネル未取得・未成立',f.h1_channel_inside.isna())]
    ax=axes[0]
    for i,(name,mask) in enumerate(groups):
        g=f.loc[mask]; value=g.net_r.mean(); ax.bar(i,value,color='#ba6849' if value<0 else '#258f7a')
        ax.text(i,value+(.02 if value>=0 else -.02),f'{len(g)}件・{(g.net_r>0).sum()}勝\n平均{value:+.3f}R',
            ha='center',va='bottom' if value>=0 else 'top',fontsize=10)
    ax.set_xticks(range(4),[x[0] for x in groups],rotation=24,ha='right',fontsize=9);ax.set_ylim(-.65,.55)
    ax.axhline(0,color='#777',lw=.8);ax.set_title('入口で分かる位置関係');ax.set_ylabel('実損益の平均R（費用・部分利確込み）')
    ax=axes[1]
    for name,mask in groups[:2]:
        g=f.loc[mask].groupby('entry_month').agg(mean=('net_r','mean'),n=('net_r','size'))
        ax.plot(g.index.str[-2:],g['mean'],marker='o',label=name)
        for month,r in g.iterrows():ax.annotate(f'n={int(r.n)}',(month[-2:],r['mean']),xytext=(0,8),textcoords='offset points',ha='center')
    ax.axhline(0,color='#777',lw=.8);ax.set_title('同じ100件の月別内訳');ax.set_xlabel('2025年の月');ax.legend(fontsize=9)
    ax=axes[2]
    g=f.loc[f.landmark30_eligible & f.h1_landmark30_recross.notna()]
    for i,state in enumerate([False,True]):
        z=g.loc[g.h1_landmark30_recross.eq(state)];value=z.net_r.mean()
        ax.bar(i,value,color='#258f7a' if value>=0 else '#ba6849')
        ax.text(i,value+(.03 if value>=0 else -.03),f'{len(z)}件・{(z.net_r>0).sum()}勝\n{value:+.3f}R',
            ha='center',va='bottom' if value>=0 else 'top')
    ax.set_xticks([0,1],['30分まで往復なし','往復あり']);ax.set_ylim(-1.1,.65)
    ax.axhline(0,color='#777',lw=.8);ax.set_title('入口後30分のH1直近線の再横断\n30分保有・観測可能群のみ、事後情報')
    for ax in axes:ax.grid(axis='y',alpha=.18)
    fig.suptitle('XAUUSD+・M5→M1：100取引の探索的診断（2025年1〜3月）\nH1/H4線は保存M1から再構成。別期間の検証・売買条件の採用はしていません。',fontsize=12)
    fig.savefig(OUT/'overview.png',dpi=150);plt.close(fig)


def main():
    f=pd.read_csv(OUT/'reconstructed_features.csv');cells=pd.read_csv(OUT/'reconstructed_fixed_cells.csv')
    overview(f,cells)
    t=pd.read_csv(OUT/'reconstructed/trade_ledger.csv');l=pd.read_csv(OUT/'reconstructed/entry_lines.csv')
    manifest=json.loads((ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text(encoding='utf-8'))
    bars={}
    for run in t.run.unique():
        b=pd.read_csv(ROOT/manifest[run]['source']['lower_bars']['path'],sep=';')
        for c in ['bar_time','closed_at','known_at']:b[c]=pd.to_datetime(b[c],format='%Y.%m.%d %H:%M:%S')
        bars[run]=b
    sample=pd.concat([t.loc[t.net_r.gt(0)].sort_values('fill_msc').head(15),t.loc[t.net_r.lt(0)].sort_values('fill_msc').head(15)]).sort_values('fill_msc')
    target=OUT/'cases';target.mkdir(exist_ok=True);records=[]
    for k,row in enumerate(sample.itertuples(),1):
        fill=pd.Timestamp(row.fill_msc,unit='ms');exit_at=pd.Timestamp(row.exit_msc,unit='ms')
        b=bars[row.run];b=b.loc[(b.closed_at>=fill-pd.Timedelta(minutes=90))&(b.closed_at<=exit_at)]
        g=l.loc[l.sample_id.eq(row.sample_id)];risk=row.original_risk_price
        fig,(ax,info)=plt.subplots(1,2,figsize=(15,5.9),layout='constrained',gridspec_kw={'width_ratios':[4.3,1.5]})
        info.axis('off');info.set_title('入口時点の線価格',loc='left',fontsize=11)
        descriptions=[]
        ax.plot(b.closed_at,b.close,color='#314b49',lw=.9,label='M1終値（Bid参照）')
        ax.axhline(row.entry_price,color='#888',ls=':',lw=1,label='約定価格')
        ax.axhline(row.initial_sl,color='#b35353',ls='--',lw=1,label='初期SL')
        post=b.loc[b.closed_at>=fill]
        x=pd.DatetimeIndex([fill]+post.closed_at.to_list())
        sec=x.to_numpy(dtype='datetime64[ns]').astype('int64')/1e9
        for tf in ['PERIOD_H1','PERIOD_H4']:
            h=g.loc[g.source_tf.eq(tf)]
            ch=h.loc[h.line_kind.isin(['CHANNEL_BASE','CHANNEL_PARALLEL'])]
            diag=h.loc[h.line_kind.isin(['TREND_HIGH','TREND_LOW','CHANNEL_BASE','CHANNEL_PARALLEL'])]
            nearest=diag.iloc[[int(np.argmin(abs(diag.room_r.to_numpy())))]] if len(diag) else diag
            selected=pd.concat([ch,nearest]).drop_duplicates('line_id')
            drawn=[]
            for line in selected.itertuples():
                y=line.p1+(line.p2-line.p1)*(sec-line.t1)/(line.t2-line.t1)
                if any(np.allclose(y,old,atol=1e-7,rtol=0) for old in drawn):continue
                drawn.append(y)
                kind={'CHANNEL_BASE':'CH基線','CHANNEL_PARALLEL':'CH平行','TREND_HIGH':'高値TL','TREND_LOW':'安値TL'}[line.line_kind]
                descriptions.append(tf.replace('PERIOD_','')+' '+kind+f'\n{line.line_at_entry:.3f} ／ {line.room_r:+.2f}R')
                ax.plot(x,y,color=INK[tf],ls='--' if line.line_kind.startswith('CHANNEL') else '-',lw=1.5,label=tf.replace('PERIOD_','')+' '+kind)
        info.text(0,.98,'\n\n'.join(descriptions) if descriptions else '斜線の情報なし',transform=info.transAxes,va='top',fontsize=9)
        info.text(0,.04,'＋R＝売買方向の先\n−R＝背後\n\n線が価格範囲の外なら、\n右欄の距離を参照。\nチャネル未成立・履歴不足は\n無理に補いません。',transform=info.transAxes,fontsize=9,va='bottom',color='#52616b')
        ax.axvline(fill,color='#235f5b',lw=1.2);ax.axvline(exit_at,color='#9d4e4e',lw=1.2)
        ax.text(.01,.97,f'入口 {fill:%m/%d %H:%M:%S}　最終決済 {exit_at:%H:%M:%S}\n初期リスク幅 {risk:.3f}　部分利確込み実損益 {row.net_r:+.3f}R',
            transform=ax.transAxes,va='top',fontsize=10,bbox={'facecolor':'white','alpha':.85,'edgecolor':'#ddd'})
        ax.set_ylim(min(b.low.min(),row.initial_sl)-risk*.3,max(b.high.max(),row.entry_price)+risk*.3)
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'));ax.grid(alpha=.16)
        ax.set_title(f'{k:02d} XAUUSD+ {row.direction}・'+('勝ち' if row.net_r>0 else '負け')+'｜入口で固定したH1/H4の線と保有中のM1終値',fontsize=12)
        ax.legend(loc='lower left',fontsize=9,ncol=4)
        fig.supxlabel('保存ログからの再構成図。MT5画面ではありません。線は入口からだけ描画し、最終決済後の動きは含めません。',fontsize=9)
        name=f'{k:02d}_'+('win' if row.net_r>0 else 'loss')+'.png';fig.savefig(target/name,dpi=130);plt.close(fig)
        features=f.loc[f.sample_id.eq(row.sample_id)].iloc[0]
        records.append({'number':k,'sample_id':row.sample_id,'image':f'cases/{name}','direction':row.direction,
            'net_r':row.net_r,'h1_channel_inside':str(features.h1_channel_inside),'h1_trade_side_outside':str(features.h1_channel_trade_side_outside),
            'sha256':hashlib.sha256((target/name).read_bytes()).hexdigest()})
    pd.DataFrame(records).to_csv(OUT/'case_index.csv',index=False,encoding='utf-8-sig')
    cards=''.join(f'<article><h2>{r["number"]:02d} {html.escape(r["direction"])} {r["net_r"]:+.3f}R</h2><p>{html.escape(r["sample_id"])}</p><img loading="lazy" src="{r["image"]}"></article>' for r in records)
    page='<!doctype html><meta charset="utf-8"><title>上位足ラインと30事例</title><style>body{font:15px sans-serif;max-width:1300px;margin:30px auto;background:#f5f7f8;color:#24343c}article{background:white;padding:16px;margin:24px 0;border:1px solid #ddd}img{width:100%}p{overflow-wrap:anywhere}</style><h1>上位足ラインと約定後の値動き：30事例</h1><p>保存済み100取引から、時系列で最初の15勝と15敗を選んだ照合用ギャラリーです。勝率を表す抽出ではありません。集計は100件全体で行っています。線は保存M1から再構成し入口で固定。欠測H4は描画せず、範囲外の線は縦軸に合わせて切れます。</p><p><a href="README.md">結果・制限</a> / <a href="case_index.csv">事例と画像SHA256</a></p>'+cards
    (OUT/'gallery.html').write_text(page,encoding='utf-8')
    print(json.dumps({'case_charts':len(records),'overview':'overview.png','gallery':'gallery.html'}))


if __name__=='__main__':main()
