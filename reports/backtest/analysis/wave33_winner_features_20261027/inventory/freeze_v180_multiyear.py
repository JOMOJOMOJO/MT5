"""Freeze additional v1.80 2023-24 input metadata and complete entry ledger."""
from pathlib import Path
import csv,json,hashlib,collections
ROOT=Path.cwd()
OUT=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027/inventory'
COMMON=Path(r'C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\Common\Files')
PREFIX='wave33_v161_B_M5_M1_orders_1672531200_49857062'
OLD=ROOT/'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both'

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()
def cfg(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return {r[0]:';'.join(r[1:]) for r in list(csv.reader(f,delimiter=';'))[1:] if len(r)>1}
a=cfg(COMMON/(PREFIX+'_config.csv')); b=cfg(OLD/'config.csv')
diff={k:{'additional_2023_2024':a.get(k),'prior_2020':b.get(k)} for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}
non_strategy={'resolved_run_tag','input_hash','audit_opposite_exit_ticks','screenshots','screenshot_limit','visual'}
assert set(diff)==non_strategy
sa={k:v for k,v in a.items() if k not in non_strategy}
sb={k:v for k,v in b.items() if k not in non_strategy}
assert sa==sb
canonical=json.dumps(sa,sort_keys=True,separators=(',',':'),ensure_ascii=False)
paths={k:COMMON/(PREFIX+'_'+k+'.csv') for k in ['config','events','lower_bars','upper_bars','opposite_ticks']}
manifest={k:dict(path=str(p),exists=p.exists(),size=p.stat().st_size if p.exists() else None,
                sha256=sha(p) if p.exists() else None) for k,p in paths.items()}
with paths['events'].open(encoding='utf-8-sig',newline='') as f:
    reader=csv.DictReader(f,delimiter=';'); header=reader.fieldnames
    selected=[];counts=collections.Counter();byyear=collections.defaultdict(collections.Counter)
    times={}; ids=collections.defaultdict(set);last=None;first=None
    for row in reader:
        typ=row['event_type'];counts[typ]+=1;eventtime=row['event_at']
        if not first: first=eventtime
        last=eventtime
        byyear[eventtime[:4]][typ]+=1
        if typ in ['ORDER','FILL','EXIT','SIGNAL','TEST_END']:
            selected.append(row)
            ids[typ].add(row['setup_id'])
            times.setdefault(typ,[]).append(eventtime)
assert counts['FILL']==674 and counts['EXIT']==674 and len(ids['FILL'])==674
with (OUT/'v180_2023_2024_entry_events.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=header,delimiter=';');w.writeheader();w.writerows(selected)
fills={r['setup_id']:r for r in selected if r['event_type']=='FILL'}
orders={r['setup_id']:r for r in selected if r['event_type']=='ORDER'}
exits={r['setup_id']:r for r in selected if r['event_type']=='EXIT'}
assert fills.keys()==exits.keys() and fills.keys()<=orders.keys()
positions=[]
for sid,entry in fills.items():
    r=entry.copy();exit=exits[sid]
    for k in ['exit_at','exit_reason','realized_r','execution_net_cash','execution_initial_risk_money','exit_price','exit_deal_reason']:
        r[k]=exit[k]
    r['order_at']=orders[sid]['event_at'];r['fill_at']=entry['event_at'];r['exit_event_at']=exit['event_at']
    positions.append(r)
with (OUT/'v180_2023_2024_positions.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(positions[0]));w.writeheader();w.writerows(positions)

quality=dict(tick_quality='UNVERIFIED_NATIVE_REPORT_NOT_LOCATED; do not infer real ticks from local cache existence',
             source_clock='BROKER_SOURCE_TIME_UNVERIFIED_UTC',
             range='2023.01.01 through 2024.12.30; warmup bar2022.12.30; no2026 payload',
             entry_definition='same logged strategy and symbol parameters as v1.80B2020 after six explicit diagnostics/display identity exclusions',
             code_identity='Not established by version string alone; no contemporaneous EX5 hash found for this user-run archive',
             differences_from_current_v192='No v192 partial1R and stepSL; old connected cancel is older pending only; different candidate/execution branch possible; keep separate',
             source_scope='Accepted FILL cohort; SIGNAL978/order675/Fill674 do not represent all possible standalone entries',
             path_limits='M1 BidOHLC only; withinbar target-versus-stop order/Askspread unknown; use bounds not actual performance',
             prior_use='User already viewed/analysed portions; year split is retrospective, not pristine OOS')
result=dict(status='PASS_ARCHIVE_FREEZE',prefix=PREFIX,source=manifest,config_differences=diff,
            strategy_only_hash_definition='SHA256 canonical sorted JSON of all config keys excluding exactly the six listed differences; retains strategy/symbol/runtime parameters',
            strategy_only_sha256=hashlib.sha256(canonical.encode()).hexdigest(),
            strategy_only_equal_to_2020=True,raw_input_hash_2023_2024=a['input_hash'],raw_input_hash_2020=b['input_hash'],
            events_first_at=first,events_last_at=last,event_counts=dict(counts),
            event_counts_by_year={y:dict(c) for y,c in byyear.items()},
            accepted_positions=len(positions),fill_ids_equal_exit_ids=True,
            unmatched_order_ids=sorted(ids['ORDER']-ids['FILL']),quality=quality,
            extracted_files={p.name:dict(sha256=sha(p),size=p.stat().st_size) for p in [OUT/'v180_2023_2024_entry_events.csv',OUT/'v180_2023_2024_positions.csv']})
(OUT/'v180_2023_2024_freeze.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(status=result['status'],strategy_only_sha256=result['strategy_only_sha256'],counts_by_year=result['event_counts_by_year'],differences=diff),ensure_ascii=False,indent=2))
