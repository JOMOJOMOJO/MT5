"""Independent accounting, geometry and selected path recomputation; offline."""
from pathlib import Path
from datetime import datetime
import csv
import hashlib
import json
import math
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/backtest/analysis/wave33_htf_channels_20261028'
FMT='%Y.%m.%d %H:%M:%S'


def main():
    checks={}
    n=pd.read_csv(OUT/'trade_ledger.csv'); raw=pd.read_csv(OUT/'frozen_native/wave33_htf_wave_snapshot_v195_raw_deals.csv',sep=';')
    money=raw.assign(net=raw[['profit','commission','swap','fee']].sum(axis=1)).groupby('position_id').net.sum()
    error=max(abs(money.loc[t.position_id]-t.net_cash) for t in n.itertuples())
    checks['native_original_position_accounting']={'pass':len(n)==17 and error<1e-8,'positions':len(n),
        'raw_deals':len(raw),'net_cash':float(money.sum()),'max_error':float(error),'partial_positions':int((n.n_exit_deals>1).sum())}
    t=pd.read_csv(OUT/'reconstructed/trade_ledger.csv'); l=pd.read_csv(OUT/'reconstructed/entry_lines.csv')
    f=pd.read_csv(OUT/'reconstructed_features.csv'); p=pd.read_csv(OUT/'reconstructed_line_paths.csv')
    checks['reconstructed_original_positions']={'pass':len(t)==len(f)==100 and t.sample_id.is_unique and
        np.allclose(t.net_cash/t.initial_risk_money,t.net_r,atol=1e-10),'n':len(t),'net_cash':float(t.net_cash.sum())}
    max_error=0; future=0; pair_checks=0
    for row in l.itertuples():
        # Parsed Python calendar arithmetic avoids pandas datetime-unit assumptions.
        at=(datetime.strptime(row.entry_at,FMT)-datetime(1970,1,1)).total_seconds()
        value=row.p1 if row.t1==row.t2 else row.p1+(row.p2-row.p1)*(at-row.t1)/(row.t2-row.t1)
        max_error=max(max_error,abs(value-row.line_at_entry))
        future+=int(row.known_at>at)
        d=1 if row.direction=='LONG' else -1
        assert abs(d*(value-row.entry_price)/row.original_risk_price-row.room_r)<1e-8
    for _,g in l.loc[l.line_kind.isin(['CHANNEL_BASE','CHANNEL_PARALLEL'])].groupby(['sample_id','source_tf']):
        assert len(g)==2
        b=g.loc[g.line_kind.eq('CHANNEL_BASE')].iloc[0]; q=g.loc[g.line_kind.eq('CHANNEL_PARALLEL')].iloc[0]
        assert b.t1==q.t1 and b.t2==q.t2
        assert abs(q.p1-b.p1-b.channel_direction*b.channel_width)<1e-8
        assert abs(q.p2-b.p2-b.channel_direction*b.channel_width)<1e-8
        pair_checks+=1
    checks['frozen_geometry_and_channel_pair']={'pass':max_error<1e-8 and future==0,
        'line_rows':len(l),'max_price_error':float(max_error),'future_line_violations':future,'channel_pairs':pair_checks}
    manifest=json.loads((ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text(encoding='utf-8'))
    bars={}
    for run in t.run.unique():
        b=pd.read_csv(ROOT/manifest[run]['source']['lower_bars']['path'],sep=';')
        for c in ['bar_time','closed_at','known_at']: b[c]=pd.to_datetime(b[c],format=FMT)
        bars[run]=b
    # Deterministic balanced audit: first 15 winners and first 15 losers by fill.
    sample=pd.concat([t.loc[t.net_r.gt(0)].sort_values('fill_msc').head(15),
        t.loc[t.net_r.lt(0)].sort_values('fill_msc').head(15)])
    audits=[]
    for trade in sample.itertuples():
        fill=pd.Timestamp(trade.fill_msc,unit='ms'); end=pd.Timestamp(trade.exit_msc,unit='ms')
        d=1 if trade.direction=='LONG' else -1; b=bars[trade.run]
        g=l.loc[l.sample_id.eq(trade.sample_id)&l.line_kind.isin(['TREND_HIGH','TREND_LOW','CHANNEL_BASE','CHANNEL_PARALLEL'])]
        for tf,gg in g.groupby('source_tf'):
            line=gg.iloc[int(np.argmin(np.abs(gg.room_r.to_numpy())))]; cross=[]; prev=None
            for bar in b.loc[(b.closed_at<=end)&(b.known_at<=end)].itertuples():
                if bar.bar_time<fill:
                    prev=bar;continue
                if prev is not None and prev.closed_at==bar.bar_time:
                    a=(bar.bar_time.to_pydatetime()-datetime(1970,1,1)).total_seconds()
                    z=(bar.closed_at.to_pydatetime()-datetime(1970,1,1)).total_seconds()
                    slope=(line.p2-line.p1)/(line.t2-line.t1)
                    va=line.p1+slope*(a-line.t1); vz=line.p1+slope*(z-line.t1)
                    if prev.close<=va and bar.close>vz:cross.append(1)
                    elif prev.close>=va and bar.close<vz:cross.append(-1)
                prev=bar
            source=p.loc[p.sample_id.eq(trade.sample_id)&p.source_tf.eq(tf)&p.nearest_entry_diagonal].iloc[0]
            expected=[d in cross,-d in cross,bool(cross and -cross[0] in cross)]
            actual=[bool(source.whole_cross_favorable),bool(source.whole_cross_adverse),bool(source.whole_recross)]
            audits.append({'sample_id':trade.sample_id,'source_tf':tf,'line_id':line.line_id,
                'cross_count':len(cross),'pass':expected==actual})
    pd.DataFrame(audits).to_csv(OUT/'independent_path_checks.csv',index=False)
    checks['balanced_30_position_path_recompute']={'pass':len(sample)==30 and all(a['pass'] for a in audits),
        'positions':len(sample),'nearest_tf_paths':len(audits),'selection':'first15WIN+first15LOSS, no outcome-size selection'}
    # The unmatched early H4 high uses the first exported source candle as A;
    # two left bars required to confirm it were never exported.
    comp=pd.read_csv(OUT/'reconstructed/native_geometry_comparison.csv')
    un=comp.loc[comp.comparison.eq('DIFFERENT_AVAILABLE_HISTORY_OR_GEOMETRY')]
    warmup=all(r.native_t1==r.first_source_bar for r in un.itertuples())
    checks['native_replay_comparison']={'pass':len(comp)==266 and int(comp.comparison.eq('MATCH_GEOMETRY').sum())==262 and
        len(un)==1 and warmup,'matched':262,'rows':len(comp),'sources_before_export':3,
        'first_source_bar_needs_unexported_left_context':len(un),
        'scope':'bounded reconstruction; not full native HTF history equivalence'}
    # All 14 fixed entry summaries, not just the most attractive pair.
    cells=pd.read_csv(OUT/'reconstructed_fixed_cells.csv')
    family=cells.loc[cells.scope.eq('ENTRY_KNOWN')&cells.dimension.eq('ALL')]
    tests=[]
    for feature,g in family.groupby('feature'):
        yes=g.loc[g.state.eq('TRUE')].iloc[0]; no=g.loc[g.state.eq('FALSE')].iloc[0]
        value=fisher_exact([[yes.wins,yes.n-yes.wins],[no.wins,no.n-no.wins]]).pvalue if yes.n and no.n else 1.0
        tests.append(dict(feature=feature,n_true=int(yes.n),n_false=int(no.n),p_fisher_two_sided=float(value),
            mean_r_difference=float(yes.mean_r-no.mean_r)))
    ordered=sorted(tests,key=lambda x:x['p_fisher_two_sided']); prior=0
    for i,row in enumerate(ordered):
        prior=max(prior,min(1,row['p_fisher_two_sided']*(len(ordered)-i)));row['p_holm_14']=prior
    pd.DataFrame(tests).to_csv(OUT/'entry_family_inference.csv',index=False)
    # Resample whole calendar weeks as a descriptive dependence sensitivity.
    f['week']=pd.to_datetime(f.entry_day).dt.to_period('W').astype(str)
    rng=np.random.default_rng(20261028); weeks=f.week.unique(); boot=[]
    for _ in range(2000):
        picked=rng.choice(weeks,len(weeks),replace=True)
        bb=pd.concat([f.loc[f.week.eq(w)] for w in picked],ignore_index=True)
        for flag in ['h1_channel_inside','h1_channel_trade_side_outside']:
            yes=bb.loc[bb[flag].eq(True),'net_r']; no=bb.loc[bb[flag].eq(False),'net_r']
            if len(yes) and len(no):boot.append((flag,float(yes.mean()-no.mean())))
    intervals=[]
    for flag in ['h1_channel_inside','h1_channel_trade_side_outside']:
        values=[v for k,v in boot if k==flag]
        intervals.append(dict(feature=flag,week_clusters=len(weeks),replicates=len(values),
            ci025=float(np.quantile(values,.025)),ci975=float(np.quantile(values,.975)),
            caveat='same-sample week resampling; selection and regime uncertainty remain'))
    pd.DataFrame(intervals).to_csv(OUT/'week_cluster_sensitivity.csv',index=False)
    result={'status':'OFFLINE_CHECK_PASS' if all(c['pass'] for c in checks.values()) else 'FAIL',
        'checks':checks,'entry_comparisons':len(tests),'holm_significant_count':sum(x['p_holm_14']<.05 for x in tests),
        'native_runtime_executed':False,'new_entry_filters_adopted':False,
        'source_identity':{str(q.relative_to(ROOT)):hashlib.sha256(q.read_bytes()).hexdigest() for q in [
            ROOT/'tools/wave33_visual/htf_channel_replay.py',ROOT/'tools/wave33_visual/summarize_htf_channel_replay.py']}}
    encoded=json.dumps(result,indent=2,default=lambda value:value.item())
    (OUT/'independent_audit.json').write_text(encoded+'\n',encoding='utf-8')
    print(encoded);assert result['status']=='OFFLINE_CHECK_PASS'


if __name__=='__main__':main()
