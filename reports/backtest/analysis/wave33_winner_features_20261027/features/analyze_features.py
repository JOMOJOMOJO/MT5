"""Retrospective realized-winner description; no fitting, cut search, or EA action.

Only an explicit whitelist of ORDER-available inputs is allowed. Net R is an
outcome, never an input. Fixed barrier-first outcomes need a separate path audit.
"""
from pathlib import Path
import hashlib, json, math
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
SOURCE = ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
SEED = 3320271031
BOOT = 5000

def wilson(k,n):
    if not n: return (np.nan,np.nan)
    z=1.959963984540054; p=k/n; a=1+z*z/n
    center=(p+z*z/(2*n))/a
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/a
    return center-half,center+half

def metrics(g):
    r=g.net_r.to_numpy(float); n=len(r); k=int(np.sum(r>0)); lo,hi=wilson(k,n)
    pos=r[r>0];neg=r[r<0]
    return dict(n=n,wins=k,losses=int(np.sum(r<0)),flat=int(np.sum(r==0)),
        realized_win_rate=k/n if n else np.nan,win_wilson95_low=lo,win_wilson95_high=hi,
        sum_net_r=float(r.sum()),mean_net_r=float(r.mean()) if n else np.nan,
        mean_win_r=float(pos.mean()) if len(pos) else np.nan,
        mean_loss_r=float(-neg.mean()) if len(neg) else np.nan,
        pf_r=float(pos.sum()/-neg.sum()) if -neg.sum()>0 else np.nan,
        entry_days=g.entry_day.nunique() if n else 0)

def groups(f,yearly=False):
    yield 'ALL','ALL',f
    for c in (['entry_month','direction','half_year'] if yearly else ['entry_month','direction']):
        if c in f:
            for v,g in f.groupby(c,dropna=False): yield c,str(v),g
    for (m,d),g in f.groupby(['entry_month','direction'],dropna=False):
        yield 'month_direction',str(m)+' '+str(d),g

def numeric_flag(x):
    return x.map(lambda v: np.nan if pd.isna(v) else 1.0 if str(v).lower() in ['true','1','1.0'] else 0.0 if str(v).lower() in ['false','0','0.0'] else np.nan)

def main():
    OUT.mkdir(exist_ok=True,parents=True)
    paths=[SOURCE/'all_features.csv',SOURCE/'all_fixed_contrasts.csv',SOURCE/'htf/definitions.json',
           SOURCE/'structure/definitions.md',SOURCE/'core/definitions.json']
    f=pd.read_csv(paths[0],low_memory=False)
    assert len(f)==100 and f.sample_id.is_unique
    assert f.net_r.gt(0).sum()==39 and f.net_r.lt(0).sum()==61
    excluded=['core__flag_signal_fill_latency_gt1s','core__flag_adverse_fill_slippage_gt005r']
    flags=[c for c in f if '__flag_' in c and c not in excluded]
    assert len(flags)==45
    for c in flags: f[c]=numeric_flag(f[c])
    cats=['core__order_h1_direction','htf__h1_native_structure_alignment','htf__h1_context_structure_alignment',
        'htf__h4_context_structure_alignment','htf__h1_ema20_alignment','htf__h4_ema20_alignment',
        'structure__lower_stage','structure__lower_recognition','structure__lower_trigger',
        'htf__ea_nearest_obstacle_tf','htf__ea_nearest_obstacle_source']
    # All names below are sourced as of ORDER; actual entry/fill/exit/MFE excluded.
    continuous=[]
    for tf in ['h1','h4']:
        continuous += ['htf__'+tf+'_'+s for s in ['atr14','atr14_to_atr50','ema20_minus50_atr',
            'ema20_slope3_atr','close_momentum3_atr','close_to_ema20_atr','body_signed',
            'entry_facing_wick_ratio','entry_risk_atr','directional_position24','range24_directional_edge_r',
            'range48_directional_edge_r','er12','age_hours']]
    continuous += ['htf__h1_native_er12','htf__h1_native_momentum3_signed','htf__h1_native_net12_signed',
        'htf__h1_native_obstacle_r','htf__h4_context_obstacle_r','htf__h1_native_prior_gap_fraction',
        'htf__h4_context_prior_gap_fraction','htf__ea_nearest_obstacle_r_planned']
    continuous += ['structure__'+s for s in ['wave1_span','wave1_duration_min','wave1_peak_confirmation_lag_min',
        'wave1_peak_known_to_order_min','wave1_span_growth_from_first_peak','wave1_revision',
        'wave1_extension_events','wave1_first_peak_to_final_peak_min','wave1_backtrack','wave1_normalized_m1_pivots',
        'preorigin_countertrend_agreement','preorigin_leg_median','wave1_over_preleg','wave1_outer_margin',
        'wave2_depth','wave2_age_min','wave2_age_over_wave1','wave2_extreme_to_order_min',
        'wave2_known_to_order_min','wave2_deepest_closed_ratio_recorded','lower_structure_known_to_order_min',
        'lower_last_pivot_to_order_min','lower_extreme_to_last_pivot_min','fib_touch_to_order_min',
        'candidate_to_order_min','previous_same_origin_candidates','previous_opposite_candidates',
        'previous_opposite_shared_anchor','previous_inside_wave1_break_candidates',
        'prior_same_direction_entry_distance_over_wave1','prior_same_direction_entry_age_min']]
    continuous += ['core__'+s for s in ['order_entry_progress','order_wave1_room_r','order_risk_over_wave1',
        'trigger_body_ratio','trigger_body_atr','order_spread_risk','m1_atr14','planned_risk_over_m1_atr14',
        'wave1_span_over_m1_atr14','pre15_range_over_atr','pre15_close_er','pre15_signed_momentum_atr',
        'pre60_range_over_atr','pre60_close_er','pre60_signed_momentum_atr',
        'planned_risk_over_pre60_range','wave1_over_pre60_range']]
    assert len(continuous)==len(set(continuous))
    assert all(c in f for c in flags+cats+continuous)
    blocked=['outcome','actual_','fill','exit','net_r','net_cash','max_favorable','partial']
    assert not any(any(s in c for s in blocked) for c in flags+cats+continuous)
    registry=[]
    for kind,columns in [('fixed_boolean',flags),('native_category',cats),('continuous_no_binning',continuous)]:
        for c in columns:
            registry.append(dict(feature=c,kind=kind,available_at='ORDER; inherited source causal audit',
                n_nonmissing=int(f[c].notna().sum()),n_unique=int(f[c].nunique()),
                source_definition='../../wave33_regime_diagnosis_20261027/'+c.split('__')[0]+'/definitions.'+('md' if c.startswith('structure__') else 'json')))
    pd.DataFrame(registry).to_csv(OUT/'feature_registry.csv',index=False,encoding='utf-8-sig')
    retained=['sample_id','run','setup_id','entry_month','direction','entry_day','net_r']+flags+cats+continuous
    f[retained].to_csv(OUT/'preorder_inputs_and_realized_label.csv',index=False,encoding='utf-8-sig')
    cells=[];members=[]
    for kind,cols in [('fixed_boolean',flags),('native_category',cats)]:
        for c in cols:
            states=['TRUE','FALSE','UNAVAILABLE'] if kind=='fixed_boolean' else sorted(f[c].dropna().astype(str).unique().tolist())+['UNAVAILABLE']
            for dimension,value,g in groups(f):
                for state in states:
                    mask=(g[c].isna() if state=='UNAVAILABLE' else g[c].eq(1 if state=='TRUE' else 0) if kind=='fixed_boolean' else g[c].astype(str).eq(state)&g[c].notna())
                    sub=g.loc[mask]
                    cells.append(dict(feature=c,kind=kind,state=state,dimension=dimension,value=value,**metrics(sub)))
                    if dimension=='ALL':
                        for sid in sub.sample_id:members.append(dict(feature=c,state=state,sample_id=sid))
    cells=pd.DataFrame(cells)
    assert len(cells[(cells.kind=='fixed_boolean')&(cells.dimension=='ALL')])==135
    cells.to_csv(OUT/'all_fixed_and_native_category_cells.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(members).to_csv(OUT/'all_cell_members.csv',index=False,encoding='utf-8-sig')
    # Same shared day resampling for all cells; these are marginal exploratory CIs.
    days=sorted(f.entry_day.unique());dayindex={d:i for i,d in enumerate(days)}
    rng=np.random.default_rng(SEED);dw=rng.multinomial(len(days),np.repeat(1/len(days),len(days)),size=BOOT)
    weights=dw[:,f.entry_day.map(dayindex).to_numpy()]
    bootrows=[]
    for row in cells.loc[cells.dimension.eq('ALL')].to_dict('records'):
        c=row['feature'];s=row['state'];kind=row['kind']
        mask=(f[c].isna() if s=='UNAVAILABLE' else f[c].eq(1 if s=='TRUE' else 0) if kind=='fixed_boolean' else f[c].astype(str).eq(s)&f[c].notna()).to_numpy()
        den=weights[:,mask].sum(axis=1);ok=den>0
        rr=weights[:,mask]@f.loc[mask,'net_r'].to_numpy()/np.where(ok,den,1)
        ww=weights[:,mask]@f.loc[mask,'net_r'].gt(0).to_numpy(float)/np.where(ok,den,1)
        out=dict(feature=c,state=s,n=int(mask.sum()),bootstrap_valid=int(ok.sum()))
        for label,values in [('mean_r',rr),('realized_win_rate',ww)]:
            out[label+'_dayboot95_low']=float(np.quantile(values[ok],.025)) if ok.any() else np.nan
            out[label+'_dayboot95_high']=float(np.quantile(values[ok],.975)) if ok.any() else np.nan
        bootrows.append(out)
    pd.DataFrame(bootrows).to_csv(OUT/'all_day_cluster_intervals.csv',index=False,encoding='utf-8-sig')
    distributions=[];contrasts=[]
    for c in continuous:
        for dimension,value,g in groups(f):
            x=pd.to_numeric(g[c],errors='coerce')
            for outcome,mask in [('WIN',g.net_r>0),('LOSS',g.net_r<0)]:
                xx=x.loc[mask].dropna()
                distributions.append(dict(feature=c,dimension=dimension,value=value,outcome=outcome,n=len(xx),
                    missing=int(mask.sum()-len(xx)),mean=xx.mean(),q10=xx.quantile(.1),q25=xx.quantile(.25),
                    median=xx.median(),q75=xx.quantile(.75),q90=xx.quantile(.9),minimum=xx.min(),maximum=xx.max()))
            valid=x.notna();xx=x[valid];yy=g.loc[valid,'net_r'].gt(0)
            nw=int(yy.sum());nl=int((~yy).sum())
            auc=(xx.rank(method='average')[yy].sum()-nw*(nw+1)/2)/(nw*nl) if nw and nl else np.nan
            contrasts.append(dict(feature=c,dimension=dimension,value=value,n_win=nw,n_loss=nl,
                win_median=xx[yy].median(),loss_median=xx[~yy].median(),
                win_larger_probability_ties_half=auc,rank_biserial=(2*auc-1)))
    pd.DataFrame(distributions).to_csv(OUT/'all_continuous_outcome_distributions.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(contrasts).to_csv(OUT/'all_continuous_rank_descriptions.csv',index=False,encoding='utf-8-sig')
    overlaps=[]
    for i,a in enumerate(flags):
        for b in flags[i+1:]:
            valid=f[a].notna()&f[b].notna();x=f.loc[valid,a].eq(1);y=f.loc[valid,b].eq(1)
            both=x&y;union=x|y
            overlaps.append(dict(feature_a=a,feature_b=b,n_valid=int(valid.sum()),both_true=int(both.sum()),
                a_only=int((x&~y).sum()),b_only=int((~x&y).sum()),neither=int((~x&~y).sum()),
                jaccard_true=float(both.sum()/union.sum()) if union.sum() else np.nan,
                identical_on_common=int(x.eq(y).all()),same_missing_pattern=bool(f[a].isna().equals(f[b].isna()))))
    pd.DataFrame(overlaps).to_csv(OUT/'all_fixed_flag_overlap.csv',index=False,encoding='utf-8-sig')
    # Preserve previous multiple-comparison outcome rather than testing a fresh family as if new.
    prev=pd.read_csv(paths[1]); prev=prev.loc[prev.flag.isin(flags)].copy()
    assert len(prev)==45 and prev.holm47_p.min()>.05
    prev.to_csv(OUT/'inherited_47family_net_r_calibration.csv',index=False,encoding='utf-8-sig')
    # Historical same-definition native categories only; do not pool exit versions.
    annualpaths=[SOURCE/'structure/annual_extension/features.csv',SOURCE/'structure/annual_h1_direction/features.csv']
    a=pd.read_csv(annualpaths[0]);b=pd.read_csv(annualpaths[1])
    old=a.merge(b[['setup_id','h1_logged_direction','h1_history_complete']],on='setup_id',validate='one_to_one')
    assert len(old)==353 and old.setup_id.is_unique and old.h1_history_complete.all()
    old['entry_month']=old.order_at.str[:7].str.replace('.','-',regex=False)
    old['entry_day']=old.order_at.str[:10].str.replace('.','-',regex=False)
    annual=[]
    for c in ['extended','h1_logged_direction']:
        for dim,val,g in groups(old,yearly=True):
            for state in sorted(old[c].astype(str).unique()):
                annual.append(dict(source_version='1.80',year=2020,feature=c,state=state,dimension=dim,value=val,
                    **metrics(g.loc[g[c].astype(str).eq(state)])))
    pd.DataFrame(annual).to_csv(OUT/'historical_2020_native_categories_separate.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame([dict(dimension=dim,value=val,**metrics(g)) for dim,val,g in groups(f)]).to_csv(OUT/'population_outcome_cells.csv',index=False,encoding='utf-8-sig')
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths+annualpaths}
    audit=dict(status='PASS',entries=100,wins=39,losses=61,net_r=float(f.net_r.sum()),entry_days=len(days),
        flags_preorder=45,categories=len(cats),continuous_whitelisted=len(continuous),
        excluded_postorder_flags=excluded,excluded_all_outcome_columns=True,
        fixed_cells=len(cells),continuous_distribution_rows=len(distributions),
        fixed_overlap_pairs=len(overlaps),historical_2020_separate_entries=353,
        bootstrap_draws=BOOT,seed=SEED,input_hashes=hashes,
        new_threshold_search=False,trained_model=False,ea_launched=False,
        label='net realized position R > 0 under v1.92 actual exit; NOT TP-first1R/2R probability',
        limits=['Previously examined sample/postselection; not clean discovery or OOS',
            'Wilson assumes Bernoulli independence; day bootstrap does not preserve long regimes',
            'Marginal intervals are not simultaneous; previous Holm47 controls only prior fixed R family',
            '2020 uses generated ticks and v1.80 exits; cannot be pooled or used as modern EA validation',
            'All100 nearest EA obstacles are M5, at/before W1 endpoint; resistance filter constant'])
    (OUT/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ['status','entries','wins','net_r','flags_preorder','categories','continuous_whitelisted','fixed_cells']},ensure_ascii=False))
    print(cells.loc[(cells.dimension=='ALL')&(cells.n>=15)].sort_values('realized_win_rate',ascending=False).head(18)[['feature','state','n','wins','realized_win_rate','win_wilson95_low','win_wilson95_high','mean_net_r']].to_string(index=False))

if __name__=='__main__':main()
