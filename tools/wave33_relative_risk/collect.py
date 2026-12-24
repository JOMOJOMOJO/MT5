"""Collect only after user resume; validate observed cost equality before acceptance."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
import re
import shutil
from decimal import Decimal

ROOT=Path(__file__).resolve().parents[2]
if os.name=='nt' and not str(ROOT).startswith('\\\\?\\'):ROOT=Path('\\\\?\\'+str(ROOT))
LATEST=ROOT/'reports/optimization/wave33_relative_cost_risk_2024h2_2025/latest.json'
load=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def lp(p):
 p=Path(p)
 return Path('\\\\?\\'+str(p)) if os.name=='nt' and not str(p).startswith('\\\\?\\') else p
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))
def read_text(p):
 b=p.read_bytes()
 return b.decode('utf-16') if b[:2] in (b'\xff\xfe',b'\xfe\xff') else b.decode('utf-8-sig')
def put(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
s=load(LATEST);out=lp(s['output']);common=Path(s['common_files'])
assert s['status'] in ['LAUNCHED_AWAIT_USER_RESUME','RESULTS_COLLECTED']
dep=load(out/'deployment.json')
for name,h in dep['files_sha256'].items():assert sha(out/'frozen'/name)==h,name
ready=[];cost_payloads=[];manifest=[];warnings=[];risk_edges=[]
for job in s['jobs']:
 runtime=Path(job['runtime']);jout=lp(job['output'])
 logs=sorted(set((runtime/'logs').glob('*.log'))|set((runtime/'Tester/logs').glob('*.log'))|set((runtime/'Tester').glob('Agent-*/logs/*.log')))
 tester='\n'.join(read_text(p) for p in (runtime/'Tester/logs').glob('*.log'))
 assert re.search(r'optimization finished, total passes 2\b',tester,re.I),job['id']
 assert not re.search(r'stopped by user',tester,re.I), 'Interrupted, not annual completion'
 combined='\n'.join(read_text(p) for p in logs)
 for marker,count in [('RELATIVE_COST_RISK_TEST_SUMMARY',48),('WAVE1_CAP_TEST_SUMMARY',46),('REWARD_RATIO_TEST_SUMMARY',54)]:
  assert len(re.findall(marker+rf' checks={count} failures=0',combined))>=2,(job['id'],marker)
 assert not re.search(r'INIT_[A-Z_]*(?:FAILED|MISMATCH)|RELATIVE_COST_CONTRACT_INVALID|RELATIVE_COST_RISK_TEST_FAIL\s',combined)
 configs=sorted(common.glob(job['tag']+'*_config.csv'));assert len(configs)==2
 arms={}
 for conf in configs:
  cr=rows(conf);cfg={r['parameter']:r['value'] for r in cr};assert len(cr)==len(cfg)
  assert cfg['ea_version']=='2.04' and cfg['cap_tp_at_wave1'] in ['true','1']
  flag=cfg['reduce_high_relative_cost_risk'] in ['true','1'];mode='on' if flag else 'off'
  assert mode not in arms and cfg['optimization']=='1'
  assert abs(float(cfg['relative_cost_threshold'])-.0305)<1e-14
  assert abs(float(cfg['high_relative_cost_multiplier'])-.5)<1e-14
  assert cfg['cost_contract_shared_status'] in ['CREATED','MATCH']
  for key in ['scale_out','step_sl','extend_tp_to_wave1','exit_on_opposite_wave1','close_before_weekend','skip_choppy_wave1','skip_prior_level_retest','skip_h1_low_efficiency','h1_breakout_wait']:
   assert cfg[key] in ['false','0'],key
  assert cfg['tester_orders'] in ['true','1'] and abs(float(cfg['max_hold_hours'])-24)<1e-12
  tag=conf.name.removesuffix('_config.csv')
  sources=set(common.glob(tag+'*.csv'))
  safe=re.sub('[^A-Za-z0-9_-]','_',tag[:80]);policy=common/(safe+'_h1efficiency_policy_tests.csv')
  assert policy.exists();sources.add(policy)
  needed=['events','raw_deals','daytrade','upper_bars','lower_bars','wave1_cap','cost_contract','relative_cost_risk']
  assert all((common/(tag+'_'+name+'.csv')).exists() for name in needed)
  contract=rows(common/(tag+'_cost_contract.csv'))
  assert contract and contract[0]['phase']=='INIT' and contract[-1]['phase']=='END'
  assert all(r['status']=='MATCH' and r['sticky_drift'] in ['false','0'] for r in contract)
  assert {r['fingerprint'] for r in contract}=={cfg['cost_contract_initial_fingerprint']}
  assert {r['payload'] for r in contract}=={cfg['cost_contract_initial_payload']}
  cost_payloads.append(cfg['cost_contract_initial_payload'])
  risk=rows(common/(tag+'_relative_cost_risk.csv'))
  assert risk
  for r in risk:
   if r['phase'] not in ['SIZE_READY','ORDER_SEND','FILL','EXIT']:continue
   ratio=float(r['ratio']);scale=float(r['scale']);base=float(r['base_budget']);eff=float(r['effective_budget'])
   assert base>0 and eff>0 and abs(eff-base*scale)<1e-7
   expected=.5 if flag and ratio>.0305 else 1.
   if abs(ratio-.0305)<1e-12:risk_edges.append(dict(job=job['id'],mode=mode,setup_id=r['setup_id'],logged_ratio=ratio,scale=scale))
   else:assert scale==expected,(mode,r['setup_id'],ratio,scale)
   assert abs(ratio-float(r['request_spread_points'])/float(r['request_risk_points']))<1e-10
   if r['phase']=='SIZE_READY':
    raw=eff/float(r['one_lot_loss']);step=float(r['volume_step']);volume=float(r['volume']);maximum=float(r['volume_max'])
    import math
    expected_volume=round(math.floor(min(raw,maximum)/step+1e-9)*step,8)
    assert abs(volume-expected_volume)<1e-9 and volume>=float(r['volume_min'])
  deals=rows(common/(tag+'_raw_deals.csv'));assert deals
  positions={};cash=Decimal(0)
  for r in deals:
   entry=r['entry'];vol=Decimal(r['volume']);commission=Decimal(r['commission']);fee=Decimal(r['fee'])
   assert entry in ['DEAL_ENTRY_IN','DEAL_ENTRY_OUT','DEAL_ENTRY_OUT_BY'] and vol>0
   expected=-Decimal(6)*vol if entry=='DEAL_ENTRY_IN' else Decimal(0)
   assert abs(commission-expected)<=Decimal('0.00500001'), 'Flat commission-profile gate failed; preserve for review'
   assert abs(fee)<=Decimal('0.00000001')
   net=sum(Decimal(r[k]) for k in ['profit','commission','swap','fee']);cash+=net
   p=positions.setdefault(r['position_id'],dict(volume_in=Decimal(0),volume_out=Decimal(0),net=Decimal(0),setup=set()))
   p['volume_in' if entry=='DEAL_ENTRY_IN' else 'volume_out']+=vol;p['net']+=net;p['setup'].add(r['setup_id'])
  assert all(p['volume_in']==p['volume_out'] and len(p['setup'])==1 for p in positions.values()),'Unclosed/censored native position'
  bars={k:sha(common/(tag+'_'+k+'.csv')) for k in ['lower_bars','upper_bars']}
  if job['id']=='year2025':
   assert all(bars[k]==s['previous2025_bars'][k]['sha256'] for k in bars),'2025 barstream changed'
  arms[mode]=dict(tag=tag,config=cfg,source=sources,bars=bars,positions=len(positions),net_cash=str(cash),risk_rows=len(risk),cost_rows=len(contract),shared_status=cfg['cost_contract_shared_status'])
 assert set(arms)=={'off','on'} and arms['off']['bars']==arms['on']['bars']
 assert {v['shared_status'] for v in arms.values()}=={'CREATED','MATCH'}
 ready.append((job,arms,logs))
assert len(set(cost_payloads))==1,'Observed initial contract differs between windows/arms'
# No normal collection until all four passes satisfy the same prespecified gates.
completion=[]
for job,arms,logs in ready:
 runtime=Path(job['runtime']);jout=lp(job['output'])
 login=re.search(r'(?m)^Login=(\d+)\s*$',read_text(Path(job['ini'])))[1]
 for mode,a in arms.items():
  dest=jout/mode/'source';dest.mkdir(parents=True,exist_ok=True)
  for src in sorted(a['source']):
   target=dest/src.name;h=sha(src)
   if target.exists():assert sha(target)==h
   else:shutil.copyfile(src,target)
   assert sha(target)==h
   manifest.append(dict(window=job['id'],mode=mode,source=str(src),sha256=h,file=str(target)))
  completion.append(dict(window=job['id'],mode=mode,tag=a['tag'],positions=a['positions'],net_cash=a['net_cash'],cost_rows=a['cost_rows'],risk_rows=a['risk_rows'],cost_contract_common=True,fee_profile='FLAT6_ENTRY0_EXIT_USD_CENT_ROUNDING_MATCH'))
 native=jout/'native';native.mkdir(exist_ok=True)
 texts=list(logs)+[p for p in runtime.glob(job['tag']+'*') if p.suffix.lower() in ['.xml','.htm','.html']]
 assert any(p.suffix=='.xml' for p in texts) or list((runtime/'Tester/cache').glob('*'))
 for idx,src in enumerate(texts):
  text=read_text(src).replace(login,'[REDACTED_ACCOUNT]')
  text=re.sub(r'\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b','[REDACTED_IP]',text)
  text=re.sub(r'''(?i)(encoding\s*=\s*["'])utf-16''',r'\1utf-8',text)
  target=native/(src.name if src.suffix=='.xml' else f'journal_{idx:02}.log')
  if target.exists():assert target.read_text(encoding='utf-8')==text
  else:target.write_text(text,encoding='utf-8')
  manifest.append(dict(window=job['id'],mode='native',source=str(src),source_sha256=sha(src),file=str(target),sha256=sha(target)))
  for line in text.splitlines():
   if re.search(r'no real ticks|generat.{0,25}ticks|mismatch|unmatched|Market closed',line,re.I):warnings.append(dict(window=job['id'],journal=target.name,line=line))
 job['status']='RESULTS_COLLECTED'
put(out/'result_manifest.json',manifest);put(out/'native_completion.json',completion)
put(out/'data_quality_warnings.json',warnings);put(out/'risk_boundary_observations.json',risk_edges)
s['status']='RESULTS_COLLECTED';s['native_performance']='COLLECTED_ANALYSIS_PENDING_COMMON_OBSERVED_CONTRACT'
s['collected_at_utc']=datetime.now(timezone.utc).isoformat()
put(out/'status.json',s);put(LATEST,s)
print(json.dumps({'status':s['status'],'passes':len(completion),'native_or_tester_launched':False,'historical_cost_fidelity':'NOT_ESTABLISHED'}))
