"""Freeze the primary 100 OFF entries; no MT5 calls or outcome selection."""
from pathlib import Path
from collections import Counter
import csv, hashlib, json

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
RUNS={
 'native_jan':'reports/backtest/runs/wave33_h1er_2025jan/20261027_005658_UTC_0796b021',
 'native_febmar':'reports/backtest/runs/wave33_h1er_2025febmar/20261027_013515_UTC_d6dba4c3',
}
def read(path,delimiter=','):
 with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=delimiter))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 OUT.mkdir(exist_ok=True)
 rows=[];manifest={}
 for run,base_rel in RUNS.items():
  base=ROOT/base_rel; source=base/'off/source'; inputs={}
  for suffix in ['config','events','lower_bars','upper_bars','raw_deals','daytrade','partial','h1_efficiency','chop','context']:
   path=next(source.glob('*_'+suffix+'.csv'))
   inputs[suffix]={'path':path.relative_to(ROOT).as_posix(),'sha256':sha(path),'size':path.stat().st_size}
  ledger=base/'analysis/positions.csv'
  inputs['positions']={'path':ledger.relative_to(ROOT).as_posix(),'sha256':sha(ledger),'size':ledger.stat().st_size}
  data=[r for r in read(ledger) if r['arm']=='off']
  assert len(data)==(29 if run=='native_jan' else 71)
  for r in data:
   r=dict(r);r['run']=run;r['sample_id']=run+'|'+r['setup_id'];r['entry_month']=r['fill_at'][:7].replace('.','-');r['source_base']=base_rel
   rows.append(r)
  manifest[run]={'base':base_rel,'source':inputs,'off_entries':len(data),'monthly_counts':dict(Counter(r['fill_at'][:7] for r in data)),
   'source_clock':'BROKER_SOURCE_TIME_UNVERIFIED_UTC','actual_account_restart':'January and February start separate accounts; Feb-Mar continuous',
   'tick_limit':'Jan reported pure real-ticks; Feb-Mar6absent+14discardedminutes generated with identicalarms; full tickstream not exported'}
 assert len(rows)==100 and len({r['setup_id'] for r in rows})==100
 rows.sort(key=lambda r:(r['fill_msc'],r['setup_id']))
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with (OUT/'entries.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 (OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'entries':len(rows),'months':dict(Counter(r['entry_month'] for r in rows)),'wins':sum(float(r['net_r'])>0 for r in rows),'losses':sum(float(r['net_r'])<0 for r in rows),'net_r':sum(float(r['net_r']) for r in rows)}))
if __name__=='__main__':main()
