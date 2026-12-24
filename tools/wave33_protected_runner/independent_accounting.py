"""Independent full native position accounting; no MT5 execution or policy edit."""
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
BATCH = ROOT / 'reports/optimization/wave33_protected_runner_2024h2_2025/20261106_162903_UTC_a62f58f7'
PARENT = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
STATE = json.loads((BATCH / 'status.json').read_text(encoding='utf-8-sig'))
COMMON = Path(STATE['common_files'])
CHECKS, INPUTS, REPAIRS = [], {}, []


def check(name, passed):
    CHECKS.append({'check': name, 'passed': bool(passed)})


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def source(path):
    INPUTS[str(path)] = sha(path)
    return path


def rows(path):
    with source(path).open(encoding='utf-8-sig', newline='') as stream:
        data = list(csv.DictReader(stream, delimiter=';'))
    check('rectangular CSV:' + path.name, all(None not in r and all(v is not None for v in r.values()) for r in data))
    return data


def config(path):
    with source(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, delimiter=';'); check('config header:' + path.name, next(reader) == ['parameter', 'value'])
        values = {}
        for number, r in enumerate(reader, 2):
            check('config parameter unique:' + path.name + ':' + str(number), r[0] not in values)
            if len(r) != 2:
                REPAIRS.append({'file': str(path), 'line': number, 'original_fields': len(r), 'repair': 'config value rejoins delimiter; source unchanged'})
            values[r[0]] = ';'.join(r[1:])
    return values


def one(directory, suffix):
    found = list(directory.glob('*' + suffix))
    assert len(found) == 1, (str(directory), suffix)
    return found[0]


def directory(window, mode):
    archived = BATCH / window / mode / 'source'
    if archived.is_dir():
        return archived, ''
    job = next(j for j in STATE['jobs'] if j['id'] == window)
    configs = list(COMMON.glob(job['tag'] + '*_config.csv'))
    selected = [p for p in configs if (config(p)['protect_and_run'] in ['true', '1']) == (mode == 'on')]
    assert len(selected) == 1
    return COMMON, selected[0].name.removesuffix('_config.csv')


def file_of(base, tag, suffix):
    return base / (tag + '_' + suffix + '.csv') if tag else one(base, '_' + suffix + '.csv')


def key(e):
    fields = ['direction', 'upper_break_confirmed_at', 'wave1_start_time', 'wave1_start_price',
              'wave1_peak_time', 'wave1_peak_price', 'wave1_revision', 'signal_at', 'signal_known_at']
    return hashlib.sha256('|'.join(e[k] for k in fields).encode()).hexdigest()[:24]


def native_fingerprint(payload):
    """W33Hash independent reproduction for the ASCII native-cost payload."""
    assert payload.isascii()
    a, b = 2166136261, 2246822519
    for forward, reverse in zip(payload, reversed(payload)):
        a = ((a ^ ord(forward)) * 16777619) & 0xffffffff
        b = ((b ^ ord(reverse)) * 3266489917) & 0xffffffff
    return f'{a:08X}{b:08X}'


def reconstruct(window, mode):
    base, tag = directory(window, mode); label = window + '/' + mode
    raw = rows(file_of(base, tag, 'raw_deals'))
    check(label + ' unique deals', len(raw) == len({r['deal_ticket'] for r in raw}))
    groups = defaultdict(list)
    for r in raw:
        groups[r['position_id']].append(r)
    orders, fills, exits, signals = {}, {}, {}, {}
    with source(file_of(base, tag, 'events')).open(encoding='utf-8-sig', newline='') as stream:
        for e in csv.DictReader(stream, delimiter=';'):
            if e['event_type'] == 'SIGNAL':
                check(label + ' unique signal:' + e['setup_id'], e['setup_id'] not in signals); signals[e['setup_id']] = e
            elif e['event_type'] == 'ORDER':
                check(label + ' unique order:' + e['setup_id'], e['setup_id'] not in orders); orders[e['setup_id']] = e
            elif e['event_type'] == 'FILL':
                fills[e['setup_id']] = e
            elif e['event_type'] == 'EXIT':
                pid = str(int(D(e['execution_position_id']))); check(label + ' unique final exit:' + pid, pid not in exits); exits[pid] = e
    check(label + ' exit/deal universe', set(exits) == set(groups))
    risk = rows(file_of(base, tag, 'relative_cost_risk'))
    requested = {r['setup_id']: r for r in risk if r['phase'] == 'ORDER_SEND'}
    filled = {r['setup_id']: r for r in risk if r['phase'] == 'FILL'}
    closed = {r['setup_id']: r for r in risk if r['phase'] == 'EXIT'}
    policy = rows(file_of(base, tag, 'protected_runner'))
    events_by = defaultdict(list)
    for r in policy:
        events_by[r['setup_id']].append(r)
    final = rows(file_of(base, tag, 'protected_runner_end'))
    check(label + ' one end snapshot', len(final) == 1)
    for field in ['owned_open_positions', 'owned_open_volume', 'unsettled_entry_records',
                  'pending_sl_records', 'pending_close_records', 'tester_forced_exit_deals', 'censored_records']:
        check(label + ' completed end snapshot:' + field, D(final[0][field]) == 0)
    if mode == 'on':
        check(label + ' every observed broker TP zero', bool(policy) and all(D(r['broker_tp']) == 0 for r in policy))
    cfg = config(one(base, '_config.csv') if not tag else base/(tag+'_config.csv'))
    contract = rows(file_of(base, tag, 'cost_contract'))
    payload, fingerprint = cfg['cost_contract_initial_payload'], cfg['cost_contract_initial_fingerprint']
    check(label + ' recomputed contract fingerprint', native_fingerprint(payload) == fingerprint)
    check(label + ' every cost observation stable', bool(contract) and all(
        r['payload'] == payload and r['fingerprint'] == fingerprint and r['initial_fingerprint'] == fingerprint
        and r['status'] == 'MATCH' and r['sticky_drift'] == 'false' for r in contract))
    result = []
    for pid, deals in groups.items():
        ins = [r for r in deals if r['entry'] == 'DEAL_ENTRY_IN']
        outs = [r for r in deals if r['entry'] in ['DEAL_ENTRY_OUT', 'DEAL_ENTRY_OUT_BY']]
        check(label + ' supported entries:' + pid, len(ins) + len(outs) == len(deals))
        check(label + ' actual IN and OUT:' + pid, bool(ins and outs))
        if not ins or not outs or pid not in exits:
            continue
        iv, ov = [sum((D(r['volume']) for r in a), D(0)) for a in [ins, outs]]
        check(label + ' quantity conserved:' + pid, iv == ov)
        sids = {r['setup_id'] for r in deals}; check(label + ' one setup:' + pid, len(sids) == 1)
        sid = next(iter(sids)); e, f, o, sig = exits[pid], fills[sid], orders[sid], signals[sid]
        actual_risk = D(e['execution_initial_risk_money'])
        check(label + ' risk positive:' + pid, actual_risk > 0)
        parts = {k: sum((D(r[k]) for r in deals), D(0)) for k in ['profit', 'commission', 'swap', 'fee']}
        cash = sum(parts.values(), D(0)); nr = cash / actual_risk
        check(label + ' final cash:' + pid, cash == D(e['execution_net_cash']))
        check(label + ' final R:' + pid, abs(nr - D(e['realized_r'])) < D('1e-8'))
        check(label + ' filled risk immutable:' + pid, abs(actual_risk - D(f['execution_initial_risk_money'])) < D('1e-8'))
        check(label + ' risk FILL source:' + pid, abs(actual_risk - D(filled[sid]['initial_risk_money'])) < D('1e-8'))
        check(label + ' risk EXIT source:' + pid, abs(actual_risk - D(closed[sid]['initial_risk_money'])) < D('1e-8'))
        for q in [filled[sid], closed[sid]]:
            check(label + ' originalSL anchor:' + pid, D(q['original_sl']) == D(o['sl_price']))
        if mode == 'off':
            check(label + ' OFF original SL unchanged:' + pid, D(o['sl_price']) == D(f['sl_price']) == D(e['sl_price']))
        request = requested[sid]
        check(label + ' requested entry volume:' + pid, iv == D(request['volume']))
        check(label + ' request effective budget:' + pid, abs(D(request['effective_budget']) - D(request['base_budget']) * D(request['scale'])) < D('1e-8'))
        entry_price = sum((D(r['volume']) * D(r['price']) for r in ins), D(0)) / iv
        exit_price = sum((D(r['volume']) * D(r['price']) for r in outs), D(0)) / ov
        direction = 1 if ins[0]['type'] == 'DEAL_TYPE_BUY' else -1
        entry_msc, exit_msc = min(int(r['time_msc']) for r in ins), max(int(r['time_msc']) for r in outs)
        ar = events_by[sid]
        fill_policy = [r for r in ar if r['event'] == 'FILL']
        if mode == 'on':
            check(label + ' broker initial TP observed:' + pid, bool(fill_policy))
            check(label + ' broker initial TP zero:' + pid, all(D(r['broker_tp']) == 0 for r in fill_policy))
        observed_initial_tp = D(fill_policy[0]['broker_tp']) if fill_policy else D(f['tp_price'])
        armed = any(r['armed'] in ['1', 'true'] for r in ar)
        forced = any(r['forced_test_end_deal'] in ['1', 'true'] for r in ar) or 'CENSORED' in e['exit_reason']
        check(label + ' cash identity:' + pid, abs(cash - nr * actual_risk) < D('1e-12'))
        result.append(dict(window=window, mode=mode, position_id=pid, setup_id=sid, candidate_key=key(sig),
            entry_msc=entry_msc, exit_msc=exit_msc, direction=direction, entry_price=entry_price, exit_price=exit_price,
            original_sl=D(o['sl_price']), planned_tp=D(o['tp_price']), broker_initial_tp=observed_initial_tp,
            broker_initial_tp_evidence='protected FILL broker observation' if fill_policy else 'legacy OFF FILL TP',
            final_recorded_sl=D(e['sl_price']), last_confirmed_sl=D(ar[-1]['confirmed_sl']) if ar else D(e['sl_price']),
            volume=iv, actual_initial_risk=actual_risk, net_cash=cash, net_r=nr, **parts,
            price_exit_r=direction * (exit_price - entry_price) / (direction * (entry_price - D(o['sl_price']))),
            exit_reason=e['exit_reason'], native_exit_reason=outs[-1]['reason'], hold_hours=D(exit_msc-entry_msc)/D(3600000),
            ratio=D(request['ratio']), risk_scale=D(request['scale']), armed=armed,
            maximum_stage=max([int(r['stage']) for r in ar] or [-1]), forced_test_end=forced,
            peak_price_r=max([D(r['peak_r']) for r in ar] or [D(0)]),
            price_zero_net_loss=abs(parts['profit']) < D('.005') and cash < 0,
            price_nonnegative_net_loss=parts['profit'] >= 0 and cash < 0,
            exit_price_equals_entry_net_loss=abs(exit_price-entry_price) < D('.005') and cash < 0,
            entry_deals=len(ins), exit_deals=len(outs), signal_at=sig['signal_at']))
    check(label + ' unique candidate keys', len(result) == len({p['candidate_key'] for p in result}))
    return result, raw, cfg, final[0]


def stats(trades, raw):
    wins = [p for p in trades if p['net_cash'] > 0]; losses = [p for p in trades if p['net_cash'] < 0]
    cash = sum((p['net_cash'] for p in trades), D(0)); nr = sum((p['net_r'] for p in trades), D(0))
    wp = sum((p['net_cash'] for p in wins), D(0)); lp = -sum((p['net_cash'] for p in losses), D(0))
    ws = ls = maxw = maxl = 0; balance = peak = dd = D(0); rbalance = rpeak = rdd = D(0)
    for p in sorted(trades, key=lambda a: (a['exit_msc'], int(a['position_id']))):
        ws = ws + 1 if p['net_cash'] > 0 else 0; ls = ls + 1 if p['net_cash'] < 0 else 0
        maxw, maxl = max(maxw, ws), max(maxl, ls)
        balance += p['net_cash']; peak = max(peak, balance); dd = max(dd, peak - balance)
        rbalance += p['net_r']; rpeak = max(rpeak, rbalance); rdd = max(rdd, rpeak-rbalance)
    deal_net = [sum((D(r[k]) for k in ['profit','commission','swap','fee']),D(0)) for r in raw]
    dg, dl = sum((v for v in deal_net if v>0),D(0)), -sum((v for v in deal_net if v<0),D(0))
    return dict(n=len(trades), wins=len(wins), losses=len(losses), flat=len(trades)-len(wins)-len(losses),
        win_rate=len(wins)/len(trades), net_cash=float(cash), net_r=float(nr), pf_net_cash=float(wp/lp),
        pf_native_deal_aggregation=float(dg/dl), mean_cash=float(cash/len(trades)), mean_r=float(nr/len(trades)),
        mean_win_r=float(sum((p['net_r'] for p in wins),D(0))/len(wins)),
        mean_loss_magnitude_r=float(-sum((p['net_r'] for p in losses),D(0))/len(losses)),
        maximum_win_streak=maxw, maximum_loss_streak=maxl, closed_cash_dd=float(dd), closed_r_dd=float(rdd),
        components={k:float(sum((p[k] for p in trades),D(0))) for k in ['profit','commission','swap','fee']},
        forced_test_end_positions=sum(p['forced_test_end'] for p in trades), over24h=sum(p['hold_hours']>24 for p in trades),
        armed_positions=sum(p['armed'] for p in trades), gross_price_zero_net_loss=sum(p['price_zero_net_loss'] for p in trades),
        gross_price_nonnegative_net_loss=sum(p['price_nonnegative_net_loss'] for p in trades),
        exit_price_equals_entry_net_loss=sum(p['exit_price_equals_entry_net_loss'] for p in trades),
        armed_net_losers=sum(p['armed'] and p['net_cash']<0 for p in trades),
        armed_negative_price_net_losers=sum(p['armed'] and p['profit']<0 and p['net_cash']<0 for p in trades),
        gross_zero_net_loser_cash=float(sum((p['net_cash'] for p in trades if p['price_zero_net_loss']),D(0))),
        gross_nonnegative_net_loser_cash=float(sum((p['net_cash'] for p in trades if p['price_nonnegative_net_loss']),D(0))),
        armed_net_loser_cash=float(sum((p['net_cash'] for p in trades if p['armed'] and p['net_cash']<0),D(0))),
        largest_loss_cash=float(min(p['net_cash'] for p in trades)),
        largest_loss_r=float(min(p['net_r'] for p in trades)),
        more_than_one_fill_positions=sum(p['entry_deals']>1 or p['exit_deals']>1 for p in trades),
        tail_positions=[{k:float(p[k]) if isinstance(p[k],D) else p[k] for k in
                        ['setup_id','entry_msc','exit_msc','entry_price','exit_price','original_sl','final_recorded_sl',
                         'last_confirmed_sl','volume','net_cash','net_r','profit','commission','swap','fee','hold_hours','armed','maximum_stage','exit_reason']}
                        for p in trades if p['net_r'] < D('-1.5') or p['hold_hours'] > 24],
        maximum_stage=max(p['maximum_stage'] for p in trades), exit_reasons=dict(Counter(p['exit_reason'] for p in trades)))


def native_xml(window):
    directory_ = BATCH/window/'native'
    if directory_.is_dir():
        path = one(directory_, '.xml')
    else:
        job = next(j for j in STATE['jobs'] if j['id']==window); path=Path(job['runtime'])/(job['tag']+'.xml')
    ns={'s':'urn:schemas-microsoft-com:office:spreadsheet'}
    root=ET.parse(source(path)).getroot()
    data=[[(''.join(c.itertext())).strip() for c in row.findall('s:Cell/s:Data',ns)] for row in root.findall('.//s:Table/s:Row',ns)]
    records=[dict(zip(data[0],r)) for r in data[1:]]
    check(window+' two XML passes',len(records)==2)
    return {'on' if r['InpProtectAndRun'].lower() in ['true','1'] else 'off':r for r in records}


def pair(off,on):
    a,b={p['candidate_key']:p for p in off},{p['candidate_key']:p for p in on}; shared=sorted(a.keys()&b.keys())
    removed,added=sorted(a.keys()-b.keys()),sorted(b.keys()-a.keys())
    rows_=[]
    for k in shared:
        before,after=a[k],b[k]
        migration=('W' if before['net_cash']>0 else 'L' if before['net_cash']<0 else 'F')+'_TO_'+('W' if after['net_cash']>0 else 'L' if after['net_cash']<0 else 'F')
        identical=all(before[f]==after[f] for f in ['entry_msc','entry_price','original_sl','direction'])
        rows_.append({'category':migration,'key':k,'delta_cash':after['net_cash']-before['net_cash'],'delta_r':after['net_r']-before['net_r'],
                      'same_entry':identical,'on_gross_zero_net_loss':after['price_zero_net_loss'],'on_gross_nonnegative_net_loss':after['price_nonnegative_net_loss']})
    for k in removed:rows_.append({'category':'REMOVED_OFF_POSITION','key':k,'delta_cash':-a[k]['net_cash'],'delta_r':-a[k]['net_r']})
    for k in added:rows_.append({'category':'ADDED_ON_POSITION','key':k,'delta_cash':b[k]['net_cash'],'delta_r':b[k]['net_r']})
    attribution=[]
    for category in sorted({r['category'] for r in rows_}):
        rr=[r for r in rows_ if r['category']==category]
        attribution.append({'category':category,'n':len(rr),'delta_cash':float(sum((r['delta_cash'] for r in rr),D(0))),
                            'delta_own_r':float(sum((r['delta_r'] for r in rr),D(0))),
                            'on_gross_zero_net_loss':sum(r.get('on_gross_zero_net_loss',False) for r in rr),
                            'on_gross_nonnegative_net_loss':sum(r.get('on_gross_nonnegative_net_loss',False) for r in rr)})
    total=sum((p['net_cash'] for p in on),D(0))-sum((p['net_cash'] for p in off),D(0))
    check('paired cash attribution exact',total==sum((r['delta_cash'] for r in rows_),D(0)))
    return {'matched':len(shared),'removed':len(removed),'added':len(added),'removed_setup_ids':[a[k]['setup_id'] for k in removed],
        'added_setup_ids':[b[k]['setup_id'] for k in added],'same_entry_count':sum(r.get('same_entry',False) for r in rows_),
        'field_differences':{f:sum(a[k][f]!=b[k][f] for k in shared) for f in ['setup_id','entry_msc','entry_price','original_sl','planned_tp','broker_initial_tp','volume','exit_msc','exit_price','exit_reason']},
        'delta_cash':float(total),'attribution':attribution,
        'common_win_to_loss_keys':[r['key'] for r in rows_ if r['category']=='W_TO_L'],
        'lost_off_wins_removed':sum(a[k]['net_cash']>0 for k in removed),'added_on_wins':sum(b[k]['net_cash']>0 for k in added)}


arms, pairs, configs, ends, all_trades, parent_parity = {}, {}, {}, {}, [], {}
for window in ['year2025','year2024h2']:
    arms[window],configs[window],ends[window]={},{},{}
    xml=native_xml(window); tr={}
    for mode in ['off','on']:
        tr[mode], raw, configs[window][mode], ends[window][mode]=reconstruct(window,mode)
        st=stats(tr[mode],raw);arms[window][mode]=st
        check(window+'/'+mode+' XML netcash',abs(D(str(st['net_cash']))-D(xml[mode]['Profit']))<D('.005'))
        check(window+'/'+mode+' XML trades',st['n']==int(xml[mode]['Trades']))
        check(window+'/'+mode+' XML deal PF',abs(st['pf_native_deal_aggregation']-float(xml[mode]['Profit Factor']))<.00000051)
        st['native_equity_dd_percent']=float(xml[mode]['Equity DD %']);st['native_xml_pf']=float(xml[mode]['Profit Factor'])
        all_trades.extend(tr[mode])
        print(json.dumps({'window':window,'mode':mode,**{k:st[k] for k in ['n','wins','losses','net_cash','net_r','native_equity_dd_percent','gross_price_zero_net_loss','armed_net_losers']}}),flush=True)
    pairs[window]=pair(tr['off'],tr['on'])
    parent_dir=PARENT/window/'on/source';oldraw=rows(one(parent_dir,'_raw_deals.csv'));newbase,newtag=directory(window,'off');newraw=rows(file_of(newbase,newtag,'raw_deals'))
    canonical=lambda rr:Counter((r['setup_id'],r['entry'],r['time_msc'],r['type'],r['volume'],r['price'],r['profit'],r['commission'],r['swap'],r['fee']) for r in rr)
    pconfig=config(one(parent_dir,'_config.csv'))
    parent_parity[window]={'parent_raw_deals':len(oldraw),'new_off_raw_deals':len(newraw),'all_time_price_quantity_cost_fields_exact':canonical(oldraw)==canonical(newraw),
        'initial_observed_contract_exact':pconfig['cost_contract_initial_payload']==configs[window]['off']['cost_contract_initial_payload'],
        'initial_contract_fingerprint_exact':pconfig['cost_contract_initial_fingerprint']==configs[window]['off']['cost_contract_initial_fingerprint'],
        'initial_contract_fingerprint':pconfig['cost_contract_initial_fingerprint'],
        'parent_native_cash':float(sum((sum((D(r[k]) for k in ['profit','commission','swap','fee']),D(0)) for r in oldraw),D(0))),
        'new_off_native_cash':arms[window]['off']['net_cash']}
    check(window+' exact parent native economic parity',parent_parity[window]['all_time_price_quantity_cost_fields_exact'])
    check(window+' exact parent observed contract parity',parent_parity[window]['initial_observed_contract_exact'])
    check(window+' exact parent fingerprint parity',parent_parity[window]['initial_contract_fingerprint_exact'])

for name,digest in INPUTS.items():check('immutable input:'+name,sha(Path(name))==digest)
errors=[c['check'] for c in CHECKS if not c['passed']]
result={'recorded_at_utc':datetime.now(timezone.utc).isoformat(),'status':'PASS_INDEPENDENT_NATIVE_ACCOUNTING' if not errors else 'FAIL_INDEPENDENT_NATIVE_ACCOUNTING',
        'accounting_checks':len(CHECKS),'accounting_errors':errors,'arms':arms,'pairs':pairs,'parent_v204_on_parity':parent_parity,
        'end_snapshots':ends,'config_memory_repairs':REPAIRS,'input_sha256':INPUTS,
        'pf_definition':'All native profit+commission+swap+fee grouped by original POSITION. Native XML deal PF reproduced separately.',
        'limitations':['Data quality explicitly accepted for this comparison; not pure real ticks or untouched OOS.',
                       'Native exit monetary risk anchored to actual filled original SL; moved final SL is not the denominator.',
                       'Legacy ORDER.tp_price is planned virtual trigger in ON, not actual submitted TP. ON broker TP=0 is checked against every protected sidecar observation and each FILL.',
                       'Closed-position cash DD differs from native intratrade equity DD.',
                       'Broker epoch timestamps are preserved; UTC conversion for formatting is not broker timezone proof.',
                       'Price-zero exits can be net losers after costs; confirmed stops and 24h deadlines do not guarantee execution prices or wall-clock closure without quotes.',
                       'No intentional partial-exit strategy; native fills are grouped without assuming one deal per position. No trailing parameter retuning performed.',
                       'No EA/preset/source evidence change, compiler execution or native restart.']}
(OUT/'independent_accounting.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
with (OUT/'independent_positions.csv').open('w',encoding='utf-8',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(all_trades[0]));writer.writeheader();writer.writerows(all_trades)
md=['# Independent protected-runner native accounting','','Status: **'+result['status']+'**. No adoption claim.','',
    '| Window | Mode | N | W/L | Net USD | Own-risk R | Position PF | Max losses | Native equity DD | Gross-zero net losers |',
    '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for window in arms:
    for mode,a in arms[window].items():
        md.append(f"| {window} | {mode} | {a['n']} | {a['wins']}/{a['losses']} | {a['net_cash']:+.2f} | {a['net_r']:+.6f} | {a['pf_net_cash']:.6f} | {a['maximum_loss_streak']} | {a['native_equity_dd_percent']:.4f}% | {a['gross_price_zero_net_loss']} |")
md+=['',f'Checks={len(CHECKS)}, errors={len(errors)}. Native IN/OUT costs are grouped by position, risk anchored to actual filled original SL. Config-only free-text delimiter overflow is repaired in memory; original CSV bytes are untouched.','',result['pf_definition'],'']
md+=['Legacy ORDER.tp_price is named planned_tp here. In ON it is a virtual trigger; broker_initial_tp=0 is independently observed at native FILL, and every protected sidecar broker_tp is zero. OFF places its normal capped TP. Shared entries and original SL match; actual TP policies intentionally differ. No intentional partial exit is used.','']
for window,p in pairs.items():
    md.append(f"- {window}: common={p['matched']}, removed={p['removed']}, added={p['added']}, same actual entry={p['same_entry_count']}; net delta={p['delta_cash']:+.2f}.")
    for a in p['attribution']:
        md.append(f"  - {a['category']}: n={a['n']}, delta USD={a['delta_cash']:+.2f}, delta own-risk R={a['delta_own_r']:+.6f}, ON gross-zero net losses={a['on_gross_zero_net_loss']}.")
md+=['','Cash migration includes changed position sizes from compounding. The retained-loss own-risk R is essentially unchanged; its cash improvement is not evidence of a better exit.','']
for window in arms:
    a=arms[window]['on']
    md.append(f"- {window} ON: armed net losers={a['armed_net_losers']} (negative gross={a['armed_negative_price_net_losers']}); exact zero-gross net losers={a['gross_price_zero_net_loss']} costing {a['gross_zero_net_loser_cash']:+.2f} USD; nonnegative gross net losers={a['gross_price_nonnegative_net_loss']} costing {a['gross_nonnegative_net_loser_cash']:+.2f} USD. Holds over 24h={a['over24h']}; largest realized loss={a['largest_loss_r']:+.6f} own-risk R.")
md+=['','Recorded/confirmed stops do not guarantee fill price during gaps. The 24h policy acts on executable quotes, so a closed market or data gap can delay closure. Tail records, including positions over 24h, are preserved in JSON without removing them from results. All four end snapshots have zero open/unsettled/pending/forced/censored records.']
md+=['','New OFF exactly reproduces parent v2.04 ON deal times, prices, quantities, all cost fields and initial observed cost payload in both windows. The older historical control failure is not reclassified.','',
     'Both periods deteriorate in cash and native equity drawdown. This fixed protected-runner rule should not be adopted or rescued by changing its thresholds after viewing results.','',
     'See JSON for full cost decomposition, end/censor snapshots, original-entry migration, fee-loss counts and input hashes. No new native execution was performed.']
(OUT/'independent_accounting.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'checks':len(CHECKS),'errors':errors,'pairs':pairs,'parent_parity':parent_parity}))
if errors:raise SystemExit(1)
