"""Prelaunch source/build/freeze checks. Native execution remains pending."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import re

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_relative_risk_20261105'
RUN=ROOT/'reports/optimization/wave33_relative_cost_risk_2024h2_2025'
EA=ROOT/'mql/Experts/Wave33RelativeCostRiskVerifier.mq5'
SCRIPT=ROOT/'mql/Scripts/Wave33RelativeCostRiskTests.mq5'
read=lambda p:p.read_text(encoding='utf-8-sig')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
checks=[]
def check(name,ok):checks.append(dict(name=name,passed=bool(ok)))
ea=read(EA);helper=read(ROOT/'mql/Include/Wave33Visual/RelativeCostRisk.mqh')
contract=read(ROOT/'mql/Include/Wave33Visual/RelativeCostRiskContract.mqh')
tests=read(ROOT/'mql/Include/Wave33Visual/RelativeCostRiskTests.mqh')
inputs=set(re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=',ea,re.M))
old=read(ROOT/'mql/Experts/Wave33Wave1CapVerifier.mq5')
oldinputs=set(re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=',old,re.M))
added={'InpReduceHighRelativeCostRisk','InpRelativeCostThreshold','InpHighRelativeCostMultiplier'}
check('exactly84 native inputs and only3 added',len(inputs)==84 and inputs==oldinputs|added)
check('v204 isolated source', '#property version "2.04"' in ea)
check('tester only inherited guard', '!MQLInfoInteger(MQL_TESTER)' in ea)
check('relative risk test gate', 'W33RunRelativeCostRiskTests()!=0' in ea)
check('fixed cap and risk policy guard', '!InpCapTPAtWave1' in ea and 'MathAbs(InpRelativeCostThreshold-.0305)>1e-14' in ea and 'MathAbs(InpHighRelativeCostMultiplier-.5)>1e-14' in ea)
check('disabled budget preserves bits','if(!enabled){r.valid=true;return r;}' in helper)
check('strict ratio boundary and no risk increase','bool above=r.ratio>threshold;' in helper and 'multiplier>1' in helper)
check('relative scaling before volume floor',ea.index('W33RelativeCostRiskPlan(InpReduce')<ea.index('W33RelativeCostRiskVolume(budget,-loss'))
check('risk uses last checked quote and original SL','s.direction,s.entry_price,g_records[n].initial_sl_price,_Point,s.spread_points,baseBudget' in ea)
check('budget is equity times original risk rate','double baseBudget=AccountInfoDouble(ACCOUNT_EQUITY)*InpRiskPercent/100.0;' in ea)
check('legacy downward lot expression','MathFloor(capped/step+1e-9)*step' in helper)
check('below minimum never enlarged','if(volume<minimum || volume<=0)' in helper)
check('no sleeps or symbol overrides',not re.search(r'\bSleep\s*\(|CustomSymbolSet',ea+helper+contract))
check('initial contract guard uses shared original prefix','W33CostOpen(g_tag,InpRunTag)' in ea)
check('exclusive guard plus readback', 'FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON' in contract and 'checked_payload==g_cost_initial' in contract)
check('OS clock bounded guard', 'GetTickCount64()-started<250' in contract and 'attempts++<4096' in contract)
check('preorder deal end cost capture','W33CostObserve("PRE_ORDER",s.setup_id)' in ea and 'W33CostObserve("DEAL"' in ea and 'W33CostObserve("END")' in contract)
check('sticky drift blocks new entries','if(!ok || current!=g_cost_initial)g_cost_drift=true;' in contract and 'COST_CONTRACT_DRIFT' in ea)
for prop in ['SYMBOL_SWAP_LONG','SYMBOL_SWAP_SHORT','SYMBOL_SWAP_MODE','SYMBOL_SWAP_ROLLOVER3DAYS','SYMBOL_SWAP_SUNDAY','SYMBOL_SWAP_SATURDAY','SYMBOL_CURRENCY_PROFIT','SYMBOL_VOLUME_STEP']:
 check('contract property '+prop,prop in contract)
opt=ROOT/'presets/wave33/Wave33RelativeCostRisk_v204_B_OPT.set'
values=dict(x.split('=',1) for x in read(opt).splitlines() if x)
base=dict(x.split('=',1) for x in read(ROOT/'presets/wave33/Wave33Wave1Cap_v203_B_ON.set').splitlines() if x)
check('preset covers84inputs',set(values)==inputs)
check('only one boolean optimized',[k for k,v in values.items() if v.endswith('||Y')]==['InpReduceHighRelativeCostRisk'])
check('exact fixed comparison',values['InpReduceHighRelativeCostRisk']=='false||false||0||true||Y' and values['InpRelativeCostThreshold']=='0.0305' and values['InpHighRelativeCostMultiplier']=='0.5')
check('all other baseline inputs unchanged',all(values[k]==v for k,v in base.items() if k!='InpRunTag'))
protected=json.loads(read(QA/'protected_before.json'))
changed=[k for k,h in protected.items() if sha(ROOT/k)!=h]
check('all221 previous assets preserved',len(protected)==221 and not changed)
for name,binary in [('ea_compile.log',EA.with_suffix('.ex5')),('tests_compile.log',SCRIPT.with_suffix('.ex5'))]:
 b=(QA/'build'/name).read_bytes();log=b.decode('utf-16') if b[:2] in (b'\xff\xfe',b'\xfe\xff') else b.decode('utf-8-sig')
 check('raw clean compile '+name,bool(re.search(r'Result:\s+0 errors,\s+0 warnings',log)))
 check('binary exists '+binary.name,binary.exists() and binary.stat().st_size>0)
closure=set()
def walk(p):
 p=p.resolve()
 if p in closure:return
 assert p.is_relative_to(ROOT)
 closure.add(p)
 for name in re.findall(r'^\s*#include\s+"([^"]+)"',read(p),re.M):walk(p.parent/name)
walk(EA);walk(SCRIPT)
for p in (ROOT/'tools/wave33_relative_risk').glob('*.py'):
 ast.parse(read(p));check('Python syntax '+p.name,True)
for name in ['prepare.ps1','launch.ps1','collect_results.ps1','PLAN.md']:
 check('runner '+name,(RUN/name).exists())
result=dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),status='PASS' if all(c['passed'] for c in checks) else 'FAIL',checks=checks,checks_count=len(checks),old_assets_unchanged=len(protected),changed_old_assets=changed,dependency_files=len(closure),native_tests_executed=False,independent_agent_review='UNAVAILABLE_USAGE_LIMIT; parent source and compile review only',tester_launched=False)
(QA/'static_checks.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
failed=[c['name'] for c in checks if not c['passed']];print(json.dumps({'status':result['status'],'checks':len(checks),'failed':failed}))
if failed:raise SystemExit(1)
files=closure|{EA.with_suffix('.ex5'),SCRIPT.with_suffix('.ex5')}
files|=set((ROOT/'presets/wave33').glob('Wave33RelativeCostRisk_v204_B_*.set'))
files|=set((ROOT/'tools/wave33_relative_risk').glob('*.py'))
files|={RUN/n for n in ['prepare.ps1','launch.ps1','collect_results.ps1','PLAN.md']}
files|={QA/'protected_before.json',QA/'static_checks.json',QA/'build/ea_compile.log',QA/'build/tests_compile.log',ROOT/'presets/wave33/Wave33Wave1Cap_v203_B_ON.set'}
files|={ROOT/'.company/qa/2026-11-05-wave33-relative-risk-native.md',ROOT/'docs/validation/wave33-relative-cost-risk-v204.md'}
assert all(p.is_file() and p.stat().st_size>0 for p in files)
dep=dict(recorded_at_utc=result['recorded_at_utc'],qa_status='BUILD_STATIC_PASS_NATIVE_PENDING',version='2.04',native_tests_executed=False,tests_compiled={'risk':48,'cap':46,'rr':54},old_assets_unchanged=len(protected),independent_review=result['independent_agent_review'],files_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(files)})
(QA/'deployment.json').write_text(json.dumps(dep,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'frozen_files':len(files),'dependency_files':len(closure),'native_pending':True}))
