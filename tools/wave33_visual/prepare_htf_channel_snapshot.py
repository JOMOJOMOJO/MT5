"""Generate isolated v1.97 observation EA from v1.96. Does not execute MT5."""
from pathlib import Path
import difflib
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'reports/qa/w33_htf_channel_snapshot_20261028'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def target(old, new, text):
    path = ROOT / new
    if path.exists():
        assert path.read_text(encoding='utf-8-sig') == text, f'Do not overwrite hand edits: {new}'
    else:
        path.write_text(text, encoding='utf-8', newline='\n')
    before = (ROOT / old).read_text(encoding='utf-8-sig')
    patch = ''.join(difflib.unified_diff(before.splitlines(True), text.splitlines(True), fromfile=old, tofile=new))
    (QA / 'patches' / (path.stem + '.patch')).write_text(patch, encoding='utf-8')


def main():
    (QA / 'patches').mkdir(parents=True, exist_ok=True)
    (QA / 'build').mkdir(exist_ok=True)
    manifest = QA / 'build/protected_before.json'
    if not manifest.exists():
        protected = [*ROOT.glob('mql/Include/Wave33Visual/*.mqh'),
                     *ROOT.glob('mql/Experts/Wave33*.mq5'), *ROOT.glob('mql/Experts/Wave33*.ex5'),
                     *ROOT.glob('presets/wave33/Wave33HTF*.set')]
        protected = [p for p in protected if not any(s in p.name for s in ['ChannelSnapshot', 'ChannelSelection'])]
        manifest.write_text(json.dumps({p.relative_to(ROOT).as_posix(): sha(p) for p in protected}, indent=2)+'\n', encoding='utf-8')

    old = 'mql/Include/Wave33Visual/HTFWave2SnapshotObserver.mqh'
    text = (ROOT / old).read_text(encoding='utf-8-sig')
    text = text.replace('WAVE33_HTF_WAVE2_SNAPSHOT_OBSERVER_MQH', 'WAVE33_HTF_CHANNEL_SNAPSHOT_OBSERVER_MQH')
    text = text.replace('CWave33HTFWave2Observer', 'CWave33HTFChannelObserver')
    text = text.replace('CWave33HTFWave2SnapshotDisplay', 'CWave33HTFChannelSnapshotDisplay')
    text = once(text, '#include "HTFWave2SnapshotDisplay.mqh"', '#include "HTFChannelSnapshotDisplay.mqh"\n#include "HTFChannelSelection.mqh"')
    text = once(text, 'bool m_focus,m_chart_breaks,m_layout_dirty;', 'bool m_focus,m_chart_breaks,m_layout_dirty,m_channel_pairs;')
    start = text.index('   int FocusIndex(')
    end = text.index('   void ObserveFrozenSource(', start)
    text = text[:start]+text[end:]
    text = once(text, 'const W33HTFSnapshotMoment capture_moment)', 'const W33HTFSnapshotMoment capture_moment,const bool channel_pairs)')
    text = once(text, 'm_capture_moment=capture_moment;', 'm_capture_moment=capture_moment;m_channel_pairs=channel_pairs;')
    text = once(text, 'W33HTFLine lines[];m_core[frame].Lines(lines);int chosen=FocusIndex(lines,reference,at);\n         if(chosen<0)',
        '''W33HTFLine lines[];m_core[frame].Lines(lines);int selected[],nearest=-1,merged=-1;
         int selected_count=W33HTFSelectChannelSnapshot(lines,reference,at,_Point,m_focus,m_channel_pairs,selected,nearest,merged);
         if(selected_count==0)''')
    text = once(text, '''         for(int i=0;i<ArraySize(lines);i++)
           {
            W33HTFLine line=lines[i];if(line.known_at>at || (m_focus && i!=chosen))continue;''',
        '''         // Verify every selected source before drawing. A failed native
         // channel side cannot leave a misleading single-sided channel.
         bool verified[];ArrayResize(verified,selected_count);bool pair_failed=false,pair_selected=false;
         for(int pick=0;pick<selected_count;pick++)
           {
            int i=selected[pick];verified[pick]=VerifySources(setup,lines[i],at);
            if(StringFind(lines[i].kind,"CHANNEL_")==0 && !verified[pick])pair_failed=true;
            for(int other=0;other<selected_count;other++)
               if(W33HTFChannelPair(lines[i],lines[selected[other]],at,_Point))pair_selected=true;
           }
         for(int pick=0;pick<selected_count;pick++)
           {
            int i=selected[pick];W33HTFLine line=lines[i];if(line.known_at>at)continue;''')
    text = once(text, 'if(!VerifySources(setup,line,at))', 'if(!verified[pick] || (m_focus && m_channel_pairs && pair_failed && StringFind(line.kind,"CHANNEL_")==0))')
    text = once(text, '"native source point audit failed; line not drawn; no entry filter"', '"native source point audit failed or paired boundary unavailable; line not drawn; no entry filter"')
    text = once(text, 'if(risk>0)detail+=', '''string focus_alias=i==merged?lines[nearest].id:"";
            detail+=" channel_pairs="+(m_channel_pairs?"ON":"OFF")+" selected_count="+IntegerToString(selected_count)+
               " focus_line_id="+(nearest>=0?Key(lines[nearest]):"")+" merged_focus_line_id="+(focus_alias!=""?W33Hash(focus_alias):"");
            if(risk>0)detail+=''')
    text = once(text, 'm_wave_view.Capture(setup,line,at);', 'm_wave_view.Capture(setup,line,at,focus_alias,pair_selected && !pair_failed);')
    target(old, 'mql/Include/Wave33Visual/HTFChannelSnapshotObserver.mqh', text)

    old = 'mql/Include/Wave33Visual/HTFWave2SnapshotDisplay.mqh'
    text = (ROOT / old).read_text(encoding='utf-8-sig')
    text = text.replace('WAVE33_HTF_WAVE2_SNAPSHOT_DISPLAY_MQH', 'WAVE33_HTF_CHANNEL_SNAPSHOT_DISPLAY_MQH')
    text = text.replace('CWave33HTFWave2SnapshotDisplay', 'CWave33HTFChannelSnapshotDisplay')
    text = once(text, 'string m_prefix,m_groups[],m_line_ids[],m_stage;', 'string m_prefix,m_groups[],m_line_ids[],m_stage,m_source_keys[];')
    text = once(text, 'm_groups[slot]=group;m_group_at[slot]=observed_at;m_line_ids[slot]="";return slot;', 'm_groups[slot]=group;m_group_at[slot]=observed_at;m_line_ids[slot]="";m_source_keys[slot]="";return slot;')
    text = once(text, 'const color ink,const string short_setup,const string tip)', 'const color ink,const string short_setup,const string tip,const bool merged_focus)')
    text = once(text, 'string caption=TF(line.tf)+" "+Kind(line);', 'string caption=TF(line.tf)+" "+Kind(line)+(merged_focus?" / TL":"");')
    text = once(text, 'ArrayResize(m_groups,m_history);ArrayResize(m_line_ids,m_history);', 'ArrayResize(m_groups,m_history);ArrayResize(m_line_ids,m_history);ArrayResize(m_source_keys,m_history);')
    text = once(text, 'm_groups[i]="";m_group_at[i]=0;m_line_ids[i]="";', 'm_groups[i]="";m_group_at[i]=0;m_line_ids[i]="";m_source_keys[i]="";')
    text = once(text, 'const datetime observed_at)\n     {\n      if(!m_enabled', 'const datetime observed_at,const string focus_alias="",const bool shared_channel_evidence=false)\n     {\n      if(!m_enabled')
    text = once(text, 'color ink=Ink(line.tf);', '''if(focus_alias!="")tip+="\\nMerged coincident nearest-focus geometry: "+focus_alias+"; channel provenance retained; no duplicate TL ink.";
      color ink=Ink(line.tf);''')
    text = once(text, 'SourceSummary(name,line,observed_at,effective_start,source_a,source_b,ink,short_setup,tip);\n      if(!m_sources)return;', '''// BASE and PARALLEL share real A/B/C. Render the evidence and its
      // multi-row caption once, with a compact label on the parallel side.
      if(line.channel_parallel && shared_channel_evidence)
         Text(name+"SIDE",observed_at,effective_start,TF(line.tf)+" CH平行 C ["+short_setup+"]"+(focus_alias!=""?" / TL":""),ink,ANCHOR_LEFT_UPPER,tip);
      else SourceSummary(name,line,observed_at,effective_start,source_a,source_b,ink,short_setup,tip,focus_alias!="");
      if(!m_sources)return;
      string source_key="\\n"+TF(line.tf)+"|"+(string)line.t1+"|"+P(source_a)+"|"+(string)line.t2+"|"+P(source_b)+
         "|"+(string)line.third_time+"|"+P(line.third_price)+"\\n";
      if(StringFind(m_source_keys[slot],source_key)>=0)return;
      m_source_keys[slot]+=source_key;''')
    target(old, 'mql/Include/Wave33Visual/HTFChannelSnapshotDisplay.mqh', text)

    old = 'mql/Experts/Wave33HTFWave2SnapshotVerifier.mq5'
    text = (ROOT / old).read_text(encoding='utf-8-sig')
    for a,b in [('"1.96"','"1.97"'),('3322261031','3322261032'),('wave33_htf_wave2_snapshot_v196','wave33_htf_channel_snapshot_v197'),
                ('CWave33HTFWave2Observer','CWave33HTFChannelObserver'),('HTFWave2SnapshotObserver.mqh','HTFChannelSnapshotObserver.mqh'),
                ('v196: 29 columns','v197: 29 columns')]:
        text=text.replace(a,b)
    text=once(text, '#property description "Wave33 static HTF snapshots at W2 reversal confirmation; native A/B provenance; v192 trading baseline."',
              '#property description "Wave33 W2 static HTF focus and paired channel boundaries; native A/B/C provenance; v192 trading baseline."')
    text=once(text, '#include "../Include/Wave33Visual/HTFSnapshotTimingTests.mqh"',
              '#include "../Include/Wave33Visual/HTFSnapshotTimingTests.mqh"\n#include "../Include/Wave33Visual/HTFChannelSelectionTests.mqh"')
    text=once(text, 'input bool InpHTFFocusView=true; // Nearest diagonal per source TF; all lines still logged.',
              'input bool InpHTFFocusView=true; // Nearest diagonal plus confirmed channel pair; all context lines logged.\ninput bool InpHTFChannelPairs=true; // Focus adds both channel boundaries; false retains the v196 focus selection.')
    text=once(text, 'value+="|WAVE_SNAPSHOT_MOMENT_V2|"+(string)InpHTFCaptureMoment;',
              'value+="|WAVE_SNAPSHOT_MOMENT_V2|"+(string)InpHTFCaptureMoment;\n   value+="|CHANNEL_PAIR_VIEW_V1|"+(string)InpHTFChannelPairs;')
    text=once(text, 'FileWrite(file,"htf_focus_view",InpHTFFocusView);',
              '''FileWrite(file,"htf_channel_pairs",InpHTFChannelPairs);
   FileWrite(file,"htf_channel_pair_policy","focus: nearest diagonal plus matched BASE/PARALLEL; coincident focus merged as alias; at most 3/TF; no invented channel; full view unchanged");
   FileWrite(file,"htf_channel_source_policy","real A/B base pivots, C opposite extreme; paired native checks before draw; static shared evidence once; no entry filter");
   FileWrite(file,"htf_focus_view",InpHTFFocusView);''')
    text=once(text, 'int OnInit()\n  {', '''int OnInit()
  {
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunChannelSelectionTests()!=0)
     {Print("INIT_HTF_CHANNEL_SELECTION_TEST_FAILED");return INIT_FAILED;}''')
    text=once(text, 'InpHTFVerifySourcePoints,InpHTFCaptureMoment))', 'InpHTFVerifySourcePoints,InpHTFCaptureMoment,InpHTFChannelPairs))')
    target(old, 'mql/Experts/Wave33HTFChannelSnapshotVerifier.mq5', text)
    for label in ['A','B']:
        source=ROOT / f'presets/wave33/Wave33HTFWave2Snapshot_v196_{label}_DIAGNOSTIC.set'
        content=source.read_text(encoding='utf-8-sig').replace('3322261031','3322261032').replace('wave33_htf_wave2_snapshot_v196','wave33_htf_channel_snapshot_v197')
        content+='InpHTFChannelPairs=true\n'
        path=ROOT / f'presets/wave33/Wave33HTFChannelSnapshot_v197_{label}_DIAGNOSTIC.set'
        if path.exists():assert path.read_text(encoding='utf-8-sig')==content
        else:path.write_text(content,encoding='utf-8',newline='\n')
    result={'version':'1.97','baseline':old,'target':'mql/Experts/Wave33HTFChannelSnapshotVerifier.mq5',
            'target_sha256':sha(ROOT / 'mql/Experts/Wave33HTFChannelSnapshotVerifier.mq5'),
            'native_execution':False,'trade_filters_added':False,'channel_pair_default':True,
            'focus_dedup_policy':'coincident nearest geometry becomes channel-side alias; distinct focus plus pair at most 3 per TF',
            'native_compile':'PENDING','native_visual':'PENDING'}
    (QA/'build/build_source.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
