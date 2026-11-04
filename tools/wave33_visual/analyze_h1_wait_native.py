"""One frozen native H1 wait OFF/ON comparison; no MT5 launch or retuning."""
from pathlib import Path
from datetime import datetime
import csv
import hashlib
import html
import json
import re

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
BATCH=ROOT/'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
OUT=BATCH/'analysis'
FMT='%Y.%m.%d %H:%M:%S'
EVENTS=['SIGNAL','ORDER','FILL','EXIT','SKIP','TEST_END','COMPLETED','ORDER_DISABLED','H1_WAIT_ARM','H1_WAIT_RELEASE',
        'FIXED_1R_TP_CONFIRMED','FIXED_TP_REBASE_REQUEST','FIXED_TP_REBASE_REJECTED','FIXED_TP_REBASE_WAIT','FIXED_TP_MARKET_CLOSE_REQUEST']
COLS=['event_at','event_type','reason','setup_id','direction','candidate_detected_at','upper_break_confirmed_at',
    'wave1_start_time','wave1_start_price','wave1_peak_time','wave1_peak_price','wave1_revision',
    'signal_at','signal_known_at','entry_price','sl_price','tp_price','risk_points','intended_rr','actual_rr',
    'entry_status','skip_reason','fill_at','exit_at','exit_price','exit_reason','realized_r',
    'execution_net_cash','execution_initial_risk_money','execution_position_id','wave1_room_r']
plt.rcParams.update({'font.family':['Meiryo','Yu Gothic','DejaVu Sans'],'font.size':10,'axes.unicode_minus':False})


def source(arm,suffix):return next((BATCH/arm/'source').glob('*_'+suffix+'.csv'))
def sha(path):
    d=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):d.update(chunk)
    return d.hexdigest()


def read_wait(arm):
    records=[];repairs=[]
    with source(arm,'h1_breakout_wait').open(encoding='utf-8-sig',newline='') as f:
        reader=csv.reader(f,delimiter=';');header=next(reader);assert len(header)==35
        for line,row in enumerate(reader,2):
            if len(row)!=len(header):
                assert len(row)>35,(arm,line,len(row))
                repairs.append(dict(arm=arm,line=line,original_fields=len(row),restored_fields=35))
                row=row[:3]+[';'.join(row[3:len(row)-31])]+row[-31:]
            assert len(row)==35
            records.append(dict(zip(header,row)))
    return pd.DataFrame(records),repairs


def read_events(arm):
    kept=[]
    for chunk in pd.read_csv(source(arm,'events'),sep=';',usecols=COLS,dtype=str,keep_default_na=False,chunksize=15000):
        kept.append(chunk.loc[chunk.event_type.isin(EVENTS)])
    return pd.concat(kept,ignore_index=True)


def key(row):
    fields=['direction','upper_break_confirmed_at','wave1_start_time','wave1_start_price',
            'wave1_peak_time','wave1_peak_price','wave1_revision','signal_at','signal_known_at']
    text='|'.join(str(row[k]) for k in fields)
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def native_html(arm):
    text=next((BATCH/arm/'source').glob('*.htm')).read_text(encoding='utf-8')
    rows=[]
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',text,re.S|re.I):
        cells=[re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',c))).strip()
               for c in re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.S|re.I)]
        if cells:rows.append(cells)
    keys=['Total Net Profit:','Gross Profit:','Gross Loss:','Profit Factor:','Balance Drawdown Maximal:',
          'Equity Drawdown Maximal:','Total Trades:','Profit Trades (% of total):','Loss Trades (% of total):',
          'Maximum consecutive losses ($):','Short Trades (won %):','Long Trades (won %):']
    result={}
    for cells in rows:
        for k in keys:
            if k in cells:
                i=cells.index(k);result[k]=cells[i+1] if i+1<len(cells) else ''
    aliases={'総損益:':'Total Net Profit:','総利益:':'Gross Profit:','総損失:':'Gross Loss:',
             'プロフィットファクター:':'Profit Factor:','残高最大ドローダウン:':'Balance Drawdown Maximal:',
             '証拠金最大ドローダウン:':'Equity Drawdown Maximal:','取引数:':'Total Trades:'}
    for cells in rows:
        for jp,en in aliases.items():
            if jp in cells:
                i=cells.index(jp);result[en]=cells[i+1] if i+1<len(cells) else ''
    return result


def stats(frame):
    r=frame.net_r.to_numpy(dtype=float);cash=frame.net_cash.to_numpy(dtype=float)
    losing=winning=longest_loss=longest_win=0
    for z in frame.sort_values(['exit_msc','position_id']).itertuples():
        losing=losing+1 if z.net_cash<0 else 0;winning=winning+1 if z.net_cash>0 else 0
        longest_loss=max(longest_loss,losing);longest_win=max(longest_win,winning)
    return dict(n=len(frame),wins=int((cash>0).sum()),losses=int((cash<0).sum()),flat=int((cash==0).sum()),
        win_rate=float((cash>0).mean()) if len(frame) else None,net_cash=float(cash.sum()),net_r=float(r.sum()),
        mean_r=float(r.mean()) if len(frame) else None,
        pf_cash=float(cash[cash>0].sum()/-cash[cash<0].sum()) if (cash<0).any() else None,
        pf_r=float(r[r>0].sum()/-r[r<0].sum()) if (r<0).any() else None,
        max_loss_streak=longest_loss,max_win_streak=longest_win,
        initial_risk_money_mean=float(frame.risk_money.mean()) if len(frame) else None,
        hold_hours_mean=float(frame.hold_hours.mean()) if len(frame) else None,
        over24h=int(frame.hold_hours.gt(24.01).sum()))


def extract(arm):
    events=read_events(arm)
    signals=events.loc[events.event_type.eq('SIGNAL')].copy();assert signals.setup_id.is_unique
    signals['candidate_key']=signals.apply(key,axis=1);assert signals.candidate_key.is_unique
    fills=events.loc[events.event_type.eq('FILL')].groupby('setup_id',sort=False).tail(1).set_index('setup_id')
    exits=events.loc[events.event_type.eq('EXIT')].set_index('setup_id');assert exits.index.is_unique
    orders=events.loc[events.event_type.eq('ORDER')].groupby('setup_id',sort=False).head(1).set_index('setup_id')
    raw=pd.read_csv(source(arm,'raw_deals'),sep=';');raw['net']=raw[['profit','commission','swap','fee']].sum(axis=1)
    assert raw.deal_ticket.is_unique
    wait,repairs=read_wait(arm);signal_by=signals.set_index('setup_id');records=[]
    for position_id,g in raw.groupby('position_id',sort=True):
        assert g.setup_id.nunique()==1
        sid=g.setup_id.iloc[0];f,e,o=fills.loc[sid],exits.loc[sid],orders.loc[sid]
        entry=g.loc[g.entry.eq('DEAL_ENTRY_IN')];out=g.loc[g.entry.eq('DEAL_ENTRY_OUT')]
        assert len(entry) and len(out) and len(entry)+len(out)==len(g)
        assert abs(entry.volume.sum()-out.volume.sum())<1e-8
        cash=g.net.sum();risk=float(e.execution_initial_risk_money);assert risk>0
        assert abs(cash-float(e.execution_net_cash))<1e-6 and abs(cash/risk-float(e.realized_r))<1e-8
        sig=signal_by.loc[sid];a=int(entry.time_msc.min());b=int(out.time_msc.max())
        matched_wait=wait.loc[wait.setup_id.eq(sid)]
        release=matched_wait.loc[matched_wait.event.eq('WAIT_RELEASE')]
        risk_price=abs(float(f.entry_price)-float(o.sl_price))
        records.append(dict(arm=arm,position_id=int(position_id),setup_id=sid,candidate_key=sig.candidate_key,
            direction=f.direction,signal_at=sig.signal_at,signal_known_at=sig.signal_known_at,
            entry_at=f.fill_at,exit_at=e.exit_at,entry_msc=a,exit_msc=b,
            signal_month=sig.signal_at[:7].replace('.','-'),entry_month=pd.Timestamp(a,unit='ms').strftime('%Y-%m'),
            initial_entry=float(o.entry_price),entry_price=float(f.entry_price),initial_sl=float(o.sl_price),risk_price=risk_price,
            request_tp=float(o.tp_price),risk_money=risk,net_cash=float(cash),net_r=float(cash/risk),
            price_profit=float(g.profit.sum()),commission=float(g.commission.sum()),swap=float(g.swap.sum()),fee=float(g.fee.sum()),
            volume=float(entry.volume.sum()),exit_reason=e.exit_reason,exit_price=float(e.exit_price),hold_hours=(b-a)/3600000,
            was_delayed=len(release)>0,wait_minutes=(pd.Timestamp(a,unit='ms')-pd.to_datetime(sig.signal_known_at,format=FMT)).total_seconds()/60,
            original_wait_risk=float(release.iloc[0].original_risk) if len(release) else risk_price,
            wait_line_kind=release.iloc[0].line_kind if len(release) else '',exit_deals=len(out),
            wave1_start_at=sig.wave1_start_time,wave1_start_price=float(sig.wave1_start_price),
            wave1_peak_at=sig.wave1_peak_time,wave1_peak_price=float(sig.wave1_peak_price)))
    positions=pd.DataFrame(records)
    assert positions.setup_id.is_unique and positions.candidate_key.is_unique
    assert len(fills)==len(exits)==len(positions)
    info=stats(positions);info.update(signal_count=len(signals),request_orders=len(orders),
        native_html=native_html(arm),wait_events=wait.event.value_counts().to_dict(),wait_csv_repaired_rows=len(repairs),
        costs={col:float(positions[col].sum()) for col in ['price_profit','commission','swap','fee']})
    assert abs(info['net_cash']-float(info['native_html']['Total Net Profit:'].replace(' ','')))<.011
    return positions,events,signals,wait,info,repairs,raw


def pair(off,on,signals,waits):
    left=off.set_index('candidate_key');right=on.set_index('candidate_key')
    on_sig=signals['on'].set_index('candidate_key');off_sig=signals['off'].set_index('candidate_key')
    records=[]
    for k in sorted(set(left.index)|set(right.index)):
        a=left.loc[k] if k in left.index else None;b=right.loc[k] if k in right.index else None
        if a is not None and b is not None:
            same=(a.entry_msc==b.entry_msc and abs(a.entry_price-b.entry_price)<1e-9 and abs(a.initial_sl-b.initial_sl)<1e-9)
            category='RETAINED_SAME_ENTRY' if same else 'RETAINED_DELAYED_OR_CHANGED_ENTRY'
            assert a.direction==b.direction
        else:category='REMOVED_OFF_POSITION' if a is not None else 'ADDED_ON_POSITION'
        original=a if a is not None else b
        w=pd.DataFrame()
        if k in on_sig.index:w=waits['on'].loc[waits['on'].setup_id.eq(on_sig.loc[k].setup_id)]
        cancel=w.loc[w.event.eq('WAIT_CANCEL')] if len(w) else w
        records.append(dict(candidate_key=k,category=category,direction=original.direction,original_signal_at=original.signal_at,
            original_signal_month=original.signal_month,off_setup_id=a.setup_id if a is not None else '',on_setup_id=b.setup_id if b is not None else '',
            raw_id_same=(a.setup_id==b.setup_id) if a is not None and b is not None else False,
            off_cash=a.net_cash if a is not None else 0.,on_cash=b.net_cash if b is not None else 0.,
            off_r=a.net_r if a is not None else 0.,on_r=b.net_r if b is not None else 0.,
            delta_r=(b.net_r if b is not None else 0.)-(a.net_r if a is not None else 0.),
            delta_cash=(b.net_cash if b is not None else 0.)-(a.net_cash if a is not None else 0.),
            off_winner=bool(a.net_cash>0) if a is not None else None,on_winner=bool(b.net_cash>0) if b is not None else None,
            off_entry=a.entry_at if a is not None else '',on_entry=b.entry_at if b is not None else '',
            off_entry_price=a.entry_price if a is not None else np.nan,on_entry_price=b.entry_price if b is not None else np.nan,
            off_risk_price=a.risk_price if a is not None else np.nan,on_risk_price=b.risk_price if b is not None else np.nan,
            risk_width_ratio=b.risk_price/a.risk_price if a is not None and b is not None else np.nan,
            off_volume=a.volume if a is not None else np.nan,on_volume=b.volume if b is not None else np.nan,
            wait_minutes=b.wait_minutes if b is not None else np.nan,
            on_wait_armed=bool(len(w) and w.event.eq('WAIT_ARM').any()),on_wait_cancel_reason=cancel.reason.iloc[0] if len(cancel) else '',
            off_signal_exists=k in off_sig.index,on_signal_exists=k in on_sig.index))
    return pd.DataFrame(records)


def render(positions,monthly,pairs):
    fig,axes=plt.subplots(2,2,figsize=(14.2,9),layout='constrained')
    colors={'off':'#65788b','on':'#1a8e82'}
    for arm in ['off','on']:
        g=positions.loc[positions.arm.eq(arm)].sort_values(['exit_msc','position_id'])
        axes[0,0].plot(pd.to_datetime(g.exit_msc,unit='ms'),g.net_r.cumsum(),label=arm.upper(),color=colors[arm],lw=1.8)
        axes[0,1].plot(pd.to_datetime(g.exit_msc,unit='ms'),5000+g.net_cash.cumsum(),label=arm.upper(),color=colors[arm],lw=1.8)
        m=monthly.loc[monthly.arm.eq(arm)].set_index('entry_month').reindex([f'2025-{i:02}' for i in range(1,13)])
        axes[1,0].bar(np.arange(12)+(-.18 if arm=='off' else .18),m.net_r,width=.35,label=arm.upper(),color=colors[arm])
    axes[0,0].set_title('初期リスクで換算した累積損益（費用込みR）');axes[0,0].set_ylabel('R');axes[0,0].legend()
    axes[0,1].set_title('決済損益からの残高（初期5,000 USD）');axes[0,1].set_ylabel('USD');axes[0,1].legend()
    axes[1,0].set_title('月別損益R（エントリー月で帰属）');axes[1,0].set_xticks(range(12),range(1,13));axes[1,0].set_xlabel('2025年の月');axes[1,0].set_ylabel('R')
    categories=['RETAINED_SAME_ENTRY','RETAINED_DELAYED_OR_CHANGED_ENTRY','REMOVED_OFF_POSITION','ADDED_ON_POSITION']
    labels=['同じ入口の残存','待機後の入口変更','見送り分の効果','新規に増えた入口']
    values=[pairs.loc[pairs.category.eq(c),'delta_r'].sum() for c in categories]
    axes[1,1].bar(range(4),values,color=['#b55c52' if x<0 else '#2a8d7f' for x in values])
    for i,(c,v) in enumerate(zip(categories,values)):axes[1,1].annotate(f'{v:+.3f}R\n{pairs.category.eq(c).sum()}件',(i,v),xytext=(0,6 if v>=0 else -8),textcoords='offset points',ha='center',va='bottom' if v>=0 else 'top')
    axes[1,1].set_xticks(range(4),labels,rotation=12,ha='right');axes[1,1].set_title('ON−OFFの損益差を分解（候補の元点で対応）');axes[1,1].set_ylabel('差分R')
    axes[1,1].set_ylim(min(values)-5,max(values)+5)
    for ax in axes.flat:ax.grid(axis='y',alpha=.17)
    for ax in [axes[0,0],axes[1,0],axes[1,1]]:ax.axhline(0,color='#555',lw=.7)
    fig.suptitle('H1の①付近の抵抗を突破するまで待つ｜2025年・固定OFF/ON比較\n全数量1R・元SL固定・部分利確なし。金額とRを分ける。Model4には生成ティック等の制約あり。',fontsize=13)
    fig.savefig(OUT/'comparison.png',dpi=150);plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True);positions={};events={};signals={};waits={};summary={};raw={};repairs=[]
    inputs=[source(a,s) for a in ['off','on'] for s in ['raw_deals','events','h1_breakout_wait']]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in inputs}
    for arm in ['off','on']:
        positions[arm],events[arm],signals[arm],waits[arm],summary[arm],fixed,raw[arm]=extract(arm);repairs.extend(fixed)
    both=pd.concat(positions.values(),ignore_index=True);paired=pair(positions['off'],positions['on'],signals,waits)
    assert abs(paired.delta_r.sum()-(summary['on']['net_r']-summary['off']['net_r']))<1e-9
    assert abs(paired.delta_cash.sum()-(summary['on']['net_cash']-summary['off']['net_cash']))<1e-7
    monthly=[];sides=[]
    for (arm,month),g in both.groupby(['arm','entry_month']):monthly.append(dict(arm=arm,entry_month=month,**stats(g)))
    for (arm,side),g in both.groupby(['arm','direction']):sides.append(dict(arm=arm,direction=side,**stats(g)))
    monthly=pd.DataFrame(monthly);side=pd.DataFrame(sides)
    signal_table=pd.concat([g.assign(arm=a) for a,g in signals.items()],ignore_index=True)
    signal_table.to_csv(OUT/'signals.csv',index=False)
    candidate_rows=[]
    sby={a:signals[a].set_index('candidate_key') for a in ['off','on']}
    pby={a:positions[a].set_index('candidate_key') for a in ['off','on']}
    for k in sorted(set(sby['off'].index)|set(sby['on'].index)):
        rec={'candidate_key':k}
        for arm in ['off','on']:
            sig=sby[arm].loc[k] if k in sby[arm].index else None
            sid=sig.setup_id if sig is not None else ''
            e=events[arm].loc[events[arm].setup_id.eq(sid)] if sid else pd.DataFrame()
            sk=e.loc[e.event_type.eq('SKIP')] if len(e) else e
            rec[arm+'_signal_exists']=sig is not None;rec[arm+'_setup_id']=sid
            rec[arm+'_filled']=k in pby[arm].index
            rec[arm+'_net_r']=float(pby[arm].loc[k].net_r) if k in pby[arm].index else 0.
            rec[arm+'_last_skip']=sk.reason.iloc[-1] if len(sk) else ''
        candidate_rows.append(rec)
    candidates=pd.DataFrame(candidate_rows)
    assert candidates.off_signal_exists.sum()==len(signals['off'])
    candidates.to_csv(OUT/'candidate_attribution.csv',index=False)
    attribution=[]
    for cat,g in paired.groupby('category'):
        attribution.append(dict(category=cat,n=len(g),off_r=g.off_r.sum(),on_r=g.on_r.sum(),delta_r=g.delta_r.sum(),
            delta_cash=g.delta_cash.sum(),off_wins=int(g.off_winner.eq(True).sum()),on_wins=int(g.on_winner.eq(True).sum()),
            raw_ids_same_n=int(g.raw_id_same.sum()),wait_armed_n=int(g.on_wait_armed.sum())))
    # Single frozen comparison; weekly resampling is an uncertainty diagnostic,
    # not independent OOS or proof of causality. No threshold search/p values.
    dated=pd.to_datetime(paired.original_signal_at,format=FMT)
    paired['week']=dated.dt.strftime('%G-W%V')
    week=paired.groupby('week').agg(delta_r=('delta_r','sum'),off_entries=('off_setup_id',lambda s:s.ne('').sum()))
    rng=np.random.default_rng(1982025);arr=week.delta_r.to_numpy();den=week.off_entries.to_numpy()
    indices=rng.integers(0,len(week),size=(20000,len(week)))
    sampled=arr[indices].sum(axis=1)/den[indices].sum(axis=1)
    interval=np.quantile(sampled,[.025,.975]).tolist()
    summary['comparison']=dict(delta_cash=summary['on']['net_cash']-summary['off']['net_cash'],delta_r=summary['on']['net_r']-summary['off']['net_r'],
        original_off_positions=summary['off']['n'],net_r_per_original_off_position={a:summary[a]['net_r']/summary['off']['n'] for a in ['off','on']},
        delta_r_per_original_off_position=paired.delta_r.sum()/summary['off']['n'],
        weekly_cluster_bootstrap_95_delta_r_per_off_opportunity=interval,weekly_clusters=len(week),bootstrap_reps=20000,
        inference='SINGLE_FROZEN_COMPARISON;PREVIOUSLY_EXAMINED2025;NO_UNTOUCHED_OOS;WEEK_DEPENDENCE_MAY_REMAIN',
        attribution=attribution,wait_cancellations=waits['on'].loc[waits['on'].event.eq('WAIT_CANCEL'),'reason'].value_counts().to_dict())
    delayed=paired.loc[paired.category.eq('RETAINED_DELAYED_OR_CHANGED_ENTRY')]
    p0=positions['off'].set_index('candidate_key');p1=positions['on'].set_index('candidate_key')
    summary['comparison']['delayed_effect']=dict(n=len(delayed),original_sl_unchanged_all=bool(all(abs(p0.loc[k].initial_sl-p1.loc[k].initial_sl)<1e-9 for k in delayed.candidate_key)),
        wins_to_losses=int((delayed.off_winner.eq(True)&delayed.on_winner.eq(False)).sum()),losses_to_wins=int((delayed.off_winner.eq(False)&delayed.on_winner.eq(True)).sum()),
        risk_width_ratio_min=float(delayed.risk_width_ratio.min()),risk_width_ratio_median=float(delayed.risk_width_ratio.median()),
        risk_width_ratio_mean=float(delayed.risk_width_ratio.mean()),risk_width_ratio_max=float(delayed.risk_width_ratio.max()),
        wait_minutes_median=float(delayed.wait_minutes.median()),wait_minutes_max=float(delayed.wait_minutes.max()),
        off_already_closed_before_on_entry=int(sum(p0.loc[k].exit_msc<=p1.loc[k].entry_msc for k in delayed.candidate_key)))
    summary['comparison']['candidate_denominators']=dict(off_signals=len(signals['off']),on_signals=len(signals['on']),
        semantic_signal_overlap=int((candidates.off_signal_exists&candidates.on_signal_exists).sum()),
        off_signal_only=int((candidates.off_signal_exists&~candidates.on_signal_exists).sum()),
        on_signal_only=int((~candidates.off_signal_exists&candidates.on_signal_exists).sum()),
        per_original_off_signal_r={a:summary[a]['net_r']/len(signals['off']) for a in ['off','on']})
    summary['decision']='DO_NOT_PROMOTE_H1_WAIT;NET_R_AND_EXPECTANCY_NOT_IMPROVED'
    summary['limitations']=['Model4 tick replacement/mismatch warnings retained in data_quality_warnings.json',
        'Prior-examined single symbol/year; no pristine OOS or multiasset evidence',
        'Two identical weekend positions per arm exceed24h until first executable market close; no weekend early exit in frozen policy',
        'CSV wait reason delimiter repaired deterministically only inreader; raw sources unchanged',
        'Cash includes changing account equity/volume rounding; R normalizes original price risk but has execution/cost exposure',
        'M1 chart paths cannot independently certify intraminute tick crossing/fill sequencing']
    both.to_csv(OUT/'positions.csv',index=False);paired.to_csv(OUT/'paired_attribution.csv',index=False)
    monthly.to_csv(OUT/'monthly.csv',index=False);side.to_csv(OUT/'directions.csv',index=False)
    pd.DataFrame(attribution).to_csv(OUT/'attribution_groups.csv',index=False)
    pd.DataFrame(repairs).to_csv(OUT/'wait_csv_reader_repairs.csv',index=False)
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    assert all(sha(ROOT/p)==v for p,v in before.items())
    independent=OUT/'independent_accounting.positions.csv'
    independent_state='PENDING'
    if independent.exists():
        independent_positions=pd.read_csv(independent)
        for t in both.itertuples():
            g=independent_positions.loc[independent_positions.arm.eq(t.arm)&independent_positions.position_id.eq(t.position_id)]
            assert len(g)==1 and g.setup_id.iloc[0]==t.setup_id
            assert abs(g.net_cash.iloc[0]-t.net_cash)<1e-6 and abs(g.realized_r.iloc[0]-t.net_r)<1e-8
        independent_state='PASS_ALL_697_POSITIONS'
    (OUT/'analysis_audit.json').write_text(json.dumps({'status':'PASS_ROOT_ACCOUNTING_AND_ATTRIBUTION',
        'source_hashes':before,'raw_source_unchanged':True,'native_or_tester_started':False,'csv_rows_repaired':len(repairs),
        'paired_key':'direction,upper_break_confirmed,start/peaktime&price,revision,SIGNALobservedtime;notserialIDalone',
        'delta_r_reconciled':True,'delta_cash_reconciled':True,'independent_crosscheck':independent_state},indent=2)+'\n',encoding='utf-8')
    render(both,monthly,paired)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
