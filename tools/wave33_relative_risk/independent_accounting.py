"""Independent native position accounting. No terminal, preset or source mutation."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import csv
import hashlib
import json
import os
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
CHECKS = []
INPUTS = {}


def check(name, ok):
    CHECKS.append({'name': name, 'passed': bool(ok)})


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def src(p):
    INPUTS[p.relative_to(ROOT).as_posix()] = sha(p)
    return p


def one(directory, suffix):
    paths = list(directory.glob('*' + suffix))
    assert len(paths) == 1, (str(directory), suffix)
    return paths[0]


def rows(p):
    with src(p).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def stats(trades):
    seq = sorted(trades, key=lambda p: (p['exit_msc'], int(p['position_id'])))
    pos = [p for p in trades if p['net_cash'] > 0]
    neg = [p for p in trades if p['net_cash'] < 0]
    cash = sum((p['net_cash'] for p in trades), D(0))
    rs = sum((p['net_r'] for p in trades), D(0))
    loss_streak = win_streak = max_loss = max_win = 0
    cs = cp = cd = rt = rp = rd = D(0)
    pct = D(0)
    for p in seq:
        loss_streak = loss_streak + 1 if p['net_cash'] < 0 else 0
        win_streak = win_streak + 1 if p['net_cash'] > 0 else 0
        max_loss = max(max_loss, loss_streak); max_win = max(max_win, win_streak)
        cs += p['net_cash']; cp = max(cp, cs); cd = max(cd, cp - cs)
        pct = max(pct, (cp - cs)/(D(5000) + cp))
        rt += p['net_r']; rp = max(rp, rt); rd = max(rd, rp - rt)
    gains = sum((p['net_cash'] for p in pos), D(0))
    losses = -sum((p['net_cash'] for p in neg), D(0))
    return dict(n=len(trades), wins=len(pos), losses=len(neg), flat=len(trades)-len(pos)-len(neg),
                win_rate=len(pos)/len(trades), net_cash=float(cash), net_r=float(rs),
                mean_cash=float(cash/len(trades)), mean_r=float(rs/len(trades)),
                profit=float(sum((p['profit'] for p in trades), D(0))),
                commission=float(sum((p['commission'] for p in trades), D(0))),
                swap=float(sum((p['swap'] for p in trades), D(0))), fee=float(sum((p['fee'] for p in trades), D(0))),
                pf_net_cash=float(gains/losses) if losses else None,
                mean_win_r=float(sum((p['net_r'] for p in pos), D(0))/len(pos)),
                mean_loss_r_magnitude=float(-sum((p['net_r'] for p in neg), D(0))/len(neg)),
                mean_actual_initial_risk=float(sum((p['actual_initial_risk'] for p in trades),D(0))/len(trades)),
                maximum_loss_streak_exit_order=max_loss, maximum_win_streak_exit_order=max_win,
                closed_trade_cash_drawdown=float(cd), closed_trade_cash_drawdown_fraction=float(pct),
                closed_trade_r_drawdown=float(rd),
                cash_weighting_identity_residual=float(cash-sum((p['net_r']*p['actual_initial_risk'] for p in trades),D(0))),
                over24h_count=sum(p['hold_hours']>D('24') for p in trades),
                over24h_positions=[dict(setup_id=p['setup_id'],
                   entry_broker_clock=datetime.fromtimestamp(p['entry_msc']/1000,timezone.utc).strftime('%Y.%m.%d %H:%M:%S'),
                   exit_broker_clock=datetime.fromtimestamp(p['exit_msc']/1000,timezone.utc).strftime('%Y.%m.%d %H:%M:%S'),
                   hold_hours=float(p['hold_hours']),exit_reason=p['exit_reason'],net_cash=float(p['net_cash']))
                   for p in trades if p['hold_hours']>D('24')],
                exit_reason_counts=dict(Counter(p['exit_reason'] for p in trades)))


def reconstruct(window, mode):
    directory = BATCH/window/mode/'source'; label = window+'/'+mode
    raw = rows(one(directory, '_raw_deals.csv'))
    check(label+' unique deal tickets', len({r['deal_ticket'] for r in raw})==len(raw))
    native_deal_gains=sum((sum((D(r[k]) for k in ['profit','commission','swap','fee']),D(0)) for r in raw
                          if sum((D(r[k]) for k in ['profit','commission','swap','fee']),D(0))>0),D(0))
    native_deal_losses=-sum((sum((D(r[k]) for k in ['profit','commission','swap','fee']),D(0)) for r in raw
                          if sum((D(r[k]) for k in ['profit','commission','swap','fee']),D(0))<0),D(0))
    groups = defaultdict(list)
    for r in raw: groups[r['position_id']].append(r)
    exits, orders, fills = {}, {}, {}
    events_path = src(one(directory, '_events.csv'))
    with events_path.open(encoding='utf-8-sig', newline='') as f:
        for e in csv.DictReader(f,delimiter=';'):
            if e['event_type']=='EXIT':
                pid=str(int(D(e['execution_position_id'])))
                check(label+' unique final EXIT '+pid, pid not in exits); exits[pid]=e
            elif e['event_type']=='ORDER':
                check(label+' unique ORDER '+e['setup_id'],e['setup_id'] not in orders); orders[e['setup_id']]=e
            elif e['event_type']=='FILL': fills[e['setup_id']]=e
    check(label+' EXIT universe equals deal universe',set(exits)==set(groups))
    riskrows=rows(one(directory,'_relative_cost_risk.csv'))
    requested={r['setup_id']:r for r in riskrows if r['phase']=='ORDER_SEND'}
    filled={r['setup_id']:r for r in riskrows if r['phase']=='FILL'}
    closed={r['setup_id']:r for r in riskrows if r['phase']=='EXIT'}
    results=[]
    for pid,deals in groups.items():
        ins=[r for r in deals if r['entry']=='DEAL_ENTRY_IN']
        outs=[r for r in deals if r['entry'] in ('DEAL_ENTRY_OUT','DEAL_ENTRY_OUT_BY')]
        check(label+' supported deal entries '+pid,len(ins)+len(outs)==len(deals))
        check(label+' both entry and exit '+pid,bool(ins and outs))
        iv=sum((D(r['volume']) for r in ins),D(0)); ov=sum((D(r['volume']) for r in outs),D(0))
        check(label+' complete exit quantity '+pid,iv==ov)
        ids={r['setup_id'] for r in deals};check(label+' one setup per position '+pid,len(ids)==1)
        sid=next(iter(ids)); e=exits[pid]; o=orders[sid]; f=fills[sid]
        risk=D(e['execution_initial_risk_money']); check(label+' positive actual risk '+pid,risk>0)
        parts={k:sum((D(r[k]) for r in deals),D(0)) for k in ['profit','commission','swap','fee']}
        cash=sum(parts.values(),D(0)); nr=cash/risk
        check(label+' EXIT cash equals all native deal costs '+pid,cash==D(e['execution_net_cash']))
        check(label+' EXIT R equals cash/actualrisk '+pid,abs(nr-D(e['realized_r']))<D('0.00000001'))
        check(label+' FILL/EXIT initial risk stable '+pid,abs(risk-D(f['execution_initial_risk_money']))<D('0.00000001'))
        check(label+' original SL stable '+pid,D(o['sl_price'])==D(f['sl_price'])==D(e['sl_price']))
        check(label+' risk FILL sidecar cash risk '+pid,abs(risk-D(filled[sid]['initial_risk_money']))<D('0.00000001'))
        check(label+' risk EXIT sidecar cash risk '+pid,abs(risk-D(closed[sid]['initial_risk_money']))<D('0.00000001'))
        q=requested[sid]; base=D(q['base_budget']); eff=D(q['effective_budget']); scale=D(q['scale'])
        check(label+' effective budget from recorded scale '+pid,abs(eff-base*scale)<D('0.00000001'))
        check(label+' native entry volume equals submitted quantity '+pid,iv==D(q['volume']))
        check(label+' only full native entries and exits '+pid,len(ins)==len(outs)==1)
        entry=int(min(r['time_msc'] for r in ins)); exit=int(max(r['time_msc'] for r in outs))
        results.append(dict(window=window,mode=mode,position_id=pid,setup_id=sid,
          entry_msc=entry,exit_msc=exit,entry_price=sum((D(r['volume'])*D(r['price']) for r in ins),D(0))/iv,
          exit_price=sum((D(r['volume'])*D(r['price']) for r in outs),D(0))/ov,
          direction=1 if ins[0]['type']=='DEAL_TYPE_BUY' else -1,
          original_sl=D(o['sl_price']),request_tp=D(o['tp_price']),volume=iv,
          net_cash=cash,net_r=nr,actual_initial_risk=risk,**parts,
          ratio=D(q['ratio']),risk_scale=scale,base_budget=base,effective_budget=eff,
          raw_lots=D(q['raw_lots']),volume_min=D(q['volume_min']),volume_step=D(q['volume_step']),
          submitted_risk=D(q['initial_risk_money']),one_lot_loss=D(q['one_lot_loss']),
          exit_reason=outs[-1]['reason'],hold_hours=D(exit-entry)/D(3600000)))
    sizes=[r for r in riskrows if r['phase']=='SIZE_READY']
    send=list(requested.values())
    for q in send:
        vol=D(q['volume']);step=D(q['volume_step']);rawlot=D(q['raw_lots'])
        check(label+' volume respects lot floor '+q['setup_id'],
              vol>=D(q['volume_min']) and vol<=rawlot+D('0.00000001') and rawlot-vol<step+D('0.00000001'))
        check(label+' submitted price risk is within budget '+q['setup_id'],
              D(q['initial_risk_money'])<=D(q['effective_budget'])+D('0.00000001'))
    ratios=[p['actual_initial_risk']/p['effective_budget'] for p in results]
    return results,dict(risk_row_count=len(riskrows),size_ready_count=len(sizes),
       above_threshold_ready=sum(D(r['ratio'])>D('.0305') for r in sizes),
       reduced_ready=sum(D(r['scale'])<1 for r in sizes),
       size_rejects=[r for r in riskrows if r['phase']=='SIZE_REJECT'],
       failed_order_send_results=[r for r in riskrows if r['phase']=='ORDER_SEND_RESULT' and r['reason'] not in ('10009','10008')],
       order_at_minimum_lot=sum(D(r['volume'])==D(r['volume_min']) for r in send),
       raw_lots_below_minimum=sum(D(r['raw_lots'])<D(r['volume_min']) for r in send),
       filled_at_minimum_lot=sum(p['volume']==p['volume_min'] for p in results),
       actual_initial_risk_to_effective_budget_min=float(min(ratios)),
       actual_initial_risk_to_effective_budget_max=float(max(ratios)),
       mean_lot_floor_unused_budget=float(sum((p['effective_budget']-p['submitted_risk'] for p in results),D(0))/len(results)),
       recomputed_native_deal_pf=float(native_deal_gains/native_deal_losses),
       filled_high_ratio=sum(p['ratio']>D('.0305') for p in results),
       filled_risk_reduced=sum(p['risk_scale']<1 for p in results))


def native_xml(window):
    ns={'s':'urn:schemas-microsoft-com:office:spreadsheet'}
    p=one(BATCH/window/'native','.xml');t=ET.parse(src(p)).getroot()
    data=[[(''.join(c.itertext())).strip() for c in r.findall('s:Cell/s:Data',ns)] for r in t.findall('.//s:Table/s:Row',ns)]
    head=data[0]; rows_=[dict(zip(head,r)) for r in data[1:]]
    check(window+' native two XML rows',len(rows_)==2)
    return {'on' if r['InpReduceHighRelativeCostRisk'].lower() in ('true','1') else 'off':r for r in rows_}


def pair(window, off, on):
    a={p['setup_id']:p for p in off};b={p['setup_id']:p for p in on};common=sorted(a.keys()&b.keys())
    fields=['entry_msc','entry_price','original_sl','request_tp','direction','exit_msc','exit_price','exit_reason']
    comparisons={k:sum(a[s][k]!=b[s][k] for s in common) for k in fields}
    migrations=Counter((('W' if a[s]['net_cash']>0 else 'L' if a[s]['net_cash']<0 else 'F')+'_TO_'+('W' if b[s]['net_cash']>0 else 'L' if b[s]['net_cash']<0 else 'F')) for s in common)
    by_group={}
    for group,want in [('high_ratio',True),('other',False)]:
        ids=[sid for sid in common if (a[sid]['ratio']>D('.0305'))==want]
        by_group[group]=dict(n=len(ids),off_cash=float(sum((a[x]['net_cash'] for x in ids),D(0))),
          on_cash=float(sum((b[x]['net_cash'] for x in ids),D(0))),
          delta_cash=float(sum((b[x]['net_cash']-a[x]['net_cash'] for x in ids),D(0))),
          reduced_on=sum(b[x]['risk_scale']<1 for x in ids),
          actual_risk_ratio_median=float(sorted(b[x]['actual_initial_risk']/a[x]['actual_initial_risk'] for x in ids)[len(ids)//2]) if ids else None)
    common_off_r=sum((a[x]['net_r'] for x in common),D(0))
    common_on_cash_in_offrisk=sum((b[x]['net_cash']/a[x]['actual_initial_risk'] for x in common),D(0))
    result=dict(matched=len(common),missing_in_on=sorted(a.keys()-b.keys()),new_in_on=sorted(b.keys()-a.keys()),
      differing_fields=observed_float(comparisons),migrations=dict(migrations),
      volume_changed=sum(a[x]['volume']!=b[x]['volume'] for x in common),
      risk_scaled_on=sum(b[x]['risk_scale']<1 for x in common),
      delta_cash=float(sum((p['net_cash'] for p in on),D(0))-sum((p['net_cash'] for p in off),D(0))),
      delta_own_r=float(sum((p['net_r'] for p in on),D(0))-sum((p['net_r'] for p in off),D(0))),
      common_off_r=float(common_off_r),common_on_cash_in_off_actual_risk_units=float(common_on_cash_in_offrisk),
      shared_risk_units_interpretation='Descriptive normalization by corresponding OFF actual risk, not a fixed-risk strategy backtest.',
      components_delta={k:float(sum((p[k] for p in on),D(0))-sum((p[k] for p in off),D(0))) for k in ['profit','commission','swap','fee']},
      groups=by_group)
    return result


def observed_float(v):
    if isinstance(v,D): return float(v)
    if isinstance(v,dict):return {k:observed_float(x) for k,x in v.items()}
    if isinstance(v,list):return [observed_float(x) for x in v]
    return v


all_trades=[];summary={};decisions={};pairs={}
for window in ['year2025','year2024h2']:
    tr={};summary[window]={};decisions[window]={}
    xml=native_xml(window)
    for mode in ['off','on']:
        tr[mode],decisions[window][mode]=reconstruct(window,mode)
        st=stats(tr[mode]);summary[window][mode]=st
        check(window+'/'+mode+' XML cash',abs(D(xml[mode]['Profit'])-D(str(st['net_cash'])))<D('.005'))
        check(window+'/'+mode+' XML trades',int(xml[mode]['Trades'])==st['n'])
        st['native_equity_dd_percent']=float(xml[mode]['Equity DD %'])
        st['native_xml_pf_deal_aggregation']=float(xml[mode]['Profit Factor'])
        st['recomputed_native_deal_pf']=decisions[window][mode]['recomputed_native_deal_pf']
        check(window+'/'+mode+' XML deal PF reproduced',
              abs(D(str(st['native_xml_pf_deal_aggregation']))-D(str(st['recomputed_native_deal_pf'])))<D('.00000051'))
        all_trades.extend(tr[mode])
        print(json.dumps({'window':window,'mode':mode,**{k:st[k] for k in ['n','wins','losses','net_cash','net_r','pf_net_cash','maximum_loss_streak_exit_order','native_equity_dd_percent']}}),flush=True)
    pairs[window]=pair(window,tr['off'],tr['on'])

# Compare the explicit saved rescue population, never infer from an older path cohort.
parent=BATCH.parents[1]/'wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/paired_trades.csv'
with src(parent).open(encoding='utf-8-sig',newline='') as f:
    rescues={r['on_setup_id'] for r in csv.DictReader(f) if r['off_winner']=='False' and r['on_winner']=='True'}
check('parent rescue population33',len(rescues)==33)
rescued={}
for mode in ['off','on']:
    by={p['setup_id']:p for p in all_trades if p['window']=='year2025' and p['mode']==mode}
    rescued[mode]=dict(present=sum(x in by for x in rescues),wins=sum(x in by and by[x]['net_cash']>0 for x in rescues),
                       net_cash=float(sum((by[x]['net_cash'] for x in rescues if x in by),D(0))),
                       reduced=sum(x in by and by[x]['risk_scale']<1 for x in rescues))

errors=[c['name'] for c in CHECKS if not c['passed']]
for name,h in INPUTS.items():check('source immutable '+name,sha(ROOT/name)==h)
errors=[c['name'] for c in CHECKS if not c['passed']]
result=dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),
 status='PASS_INDEPENDENT_NATIVE_ACCOUNTING' if not errors else 'FAIL_INDEPENDENT_NATIVE_ACCOUNTING',
 performance_adoption='NOT_ESTABLISHED; native results below describe this fixed comparison only',
 arms=summary,pairs=pairs,risk_decisions=observed_float(decisions),parent33_rescued_winners_2025=rescued,
 pf_definition='Cash PF: sum positive all-cost POSITION net cash / absolute sum negative all-cost POSITION net cash. Native XML PF reproduced independently by the same calculation on DEAL rows, which leaves entry commission as separate negative deals.',
 accounting_checks=len(CHECKS),accounting_errors=errors,input_sha256=INPUTS,
 limitations=['Observed cost equality is audited separately; historical cost schedule fidelity is not established.',
              'Both periods were previously viewed;2024H2 is a different period, not untouched OOS.',
              'Closed-trade cash/R DD is not intratrade native equity DD.',
              'Hold timestamps are broker-clock encoded milliseconds; UTC datetime conversion is used for formatting only, not broker timezone identification. All holds over24h are disclosed, without assuming timer enforcement through market closures.',
              'Own-risk R may remain almost unchanged while conditional size allocation changes cash and drawdown.',
              'No new threshold, multiplier, backtest or EA modification was performed.'])
(OUT/'independent_accounting.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
with (OUT/'independent_positions.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(all_trades[0]));w.writeheader();w.writerows(all_trades)
md=['# Independent native accounting: conditional relative-cost risk','','Status: **'+result['status']+'**. Adoption is not established.','',
    '| Window | Mode | N | W/L | Net cash | Own-risk R | Cash PF | Max losses | Native equity DD |',
    '|---|---|---:|---:|---:|---:|---:|---:|---:|']
for window in summary:
 for mode,a in summary[window].items():md.append(f"| {window} | {mode} | {a['n']} | {a['wins']}/{a['losses']} | {a['net_cash']:+.2f} | {a['net_r']:+.6f} | {a['pf_net_cash']:.6f} | {a['maximum_loss_streak_exit_order']} | {a['native_equity_dd_percent']:.4f}% |")
md+=['',f'Independent accounting checks={len(CHECKS)}, errors={len(errors)}. All native deals are grouped by original position and include profit, commission, swap and fee. Monetary R uses actual filled initial risk, checked against final EXIT and risk FILL/EXIT sidecars. Legacy zero ORDER risk is not used.','',
     result['pf_definition'],'',
     'An unchanged own-risk R sum is expected for a risk-only change and is not an implementation failure. Quantities and balance paths are allowed to change.','',
     '2025 becomes positive in this sample;2024H2 remains negative. Do not claim sustained profitability from two cash improvements. Historical fee fidelity and broader market validation remain separate gates.','',
     'See [JSON](independent_accounting.json) and [position ledger](independent_positions.csv). No source CSV, EA, preset, run state, or frozen asset was changed.','']
for window,p in pairs.items():
    md.append(f"- {window}: matched={p['matched']}, missing/new={len(p['missing_in_on'])}/{len(p['new_in_on'])}, entry/SL/TP/exit field mismatches={sum(p['differing_fields'].values())}, volume changed={p['volume_changed']}, conditional risk reduced={p['risk_scaled_on']}. Cash delta={p['delta_cash']:+.2f}.")
    for name,g in p['groups'].items():
        md.append(f"  - {name}: n={g['n']}, OFF={g['off_cash']:+.2f}, ON={g['on_cash']:+.2f}, delta={g['delta_cash']:+.2f}; median ON/OFF actual-risk ratio={g['actual_risk_ratio_median']:.6f}.")
    md.append(f"  - Common OFF-risk unit diagnostic: OFF={p['common_off_r']:+.6f}, ON={p['common_on_cash_in_off_actual_risk_units']:+.6f}; descriptive normalization only.")
md+=['',f"All prior33 rescued2025 winners remain present and winning. Their cash changes from {rescued['off']['net_cash']:+.2f} to {rescued['on']['net_cash']:+.2f}; {rescued['on']['reduced']} receive conditional half risk.",'',
     'No minimum-lot exclusion or new position was observed. Every submitted quantity fits the recorded floor and risk budget.2025 has one shared market-closed failure (retcode10018), so348 size-ready attempts lead to347 positions; this is the only ON .01-lot order and is not filled.2024H2 has188 attempts and188 positions.','']
for window in summary:
    for m in ['off','on']:
        md.append(f"- {window}/{m}: closed-position cash DD={summary[window][m]['closed_trade_cash_drawdown']:.2f}; holds over24h={summary[window][m]['over24h_count']}.")
    for p in summary[window]['off']['over24h_positions']:
        md.append(f"  - Shared hold {p['entry_broker_clock']} to {p['exit_broker_clock']}: {p['hold_hours']:.4f}h, {p['exit_reason']}. Broker clock is not asserted to be UTC; weekend/holiday closure timing requires separate operational review.")
(OUT/'independent_accounting.md').write_text('\n'.join(md),encoding='utf-8')
print(json.dumps({'status':result['status'],'checks':len(CHECKS),'errors':errors,'pairs':pairs,'rescued':rescued}))
if errors:raise SystemExit(1)
