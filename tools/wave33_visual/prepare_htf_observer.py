"""Create an isolated instrumented EA; never changes v1.92 or starts MT5."""
from pathlib import Path
import hashlib,json,difflib

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'mql/Experts/Wave33H1EfficiencyVerifier.mq5'
TARGET=ROOT/'mql/Experts/Wave33HTFStructureVerifier.mq5'
QA=ROOT/'reports/qa/w33_htf_structure_20261028'
INPUTS='''// Upper structure observation only; no entry/exit veto is introduced.
input bool InpHTFStructure=true;
input ENUM_TIMEFRAMES InpHTFContext1=PERIOD_H1;
input ENUM_TIMEFRAMES InpHTFContext2=PERIOD_H4;
input int InpHTFSwingLeft=2;
input int InpHTFSwingRight=2;
input int InpHTFHistoryBars=256;
input int InpHTFForwardChartBars=12;
input bool InpHTFDraw=true;
input bool InpHTFLabels=false; // Compact tooltips carry source/known times; avoid overlapping text.
input bool InpHTFSourceLinks=true; // Grey retrospective source connectors, not historical active lines.
input bool InpHTFKeepHistory=false; // Show current context lines; CSV retains every observation.
input double InpHTFTouchPoints=0.0;
input int InpHTFRetestBars=12;

'''

def main():
 QA.mkdir(parents=True,exist_ok=True)
 original=BASE.read_text(encoding='utf-8-sig');text=original;changes=[]
 def replace(a,b):
  nonlocal text
  assert text.count(a)==1,a
  text=text.replace(a,b);changes.append({'before':a,'after':b})
 replace('#property version "1.92"','#property version "1.93"')
 replace('#property description "Wave33 H1 ER12 fixed comparison; v191 partial/step/24h exits; tester orders only."',
         '#property description "Wave33 upper horizontal/trend/channel observer; v192 trading baseline; tester-only orders."')
 anchor='#include "../Include/Wave33Visual/H1EfficiencyTests.mqh"'
 replace(anchor,anchor+'\n#include "../Include/Wave33Visual/HTFStructureObserver.mqh"\n#include "../Include/Wave33Visual/HTFStructureCoreTests.mqh"')
 replace('input W33Pattern InpPattern=M15_M5;',INPUTS+'input W33Pattern InpPattern=M15_M5;')
 replace('input ulong InpMagic=3322261027;','input ulong InpMagic=3322261028;')
 replace('input string InpRunTag="wave33_h1er_v192";','input string InpRunTag="wave33_htf_structure_v193";')
 replace('CWave33PriorContext g_prior;','CWave33PriorContext g_prior;\nCWave33HTFObserver g_htf;')
 anchor='value+="|"+(string)InpSkipH1LowEfficiency+"|NATIVE_H1_CLOSED_ER12_025_V1|NA_ALLOW|GAP_OBSERVED";'
 replace(anchor,anchor+'''
   value+="|HTF_OBSERVATION_V1|"+(string)InpHTFStructure+"|"+EnumToString(InpHTFContext1)+"|"+EnumToString(InpHTFContext2);
   value+="|"+(string)InpHTFSwingLeft+"|"+(string)InpHTFSwingRight+"|"+(string)InpHTFHistoryBars+"|"+(string)InpHTFForwardChartBars;
   value+="|"+(string)InpHTFDraw+"|"+(string)InpHTFLabels+"|"+(string)InpHTFSourceLinks+"|"+(string)InpHTFKeepHistory;
   value+="|"+DoubleToString(InpHTFTouchPoints,16)+"|"+(string)InpHTFRetestBars;''')
 replace('string reason="";bool valid=Plan(s,reason);','string reason="";bool valid=Plan(s,reason);\n   g_htf.Snapshot(s,TimeCurrent()); // Instrumentation only; result never gates Plan or orders.')
 replace('FileWrite(file,"ea_version","1.92")','FileWrite(file,"ea_version","1.93")')
 anchor='FileWrite(file,"stops_level",SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL));'
 replace(anchor,'''FileWrite(file,"htf_structure",InpHTFStructure);FileWrite(file,"htf_tf1",EnumToString(InpHTFContext1));FileWrite(file,"htf_tf2",EnumToString(InpHTFContext2));
   FileWrite(file,"htf_swing_left",InpHTFSwingLeft);FileWrite(file,"htf_swing_right",InpHTFSwingRight);FileWrite(file,"htf_history_bars",InpHTFHistoryBars);
   FileWrite(file,"htf_touch_points",InpHTFTouchPoints);FileWrite(file,"htf_retest_bars",InpHTFRetestBars);FileWrite(file,"htf_forward_chart_bars",InpHTFForwardChartBars);
   FileWrite(file,"htf_labels",InpHTFLabels);FileWrite(file,"htf_source_links",InpHTFSourceLinks);FileWrite(file,"htf_keep_history",InpHTFKeepHistory);
   FileWrite(file,"htf_policy","OBSERVATION_ONLY; latest confirmed high/low horizontals; last2 same-side trend lines; one deterministic parallel channel; all source+availability logged");
   FileWrite(file,"htf_availability","bootstrap source history available at first update only; no historical break replay; old lines tested before new pivot feed; line known before tested source candle");
   FileWrite(file,"htf_retest_assumption","OHLC-envelope overlap with closes on breakout side; candidate only; unknown intrabar moving-line intersection");
   FileWrite(file,"htf_display","coloured projection starts at availability; optional grey source connectors are retrospective evidence; finite endpoints and current lines by default");
   '''+anchor)
 replace('int OnInit()\n  {','''int OnInit()
  {
   if(InpHTFStructure && (InpHTFContext1==InpHTFContext2 || InpHTFContext1==PERIOD_CURRENT || InpHTFContext2==PERIOD_CURRENT ||
      InpHTFContext1==PERIOD_MN1 || InpHTFContext2==PERIOD_MN1 ||
      InpHTFSwingLeft<1 || InpHTFSwingRight<1 || InpHTFHistoryBars<InpHTFSwingLeft+InpHTFSwingRight+3 || InpHTFHistoryBars>2000 ||
      InpHTFForwardChartBars<1 || InpHTFForwardChartBars>100 || InpHTFRetestBars<1 || InpHTFRetestBars>200 ||
      !MathIsValidNumber(InpHTFTouchPoints) || InpHTFTouchPoints<0))
     {Print("Wave33 HTF invalid observation parameters");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunCoreTests()!=0)
     {Print("INIT_HTF_CORE_TEST_FAILED");return INIT_FAILED;}''')
 anchor='g_display.ConfigureReadability(InpReadableLabels);'
 replace(anchor,anchor+'''
   if(!g_htf.Open(g_tag,g_prefix,InpHTFStructure,g_effective_draw && InpHTFDraw,InpHTFContext1,InpHTFContext2,
      InpHTFSwingLeft,InpHTFSwingRight,InpHTFHistoryBars,InpHTFForwardChartBars,InpHTFTouchPoints,InpHTFRetestBars,
      InpHTFLabels,InpHTFSourceLinks,InpHTFKeepHistory))
     {Print("INIT_HTF_OBSERVER_OPEN_FAILED");return INIT_FAILED;}''')
 replace('if(!g_ready)return;g_tick_order++;ReconcileDayPartials();','if(!g_ready)return;g_htf.Update(TimeCurrent());g_tick_order++;ReconcileDayPartials();')
 replace('void OnDeinit(const int reason)\n  {','void OnDeinit(const int reason)\n  {\n   g_htf.Close(InpKeepObjects);')
 if TARGET.exists():assert TARGET.read_text(encoding='utf-8')==text,'New target already differs; do not overwrite hand edits'
 else:TARGET.write_text(text,encoding='utf-8',newline='\n')
 (QA/'instrumentation.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile=BASE.name,tofile=TARGET.name)),encoding='utf-8')
 (QA/'build_source.json').write_text(json.dumps({'baseline':BASE.relative_to(ROOT).as_posix(),'baseline_sha256':hashlib.sha256(BASE.read_bytes()).hexdigest(),
   'target':TARGET.relative_to(ROOT).as_posix(),'target_sha256':hashlib.sha256(TARGET.read_bytes()).hexdigest(),'replacements':len(changes),'baseline_unmodified':True,
   'no_trade_gate_added':True,'default_tester_orders':False,'native_tests_executed':False},indent=2),encoding='utf-8')
 print(json.dumps({'created':str(TARGET),'reviewable_replacements':len(changes)}))

if __name__=='__main__':main()
