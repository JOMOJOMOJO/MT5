"""Post-result exploratory continuation targets on frozen Wave33 entries.

Read-only source use. Imports only pure existing barrier functions; never calls
the old prepare/main or starts an EA, tester, optimization or terminal.
"""
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import hashlib

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030'
OUT=BASE/'continuation'
OLD=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'
NATIVE=ROOT/'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
FMT='%Y.%m.%d %H:%M:%S'
FLAGS=['retest_prior_outer','breaks_prior_outer','prior_mature','w1_twice_prior_leg',
       'origin_inside_prior_range','w1_ge4h','extended']


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()


def import_barriers():
    p=OLD/'paths/build_path_labels.py'
    spec=importlib.util.spec_from_file_location('wave1_existing_pure_barrier_labels',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def target_plan(t,target):
    sign=1 if t.direction=='LONG' else -1
    distance=sign*(target-t.entry_price)
    return distance/t.risk_price,distance>1e-9


def extra_selftests(module):
    long=SimpleNamespace(direction='LONG',entry_price=100.,risk_price=1.)
    short=SimpleNamespace(direction='SHORT',entry_price=100.,risk_price=1.)
    for t,target,expected_rr,ahead in [(long,99.,-1.,False),(long,100.,0.,False),(long,101.,1.,True),
                                       (short,101.,-1.,False),(short,100.,0.,False),(short,99.,1.,True)]:
        rr,actual=target_plan(t,target);assert rr==expected_rr and actual==ahead
    t=pd.Series(dict(cohort='TEST',sample_id='test',run='test',setup_id='test',direction='LONG',
                     entry_month='2025-01',order_at='2025-01-01 00:00:00',fill_at='2025-01-01 00:00:00',
                     fill_msc=int(pd.Timestamp('2025-01-01 00:00:00.017').value//1_000_000),
                     entry_price=100.,initial_sl=99.,risk_price=1.,entry_spread_price=.1,
                     actual_exit_at='',actual_net_r=0.,actual_winner=False,source_version='TEST'))
    def bars(values):
        return pd.DataFrame(values,columns=['open','high','low','close'],
                            index=pd.date_range('2025-01-01',periods=len(values),freq='min'))
    f=bars([[100,100.2,99.8,100],[100,100.7,99.8,100.6],[100,100.2,98.8,99]])
    assert module.label(t,f,.5,'LONG_BID_OHLC')['status']=='CONFIRMED_WIN'
    assert module.label(t,f,1.5,'LONG_BID_OHLC')['status']=='CONFIRMED_LOSS'
    f=bars([[100,100.2,99.8,100],[100,101.7,98.8,100]])
    assert module.label(t,f,1.5,'LONG_BID_OHLC')['status']=='AMBIGUOUS'
    f=bars([[100,101.7,99.8,100],[100,100.2,98.8,99]])
    assert module.label(t,f,1.5,'LONG_BID_OHLC')['status']=='AMBIGUOUS'
    return 10


def label_metrics(frame):
    n=len(frame);ahead=frame.target_ahead.eq(True);n_ahead=int(ahead.sum())
    already=int(frame.status.eq('ALREADY_BEYOND_AT_ENTRY').sum())
    win=int(frame.status.eq('CONFIRMED_WIN').sum())
    unresolved=frame.status.isin(['AMBIGUOUS','CENSORED'])
    possible=frame.possible_results.astype(str).str.contains('TP|UNKNOWN',regex=True)
    upper=win+int((unresolved & possible).sum())
    rr=frame.loc[ahead,'target_rr'].astype(float)
    return dict(n_all=n,n_target_ahead=n_ahead,n_already_beyond=already,
                n_target_first=win,n_sl_first=int(frame.status.eq('CONFIRMED_LOSS').sum()),
                n_timeout=int(frame.status.eq('TIMEOUT').sum()),
                n_ambiguous=int(frame.status.eq('AMBIGUOUS').sum()),
                n_censored=int(frame.status.eq('CENSORED').sum()),
                target_rr_median=rr.median() if len(rr) else np.nan,
                target_rr_mean=rr.mean() if len(rr) else np.nan,
                reach_lower_all=win/n if n else np.nan,
                reach_upper_all=upper/n if n else np.nan,
                reach_lower_target_ahead=win/n_ahead if n_ahead else np.nan,
                reach_upper_target_ahead=upper/n_ahead if n_ahead else np.nan,
                limitation='identification_bounds_not_CI;variable_target_distance;not_native_net_profit')


def summarize(frame):
    rows=[]
    for (dataset,year,model,target),g in frame.groupby(['dataset','year','price_model','target_name'],sort=True):
        for direction in ['ALL','LONG','SHORT']:
            sub=g if direction=='ALL' else g.loc[g.direction.eq(direction)]
            rows.append(dict(dataset=dataset,year=int(year),direction=direction,price_model=model,
                             target_name=target,feature='ALL',group='ALL',**label_metrics(sub)))
            for feature in FLAGS:
                for value in ['True','False','NA']:
                    selected=sub.loc[sub[feature].astype(str).eq(value)]
                    rows.append(dict(dataset=dataset,year=int(year),direction=direction,price_model=model,
                                     target_name=target,feature=feature,group=value,**label_metrics(selected)))
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    module=import_barriers();module.self_tests();extra_tests=extra_selftests(module)
    source_files=[BASE/'structure/features.csv',OLD/'paths/metadata.csv',OLD/'paths/build_path_labels.py',
                  NATIVE/'analysis/positions.csv',NATIVE/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_events.csv',
                  NATIVE/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_config.csv']
    before={p.relative_to(ROOT).as_posix():sha(p) for p in source_files}
    features=pd.read_csv(source_files[0],keep_default_na=False)
    meta=pd.read_csv(source_files[1],keep_default_na=False).set_index('sample_id')
    positions=pd.read_csv(source_files[3]);positions=positions.loc[positions.arm.eq('off')].set_index('setup_id')
    assert len(features)==1383 and features.sample_id.is_unique and len(positions)==356
    cfg=dict(line.split(';',1) for line in source_files[-1].read_text(encoding='utf-8-sig').splitlines()[1:] if ';' in line)
    point=float(cfg['point'])
    ev=pd.read_csv(source_files[-2],sep=';',usecols=['event_at','event_type','setup_id','spread_points'],dtype=str,keep_default_na=False)
    orders=ev.loc[ev.event_type.eq('ORDER')].set_index('setup_id');assert orders.index.is_unique
    natives=[]
    for f in features.loc[features.dataset.eq('native_v198_2025')].itertuples():
        p=positions.loc[f.setup_id];o=orders.loc[f.setup_id]
        assert abs(p.entry_price-f.entry_price)<1e-8 and abs(p.risk_price-f.risk_price)<1e-8
        assert pd.Timestamp(o.event_at)<=pd.Timestamp(int(p.entry_msc),unit='ms')
        natives.append(dict(sample_id=f.sample_id,cohort='native_v198_2025',run='v198_OFF_2025',setup_id=f.setup_id,
                            direction=f.direction,entry_month=f.entry_month,order_at=f.order_at,fill_at=p.entry_at,
                            fill_msc=int(p.entry_msc),entry_price=float(p.entry_price),initial_sl=float(p.initial_sl),
                            risk_price=float(p.risk_price),entry_spread_price=float(o.spread_points)*point,
                            actual_exit_at=p.exit_at,actual_net_r=float(p.net_r),actual_winner=p.net_r>0,
                            source_version='1.98_FIXED1R_OFF'))
    native_meta=pd.DataFrame(natives).set_index('sample_id')
    for flag in FLAGS:
        features[flag]=features[flag].map(lambda v:str(v) if str(v) in ['True','False'] else 'NA')
    bars_by_cohort={
        'native_v198_2025':[NATIVE/'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_lower_bars.csv'],
        'archive_2020_v180B':[ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv'],
        'archive_2023_2024_v180B':[OLD/'inventory/frozen_v180_2023_2024/lower_bars.csv'],
    }
    rows=[];availability=[];bar_ranges={}
    for cohort,paths in bars_by_cohort.items():
        bars,overlap=module.load_bars(paths)
        bar_ranges[cohort]=dict(first=str(bars.index.min()),last=str(bars.index.max()),rows=len(bars),duplicate_overlap=overlap)
        if cohort=='native_v198_2025':selected=features.loc[features.dataset.eq(cohort)]
        elif cohort=='archive_2020_v180B':selected=features.loc[features.year.eq(2020)]
        else:selected=features.loc[features.dataset.eq('archive_v180') & features.year.isin([2023,2024])]
        for f in selected.itertuples():
            t=(native_meta.loc[f.sample_id] if cohort=='native_v198_2025' else meta.loc[f.sample_id]).copy()
            t['sample_id']=f.sample_id
            sign=1 if f.direction=='LONG' else -1
            assert abs(t.entry_price-f.entry_price)<1e-8 and abs(t.risk_price-f.risk_price)<1e-8
            assert abs(abs(t.entry_price-t.initial_sl)-t.risk_price)<1e-7
            assert (t.entry_price>t.initial_sl)==(sign==1)
            assert pd.Timestamp(f.peak_known_at)<=pd.Timestamp(f.order_at)<=pd.Timestamp(int(t.fill_msc),unit='ms')
            assert pd.Timestamp(f.start_known_at)<=pd.Timestamp(f.order_at)
            assert f.w1_span>0 and sign*(f.peak_price-f.start_price)>0
            assert abs(sign*(f.peak_price-f.start_price)-f.w1_span)<1e-7
            availability.append(dict(sample_id=f.sample_id,peak_known_before_order=True,origin_known_before_order=True,
                                     order_before_fill=True,fill_sl_risk_matches=True))
            # MIXED_PRIMARY_PROXY means Bid for longs, entry-spread Ask proxy
            # for shorts. A separate zero-spread short model is a sensitivity.
            models=['LONG_BID_OHLC'] if sign==1 else ['SHORT_FIXED_ENTRY_SPREAD_PROXY','SHORT_ZERO_SPREAD_OPTIMISTIC_PROXY']
            for name,target in [('W1_PEAK',f.peak_price),('W1_PLUS_HALF_SPAN',f.peak_price+sign*.5*f.w1_span)]:
                rr,ahead=target_plan(t,target)
                for model in models:
                    if ahead:
                        row=module.label(t,bars,rr,model)
                        assert abs(row['target_price']-target)<1e-7
                    else:
                        row=dict(cohort=cohort,sample_id=f.sample_id,run=t.run,setup_id=f.setup_id,
                                 direction=f.direction,entry_month=f.entry_month,order_at=f.order_at,fill_at=t.fill_at,
                                 price_model=model,status='ALREADY_BEYOND_AT_ENTRY',possible_results='ALREADY_BEYOND',
                                 ambiguity_or_censor_reasons='TARGET_NOT_AHEAD_OF_EXECUTABLE_FILL',
                                 entry_price=t.entry_price,initial_sl=t.initial_sl,target_price=target,
                                 original_risk_price=t.risk_price,assumed_ask_minus_bid=t.entry_spread_price if model=='SHORT_FIXED_ENTRY_SPREAD_PROXY' else 0,
                                 deadline=str(pd.Timestamp(int(t.fill_msc),unit='ms')+pd.Timedelta(hours=24)),
                                 terminal_observed_bar='',last_observed_bar='',examined_scheduled_minutes=0)
                    row.update(dataset=f.dataset,year=int(f.year),target_name=name,target_rr=rr,target_ahead=ahead,
                               w1_span=f.w1_span,w1_peak_price=f.peak_price,w1_peak_known_at=f.peak_known_at,
                               annotation='POST_RESULT_EXPLORATORY_REACH_LABEL;NOT_ELLIOTT_WAVE3_OR_NATIVE_PROFIT')
                    row.update({flag:getattr(f,flag) for flag in FLAGS})
                    rows.append(row)
        del bars
        print(f'completed {cohort}: {len(selected)} entries',flush=True)
    labels=pd.DataFrame(rows)
    primary=labels.loc[labels.price_model.ne('SHORT_ZERO_SPREAD_OPTIMISTIC_PROXY')].copy()
    assert len(primary)==1383*2 and not primary.duplicated(['sample_id','target_name']).any()
    assert primary.groupby('target_name').size().to_dict()=={'W1_PEAK':1383,'W1_PLUS_HALF_SPAN':1383}
    assert labels.loc[labels.status.eq('ALREADY_BEYOND_AT_ENTRY'),'target_ahead'].eq(False).all()
    wide=primary.pivot(index='sample_id',columns='target_name',values='status')
    assert not ((wide.W1_PLUS_HALF_SPAN=='CONFIRMED_WIN') & (wide.W1_PEAK!='CONFIRMED_WIN')).any()
    labels.to_csv(OUT/'target_labels_all_models.csv',index=False)
    primary.to_csv(OUT/'target_labels_primary.csv',index=False)
    # Add a mixed long/short primary table without pooling it with sensitivity.
    mixed=primary.copy();mixed['price_model']='PRIMARY_LONG_BID_SHORT_FIXED_ENTRY_SPREAD_PROXY'
    summary=summarize(pd.concat([labels,mixed],ignore_index=True))
    for _,g in summary.groupby(['dataset','year','direction','price_model','target_name']):
        total=int(g.loc[g.feature.eq('ALL'),'n_all'].iloc[0])
        for flag in FLAGS:assert int(g.loc[g.feature.eq(flag),'n_all'].sum())==total
    assert (summary.n_already_beyond+summary.n_target_first+summary.n_sl_first+
            summary.n_timeout+summary.n_ambiguous+summary.n_censored).eq(summary.n_all).all()
    summary.to_csv(OUT/'target_summary_year_direction_flags.csv',index=False)
    pd.DataFrame(availability).to_csv(OUT/'availability_audit.csv',index=False)
    source_hashes={**before,**module.INPUTS}
    assert all(sha(ROOT/p)==h for p,h in source_hashes.items())
    audit=dict(status='PASS_EXPLORATORY_SAVED_BAR_CONTINUATION_LABELS',entries=1383,primary_labels=len(primary),
               all_models_labels=len(labels),targets=['W1_PEAK','W1_PLUS_HALF_SPAN'],max_hours=24,
               original_files_unchanged=True,native_or_tester_started=False,existing_pure_label_selftests=10,
               extra_variable_target_selftests=extra_tests,target_nesting_invariant=True,
               all_summary_partitions_reconcile=True,old_prepare_or_main_called=False,
               availability_checks=len(availability),source_hashes=source_hashes,
               bar_ranges=bar_ranges,primary_status_counts=primary.groupby(['dataset','year','target_name','status']).size().to_dict().__str__(),
               limitations=['Post-result exploratory labels, not a re-test or promotion of the six fixed features',
                            'Variable target-R differs by shape/extension and mechanically changes reach probability',
                            'Already-beyond-at-entry remains separate and never counts as a new target hit',
                            'M1 OHLC interval ambiguity, partial entry/deadline bars, gaps/session closure censored',
                            'Native 24h label observation is not actual weekend49h time-close policy',
                            'SHORT fixed entry-spread Ask proxy; zero-spread sensitivity separate; no native tick proof',
                            'No net-profit, fee/swap, same-Elliott-wave3 or causal-improvement claim',
                            'Previously examined years are not fresh OOS'])
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ['status','entries','primary_labels','all_models_labels','availability_checks']},ensure_ascii=False))


if __name__=='__main__':main()
