"""Create separate v1.95 static wave-context EA. No MT5/EA launch."""
from pathlib import Path
import difflib
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_htf_wave_snapshot_20261028'
BASE=ROOT/'mql/Experts/Wave33HTFBreakoutVerifier.mq5'
TARGET=ROOT/'mql/Experts/Wave33HTFWaveSnapshotVerifier.mq5'


def main():
    QA.mkdir(parents=True,exist_ok=True)
    original=BASE.read_text(encoding='utf-8-sig');text=original;changes=[]

    def replace(a,b):
        nonlocal text
        assert text.count(a)==1,a
        text=text.replace(a,b);changes.append(a)

    replace('#property version "1.94"','#property version "1.95"')
    replace('#property description "Wave33 readable chart/source closed break markers; observation only; v192 trading baseline."',
            '#property description "Wave33 static HTF snapshots at blue W1; native A/B provenance; v192 trading baseline."')
    replace('#include "../Include/Wave33Visual/HTFStructureBreakObserver.mqh"',
            '#include "../Include/Wave33Visual/HTFWaveSnapshotObserver.mqh"')
    replace('input bool InpHTFSourceLinks=false;','input bool InpHTFSourceLinks=true;')
    replace('input int InpHTFForwardChartBars=12;','input int InpHTFForwardChartBars=480;')
    replace('input int InpHTFBreakHistory=8;', '''input int InpHTFBreakHistory=4;''')
    anchor='input bool InpHTFFocusView=true;'
    replace(anchor,'''input int InpHTFWaveSnapshotHistory=3;
input bool InpHTFVerifySourcePoints=true; // Check actual native source candles only at capture.
'''+anchor)
    replace('input bool InpReadableLabels=true;','input bool InpReadableLabels=false;')
    replace('input ulong InpMagic=3322261029;','input ulong InpMagic=3322261030;')
    replace('input string InpRunTag="wave33_htf_breakout_v194";','input string InpRunTag="wave33_htf_wave_snapshot_v195";')
    replace('CWave33HTFBreakObserver g_htf;','CWave33HTFWaveObserver g_htf;')
    anchor='value+="|HTF_BREAK_VIEW_V1|"+(string)InpHTFFocusView+"|"+(string)InpHTFChartBreaks+"|"+(string)InpHTFBreakMarkers+"|"+(string)InpHTFBreakHistory;'
    replace(anchor,anchor+'''
   value+="|WAVE1_FROZEN_STATIC_V1|"+(string)InpHTFWaveSnapshotHistory+"|"+(string)InpHTFVerifySourcePoints;''')
    replace('g_ledger.Write(e);g_display.Event(e);DayTradeHideTarget(e.setup);',
            'g_ledger.Write(e);g_htf.WaveEvent(e);g_display.Event(e);DayTradeHideTarget(e.setup);')
    replace('void Panel()\n  {','void Panel()\n  {\n   if(!InpShowInfoPanel)return; // Avoid building a hidden panel every second.')
    replace('FileWrite(file,"ea_version","1.94")','FileWrite(file,"ea_version","1.95")')
    anchor='FileWrite(file,"htf_marker_policy","known-at arrow, frozen finite line; group same source/stage/time/direction; retain latest N groups; chronological CSV remains complete");'
    replace(anchor,'''FileWrite(file,"htf_marker_policy","only frozen Wave1 lines; latest snapshot per direction; stop on setup end or fixed display horizon; no entry filter");
   FileWrite(file,"htf_wave_snapshot_history",InpHTFWaveSnapshotHistory);FileWrite(file,"htf_verify_source_points",InpHTFVerifySourcePoints);
   FileWrite(file,"htf_capture_events","WAVE1_PEAK_CONFIRMED or WAVE1_EXTENDED_CONFIRMED; same publication as blue W1; snapshot immutable");
   FileWrite(file,"htf_static_display","source A/B dates and prices; grey retrospective connector; solid effective line from snapshot; no per-chart-bar redraw");
   FileWrite(file,"htf_csv_schema","v195: 29 columns with explicit CSV quoting; source point audit in separate 15-column CSV");''')
    replace('InpHTFForwardChartBars<1 || InpHTFForwardChartBars>100 ||',
            'InpHTFForwardChartBars<1 || InpHTFForwardChartBars>10000 ||\n      InpHTFWaveSnapshotHistory<1 || InpHTFWaveSnapshotHistory>100 ||')
    replace('InpHTFFocusView,InpHTFChartBreaks,InpHTFBreakMarkers,InpHTFBreakHistory))',
            'InpHTFFocusView,InpHTFChartBreaks,InpHTFBreakMarkers,InpHTFBreakHistory,InpHTFWaveSnapshotHistory,InpHTFVerifySourcePoints))')
    replace('Panel();g_display.Layout(g_htf.TakeLayoutDirty());','Panel();if(InpReadableLabels)g_display.Layout(g_htf.TakeLayoutDirty());')
    replace('if(g_ready && id==CHARTEVENT_CHART_CHANGE)g_display.Layout(true);',
            'if(g_ready && InpReadableLabels && id==CHARTEVENT_CHART_CHANGE)g_display.Layout(true);')
    if TARGET.exists():assert TARGET.read_text(encoding='utf-8')==text,'Do not overwrite hand edits'
    else:TARGET.write_text(text,encoding='utf-8',newline='\n')
    (QA/'ea.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile=BASE.name,tofile=TARGET.name)),encoding='utf-8')
    old=ROOT/'mql/Include/Wave33Visual/HTFStructureBreakObserver.mqh';new=ROOT/'mql/Include/Wave33Visual/HTFWaveSnapshotObserver.mqh'
    (QA/'observer.patch').write_text(''.join(difflib.unified_diff(old.read_text(encoding='utf-8').splitlines(True),new.read_text(encoding='utf-8').splitlines(True),fromfile=old.name,tofile=new.name)),encoding='utf-8')
    presets=[]
    for label in ['A','B']:
        p=ROOT/f'presets/wave33/Wave33HTFBreakout_v194_{label}_DIAGNOSTIC.set'
        values=dict(line.split('=',1) for line in p.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
        values.update({'InpReadableLabels':'false','InpHTFSourceLinks':'true','InpHTFForwardChartBars':'480',
                       'InpHTFWaveSnapshotHistory':'3','InpHTFVerifySourcePoints':'true','InpHTFBreakHistory':'4',
                       'InpEnableTesterOrders':'false','InpMagic':'3322261030','InpRunTag':f'wave33_htf_wave_snapshot_v195_{label.lower()}_diag'})
        p=ROOT/f'presets/wave33/Wave33HTFWaveSnapshot_v195_{label}_DIAGNOSTIC.set'
        content='\n'.join(f'{k}={v}' for k,v in values.items())+'\n'
        if p.exists():assert p.read_text(encoding='utf-8')==content
        else:p.write_text(content,encoding='utf-8',newline='\n')
        presets.append(p.relative_to(ROOT).as_posix())
    metadata={'baseline':BASE.relative_to(ROOT).as_posix(),'baseline_sha256':hashlib.sha256(BASE.read_bytes()).hexdigest(),
              'target':TARGET.relative_to(ROOT).as_posix(),'target_sha256':hashlib.sha256(TARGET.read_bytes()).hexdigest(),
              'replacements':len(changes),'presets':presets,'trade_filters_added':False,'native_execution':False}
    (QA/'build_source.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(metadata,indent=2))


if __name__=='__main__':main()
