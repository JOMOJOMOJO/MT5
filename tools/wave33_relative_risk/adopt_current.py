"""Materialize the user-adopted current EA; preserve every historical verifier."""
from pathlib import Path
import hashlib
import json
import os

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
OUT = ROOT / 'reports/qa/w33_current_20261106'
OUT.mkdir(parents=True, exist_ok=True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


protected = list((ROOT / 'mql/Experts').glob('Wave33*.mq5')) + list((ROOT / 'mql/Experts').glob('Wave33*.ex5'))
protected += list((ROOT / 'mql/Include/Wave33Visual').glob('*.mqh')) + list((ROOT / 'presets/wave33').glob('*.set'))
previous = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
protected += list((previous / 'analysis').glob('*')) + [previous / 'status.json', previous.parent / 'latest.json']
protected = [p for p in protected if p.is_file() and p.name not in ['Wave33Current.mq5', 'Wave33Current.ex5', 'CurrentCostObservation.mqh', 'CurrentCapExecution.mqh'] and not p.name.startswith('Wave33Current_')]
before_path = OUT / 'protected_before.json'
if not before_path.exists():
    save('protected_before.json', {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(protected)})
protected_hashes = json.loads(before_path.read_text(encoding='utf-8'))
for path, digest in protected_hashes.items():
    assert sha(ROOT / path) == digest, path

original = (ROOT / 'mql/Experts/Wave33RelativeCostRiskVerifier.mq5').read_text(encoding='utf-8-sig')
source = original
replacements = []


def replace(old, new):
    global source
    assert source.count(old) == 1, old[:120]
    source = source.replace(old, new)
    replacements.append({'old': old, 'new': new})


replace('#property version "2.04"', '#property version "2.05"')
replace('#property description "Wave33 native full1R versus cap-only at known Wave1; immutable original SL, order-time cap and24h."',
        '#property description "Wave33 current: W1-capped full TP, conditional risk reduction, original SL and24h. Tester orders only."')
replace('input double InpRewardR=1.0; // Frozen1R baseline for this single-policy experiment.',
        'input double InpRewardR=1.0; // 基準TPのRR。①手前が近ければ短縮。検証済み標準値1.0。')
replace('input bool InpReduceHighRelativeCostRisk=false;', 'input bool InpReduceHighRelativeCostRisk=true; // spread/元SL比が境界より大きい場合だけrisk予算を縮小。')
replace('input double InpRelativeCostThreshold=0.0305;', 'input double InpRelativeCostThreshold=0.0305; // 境界3.05%。等しい場合は縮小しない。')
replace('input double InpHighRelativeCostMultiplier=0.5;', 'input double InpHighRelativeCostMultiplier=0.5; // 対象のrisk予算を半分。lot刻みは切り下げ。')
replace('input bool InpEnableTesterOrders=false;', 'input bool InpEnableTesterOrders=true;')
replace('input ulong InpMagic=3322261033;', 'input ulong InpMagic=3325261106;')
replace('input string InpRunTag="wave33_relative_risk_v204";', 'input string InpRunTag="wave33_current_v205";')
replace('#include "../Include/Wave33Visual/RelativeCostRiskContract.mqh"', '#include "../Include/Wave33Visual/CurrentCostObservation.mqh"')
replace('#include "../Include/Wave33Visual/Wave1CapExecution.mqh"', '#include "../Include/Wave33Visual/CurrentCapExecution.mqh"')
replace('   string value="2.03_WAVE1_CAP_ONLY|"', '   string value="2.05_CURRENT|"')
replace('   if(!W33CostObserve("PRE_ORDER",s.setup_id))\n     {s.entry_status="SKIPPED";s.skip_reason="COST_CONTRACT_DRIFT";g_records[n].setup=s;Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}',
        '   W33CostObserve("PRE_ORDER",s.setup_id); // 観測のみ。為替換算tick値やswap変更で入口を止めない。')
replace('FileWrite(file,"ea_version","2.04")', 'FileWrite(file,"ea_version","2.05")')
replace('   FileWrite(file,"fixed_tp","W1_CAP_ONLY_V1; base=actualweightedfill+direction*originalSLrisk*1R; nearer frozen W1 target caps base; broker confirmation required; original SL unchanged");',
        '   FileWrite(file,"fixed_tp","W1_CAP_ONLY_V1; base=actualweightedfill+direction*originalSLrisk*InpRewardR; nearer frozen W1 target caps base; broker confirmation required; original SL unchanged");')
replace('cap current actual-fill1R;', 'cap current actual-fill requestedRR;')
replace('   FileWrite(file,"cost_contract_policy","shared initial observed native specification; sticky drift stops new entries and invalidates comparison; not a historical swap override");',
        '   FileWrite(file,"cost_contract_policy","CURRENT_RUN_LOCAL_OBSERVATION_ONLY; changes and unavailable fields logged; no shared guard, no entry veto, no broker specification override; not strict paired-contract research mode");')
replace('   FileWrite(file,"commission_policy","Actual deal charges audited against preregistered USD6 per entry lot and zero exit fees within cent rounding; account tier profile not exposed by SymbolInfo");',
        '   FileWrite(file,"commission_policy","Actual native deal charges logged; no assumed universal flat commission; historical cost fidelity not established by current observer");')
replace('   if(!InpCapTPAtWave1 || !MathIsValidNumber(InpRelativeCostThreshold) || MathAbs(InpRelativeCostThreshold-.0305)>1e-14 ||\n      !MathIsValidNumber(InpHighRelativeCostMultiplier) || MathAbs(InpHighRelativeCostMultiplier-.5)>1e-14)\n     {Print("v204 fixed experiment requires cap ON, threshold .0305 and multiplier .5");return INIT_PARAMETERS_INCORRECT;}',
        '   if(!MathIsValidNumber(InpRelativeCostThreshold) || InpRelativeCostThreshold<=0 || InpRelativeCostThreshold>=1 ||\n      !MathIsValidNumber(InpHighRelativeCostMultiplier) || InpHighRelativeCostMultiplier<=0 || InpHighRelativeCostMultiplier>1)\n     {Print("Current risk inputs require 0<threshold<1 and 0<multiplier<=1");return INIT_PARAMETERS_INCORRECT;}')
replace('   if(!MQLInfoInteger(MQL_TESTER) || _Symbol!="XAUUSD+" || _Period!=PERIOD_M1 || InpFixedEntryRRAudit ||\n      !MathIsValidNumber(InpRewardR) || MathAbs(InpRewardR-1.0)>1e-12)\n     {Print("v203 requires tester XAUUSD+ M1, reward1R, fixed-cohort observer OFF.");return INIT_PARAMETERS_INCORRECT;}',
        '   if((InpPattern!=M15_M5 && InpPattern!=M5_M1) || InpFixedEntryRRAudit)\n     {Print("Current requires pattern M15_M5 or M5_M1; frozen-cohort observer remains OFF.");return INIT_PARAMETERS_INCORRECT;}')
replace('Print("v203 requires W2 capture=1 and H1BreakoutWait=false. Human geometry is observation only.")',
        'Print("Current requires W2 capture=1 and H1BreakoutWait=false. Human geometry is observation only.")')
replace('Print("RR experiment requires full volume, original SL, no partial/trail/W1 extension/opposite/weekend exit, 24h, wait60.")',
        'Print("Current uses full volume, original SL, no partial/trail/W1 extension/opposite/weekend exit, 24h, wait60.")')
replace('input bool InpCapTPAtWave1=true; // Known W1 nearer than1R: shorten only, never extend.',
        'input bool InpCapTPAtWave1=true; // ①手前が基準RRのTPより近ければ短縮。延長はしない。')
replace('input bool InpExtendTPToWave1=false; // Must remain false for this experiment.',
        'input bool InpExtendTPToWave1=false; // 現行版は延長なし。trueは起動拒否。')
replace('input bool InpScaleOut=false; // Must remain false for full-position requested RR.',
        'input bool InpScaleOut=false; // 現行版は全量決済。trueは起動拒否。')
replace('input bool InpStepSL=false; // Must remain false: original SL never trails.',
        'input bool InpStepSL=false; // 現行版は元SL固定。trueは起動拒否。')
(ROOT / 'mql/Experts/Wave33Current.mq5').write_text(source, encoding='utf-8')

# Only audit descriptions change; preserve the protected original include and
# every executable branch/calculation, including the original-SL reconciliation.
cap = (ROOT / 'mql/Include/Wave33Visual/Wave1CapExecution.mqh').read_text(encoding='utf-8-sig')
cap = cap.replace('WAVE33_WAVE1_CAP_EXECUTION_MQH', 'WAVE33_CURRENT_CAP_EXECUTION_MQH')
for old, new in [('no1R fallback', 'no base-RR fallback'), (' base1R=', ' baseRequestedRR='),
                 ('cap(actual-fill1R,immutable knownW1)', 'cap(actual-fill requestedRR,immutable knownW1)')]:
    assert cap.count(old) == 1, old
    cap = cap.replace(old, new)
(ROOT / 'mql/Include/Wave33Visual/CurrentCapExecution.mqh').write_text(cap, encoding='utf-8')

contract = (ROOT / 'mql/Include/Wave33Visual/RelativeCostRiskContract.mqh').read_text(encoding='utf-8-sig')
payload_functions = contract[contract.index('bool W33CostI('):contract.index('bool W33CostObserve(')]
payload_functions = payload_functions.replace('W33_NATIVE_COST_V204', 'W33_CURRENT_COST_V205')
observer = '''#ifndef WAVE33_CURRENT_COST_OBSERVATION_MQH
#define WAVE33_CURRENT_COST_OBSERVATION_MQH

// Per resolved run tag only. No cross-run FILE_COMMON contract/lock and no
// entry veto. Currency conversion tick values may change during a normal run.
int g_cost_file=INVALID_HANDLE;
ulong g_cost_seq=0;
bool g_cost_drift=false;
string g_cost_initial="",g_cost_initial_hash="",g_cost_guard="";
string g_cost_guard_status="RUN_LOCAL_OBSERVATION_ONLY";
'''+payload_functions+'''
bool W33CostObserve(const string phase,const string setup_id="")
  {
   string current="";bool ok=W33CostPayload(current);
   bool changed=!ok || current!=g_cost_initial;
   bool first_change=changed && !g_cost_drift;
   g_cost_drift=g_cost_drift || changed;
   string status=!ok?"READ_INCOMPLETE":(changed?"CHANGED_FROM_INIT":"MATCH");
   if(g_cost_file!=INVALID_HANDLE)
     {
      FileWrite(g_cost_file,W33Time(TimeCurrent()),++g_cost_seq,phase,setup_id,W33Hash(current),g_cost_initial_hash,status,g_cost_drift,current);
      FileFlush(g_cost_file);
     }
   if(first_change)Print("CURRENT_COST_SPEC_CHANGED_OBSERVATION_ONLY phase=",phase," status=",status);
   return ok;
  }
bool W33CostOpen(const string tag,const string requested_prefix)
  {
   // requested_prefix is retained for adapter call compatibility; it is not
   // used as a shared guard key. The unique resolved tag owns this CSV.
   W33CostPayload(g_cost_initial);g_cost_initial_hash=W33Hash(g_cost_initial);
   if(tag=="" || FileIsExist(tag+"_cost_contract.csv",FILE_COMMON))return false;
   g_cost_file=FileOpen(tag+"_cost_contract.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_cost_file==INVALID_HANDLE)return false;
   FileWrite(g_cost_file,"observed_at","sequence","phase","setup_id","fingerprint","initial_fingerprint","status","sticky_drift","payload");
   W33CostObserve("INIT");return true;
  }
void W33CostClose()
  {
   if(g_cost_file==INVALID_HANDLE)return;
   W33CostObserve("END");FileClose(g_cost_file);g_cost_file=INVALID_HANDLE;
  }
#endif
'''
(ROOT / 'mql/Include/Wave33Visual/CurrentCostObservation.mqh').write_text(observer, encoding='utf-8')

template = (ROOT / 'presets/wave33/Wave33RelativeCostRisk_v204_B_ON.set').read_text(encoding='utf-8-sig')
presets = []
for pattern, visual, suffix in [(1, True, 'B_M5_M1_VISUAL'), (1, False, 'B_M5_M1_TEST'), (0, True, 'A_M15_M5_VISUAL')]:
    values = dict(line.split('=', 1) for line in template.splitlines() if line and not line.startswith(';'))
    values.update(InpPattern=str(pattern), InpMagic='3325261106', InpRunTag='w33current_v205',
                  InpReduceHighRelativeCostRisk='true', InpDraw=str(visual).lower(), InpHTFDraw=str(visual).lower(),
                  InpChopLabels='false', InpReadableLabels='false')
    text = '; Wave33Current v2.05: adopted cap + relative-cost risk policy; tester orders only.\n'
    text += '; Historical performance evidence covers XAUUSD+ M5_M1 only; other patterns/symbols unvalidated.\n'
    text += '\n'.join(f'{key}={value}' for key, value in values.items()) + '\n'
    path = ROOT / f'presets/wave33/Wave33Current_v205_{suffix}.set'
    path.write_text(text, encoding='utf-8')
    presets.append(path.relative_to(ROOT).as_posix())

for path, digest in protected_hashes.items():
    assert sha(ROOT / path) == digest, path
save('generation.json', {'status': 'GENERATED_NOT_YET_COMPILED', 'historical_assets_unchanged': len(protected_hashes),
     'source': 'mql/Experts/Wave33Current.mq5', 'version': '2.05', 'base_source_sha256': sha(ROOT / 'mql/Experts/Wave33RelativeCostRiskVerifier.mq5'),
     'current_source_sha256': sha(ROOT / 'mql/Experts/Wave33Current.mq5'), 'source_replacements': replacements,
     'presets': presets, 'native_test_started': False, 'normal_chart_orders_enabled': False,
     'strategy': 'Adopt exact v2.04 ON defaults; run-local cost observation replaces experiment-only shared contract veto.'})
print(json.dumps({'status': 'GENERATED_NOT_YET_COMPILED', 'protected_assets': len(protected_hashes), 'presets': presets}))
