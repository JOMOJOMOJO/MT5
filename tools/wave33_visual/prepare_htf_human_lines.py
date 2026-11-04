"""Create an isolated W2-only human-convention context view; never run MT5."""
from pathlib import Path
import difflib
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_htf_human_lines_20261029'


def once(text,old,new):
    assert text.count(old)==1,(old,text.count(old))
    return text.replace(old,new)


def target(old,new,text):
    dest=ROOT/new
    if dest.exists():
        assert dest.read_text(encoding='utf-8-sig')==text,f'Preserve hand edits: {new}'
    else:dest.write_text(text,encoding='utf-8',newline='\n')
    patch=''.join(difflib.unified_diff((ROOT/old).read_text(encoding='utf-8-sig').splitlines(True),text.splitlines(True),fromfile=old,tofile=new))
    (QA/'patches'/f'{dest.stem}.patch').write_text(patch,encoding='utf-8')


def main():
    (QA/'patches').mkdir(parents=True,exist_ok=True)
    (QA/'build').mkdir(exist_ok=True)
    old='mql/Include/Wave33Visual/HTFChannelSnapshotObserver.mqh'
    text=(ROOT/old).read_text(encoding='utf-8-sig')
    for a,b in [('WAVE33_HTF_CHANNEL_SNAPSHOT_OBSERVER_MQH','WAVE33_HTF_HUMAN_OBSERVER_MQH'),
                ('CWave33HTFChannelObserver','CWave33HTFHumanObserver'),('CWave33HTFCore m_core','CWave33HTFHumanCore m_core'),
                ('CWave33HTFChannelSnapshotDisplay','CWave33HTFHumanDisplay'),('HTFChannelSnapshotDisplay.mqh','HTFHumanDisplay.mqh')]:text=text.replace(a,b)
    text=once(text,'#include "HTFStructureCore.mqh"','#include "HTFHumanCore.mqh"\n#include "HTFHumanSelection.mqh"')
    text=once(text,'   datetime captured_at,expires;','   datetime captured_at,expires;\n   string human_detail;')
    text=once(text,'      FileWrite(m_file,W33CSVCell(event),T(at),',
        '      string quality="";for(int frame=0;frame<2;frame++)if(m_tf[frame]==line.tf)quality=m_core[frame].Describe(line);\n      FileWrite(m_file,W33CSVCell(event),T(at),')
    text=once(text,'W33CSVCell(state),W33CSVCell(detail),','W33CSVCell(state),W33CSVCell(detail+" | "+quality),')
    text=once(text,'+" filter=OFF";}','+" filter=OFF | frozen_quality="+frozen.human_detail;}')
    text=once(text,'      m_capture_moment=capture_moment;m_channel_pairs=channel_pairs;',
        '      if(capture_moment!=W33_HTF_W2_REVERSAL_CONFIRMED)return false;\n      m_capture_moment=W33_HTF_W2_REVERSAL_CONFIRMED;m_channel_pairs=channel_pairs;')
    text=once(text,'m_core[i].Configure(m_tf[i],left,right,history)',
        'm_core[i].Configure(m_tf[i],left,right,history,MathMax(_Point,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE)))')
    text=once(text,'      bool capture=W33HTFShouldCapture(m_capture_moment,event);',
        '      bool capture=event.event_type=="SIGNAL" && W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event);')
    text=once(text,'W33HTFLine lines[];m_core[frame].Lines(lines);int selected[],nearest=-1,merged=-1;\n         int selected_count=W33HTFSelectChannelSnapshot(lines,reference,at,_Point,m_focus,m_channel_pairs,selected,nearest,merged);',
        'W33HTFLine lines[];m_core[frame].Lines(lines);int selected[];string aliases[];\n         int selected_count=W33HTFSelectHumanSnapshot(lines,at,_Point,m_focus,m_channel_pairs,selected,aliases);')
    text=once(text,'m_frozen[n].direction=setup.direction;m_frozen[n].frame=frame;m_frozen[n].captured_at=at;',
        'm_frozen[n].direction=setup.direction;m_frozen[n].frame=frame;m_frozen[n].captured_at=at;\n            m_frozen[n].human_detail=m_core[frame].Describe(line);')
    text=once(text,'string focus_alias=i==merged?lines[nearest].id:"";','string focus_alias=aliases[pick];')
    text=once(text,'" focus_line_id="+(nearest>=0?Key(lines[nearest]):"")+" merged_focus_line_id="+(focus_alias!=""?W33Hash(focus_alias):"");',
        '" focus_policy=SUPPORT_AND_RESISTANCE_PLUS_CHANNEL merged_focus_line_id="+(focus_alias!=""?W33Hash(focus_alias):"");')
    text=once(text,'m_wave_view.Capture(setup,line,at,focus_alias,pair_selected && !pair_failed);',
        'W33HTFHumanQuality quality;ZeroMemory(quality);m_core[frame].Quality(line,quality);\n            m_wave_view.Capture(setup,line,at,focus_alias,pair_selected && !pair_failed,quality.touches,quality.broken_at,m_core[frame].Describe(line));')
    text=once(text,'"latest confirmed pivot construction; no replayed break signals"','"human exterior line construction; no replayed break signals"')
    target(old,'mql/Include/Wave33Visual/HTFHumanObserver.mqh',text)

    old='mql/Include/Wave33Visual/HTFChannelSnapshotDisplay.mqh'
    text=(ROOT/old).read_text(encoding='utf-8-sig')
    text=text.replace('WAVE33_HTF_CHANNEL_SNAPSHOT_DISPLAY_MQH','WAVE33_HTF_HUMAN_DISPLAY_MQH').replace('CWave33HTFChannelSnapshotDisplay','CWave33HTFHumanDisplay')
    text=once(text,'const color ink,const string short_setup,const string tip,const bool merged_focus)',
        'const color ink,const string short_setup,const string tip,const bool merged_focus,const string quality_status)')
    text=once(text,'string caption=TF(line.tf)+" "+Kind(line)+(merged_focus?" / TL":"");',
        'string caption=TF(line.tf)+" "+Kind(line)+(merged_focus?" / TL":"")+" "+quality_status;')
    text=once(text,'const datetime observed_at,const string focus_alias="",const bool shared_channel_evidence=false)',
        'const datetime observed_at,const string focus_alias="",const bool shared_channel_evidence=false,\n                const int touches=2,const datetime broken_at=0,const string quality_detail="")')
    text=once(text,'      color ink=Ink(line.tf);',
        '''      bool channel=StringFind(line.kind,"CHANNEL_")==0;
      string quality_status=(channel?"基線":"")+(broken_at>0?"突破済(旧線)":(touches>=3?"3点確認":"2点候補"));
      if(StringFind(line.kind,"HORIZONTAL_")==0)quality_status="直近確定水平";
      tip+="\\nHuman rule assessment: "+quality_detail+"\\nStatus assessed at W2, not a historical availability assertion or a trade filter.";
      color ink=broken_at>0?clrDarkGray:Ink(line.tf);''')
    text=once(text,'Segment(name+"L",observed_at,effective_start,end,effective_end,ink,STYLE_SOLID,2,tip);',
        'Segment(name+"L",observed_at,effective_start,end,effective_end,ink,broken_at>0?STYLE_DASH:STYLE_SOLID,2,tip);')
    text=once(text,'TF(line.tf)+" CH平行 C ["+short_setup+"]"+(focus_alias!=""?" / TL":"")',
        'TF(line.tf)+" CH平行 C ["+short_setup+"] "+quality_status+(focus_alias!=""?" / TL":"")')
    text=once(text,'SourceSummary(name,line,observed_at,effective_start,source_a,source_b,ink,short_setup,tip,focus_alias!="");',
        'SourceSummary(name,line,observed_at,effective_start,source_a,source_b,ink,short_setup,tip,focus_alias!="",quality_status);')
    target(old,'mql/Include/Wave33Visual/HTFHumanDisplay.mqh',text)

    old='mql/Experts/Wave33H1BreakoutWaitVerifier.mq5'
    text=(ROOT/old).read_text(encoding='utf-8-sig')
    for a,b in [('"1.98"','"1.99"'),('1.98_FULL_FIXED_1R','1.99_HUMAN_HTF_VIEW_FIXED_1R'),
                ('wave33_h1_breakout_wait_v198','wave33_htf_human_lines_v199'),('3322261029','3322261033'),
                ('HTFChannelSnapshotObserver.mqh','HTFHumanObserver.mqh'),('CWave33HTFChannelObserver','CWave33HTFHumanObserver')]:text=text.replace(a,b)
    line=next(x for x in text.splitlines() if x.startswith('#property description'))
    text=once(text,line,'#property description "Wave33 human-convention exterior HTF support/resistance and paired channels; W2-only static view; fixed-1R OFF baseline."')
    text=once(text,'#include "../Include/Wave33Visual/HTFStructureCoreTests.mqh"',
        '#include "../Include/Wave33Visual/HTFStructureCoreTests.mqh"\n#include "../Include/Wave33Visual/HTFHumanCoreTests.mqh"')
    text=once(text,'input bool InpH1BreakoutWait=true; // ON/OFF is the only A/B policy difference.',
        'input bool InpH1BreakoutWait=false; // Human geometry is observation-only. This version rejects true.')
    text=once(text,'input bool InpHTFFocusView=true; // Nearest diagonal plus confirmed channel pair; all context lines logged.',
        'input bool InpHTFFocusView=true; // Exterior support and resistance plus channel; quality is explicit, no trade filter.')
    text=once(text,'// ② reversal SIGNAL, never backdated to its extreme.',
        '// W2-only view: setting W1 is rejected, never backdated to its extreme.')
    text=once(text,'int OnInit()\n  {',
        '''int OnInit()
  {
   if(InpHTFCaptureMoment!=W33_HTF_W2_REVERSAL_CONFIRMED || InpH1BreakoutWait)
     {Print("v199 requires W2 capture=1 and H1BreakoutWait=false. Human geometry is observation only.");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunHumanCoreTests()!=0)
     {Print("INIT_HTF_HUMAN_CORE_TEST_FAILED");return INIT_FAILED;}''')
    text=once(text,'OBSERVATION_ONLY; latest confirmed high/low horizontals; last2 same-side trend lines; one deterministic parallel channel; all source+availability logged',
        'OBSERVATION_ONLY; confirmed rising-low support/falling-high resistance; exterior endpoint-body check; bounded12-pivot pairs; 2-point provisional or independent third touch; broken explicit; W2 only')
    text=once(text,'focus: nearest diagonal plus matched BASE/PARALLEL; coincident focus merged as alias; at most 3/TF; no invented channel; full view unchanged',
        'focus: exterior support and resistance or horizontal fallback plus paired BASE/PARALLEL; same anchored geometry merged; channel quality describes BASE; no invented channel')
    text=once(text,'FileWrite(file,"htf_static_display",',
        'FileWrite(file,"htf_human_geometry","HUMAN_V1; ATR14=SMA(TR); tolerance=max(tick,0.05ATR14); min_anchor_bars=left+right+1; candidate_pivots=12; endpoints open@bar_time close@closed_at; touches assessed at snapshot; no future knowledge");\n   FileWrite(file,"htf_static_display",')
    target(old,'mql/Experts/Wave33HTFHumanLinesVerifier.mq5',text)
    for label in ['A','B']:
        p=ROOT/f'presets/wave33/Wave33H1BreakoutWait_v198_{label}_OFF.set'
        content=p.read_text(encoding='utf-8-sig').replace('3322261029','3322261033').replace('wave33_h1_breakout_wait_v198','wave33_htf_human_lines_v199')
        content=once(content,'InpDraw=false','InpDraw=true');content=once(content,'InpHTFDraw=false','InpHTFDraw=true')
        dest=ROOT/f'presets/wave33/Wave33HTFHumanLines_v199_{label}_VISUAL.set'
        if dest.exists():assert dest.read_text(encoding='utf-8-sig')==content
        else:dest.write_text(content,encoding='utf-8',newline='\n')
    manifest={'version':'1.99','source':'Wave33H1BreakoutWaitVerifier v1.98 OFF fixed1R',
        'target':'mql/Experts/Wave33HTFHumanLinesVerifier.mq5','capture':'W2_SIGNAL_ONLY',
        'new_trade_filter':False,'h1_wait_allowed':False,'native_or_tester_launched':False,
        'build':'PENDING','native_tests':'PENDING','native_visual':'PENDING',
        'source_sha256':hashlib.sha256((ROOT/'mql/Experts/Wave33HTFHumanLinesVerifier.mq5').read_bytes()).hexdigest()}
    (QA/'build/source.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,indent=2))


if __name__=='__main__':main()
