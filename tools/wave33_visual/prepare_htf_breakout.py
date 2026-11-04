"""Isolated v1.94 breakout readability EA/presets. Never launches MT5."""
from pathlib import Path
import hashlib
import json
import difflib

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'reports/qa/w33_htf_breakout_20261028'
BASE = ROOT / 'mql/Experts/Wave33HTFStructureVerifier.mq5'
TARGET = ROOT / 'mql/Experts/Wave33HTFBreakoutVerifier.mq5'


def main():
    QA.mkdir(parents=True, exist_ok=True)
    original = BASE.read_text(encoding='utf-8-sig')
    text = original
    changes = []

    def replace(before, after):
        nonlocal text
        assert text.count(before) == 1, before
        text = text.replace(before, after)
        changes.append(before)

    replace('#property version "1.93"', '#property version "1.94"')
    replace('#property description "Wave33 upper horizontal/trend/channel observer; v192 trading baseline; tester-only orders."',
            '#property description "Wave33 readable chart/source closed break markers; observation only; v192 trading baseline."')
    replace('#include "../Include/Wave33Visual/HTFStructureObserver.mqh"',
            '#include "../Include/Wave33Visual/HTFStructureBreakObserver.mqh"\n#include "../Include/Wave33Visual/HTFBreakoutPolicyTests.mqh"')
    replace('input bool InpHTFLabels=false;', 'input bool InpHTFLabels=true;')
    replace('input bool InpHTFSourceLinks=true;', 'input bool InpHTFSourceLinks=false;')
    replace('input int InpHTFRetestBars=12;', '''input int InpHTFRetestBars=12;
input bool InpHTFFocusView=true; // Nearest diagonal per source TF; all lines still logged.
input bool InpHTFChartBreaks=true; // Closed chart crossings are provisional observations only.
input bool InpHTFBreakMarkers=true;
input int InpHTFBreakHistory=8; // Most recent marker groups, not a winner/loser selection.''')
    replace('input ulong InpMagic=3322261028;', 'input ulong InpMagic=3322261029;')
    replace('input string InpRunTag="wave33_htf_structure_v193";', 'input string InpRunTag="wave33_htf_breakout_v194";')
    replace('CWave33HTFObserver g_htf;', 'CWave33HTFBreakObserver g_htf;')
    anchor='value+="|"+DoubleToString(InpHTFTouchPoints,16)+"|"+(string)InpHTFRetestBars;'
    replace(anchor, anchor+'''
   value+="|HTF_BREAK_VIEW_V1|"+(string)InpHTFFocusView+"|"+(string)InpHTFChartBreaks+"|"+(string)InpHTFBreakMarkers+"|"+(string)InpHTFBreakHistory;''')
    replace('FileWrite(file,"ea_version","1.93")', 'FileWrite(file,"ea_version","1.94")')
    anchor='FileWrite(file,"htf_display","coloured projection starts at availability; optional grey source connectors are retrospective evidence; finite endpoints and current lines by default");'
    replace(anchor, anchor+'''
   FileWrite(file,"htf_focus_view",InpHTFFocusView);FileWrite(file,"htf_chart_breaks",InpHTFChartBreaks);
   FileWrite(file,"htf_break_markers",InpHTFBreakMarkers);FileWrite(file,"htf_break_history",InpHTFBreakHistory);
   FileWrite(file,"htf_chart_break_policy","closed chart candle before HTF update; line known before chart candle; no bootstrap/gap replay; chart marker does not confirm source TF");
   FileWrite(file,"htf_marker_policy","known-at arrow, frozen finite line; group same source/stage/time/direction; retain latest N groups; chronological CSV remains complete");''')
    replace('InpHTFForwardChartBars<1 || InpHTFForwardChartBars>100 || InpHTFRetestBars<1 || InpHTFRetestBars>200 ||',
            'InpHTFForwardChartBars<1 || InpHTFForwardChartBars>100 || InpHTFRetestBars<1 || InpHTFRetestBars>200 ||\n      InpHTFBreakHistory<1 || InpHTFBreakHistory>64 ||')
    anchor='if(MQLInfoInteger(MQL_TESTER) && W33HTFRunCoreTests()!=0)'
    replace(anchor, '''if(MQLInfoInteger(MQL_TESTER) && W33HTFRunBreakoutPolicyTests()!=0)
     {Print("INIT_HTF_BREAKOUT_POLICY_TEST_FAILED");return INIT_FAILED;}
   '''+anchor)
    replace('InpHTFLabels,InpHTFSourceLinks,InpHTFKeepHistory))',
            'InpHTFLabels,InpHTFSourceLinks,InpHTFKeepHistory,InpHTFFocusView,InpHTFChartBreaks,InpHTFBreakMarkers,InpHTFBreakHistory))')
    replace('last=TimeCurrent();Panel();g_display.Layout();',
            'last=TimeCurrent();Panel();g_display.Layout(g_htf.TakeLayoutDirty());')
    if TARGET.exists():
        assert TARGET.read_text(encoding='utf-8') == text, 'Do not overwrite hand edits'
    else:
        TARGET.write_text(text, encoding='utf-8', newline='\n')
    (QA/'ea.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True), text.splitlines(True), fromfile=BASE.name, tofile=TARGET.name)),encoding='utf-8')
    old = ROOT/'mql/Include/Wave33Visual/HTFStructureObserver.mqh'
    new = ROOT/'mql/Include/Wave33Visual/HTFStructureBreakObserver.mqh'
    (QA/'observer.patch').write_text(''.join(difflib.unified_diff(old.read_text(encoding='utf-8').splitlines(True),new.read_text(encoding='utf-8').splitlines(True),fromfile=old.name,tofile=new.name)),encoding='utf-8')
    presets=[]
    for label in ['A','B']:
        source=ROOT/f'presets/wave33/Wave33HTFStructure_v193_{label}_DIAGNOSTIC.set'
        values=dict(line.split('=',1) for line in source.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
        values.update({'InpHTFFocusView':'true','InpHTFChartBreaks':'true','InpHTFBreakMarkers':'true','InpHTFBreakHistory':'8',
                       'InpHTFLabels':'true','InpHTFSourceLinks':'false','InpHTFKeepHistory':'false','InpChopLabels':'false',
                       'InpEnableTesterOrders':'false','InpMagic':'3322261029','InpRunTag':f'wave33_htf_breakout_v194_{label.lower()}_diag'})
        path=ROOT/f'presets/wave33/Wave33HTFBreakout_v194_{label}_DIAGNOSTIC.set'
        content='\n'.join(f'{k}={v}' for k,v in values.items())+'\n'
        if path.exists():
            assert path.read_text(encoding='utf-8') == content
        else:
            path.write_text(content,encoding='utf-8',newline='\n')
        presets.append(path.relative_to(ROOT).as_posix())
    metadata={'baseline':BASE.relative_to(ROOT).as_posix(),'baseline_sha256':hashlib.sha256(BASE.read_bytes()).hexdigest(),
              'target':TARGET.relative_to(ROOT).as_posix(),'target_sha256':hashlib.sha256(TARGET.read_bytes()).hexdigest(),
              'replacements':len(changes),'presets':presets,'trade_filters_added':False,'native_execution':False}
    (QA/'build_source.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(metadata,indent=2))


if __name__=='__main__':
    main()
