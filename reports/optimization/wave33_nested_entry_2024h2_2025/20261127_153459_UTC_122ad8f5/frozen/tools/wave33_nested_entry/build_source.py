"""Create separate native comparison source from the economic OFF control."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ROOT / 'mql/Include/Wave33Visual'
EXPERTS = ROOT / 'mql/Experts'


def replace(source, old, new):
    assert source.count(old) == 1, old
    return source.replace(old, new, 1)


engine = (INCLUDE / 'OppositeConflictEngine.mqh').read_text(encoding='utf-8-sig')
engine = engine.replace('WAVE33_OPPOSITE_CONFLICT_ENGINE_MQH', 'WAVE33_NESTED_ENTRY_ENGINE_MQH')
engine = engine.replace('CWave33ConflictEngine', 'CWave33NestedEntryEngine')
engine = engine.replace('CWave33ConflictSeries', 'CWave33NestedEntrySeries')
engine = replace(engine, '   datetime m_last_break[2];',
                 '   bool m_require_nested;\n   string m_nested_setup[2];\n   datetime m_last_break[2];')
engine = replace(engine, '      m_skip_connected_pair=false;',
                 '      m_skip_connected_pair=false;\n      m_require_nested=false;')
engine = replace(engine, '   void SetPoint(',
                 '   void SetNestedEntry(const bool enabled) { m_require_nested=enabled; }\n   void SetPoint(')
engine = replace(engine, '         m_has[i]=false; m_frozen[i]=false;',
                 '         m_has[i]=false; m_frozen[i]=false; m_nested_setup[i]="";')
engine = replace(engine, '      m_has[i]=true;\n      m_frozen[i]=false;',
                 '      m_has[i]=true;\n      m_frozen[i]=false;\n      m_nested_setup[i]="";')
engine = replace(engine, '      // The scenario\'s entry-time W2 and risk anchor remain historical facts.', '''      if(NestedPending(slot))
        {
         double extreme=d>0 ? bar.low : bar.high;
         if(d*(extreme-m_setup[slot].wave2_extreme_price)<0)
            Invalidate(slot,knownAt,"NESTED_WAVE2_BROKEN");
         return;
        }
      // The scenario's entry-time W2 and risk anchor remain historical facts.''')

# The same PublishSignal path is used by both arms. OFF keeps the original
# trigger/freeze ordering and leaves the trade, risk and exit code intact.
old = '''      m_setup[slot].trigger_type=usePivot ? "PIVOT_BREAK" : "TRENDLINE_BREAK";
      m_setup[slot].trigger_line_price=usePivot ? pivotLine : trendLine;
      m_setup[slot].trigger_known_at=m_setup[slot].lower_structure_known_at;
'''
first = engine.index(old)
last = engine.index('   void UpdateUpper(', first)
publish = engine[first:last].replace(old, '''      m_frozen[slot]=true;
      int d=m_setup[slot].direction;
      datetime closeAt=bar.time+PeriodSeconds(m_lower_tf);
      m_setup[slot].trigger_type=type;
      m_setup[slot].trigger_line_price=level;
      m_setup[slot].trigger_known_at=levelKnown;
''', 1)
native = (Path(__file__).with_name('trigger_methods.txt')).read_text(encoding='utf-8')
engine = engine[:first] + '''      PublishSignal(slot,bar,knownAt,usePivot?"PIVOT_BREAK":"TRENDLINE_BREAK",
                    usePivot?pivotLine:trendLine,m_setup[slot].lower_structure_known_at);
     }
''' + engine[last:]
engine = replace(engine, '   void Trigger(const int slot,const MqlRates &bar,const datetime knownAt)\n',
                 native + '''   void PublishSignal(const int slot,const MqlRates &bar,const datetime knownAt,
                      const string type,const double level,const datetime levelKnown)
     {
''' + publish + '   void Trigger(const int slot,const MqlRates &bar,const datetime knownAt)\n')
engine = replace(engine, '''   void Trigger(const int slot,const MqlRates &bar,const datetime knownAt)
     {
''', '''   void Trigger(const int slot,const MqlRates &bar,const datetime knownAt)
     {
      if(NestedPending(slot))
        {
         if(m_setup[slot].active) TryNestedSignal(slot,bar,knownAt);
         return;
        }
''')
engine = replace(engine, '''      // A diagnostic hit from the unselected trigger must never change the
      // selected arm's subsequent swing tracking. Freeze only at its SIGNAL.
      m_frozen[slot]=true;
''', '''      if(m_require_nested)
        {
         m_nested_setup[slot]=m_setup[slot].setup_id;
         m_frozen[slot]=true;
         Emit(slot,"NESTED_WAIT_ARMED",knownAt,"OBSERVATION","BASELINE_TRIGGER");
         TryNestedSignal(slot,bar,knownAt);
         return;
        }
''')
(INCLUDE / 'NestedEntryEngine.mqh').write_text(engine, encoding='utf-8')

expert = (EXPERTS / 'Wave33ProtectedRunnerVerifier.mq5').read_text(encoding='utf-8-sig')
expert = replace(expert, '#property version "2.07"', '#property version "2.08"')
expert = replace(expert, '#include "../Include/Wave33Visual/OppositeConflictEngine.mqh"',
                 '#include "../Include/Wave33Visual/NestedEntryEngine.mqh"')
expert = replace(expert, 'CWave33ConflictEngine g_engine;', 'CWave33NestedEntryEngine g_engine;')
expert = replace(expert, 'input bool InpProtectAndRun=false; // Only optimized policy: virtual currentTP arms BE, then each further0.5R raises desiredSL0.5R.',
                 'const bool InpProtectAndRun=false; // Economic control uses full TP.\n'
                 'input bool InpWaitForNestedM1=false; // Only comparison parameter.')
expert = replace(expert, '   g_engine.SetLowerRecognition(InpLowerRecognition);',
                 '   g_engine.SetLowerRecognition(InpLowerRecognition);\n'
                 '   g_engine.SetNestedEntry(InpWaitForNestedM1);')
expert = replace(expert, '   g_engine.Configure(g_upper,g_lower,', '''   if(InpWaitForNestedM1 && (g_upper!=PERIOD_M5 || g_lower!=PERIOD_M1 || InpSwingLeft!=2 || InpSwingRight!=2))
     { Print("Nested entry requires M5/M1 and two bars each side for swing confirmation"); return INIT_PARAMETERS_INCORRECT; }
   g_engine.Configure(g_upper,g_lower,''')
expert = replace(expert, '   value+="|PROTECTED_RUNNER_V1|"',
                 '   value+="|NESTED_M1_V1|"+(string)InpWaitForNestedM1;\n   value+="|PROTECTED_RUNNER_V1|"')
expert = replace(expert, '   FileWrite(file,"protect_and_run",InpProtectAndRun);',
                 '   FileWrite(file,"wait_for_nested_m1",InpWaitForNestedM1);\n   FileWrite(file,"protect_and_run",InpProtectAndRun);')
(EXPERTS / 'Wave33NestedEntryVerifier.mq5').write_text(expert, encoding='utf-8')
print('Generated isolated MQ5 and engine; no existing EA sources changed')
