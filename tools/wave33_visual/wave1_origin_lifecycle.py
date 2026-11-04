"""Causal W1 lifecycle audit of the frozen v198 OFF 2025 positions.

No EA launch, source mutation, new entry, retuned threshold, or EXIT anchors.
The raw event row ordinal supplies sequence because the CSV has no such field.
"""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BATCH=ROOT/'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
OUT=ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030/lifecycle'
FMT='%Y.%m.%d %H:%M:%S'


def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()


def timestamp(v):return pd.to_datetime(v,format=FMT,errors='raise')
def number(v):return float(v) if str(v) else np.nan


def metrics(g):
    x=g.net_r.astype(float)
    return {'n':len(g),'wins':int((x>0).sum()),'losses':int((x<0).sum()),
            'net_r':float(x.sum()),'mean_r':float(x.mean()) if len(g) else None,
            'win_rate':float((x>0).mean()) if len(g) else None,
            'net_cash':float(g.net_cash.sum()),
            'pf_r':float(x[x>0].sum()/-x[x<0].sum()) if (x<0).any() else None}


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    positions_path=BATCH/'analysis/positions.csv'
    pos=pd.read_csv(positions_path,keep_default_na=False).query("arm == 'off'")
    assert len(pos)==356 and pos.setup_id.is_unique
    targets=set(pos.setup_id)
    event_path=next((BATCH/'off/source').glob('*_events.csv'))
    bars_path=next((BATCH/'off/source').glob('*_upper_bars.csv'))
    code_paths=[ROOT/'mql/Include/Wave33Visual/Engine.mqh',ROOT/'mql/Include/Wave33Visual/Types.mqh']
    frozen=json.loads((BATCH/'deployment.json').read_text(encoding='utf-8-sig'))['files_sha256']
    assert all(digest(p)==frozen[p.relative_to(ROOT).as_posix()] for p in code_paths)
    hashes={str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for p in [positions_path,event_path,bars_path,*code_paths]}
    keep=['event_at','event_type','reason','setup_id','direction','candidate_detected_at',
          'upper_break_level','upper_break_confirmed_at','upper_break_bar_time','upper_break_level_time','upper_break_level_known_at',
          'wave1_start_time','wave1_start_price','wave1_start_known_at','wave1_peak_time','wave1_peak_price','wave1_peak_known_at',
          'wave1_provisional_time','wave1_provisional_price','wave1_revision','wave1_extension_pending','wave1_extension_locked',
          'wave1_extension_started_at','wave1_extension_known_at','wave1_previous_peak_time','wave1_previous_peak_price','wave1_previous_peak_known_at',
          'wave1_extension_lock_bar_time','wave1_extension_lock_known_at','wave1_extension_lock_reason',
          'fib_382_price','fib_618_price','fib_touch_at','fib_touch_known_at','wave2_start_time','wave2_extreme_time','wave2_extreme_price','wave2_extreme_known_at',
          'retracement_ratio','h1_direction','lower_entry_stage','lower_recognition','lower_structure_known_at','trigger_known_at',
          'entry_price','sl_price','risk_points','spread_points','signal_at','signal_known_at']
    chunks=[];ordinal=0
    for c in pd.read_csv(event_path,sep=';',usecols=keep,dtype=str,keep_default_na=False,chunksize=40000):
        c['sequence']=np.arange(ordinal,ordinal+len(c),dtype=np.int64);ordinal+=len(c)
        chunks.append(c.loc[c.setup_id.isin(targets)|c.event_type.eq('WAVE1_BREAK')|c.reason.eq('ACTIVE_SETUP_SAME_DIRECTION')])
    events=pd.concat(chunks,ignore_index=True)
    events['event_dt']=pd.to_datetime(events.event_at,format=FMT)
    orders=events.loc[events.setup_id.isin(targets)&events.event_type.eq('ORDER')].set_index('setup_id')
    assert len(orders)==356 and orders.index.is_unique
    skipped=events.loc[events.event_type.eq('SKIP')&events.reason.eq('ACTIVE_SETUP_SAME_DIRECTION')]
    bars=pd.read_csv(bars_path,sep=';',usecols=['bar_time','closed_at','known_at'])
    for k in bars:bars[k]=pd.to_datetime(bars[k],format=FMT)
    assert bars.bar_time.is_monotonic_increasing and bars.bar_time.is_unique
    rows=[];checks=[];traces=[]
    invariant=['wave1_start_time','wave1_start_price','wave1_start_known_at','upper_break_level','upper_break_confirmed_at',
               'upper_break_bar_time','upper_break_level_time','upper_break_level_known_at','candidate_detected_at']
    trace_types={'WAVE1_BREAK','WAVE1_PEAK_CONFIRMED','WAVE1_EXTENSION_PREVIOUS_ANCHORS','WAVE1_EXTENSION_STARTED',
                 'WAVE1_EXTENDED_CONFIRMED','WAVE1_EXTENSION_LOCKED','FIB_TOUCH','LOWER_STRUCTURE_CONFIRMED','SIGNAL','ORDER'}
    for p in pos.itertuples(index=False):
        sid=p.setup_id;o=orders.loc[sid];cutoff=o.event_dt
        own=events.loc[events.setup_id.eq(sid)&events.sequence.le(o.sequence)&events.event_dt.le(cutoff)].copy()
        initial=own.loc[own.event_type.eq('WAVE1_BREAK')]
        first_fixed=own.loc[own.event_type.eq('WAVE1_PEAK_CONFIRMED')]
        started=own.loc[own.event_type.eq('WAVE1_EXTENSION_STARTED')]
        confirmed=own.loc[own.event_type.eq('WAVE1_EXTENDED_CONFIRMED')]
        previous=own.loc[own.event_type.eq('WAVE1_EXTENSION_PREVIOUS_ANCHORS')]
        assert len(initial)==1 and len(first_fixed)==1,sid
        b=initial.iloc[0];f=first_fixed.iloc[0]
        direction=1 if p.direction=='LONG' else -1;revision=int(number(o.wave1_revision))
        assert len(started)==len(confirmed)==len(previous)==revision,(sid,revision,len(started),len(confirmed),len(previous))
        assert o.wave1_extension_pending=='0'
        assert all(own[k].eq(b[k]).all() for k in invariant),sid
        assert (own.event_dt<=cutoff).all() and (own.sequence<=o.sequence).all()
        origin=timestamp(o.wave1_start_time);first_peak=timestamp(f.wave1_peak_time);peak=timestamp(o.wave1_peak_time)
        first_span=direction*(number(f.wave1_peak_price)-number(f.wave1_start_price))
        final_span=direction*(number(o.wave1_peak_price)-number(o.wave1_start_price))
        assert first_span>0 and final_span>=first_span-1e-8
        for k in ['wave1_start_known_at','upper_break_level_known_at','wave1_peak_known_at','wave2_extreme_known_at','signal_known_at','trigger_known_at']:
            assert timestamp(o[k])<=cutoff,(sid,k,o[k],str(cutoff))
        if revision:
            assert timestamp(o.wave1_extension_known_at)<=cutoff
            assert (started.sequence.to_numpy()<confirmed.sequence.to_numpy()).all()
            assert (started.wave1_revision.astype(int).to_numpy()==np.arange(1,revision+1)).all()
            assert (confirmed.wave1_revision.astype(int).to_numpy()==np.arange(1,revision+1)).all()
        first_bars=bars.loc[bars.bar_time.ge(origin)&bars.bar_time.le(first_peak)&bars.known_at.le(cutoff)]
        final_bars=bars.loc[bars.bar_time.ge(origin)&bars.bar_time.le(peak)&bars.known_at.le(cutoff)]
        duration=(peak-origin).total_seconds()/60;first_duration=(first_peak-origin).total_seconds()/60
        ignored=skipped.loc[skipped.direction.eq(p.direction)&skipped.sequence.gt(b.sequence)&skipped.sequence.lt(o.sequence)&skipped.event_dt.le(cutoff)]
        new_breaks=ignored.drop_duplicates('setup_id')
        level_fraction_initial=direction*(number(b.upper_break_level)-number(b.wave1_start_price))/first_span
        level_fraction_final=direction*(number(o.upper_break_level)-number(o.wave1_start_price))/final_span
        rows.append(dict(setup_id=sid,candidate_key=p.candidate_key,direction=p.direction,order_at=o.event_at,entry_at=p.entry_at,
            entry_month=p.entry_month,half_year='JanJun' if cutoff.month<=6 else 'JulDec',order_sequence=int(o.sequence),
            initial_break_sequence=int(b.sequence),first_peak_sequence=int(f.sequence),
            net_r=float(p.net_r),net_cash=float(p.net_cash),initial_sl=float(p.initial_sl),risk_price=float(p.risk_price),
            revision=revision,extended=revision>0,extension_count=int(len(confirmed)),
            first_break_at=b.event_at,first_break_price=number(b.upper_break_level),first_break_source_time=b.upper_break_bar_time,
            wave1_start_time=o.wave1_start_time,wave1_start_price=number(o.wave1_start_price),
            first_peak_time=f.wave1_peak_time,first_peak_price=number(f.wave1_peak_price),first_peak_known_at=f.wave1_peak_known_at,
            final_peak_time=o.wave1_peak_time,final_peak_price=number(o.wave1_peak_price),final_peak_known_at=o.wave1_peak_known_at,
            first_span=first_span,final_span=final_span,width_multiple=final_span/first_span,
            added_span_fraction=(final_span-first_span)/first_span,first_duration_minutes=first_duration,
            final_duration_minutes=duration,wall_duration_multiple=duration/first_duration if first_duration>0 else np.nan,
            first_observed_m5_bars=len(first_bars),final_observed_m5_bars=len(final_bars),
            observed_duration_multiple=(len(final_bars)-1)/(len(first_bars)-1) if len(first_bars)>1 else np.nan,
            origin_to_peak_observed_minutes=max(0,len(final_bars)-1)*5,
            break_to_order_minutes=(cutoff-timestamp(b.event_at)).total_seconds()/60,
            first_peak_confirmation_to_order_minutes=(cutoff-timestamp(f.event_at)).total_seconds()/60,
            latest_peak_confirmation_to_order_minutes=(cutoff-timestamp(o.wave1_peak_known_at)).total_seconds()/60,
            initial_break_fraction_of_first_span=level_fraction_initial,initial_break_fraction_of_final_span=level_fraction_final,
            final_w2_time=o.wave2_extreme_time,final_w2_price=number(o.wave2_extreme_price),final_retracement=number(o.retracement_ratio),
            w2_beyond_first_peak=bool(direction*(number(o.wave2_extreme_price)-number(f.wave1_peak_price))>0),
            w2_relative_first_span=direction*(number(f.wave1_peak_price)-number(o.wave2_extreme_price))/first_span,
            origin_and_break_invariant=True,
            intervening_same_side_candidates=len(new_breaks),intervening_candidate_ids='|'.join(new_breaks.setup_id),
            h1_direction_at_creation=b.h1_direction,h1_direction_at_order=o.h1_direction,
            h1_snapshot_changed=b.h1_direction!=o.h1_direction,lower_entry_stage=o.lower_entry_stage,
            lower_recognition=o.lower_recognition,wave1_duration_ge_h1=(max(0,len(final_bars)-1)*5>=60),
            extended_width_ge2=revision>0 and final_span/first_span>=2,
            extended_duration_ge2=revision>0 and len(first_bars)>1 and (len(final_bars)-1)/(len(first_bars)-1)>=2))
        checks.append(dict(setup_id=sid,order_sequence=int(o.sequence),order_at=o.event_at,all_sources_before_order=True,
            original_origin_and_break_level_retained=True,first_peak_events=1,started=revision,confirmed=revision,
            pending_at_order=False,extended_fib_recomputed=True))
        for z in own.loc[own.event_type.isin(trace_types)].itertuples(index=False):
            r={k:getattr(z,k) for k in ['sequence','event_at','event_type','reason','wave1_revision','upper_break_level','upper_break_confirmed_at',
                 'wave1_start_time','wave1_start_price','wave1_peak_time','wave1_peak_price','wave1_peak_known_at','wave1_previous_peak_time','wave1_previous_peak_price',
                 'fib_382_price','fib_618_price','wave2_extreme_time','wave2_extreme_price','h1_direction','lower_entry_stage','lower_recognition']}
            r.update(setup_id=sid,net_r=float(p.net_r));traces.append(r)
        assert abs(number(o.fib_382_price)-(number(o.wave1_peak_price)-direction*final_span*.382))<1e-7
        assert abs(number(o.fib_618_price)-(number(o.wave1_peak_price)-direction*final_span*.618))<1e-7
    frame=pd.DataFrame(rows).sort_values('order_at');frame.to_csv(OUT/'features.csv',index=False)
    pd.DataFrame(checks).to_csv(OUT/'availability_audit.csv',index=False)
    pd.DataFrame(traces).to_csv(OUT/'event_traces.csv',index=False)
    cells=[]
    for split in ['ALL','LONG','SHORT','JanJun','JulDec',*sorted(frame.entry_month.unique())]:
        g=frame if split=='ALL' else frame.loc[frame.direction.eq(split)|frame.half_year.eq(split)|frame.entry_month.eq(split)]
        for feature,base in [('extended',g),('wave1_duration_ge_h1',g),('intervening_same_side_candidates_positive',g),
                             ('extended_width_ge2',g.loc[g.extended]),('extended_duration_ge2',g.loc[g.extended]),
                             ('w2_beyond_first_peak',g.loc[g.extended])]:
            mask=base.intervening_same_side_candidates.gt(0) if feature=='intervening_same_side_candidates_positive' else base[feature]
            for flag in [False,True]:cells.append({'split':split,'feature':feature,'value':flag,**metrics(base.loc[mask.eq(flag)])})
    pd.DataFrame(cells).to_csv(OUT/'fixed_cells.csv',index=False)
    cont=[]
    for feature in ['revision','width_multiple','observed_duration_multiple','break_to_order_minutes','first_peak_confirmation_to_order_minutes',
                    'latest_peak_confirmation_to_order_minutes','initial_break_fraction_of_final_span','intervening_same_side_candidates']:
        for extended in [False,True]:
            for outcome in ['WIN','LOSS']:
                g=frame.loc[frame.extended.eq(extended)&(frame.net_r.gt(0) if outcome=='WIN' else frame.net_r.lt(0))]
                x=g[feature].dropna();cont.append(dict(feature=feature,extended=extended,outcome=outcome,n=len(x),median=x.median(),q25=x.quantile(.25),q75=x.quantile(.75)))
    pd.DataFrame(cont).to_csv(OUT/'continuous_summary.csv',index=False)
    examples=[]
    for direction in ['LONG','SHORT']:
        for label,winning in [('WIN',True),('LOSS',False)]:
            g=frame.loc[frame.extended&frame.direction.eq(direction)&frame.net_r.gt(0).eq(winning)]
            if len(g):
                item=g.sort_values('order_at').iloc[0].to_dict()
                item['selection']=f'EARLIEST_EXTENDED_{direction}_{label}'
                examples.append(item)
    item=frame.loc[frame.extended].sort_values(['width_multiple','order_at'],ascending=[False,True]).iloc[0].to_dict()
    item['selection']='LARGEST_WIDTH_MULTIPLE_WITHOUT_OUTCOME_SELECTION';examples.append(item)
    pd.DataFrame(examples).to_csv(OUT/'representative_cases.csv',index=False)
    summary={'status':'PASS_CAUSAL_LIFECYCLE_AUDIT','n':len(frame),'baseline':metrics(frame),'extended':metrics(frame.loc[frame.extended]),
        'not_extended':metrics(frame.loc[~frame.extended]),'revision_counts':{str(k):int(v) for k,v in frame.revision.value_counts().sort_index().items()},
        'origin_and_break_invariant':int(frame.origin_and_break_invariant.sum()),'h1_snapshot_changed':int(frame.h1_snapshot_changed.sum()),
        'extended_width_multiple':frame.loc[frame.extended,'width_multiple'].describe().to_dict(),
        'extended_observed_duration_multiple':frame.loc[frame.extended,'observed_duration_multiple'].describe().to_dict(),
        'intervening_candidate_examples':int(frame.intervening_same_side_candidates.gt(0).sum()),
        'extended_w2_beyond_first_peak':int(frame.loc[frame.extended,'w2_beyond_first_peak'].sum()),
        'source_rows':ordinal,'event_sequence':'0-based ordinal of data records in raw CSV; never wall-clock alone',
        'source_hashes':hashes,'tested_engine_matches_current_engine':True,
        'analysis_script_sha256':digest(Path(__file__)),
        'no_ea_or_tester_launch':True,'no_ea_source_change':True,
        'scope':'Descriptive current frozen OFF356; no intervention, no filter adoption, single previously examined 2025 gold year',
        'limitations':['Native fills include prior documented tick replacement/mismatch and weekend holding limitations',
          'Extension associates with regime, time, price span, stop distance; cannot identify causal effect of disabling extension',
          'An observed span equivalent to >=1 hour does not prove an Elliott wave degree',
          'Retained original origin/break are deliberate engine design, not automatically stale or a software bug',
          'Old2020 and current2025 exits differ; do not pool cohorts']}
    assert all(digest(ROOT/k)==v for k,v in hashes.items())
    (OUT/'audit.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:summary[k] for k in ['status','n','baseline','extended','not_extended','revision_counts','h1_snapshot_changed','intervening_candidate_examples','extended_w2_beyond_first_peak']},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
