"""Generate an isolated v1.98 full-RR1 breakout-wait EA; never executes MT5."""
from pathlib import Path
import difflib
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_h1_breakout_wait_20261029'


def once(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new)


def main():
    QA.mkdir(parents=True,exist_ok=True)
    protected=[p for parent in ['mql/Experts','mql/Include/Wave33Visual','presets/wave33'] for p in (ROOT/parent).rglob('*')
        if p.is_file() and p.suffix in ['.mq5','.mqh','.ex5','.set'] and 'H1BreakoutWait' not in p.name]
    before={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    manifest=QA/'protected_before.json'
    if manifest.exists():
        saved=json.loads(manifest.read_text(encoding='utf-8'))
        for name,value in saved.items():assert before[name]==value,('Protected file changed',name)
    else:manifest.write_text(json.dumps(before,indent=2)+'\n',encoding='utf-8')
    origin='mql/Experts/Wave33HTFChannelSnapshotVerifier.mq5'
    text=(ROOT/origin).read_text(encoding='utf-8-sig')
    text=once(text,'#property version "1.97"','#property version "1.98"')
    text=once(text,'#property description "Wave33 W2 static HTF focus and paired channel boundaries; native A/B/C provenance; v192 trading baseline."',
        '#property description "Wave33 native H1 near-W1 breakout wait; full fixed1R, original SL, 24h; tester only."')
    text=once(text,'enum W33Pattern', '#include "../Include/Wave33Visual/H1BreakoutWaitTests.mqh"\n\nenum W33Pattern')
    text=once(text,'input W33Pattern InpPattern=M15_M5;', '''input bool InpH1BreakoutWait=true; // ON/OFF is the only A/B policy difference.
input int InpH1WaitMinutes=60; // Frozen experiment: maximum 60 elapsed minutes.
input W33Pattern InpPattern=M5_M1;''')
    text=once(text,'input double InpRewardR=1.0; // 診断用RR参照値。このEAの実注文に固定TPは設定しない。',
        'input double InpRewardR=1.0; // This isolated experiment requires full-position 1R.')
    text=once(text,'input bool InpExtendTPToWave1=true;', 'input bool InpExtendTPToWave1=false;')
    text=once(text,'input bool InpScaleOut=true;', 'input bool InpScaleOut=false;')
    text=once(text,'input bool InpExitOnOppositeWave1=true;', 'input bool InpExitOnOppositeWave1=false;')
    text=once(text,'input bool InpStepSL=true;', 'input bool InpStepSL=false;')
    text=once(text,'input bool InpCloseBeforeWeekend=true;', 'input bool InpCloseBeforeWeekend=false;')
    text=text.replace('3322261032','3322261029').replace('wave33_htf_channel_snapshot_v197','wave33_h1_breakout_wait_v198')
    text=text.replace('"1.97"','"1.98"')
    text=once(text,'   W33Setup setup;\n   ulong position_id;', '''   W33Setup setup;
   W33H1WaitState h1_wait;
   bool h1_delayed_entry;
   double fixed_tp_confirmed;
   datetime fixed_tp_next_retry;
   string fixed_tp_wait_reason;
   ulong position_id;''')
    text=once(text,'#include "../Include/Wave33Visual/H1EfficiencyExecution.mqh"',
        '#include "../Include/Wave33Visual/H1EfficiencyExecution.mqh"\n#include "../Include/Wave33Visual/H1BreakoutWaitExecution.mqh"')
    text=once(text,'string value="1.92|"','string value="1.98_FULL_FIXED_1R|"')
    text=once(text,'   return W33Hash(value);', '''   value+="|"+W33_H1_BREAKOUT_WAIT_VERSION+"|"+(string)InpH1BreakoutWait+"|"+(string)InpH1WaitMinutes;
   return W33Hash(value);''')
    text=text.replace('|NO_FIXED_TP','|FULL_FIXED_1R_ORIGINAL_SL_24H')
    text=once(text,'g_ledger.Write(e);g_htf.WaveEvent(e);g_display.Event(e);DayTradeHideTarget(e.setup);',
        '''g_ledger.Write(e);g_htf.WaveEvent(e);
   W33Event drawing=e;if(e.event_type=="SIGNAL")drawing.setup.entry_status="SIGNAL_RISK_REJECTED";
   g_display.Event(drawing);DayTradeHideTarget(e.setup); // ENTRY only at native ORDER/FILL, never while merely waiting.''')
    begin=text.index('   W33Wave1TargetResult target=',text.index('bool Plan('))
    end=text.index('   Obstacle(s);',begin)
    text=text[:begin]+'''   s.tp_extended_to_wave1=false;s.tp_wave1_target_price=0;
   s.tp_adjustment_reason="FULL_FIXED_1R_ORIGINAL_SL";
'''+text[end:]
    begin=text.index('   // This separate EA has no final fixed TP.')
    end=text.index('   if(!roomAllowed)',begin)
    text=text[:begin]+'''   s.actual_rr=s.direction*(s.tp_price-s.entry_price)/risk;
'''+text[end:]
    # Isolate native submission so both immediate and delayed plans have the
    # identical ownership, sizing, broker validation, and submission guard.
    begin=text.index('   if(!InpEnableTesterOrders)\n',text.index('void HandleSignal'))
    end=text.index('\nvoid Drain()',begin)
    send=text[begin:end]
    assert send.endswith('\n  }')
    send=send[:-4]
    send=once(send,'   ENUM_ORDER_TYPE type=s.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;',
        '''   if(!RefreshFixedEntry(n,s,reason))
     {s.entry_status="SKIPPED";s.skip_reason=reason;g_records[n].setup=s;Emit(s,"SKIP","EXCLUSION",reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);return;}
   ENUM_ORDER_TYPE type=s.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;''')
    send=once(send,'   if(!marked && (InpCancelConnectedOpposite || InpSkipBothConnectedWave1))','   if(!marked)')
    send=once(send,'   bool marked=g_engine.MarkOrderSubmitted', '''   if(g_records[n].h1_delayed_entry)
     {
      MqlTick final_tick;
      if(!SymbolInfoTick(_Symbol,final_tick) || !H1WaitFinalGate(n,final_tick,reason))
        {if(reason=="")reason="H1_WAIT_NO_FINAL_QUOTE";s.entry_status="SKIPPED";s.skip_reason=reason;g_records[n].setup=s;
         H1WaitLog(n,"WAIT_FINAL_SUBMISSION_REJECTED",reason);Emit(s,"SKIP","EXCLUSION",reason);g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);return;}
     }
   bool marked=g_engine.MarkOrderSubmitted''')
    replacement='''   EvaluateH1Wait(n,s);
  }
void SubmitFixedOrder(const int n,W33Setup &s)
  {
   string reason="";
'''+send+'''\n  }'''
    text=text[:begin]+replacement+text[end:]
    text=once(text,'   if(InpHTFCaptureMoment!=W33_HTF_W1_CONFIRMED', '''   if(MQLInfoInteger(MQL_TESTER) && W33H1RunBreakoutWaitTests()!=0)
     {Print("INIT_H1_BREAKOUT_WAIT_TEST_FAILED");return INIT_FAILED;}
   if(InpScaleOut || InpStepSL || InpExtendTPToWave1 || InpExitOnOppositeWave1 || InpCloseBeforeWeekend ||
      MathAbs(InpRewardR-1.0)>1e-12 || InpH1WaitMinutes!=60 || MathAbs(InpMaxHoldHours-24.0)>1e-12)
     {Print("Fixed RR1 experiment requires full 1R, original SL, no partial/trail/W1 extension/opposite/weekend exit, 24h, wait60.");return INIT_PARAMETERS_INCORRECT;}
   if(InpHTFCaptureMoment!=W33_HTF_W1_CONFIRMED''')
    text=once(text,'   if(!H1EfficiencyOpen())return INIT_FAILED;', '   if(!H1EfficiencyOpen() || !H1WaitOpen())return INIT_FAILED;')
    text=once(text,'   if(!g_ready)return;g_htf.Update(TimeCurrent());g_tick_order++;ReconcileDayPartials();DayTradeReconcile();ManageDayTradeTimeExits();\n   FeedClosed();ManageOppositeExits();ManageDayPartials();ManageDayTradeStops();',
        '''   if(!g_ready)return;UpdateH1WaitSource();g_htf.Update(TimeCurrent());g_tick_order++;DayTradeReconcile();ManageDayTradeTimeExits();
   FeedClosed();ProcessH1Waits();ReconcileFixed1R();''')
    text=once(text,'      s.actual_rr=0; // No fixed TP in this EA.',
        '      s.actual_rr=s.risk_points>0?s.direction*(s.tp_price-s.entry_price)/(s.risk_points*_Point):0; // Request TP drift; native confirmation reconciles to fill R.')
    text=once(text,'      bool dayDeal=DayTradeAccountCloseDeal(index,trans.deal,dealOrder);', '''      if(StringFind(HistoryDealGetString(trans.deal,DEAL_COMMENT),"W33_FIXED_1R_FILL_DRIFT")==0)
        {g_records[index].day_close_reason="FIXED_1R_TP_FILL_DRIFT";DayTradeRegisterClose(index,dealOrder);}
      bool dayDeal=DayTradeAccountCloseDeal(index,trans.deal,dealOrder);''')
    text=once(text,'   g_htf.Close(InpKeepObjects);', '''   for(int i=0;i<ArraySize(g_records);i++)if(g_records[i].h1_wait.active)
      H1WaitLog(i,"WAIT_TEST_END_CENSORED","tester/EA stopped before a wait decision");
   H1WaitClose();g_htf.Close(InpKeepObjects);''')
    # Replace misleading inherited mode descriptions; config is evidence.
    text=text.replace('"HALF_AT_FIXED_R_THEN_STEP_SL"','"FULL_FIXED_1R_ORIGINAL_SL_24H"')
    text=text.replace('"NONE; legacy RR/W1 targets diagnostic only"','"FULL_VOLUME_1R_FROM_ACTUAL_FILL; broker request TP first, reconcile after settled fill; rounded away to tick"')
    text=text.replace('"REFERENCE_ONLY; no fixed TP is sent; intended_rr/legacy W1 reference are not executable exit targets"','"DISABLED; no W1 target extension in this fixed comparison"')
    text=text.replace('"exact half actual settled entry volume at fixed initial R; no BE on partial; step SL starts later; final TP none; confirmed unique deals only"','"DISABLED_BY_INIT_GUARD; full-position fixed1R only"')
    text=text.replace('"round risk-sized opening volume DOWN to even valid step count; skip if impossible; if actual partial entry cannot split exactly log unavailable, no full-close fallback"','"NORMAL_RISK_VOLUME_DOWN; no even-half sizing requirement"')
    text=text.replace('"NO automatic BE; original SL retained at half; after confirmed half, start_r/step_r/lag_r govern SL; immutable initial full-volume monetary R"','"NO_PARTIAL_NO_BE_NO_STEP; original SL immutable"')
    text=text.replace('"submitted/open prior trade protected; reverse candidate continues; existing post-fill opposite confirmation profit exit unchanged"','"submitted/open prior trade protected; reverse candidate continues; post-fill opposite exit OFF in fixed1R comparison"')
    text=text.replace('"Wave33 v1 | "','"Wave33 v1.98 full1R | "')
    text=once(text,'" pt | half "+DoubleToString(InpPartialAtR,1)+"R, SL step "+DoubleToString(InpStepSizeR,1)+"R | hold "',
        '" pt | full TP 1R / original SL | hold "')
    text=text.replace('// Fixed initial R; exact-half partial first, then step SL on the remainder.',
        '// Legacy execution-adapter inputs retained for schema compatibility; partial and step SL are forbidden here.')
    text=text.replace('// Exact half at fixed initial R; no W1 target adjustment.', '// Inactive: full-position fixed1R experiment.')
    text=text.replace('// After half confirmed: +1.5R -> SL+1R; then 0.5R steps.', '// Must remain false: original SL never trails.')
    text=text.replace('"FIRST actual fill millisecond + elapsed hours; first executable tick; weekly session gap >=24h closes before session end; holidays may be unavailable"','"FIRST actual fill millisecond +24 elapsed hours, first executable tick; no weekend early exit in this experiment"')
    text=once(text,'   FileWrite(file,"daytrade_mode",', '''   FileWrite(file,"h1_breakout_wait",InpH1BreakoutWait);FileWrite(file,"h1_wait_minutes",InpH1WaitMinutes);
   FileWrite(file,"h1_wait_rule","nearest ahead native H1 geometry <=1 original plannedR AND line at original entry decision within0.25R W1 endpoint; freeze A/B/C; full new M1 Bid close crossing; next quote, frozen original SL, fresh sizing and 1R target");
   FileWrite(file,"h1_wait_source","native H1 closed256 bars; strict2/2 pivots; first snapshot known at bootstrap; later bar observed at current tick; H4 remains diagnostic only");
   FileWrite(file,"h1_wait_cancel","max60 elapsed minutes; executable originalSL touch; engine inactive/revision/origin/timeout/connected-pair; no additional post-signal Fib-close filter");
   FileWrite(file,"h1_wait_room","original minW1room check only; deliberate delayed breakout must not be vetoed by reapplying W1 room on release");
   FileWrite(file,"h1_wait_missing","ALLOW_UNAVAILABLE; no fabricated numeric zero or line; OFF still logs gate selection");
   FileWrite(file,"daytrade_mode",''')
    text=text.replace(' // 診断用①TP参照。実際の発注TPは常に0。',' // Must remain false for this experiment.')
    text=text.replace(' // true: +InpPartialAtRで初回約定数量の半分を利確。直後はSLを動かさない。',' // Must remain false for full-position RR1.')
    destination=ROOT/'mql/Experts/Wave33H1BreakoutWaitVerifier.mq5'
    if destination.exists():assert destination.read_text(encoding='utf-8-sig')==text,'Do not overwrite manual edits'
    else:destination.write_text(text,encoding='utf-8',newline='\n')
    original=(ROOT/origin).read_text(encoding='utf-8-sig')
    (QA/'ea.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile=origin,tofile=str(destination.relative_to(ROOT)))),encoding='utf-8')
    for arm in ['A','B']:
        source=ROOT/f'presets/wave33/Wave33HTFChannelSnapshot_v197_{arm}_DIAGNOSTIC.set'
        settings=dict(line.split('=',1) for line in source.read_text(encoding='utf-8-sig').splitlines() if line.startswith('Inp'))
        settings.update(InpScaleOut='false',InpStepSL='false',InpExtendTPToWave1='false',InpExitOnOppositeWave1='false',InpCloseBeforeWeekend='false',InpRewardR='1.0',InpMaxHoldHours='24.0',InpH1WaitMinutes='60',InpEnableTesterOrders='true',InpDraw='false',InpHTFDraw='false',InpMagic='3322261029')
        for state in ['OFF','ON']:
            settings['InpH1BreakoutWait']='true' if state=='ON' else 'false'
            settings['InpRunTag']=f'wave33_h1_breakout_wait_v198_{arm.lower()}_{state.lower()}'
            target=ROOT/f'presets/wave33/Wave33H1BreakoutWait_v198_{arm}_{state}.set'
            content='\n'.join(k+'='+v for k,v in settings.items())+'\n'
            if target.exists():assert target.read_text(encoding='utf-8')==content,'Do not overwrite manual preset edits'
            else:target.write_text(content,encoding='utf-8',newline='\n')
    after={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in before}
    assert before==after,'Existing strategy sources changed'
    (QA/'preparation.json').write_text(json.dumps({'status':'PREPARED_NATIVE_PENDING','protected_unchanged':len(before),'native_test_started':False,'no_old_EA_changed':True},indent=2)+'\n',encoding='utf-8')
    print('Prepared isolated v198 and A/B presets; existing source hashes unchanged.')


if __name__=='__main__':main()
