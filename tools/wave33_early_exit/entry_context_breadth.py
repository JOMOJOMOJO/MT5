"""Fixed-band, at-order Wave33 feature study on the original-position cohort."""
import csv
import json
import re
from collections import defaultdict

import numpy as np
import pandas as pd

from observe import batch, fmt, hash_file, root


OUT = root / 'reports/backtest/analysis/wave33_expectancy_20261128'
WINDOWS = ['year2024h2', 'year2025']
UNKNOWN = 'unavailable'
TIMEFRAMES = ['H1', 'H4']
MIN_SIDE = 30


def select(source, key, event_field, event_values, ids):
    with source[key].open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, delimiter=';')
        names = next(reader)
        event_idx, id_idx = names.index(event_field), names.index('setup_id')
        return [dict(zip(names, row)) for row in reader if row[event_idx] in event_values and row[id_idx] in ids]


def by_setup(rows):
    result = {r['setup_id']: r for r in rows}
    assert len(result) == len(rows)
    return result


def band(value, thresholds, names):
    if not np.isfinite(value):
        return UNKNOWN
    return names[np.searchsorted(thresholds, value + 1e-9, side='right')]


class ClosedBars:
    def __init__(self, source, minutes):
        bars = pd.read_csv(source, sep=';', usecols=['bar_time','known_at','high','low','close'])
        self.minutes = minutes
        self.time, self.known = (pd.to_datetime(bars[k], format=fmt).to_numpy(dtype='datetime64[s]').astype('int64')
                                 for k in ['bar_time','known_at'])
        self.high, self.low, self.close = (bars[k].to_numpy() for k in ['high','low','close'])
        assert np.all(np.diff(self.time) > 0) and np.all(np.diff(self.known) >= 0)

    def before(self, at, n, include_closed_at=False):
        upper = min(self.time.searchsorted(at - 60*self.minutes, side='right'),
                    self.known.searchsorted(at, side='right' if include_closed_at else 'left'))
        start = upper - n
        if start < 0 or np.any(np.diff(self.time[start:upper]) != self.minutes*60):
            return None
        if at - self.time[upper-1] - self.minutes*60 > self.minutes*60:
            return None
        return slice(start, upper)


def audit_h4_geometry(k, rows, cp, p, decision):
    by_kind={r['line_kind']:r for r in rows}
    base,parallel,state=(by_kind[name] for name in ['CHANNEL_BASE','CHANNEL_PARALLEL','CHANNEL_POSITION'])
    lo,hi=sorted([float(base['line_price']),float(parallel['line_price'])])
    assert hi>lo
    assert all(r['observed_at']==decision for r in [base,parallel,state])
    noted=re.match(r'low=([0-9.]+) high=([0-9.]+)',state['detail'])
    assert abs(float(noted[1])-lo)<1e-8 and abs(float(noted[2])-hi)<1e-8
    def place(price):
        return 'ABOVE_CHANNEL' if price>hi else 'BELOW_CHANNEL' if price<lo else 'INSIDE_CHANNEL'
    recorded=float(state['evaluated_price'])
    assert place(recorded)==state['state'] and base['point1_at'] and base['point2_at'] and parallel['third_at']
    quality=re.search(r'state=([^ |]+)',base['detail'])[1]
    geom_known=max(base['line_available_at'],parallel['line_available_at'])
    assert geom_known <= decision
    age=(pd.to_datetime(decision,format=fmt)-pd.to_datetime(geom_known,format=fmt)).total_seconds()/3600
    return dict(window=p.window,setup_id=k,side=p.direction,signal_at=decision,evaluated_signal_price=recorded,
                requested_price=float(cp['entry']),filled_price=p.entry_price,lower_edge=lo,upper_edge=hi,
                at_signal=state['state'],at_request=place(float(cp['entry'])),at_fill=place(p.entry_price),base_quality=quality,
                base_a_at=base['point1_at'],base_a_price=base['point1_price'],base_b_at=base['point2_at'],base_b_price=base['point2_price'],
                channel_c_at=parallel['third_at'],channel_c_price=parallel['third_price'],
                latest_geometry_known_at=geom_known,available_age_hours=age)


def group_window(window, geometry):
    folder = batch / window
    manifest = json.loads((folder/'source_manifest.json').read_text(encoding='utf-8'))
    names = ['events','context','chop','h1_efficiency','htf_structure','relative_cost_risk',
             'wave1_cap','lower_bars','upper_bars']
    files = {k: next((folder/'off/source').glob('*_'+k+'.csv')) for k in names}
    for source in files.values():
        assert hash_file(source) == manifest[source.relative_to(folder).as_posix()]
    pos = pd.read_csv(folder/'off_positions.csv')
    ids = set(pos.setup_id)
    sigs = by_setup(select(files,'events','event_type',{'SIGNAL'},ids))
    ctx = by_setup(select(files,'context','source_event',{'SIGNAL'},ids))
    chops = by_setup(select(files,'chop','source_event',{'SIGNAL'},ids))
    size = by_setup(select(files,'relative_cost_risk','phase',{'SIZE_READY'},ids))
    cap = by_setup(select(files,'wave1_cap','phase',{'ORDER_FREEZE'},ids))
    trend = by_setup(select(files,'h1_efficiency','setup_id',ids,ids))
    htf = defaultdict(list)
    for row in select(files,'htf_structure','event',{'SIGNAL_CHANNEL_CONTEXT','SIGNAL_LINE_CONTEXT'},ids):
        htf[row['setup_id'],row['source_tf']].append(row)
    assert all(set(d)==ids for d in [sigs,ctx,chops,size,cap,trend])
    one, five = ClosedBars(files['lower_bars'],1), ClosedBars(files['upper_bars'],5)
    for p in pos.itertuples():
        k = p.setup_id
        s, c, ch, sz, cp, er = (lut[k] for lut in [sigs,ctx,chops,size,cap,trend])
        decision=s['signal_known_at']
        assert s['event_at'] == decision == p.signal_known_at and decision <= p.entry_at
        assert all(v <= decision for v in [s['wave1_peak_known_at'],s['wave2_extreme_known_at'],c['evaluation_at'],
                   c['source_known_at'],ch['evaluation_at'],er['decision_at'],er['last_close'],*ch['path_known_at'].split('|')])
        assert decision <= sz['observed_at'] <= p.entry_at and decision <= cp['observed_at'] <= p.entry_at
        t = pd.to_datetime(decision,format=fmt)
        seconds=int(t.value//10**9)
        d=1 if p.direction=='LONG' else -1
        entry, sl, tp=(float(cp[n]) for n in ['entry','original_sl','selected_tp'])
        risk=abs(entry-sl)
        tp_r=d*(tp-entry)/risk
        assert risk>0 and 0 < tp_r <= 1.000001 and abs(tp-p.request_tp)<1e-7
        start, peak, w2=(pd.to_datetime(s[n],format=fmt) for n in ['wave1_start_time','wave1_peak_time','wave2_extreme_time'])
        wave_span=d*(float(s['wave1_peak_price'])-float(s['wave1_start_price']))
        assert wave_span>0
        rel_spread=float(sz['ratio'])
        backtrack=float(ch['backtrack_ratio']) if ch['status']!='UNAVAILABLE' else np.nan
        f=dict(side=p.direction,server_session=['00-07','08-15','16-23'][t.hour//8],weekday=t.day_name(),
               wave1_duration=band((peak-start).total_seconds()/60,[30,60],['lt30m','30-59m','ge60m']),
               wave1_revision='extended' if int(s['wave1_revision']) else 'initial',
               wave1_backtrack=band(backtrack,[.5,1],['lt0.5','0.5-1','ge1']),
               wave2_retrace=band(float(s['retracement_ratio']),[.5,.618],['lt50%','50-61.8%','ge61.8%']),
               wave2_to_entry=band((t-w2).total_seconds()/60,[5,15],['lt5m','5-14m','ge15m']),
               wave1_to_entry=band((t-peak).total_seconds()/60,[30,60],['lt30m','30-59m','ge60m']),
               lower_recognition=s['lower_recognition'], trigger_body_fraction=band(float(s['candle_body_ratio']),[.5,.75],['lt50%','50-75%','ge75%']),
               trigger_body_atr=band(float(s['candle_body_atr']),[.5,1],['lt0.5','0.5-1','ge1']),
               prior_peak_band=UNKNOWN if c['status']=='UNAVAILABLE' else ('near' if int(c['wave1_near_band']) else 'away'),
               h1_swing_direction=s['h1_direction'], tp_apex_cap='applied' if cp['applied']=='true' else 'original_1R',
               tp_room=band(tp_r,[.5,.75,.999999],['lt0.50R','0.50-0.75R','0.75-1R','full_1R']),
               relative_spread='half_budget' if rel_spread>float(sz['threshold']) else 'full_budget',
               m1_range_fast_slow=UNKNOWN,m5_momentum=UNKNOWN,prewave_2h_extreme=UNKNOWN,
               h1_er=UNKNOWN,h1_close_direction=UNKNOWN)
        if float(s['nearest_obstacle_price'])>0:
            assert s['nearest_obstacle_known_at']<=decision
            obs=d*(float(s['nearest_obstacle_price'])-entry)/risk
            f['m5_m15_obstacle']='before_tp' if 0<obs<=tp_r else 'outside_path'
        else:
            f['m5_m15_obstacle']=UNKNOWN
        if er['valid']=='true':
            closes=np.array(er['closes'].split('|'),dtype=float)
            er_val=abs(closes[-1]-closes[0])/np.abs(np.diff(closes)).sum()
            assert len(closes)==13 and abs(er_val-float(er['er']))<1e-9
            f['h1_er']=band(er_val,[.25,.5],['lt0.25','0.25-0.5','ge0.5'])
            f['h1_close_direction']='aligned' if d*(closes[-1]-closes[0])>0 else 'flat_or_counter'
        sample=one.before(seconds,60)
        if sample:
            ranges=one.high[sample]-one.low[sample]
            if ranges.mean()>0:
                f['m1_range_fast_slow']=band(ranges[-10:].mean()/ranges.mean(),[.8,1.2],['quiet','normal','expanded'])
        sample=five.before(seconds,7)
        if sample:
            cl=five.close[sample]
            f['m5_momentum']='aligned' if d*(cl[-1]-cl[0])>0 else 'flat_or_counter'
        # The 24 M5 candles end before Wave 1's origin candle opens.
        sample=five.before(int(start.value//10**9),24,include_closed_at=True)
        if sample:
            prior=five.high[sample].max() if d==1 else five.low[sample].min()
            excess=d*(float(s['wave1_peak_price'])-prior)/wave_span
            f['prewave_2h_extreme']=band(excess,[-.1,.1],['inside_by_10%','near_prior_edge','exceeded_by_10%'])
        for tf in TIMEFRAMES:
            lines=htf[k,'PERIOD_'+tf]
            for v in lines:
                assert all(v[h] <= decision for h in ['line_available_at','observed_at','point1_known_at','point2_known_at','third_known_at'])
            channel=[v for v in lines if v['event']=='SIGNAL_CHANNEL_CONTEXT' and v['state'] in ['INSIDE_CHANNEL','ABOVE_CHANNEL','BELOW_CHANNEL']]
            chstate=UNKNOWN
            if channel:
                assert len(channel)==1
                state=channel[0]['state']
                chstate='inside' if state=='INSIDE_CHANNEL' else ('beyond_in_trade_direction' if (state=='ABOVE_CHANNEL')==(d==1) else 'outside_against_trade')
                if tf=='H4':
                    geometry.append(audit_h4_geometry(k,lines,cp,p,decision))
            f[tf.lower()+'_channel']=chstate
            for label,kinds in [('horizontal',{'HORIZONTAL_HIGH','HORIZONTAL_LOW'}),('trend',{'TREND_HIGH','TREND_LOW'}),
                                ('channel_edge',{'CHANNEL_BASE','CHANNEL_PARALLEL'})]:
                prices=[float(v['line_price']) for v in lines if v['line_kind'] in kinds and v['state'] in ['ABOVE','BELOW','AT_LINE'] and float(v['line_price'])>0]
                # Classify a missing second line as unknown unless the available line already establishes the event.
                on_path=any(0<d*(q-entry)<=d*(tp-entry)+1e-9 for q in prices)
                f[tf.lower()+'_'+label+'_before_tp']='yes' if on_path else ('no' if len(prices)>=2 else UNKNOWN)
        yield dict(window=window,setup_id=k,entry_at=p.entry_at,week=t.to_period('W-SUN').start_time.date().isoformat(),
                   net_r=p.net_r,net_cash=p.net_cash,**f)


def scores(g):
    r=g.net_r.to_numpy(); cash=g.net_cash.to_numpy()
    features=g.columns[6:]; n=len(r)
    categories=[(f,v) for f in features for v in sorted(g[f].unique())]
    membership=np.array([g[f].eq(v) for f,v in categories],dtype=float).T
    count=membership.sum(axis=0)
    # Cluster influence of within-category mean minus the entire complementary cohort.
    valid=(count>=MIN_SIDE)&(n-count>=MIN_SIDE)&np.array([v!=UNKNOWN for _,v in categories])
    weeks,week_id=np.unique(g.week,return_inverse=True)
    mean_in=(r@membership)/count
    mean_out=np.divide((r@(1-membership)),n-count,out=np.zeros(len(count)),where=n!=count)
    influence=membership*(r[:,None]-mean_in)/count
    influence-=np.divide((1-membership)*(r[:,None]-mean_out),n-count,out=np.zeros_like(influence),where=n!=count)
    week_score=np.zeros((len(weeks),len(count)))
    np.add.at(week_score,week_id,influence)
    se=np.sqrt((week_score**2).sum(axis=0)*len(weeks)/(len(weeks)-1))
    rng=np.random.default_rng(20261128)
    signs=rng.choice([-1.,1.],size=(10000,len(weeks)))
    valid &= se>0
    joint=np.max(np.abs(signs@week_score[:,valid]/se[valid]),axis=1)
    for i,(name,value) in enumerate(categories):
        mask=membership[:,i].astype(bool)
        a=r[mask]; p=cash[mask]
        wins=a[a>0]; losses=a[a<0]
        payoff=wins.mean()/-losses.mean() if len(wins) and len(losses) else np.nan
        diff=mean_in[i]-mean_out[i]
        corrected=(1+np.sum(joint>=abs(diff)/se[i]))/(1+len(joint)) if valid[i] else np.nan
        yield dict(window=g.window.iloc[0],feature=name,group=value,n=len(a),population=n,old_wins=len(wins),
                   old_losses=len(losses),win_rate=len(wins)/len(a),avg_winner_r=wins.mean() if len(wins) else np.nan,
                   abs_avg_loser_r=-losses.mean() if len(losses) else np.nan,break_even_rate=1/(1+payoff),
                   mean_net_r=a.mean(),total_net_r=a.sum(),net_cash=p.sum(),cash_pf=p[p>0].sum()/-p[p<0].sum() if (p<0).any() else np.nan,
                   delta_sum_r_if_skip=-a.sum(),delta_cash_if_skip=-p.sum(),mean_contrast_r=diff if count[i]<n else np.nan,
                   eligible=valid[i],family_tests=int(valid.sum()),family_adjusted_p=corrected,cluster_se=se[i])


def h4_checks(trades):
    """Attribution for the exploratory channel observation, never used to select an order."""
    for window,g in trades.groupby('window'):
        quarter=pd.PeriodIndex(pd.to_datetime(g.entry_at,format=fmt),freq='Q').astype(str)
        sample=g.assign(quarter=quarter,all_trades='all',channel_observation=np.where(
            g.h4_channel.eq('outside_against_trade'),'return_toward_channel','other'))
        for by in ['all_trades','side','tp_apex_cap','relative_spread','quarter','h4_channel_edge_before_tp']:
            for (label,observation),a in sample.groupby([by,'channel_observation']):
                # Weeks with zero subgroup trades carry zero weight for trade expectancy.
                weeks=a.groupby('week').net_r.agg(['size','sum'])
                rng=np.random.default_rng(20261128)
                weights=rng.multinomial(len(weeks),np.repeat(1/len(weeks),len(weeks)),size=10000)
                low,high=np.quantile((weights@weeks['sum'].to_numpy())/(weights@weeks['size'].to_numpy()),[.025,.975])
                yield dict(window=window,split=by,group=label,channel_observation=observation,n=len(a),weeks=len(weeks),
                           wins=int((a.net_r>0).sum()),win_rate=(a.net_r>0).mean(),mean_net_r=a.net_r.mean(),sum_net_r=a.net_r.sum(),
                           net_cash=a.net_cash.sum(),week_ci_low=low,week_ci_high=high)


def h4_standardized(trades):
    # Fixed-composition descriptive difference. Cells are defined only by variables observed at order time.
    for window,g in trades.groupby('window'):
        g=g.copy()
        for comparison in ['all_other','inside_only']:
            base=g if comparison=='all_other' else g[g.h4_channel.isin(['inside','outside_against_trade'])]
            for adjustments in [['side'],['tp_apex_cap'],['relative_spread'],['side','tp_apex_cap','relative_spread']]:
                cells=[]
                for labels,cell in base.groupby(adjustments):
                    treatment=cell.h4_channel.eq('outside_against_trade')
                    if treatment.any() and (~treatment).any():
                        cells.append((cell,treatment))
                supported=sum(int(t.sum()) for _,t in cells)
                t_original=base.h4_channel.eq('outside_against_trade').sum()
                delta=0
                influence=pd.Series(0.,index=base.index)
                for cell,t in cells:
                    a=cell[t].net_r; b=cell[~t].net_r
                    weight=len(a)/supported
                    delta+=weight*(a.mean()-b.mean())
                    influence.loc[a.index]=weight*(a-a.mean())/len(a)
                    influence.loc[b.index]=-weight*(b-b.mean())/len(b)
                by_week=influence.groupby(base.week).sum()
                se=np.sqrt((by_week**2).sum()*len(by_week)/(len(by_week)-1))
                yield dict(window=window,comparison=comparison,composition='|'.join(adjustments),supported_cells=len(cells),
                           outside_n=int(t_original),supported_outside_n=supported,standardized_mean_contrast_r=delta,
                           fixed_mix_ci95_low=delta-1.96*se,fixed_mix_ci95_high=delta+1.96*se)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    geometry=[]
    trades=pd.DataFrame([row for window in WINDOWS for row in group_window(window,geometry)])
    assert len(trades)==535 and not trades.duplicated(['window','setup_id']).any()
    trades.to_csv(OUT/'entry_positions.csv',index=False)
    audit=pd.DataFrame(geometry)
    assert len(audit)==535
    audit.to_csv(OUT/'entry_h4_geometry.csv',index=False)
    per=pd.DataFrame([s for _,g in trades.groupby('window') for s in scores(g)])
    per.to_csv(OUT/'entry_groups.csv',index=False)
    train=per[(per.window=='year2024h2') & per.eligible].sort_values(['delta_sum_r_if_skip','feature','group'],ascending=[False,True,True])
    top=train.iloc[0]
    picked=per[(per.feature==top.feature)&(per.group==top.group)]
    picked.to_csv(OUT/'entry_chronological_pick.csv',index=False)
    pd.DataFrame(h4_checks(trades)).to_csv(OUT/'entry_h4_attribution.csv',index=False)
    pd.DataFrame(h4_standardized(trades)).to_csv(OUT/'entry_h4_standardized.csv',index=False)
    for window in WINDOWS:
        print(window,'groups',len(per[per.window==window]),'eligible',len(per[(per.window==window)&per.eligible]),
              'significant',len(per[(per.window==window)&(per.family_adjusted_p<=.05)]))
    print(picked[['window','feature','group','n','mean_net_r','win_rate','delta_sum_r_if_skip','delta_cash_if_skip','family_adjusted_p']].to_string(index=False))


if __name__=='__main__':
    main()
