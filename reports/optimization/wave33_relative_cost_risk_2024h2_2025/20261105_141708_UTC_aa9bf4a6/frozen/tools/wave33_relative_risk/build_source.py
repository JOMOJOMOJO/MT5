"""Create an isolated risk-only EA; never alter the prior source or launch MT5."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / 'mql/Experts/Wave33Wave1CapVerifier.mq5').read_text(encoding='utf-8-sig')


def replace(old, new):
    global source
    assert source.count(old) == 1, old[:100]
    source = source.replace(old, new)


replace('#property version "2.03"', '#property version "2.04"')
replace('#include "../Include/Wave33Visual/Wave1CapTests.mqh"', '#include "../Include/Wave33Visual/Wave1CapTests.mqh"\n#include "../Include/Wave33Visual/RelativeCostRiskTests.mqh"')
replace('input bool InpCapTPAtWave1=false;', 'input bool InpReduceHighRelativeCostRisk=false;\ninput double InpRelativeCostThreshold=0.0305;\ninput double InpHighRelativeCostMultiplier=0.5;\ninput bool InpCapTPAtWave1=true;')
replace('input string InpRunTag="wave33_wave1_cap_v203";', 'input string InpRunTag="wave33_relative_risk_v204";')
replace('struct W33Execution\n  {\n   W33Setup setup;', 'struct W33Execution\n  {\n   W33Setup setup;\n   W33RelativeCostRiskResult relative_cost_plan;\n   double relative_raw_lots,relative_volume,relative_one_lot_loss;')
replace('#include "../Include/Wave33Visual/Wave1CapExecution.mqh"', '#include "../Include/Wave33Visual/Wave1CapExecution.mqh"\n#include "../Include/Wave33Visual/RelativeCostRiskContract.mqh"\n#include "../Include/Wave33Visual/RelativeCostRiskAudit.mqh"')
replace('   value+="|W1_CAP_ONLY_V1|"+(string)InpCapTPAtWave1;', '   value+="|W1_CAP_ONLY_V1|"+(string)InpCapTPAtWave1;\n   value+="|RELATIVE_COST_RISK_V204|"+(string)InpReduceHighRelativeCostRisk+"|"+DoubleToString(InpRelativeCostThreshold,16)+"|"+DoubleToString(InpHighRelativeCostMultiplier,16);')
replace('   ENUM_ORDER_TYPE type=s.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;\n   double loss=0;', '''   if(!W33CostObserve("PRE_ORDER",s.setup_id))
     {s.entry_status="SKIPPED";s.skip_reason="COST_CONTRACT_DRIFT";g_records[n].setup=s;Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}
   ENUM_ORDER_TYPE type=s.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   double loss=0;''')
old = '''   double budget=AccountInfoDouble(ACCOUNT_EQUITY)*InpRiskPercent/100.0;
   double step=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP),minLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN),maxLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX);
   double volume=step>0?MathFloor(MathMin(budget/(-loss),maxLot)/step+1e-9)*step:0;
   volume=NormalizeDouble(volume,8);
   if(volume<minLot || volume<=0)
     {s.skip_reason="RISK_SIZE_BELOW_MIN_LOT";s.entry_status="SKIPPED";Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;return;}'''
new = '''   double baseBudget=AccountInfoDouble(ACCOUNT_EQUITY)*InpRiskPercent/100.0;
   W33RelativeCostRiskResult riskPlan=W33RelativeCostRiskPlan(InpReduceHighRelativeCostRisk,s.direction,s.entry_price,g_records[n].initial_sl_price,_Point,s.spread_points,baseBudget,InpRelativeCostThreshold,InpHighRelativeCostMultiplier);
   g_records[n].relative_cost_plan=riskPlan;
   if(!riskPlan.valid)
     {s.skip_reason=riskPlan.reason;s.entry_status="SKIPPED";g_records[n].setup=s;RelativeRiskLog(n,s,"SIZE_REJECT");Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}
   double budget=riskPlan.effective_budget;
   double step=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP),minLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN),maxLot=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX);
   double rawLots=0,cappedLots=0,volume=0;string sizingReason="";
   bool sized=W33RelativeCostRiskVolume(budget,-loss,minLot,step,maxLot,rawLots,cappedLots,volume,sizingReason);
   g_records[n].relative_raw_lots=rawLots;g_records[n].relative_volume=volume;g_records[n].relative_one_lot_loss=-loss;
   RelativeRiskLog(n,s,sized?"SIZE_READY":"SIZE_REJECT",sizingReason);
   if(!sized)
     {s.skip_reason=sizingReason;s.entry_status="SKIPPED";Emit(s,"SKIP","EXCLUSION",s.skip_reason);g_records[n].setup=s;
      if(InpReduceHighRelativeCostRisk)g_engine.FinishUnordered(s.setup_id,TimeCurrent(),s.skip_reason);return;}'''
replace(old, new)
replace('   bool sent=OrderSend(request,result);\n   g_records[n].entry_order_ticket=result.order;', '   RelativeRiskLog(n,s,"ORDER_SEND");\n   bool sent=OrderSend(request,result);\n   RelativeRiskLog(n,s,"ORDER_SEND_RESULT",IntegerToString((int)result.retcode));\n   g_records[n].entry_order_ticket=result.order;')
replace('   FileWrite(file,"version","1.0");FileWrite(file,"ea_version","2.03");', '   FileWrite(file,"version","1.0");FileWrite(file,"ea_version","2.04");')
replace('   FileWrite(file,"cap_tp_at_wave1",InpCapTPAtWave1);', '''   FileWrite(file,"cap_tp_at_wave1",InpCapTPAtWave1);
   FileWrite(file,"reduce_high_relative_cost_risk",InpReduceHighRelativeCostRisk);
   FileWrite(file,"relative_cost_threshold",DoubleToString(InpRelativeCostThreshold,16));
   FileWrite(file,"high_relative_cost_multiplier",DoubleToString(InpHighRelativeCostMultiplier,16));
   FileWrite(file,"relative_cost_formula","final pre-order spread_points / originalSL risk_points; strict > threshold; budget scaled BEFORE lot-floor; no new SLTP or exclusion");
   FileWrite(file,"cost_contract_initial_fingerprint",g_cost_initial_hash);
   FileWrite(file,"cost_contract_shared_file",g_cost_guard);
   FileWrite(file,"cost_contract_shared_status",g_cost_guard_status);
   FileWrite(file,"cost_contract_initial_payload",g_cost_initial);
   FileWrite(file,"cost_contract_policy","shared initial observed native specification; sticky drift stops new entries and invalidates comparison; not a historical swap override");
   FileWrite(file,"commission_policy","Actual deal charges audited against preregistered USD6 per entry lot and zero exit fees within cent rounding; account tier profile not exposed by SymbolInfo");''')
replace('int OnInit()\n  {', '''int OnInit()
  {
   if(MQLInfoInteger(MQL_TESTER) && W33RunRelativeCostRiskTests()!=0)
     {Print("INIT_RELATIVE_COST_RISK_TEST_FAILED");return INIT_FAILED;}
   if(!InpCapTPAtWave1 || !MathIsValidNumber(InpRelativeCostThreshold) || MathAbs(InpRelativeCostThreshold-.0305)>1e-14 ||
      !MathIsValidNumber(InpHighRelativeCostMultiplier) || MathAbs(InpHighRelativeCostMultiplier-.5)>1e-14)
     {Print("v204 fixed experiment requires cap ON, threshold .0305 and multiplier .5");return INIT_PARAMETERS_INCORRECT;}''')
replace('   if(!Wave1CapOpen())return INIT_FAILED;\n   if(!Config())return INIT_FAILED;', '   if(!Wave1CapOpen())return INIT_FAILED;\n   if(!W33CostOpen(g_tag,InpRunTag) || !RelativeRiskOpen())return INIT_FAILED;\n   if(!Config())return INIT_FAILED;')
replace('   RememberExecutionDeal(trans.deal);WriteExecutionDeal(index,trans.deal);', '   W33CostObserve("DEAL",g_records[index].setup.setup_id);\n   RememberExecutionDeal(trans.deal);WriteExecutionDeal(index,trans.deal);')
replace('      Wave1CapFillObservation(index,s);', '      Wave1CapFillObservation(index,s);\n      RelativeRiskLog(index,s,"FILL");')
replace('      Emit(s,closed?"EXIT":"PARTIAL_EXIT","OBSERVATION",s.exit_reason);', '      RelativeRiskLog(index,s,closed?"EXIT":"PARTIAL_EXIT");\n      Emit(s,closed?"EXIT":"PARTIAL_EXIT","OBSERVATION",s.exit_reason);')
replace('      W33ReleaseBatchRunTag(g_run_claim);return;\n     }\n   Drain();', '      RelativeRiskClose();W33CostClose();\n      W33ReleaseBatchRunTag(g_run_claim);return;\n     }\n   Drain();')
replace('   if(!InpKeepObjects){g_prior.Clear();g_chop.Clear();g_display.Clear();}ChartRedraw();g_ready=false;', '   RelativeRiskClose();W33CostClose();\n   if(!InpKeepObjects){g_prior.Clear();g_chop.Clear();g_display.Clear();}ChartRedraw();g_ready=false;')
target = ROOT / 'mql/Experts/Wave33RelativeCostRiskVerifier.mq5'
target.write_text(source, encoding='utf-8')
oldset = (ROOT / 'presets/wave33/Wave33Wave1Cap_v203_B_ON.set').read_text(encoding='utf-8-sig')
for mode, flag in [('OFF', 'false'), ('ON', 'true'), ('OPT', 'false||false||0||true||Y')]:
    values = dict(line.split('=', 1) for line in oldset.splitlines() if line)
    values.update(InpRunTag='w33rrisk_v204', InpReduceHighRelativeCostRisk=flag,
                  InpRelativeCostThreshold='0.0305', InpHighRelativeCostMultiplier='0.5')
    (ROOT / ('presets/wave33/Wave33RelativeCostRisk_v204_B_' + mode + '.set')).write_text(''.join(k+'='+v+'\n' for k,v in values.items()), encoding='ascii')
print('Created v2.04 isolated EA and84-input presets; original source preserved')
