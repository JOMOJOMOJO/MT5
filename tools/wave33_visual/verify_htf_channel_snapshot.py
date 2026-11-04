"""Offline v1.97 source/build audit. Does not execute MQL or launch MT5."""
from pathlib import Path
import hashlib
import json
import re
from verify_htf_observer_source import arguments

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'reports/qa/w33_htf_channel_snapshot_20261028'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return (ROOT / path).read_text(encoding='utf-8-sig')


def section(text, start, end):
    i=text.index(start)
    return text[i:text.index(end,i)]


def main():
    baseline='mql/Experts/Wave33HTFWave2SnapshotVerifier.mq5'
    target='mql/Experts/Wave33HTFChannelSnapshotVerifier.mq5'
    observer='mql/Include/Wave33Visual/HTFChannelSnapshotObserver.mqh'
    display='mql/Include/Wave33Visual/HTFChannelSnapshotDisplay.mqh'
    policy='mql/Include/Wave33Visual/HTFChannelSelection.mqh'
    tests='mql/Include/Wave33Visual/HTFChannelSelectionTests.mqh'
    old,new=read(baseline),read(target)
    ob,view,select,fixtures=map(read,[observer,display,policy,tests])
    checks={}
    protected=json.loads((QA/'build/protected_before.json').read_text(encoding='utf-8-sig'))
    changed=[p for p,v in protected.items() if not (ROOT/p).exists() or sha(ROOT/p)!=v]
    checks['protected_old_files']={'pass':not changed,'count':len(protected),'changed':changed}
    for name,start,end in [
        ('plan','bool Plan(','bool PositionBusy('),
        ('handle_signal','void HandleSignal(','void Drain('),
        ('closed_bar_feed','void FeedClosed(','void Panel('),
        ('opposite_exits','void ManageOppositeExits(','void Screenshot('),
    ]:
        a,b=section(old,start,end),section(new,start,end)
        checks['trade_'+name+'_identical']={'pass':a==b,'baseline_sha256':hashlib.sha256(a.encode()).hexdigest(),
            'target_sha256':hashlib.sha256(b.encode()).hexdigest(),'scope':'exact source section; no native trade-parity replay'}
    old_context=section(read('mql/Include/Wave33Visual/HTFWave2SnapshotObserver.mqh'),'   void Snapshot(','   void Close(')
    new_context=section(ob,'   void Snapshot(','   void Close(')
    checks['all_signal_line_channel_context_preserved']={'pass':old_context==new_context,
        'scope':'SIGNAL_LINE_CONTEXT and SIGNAL_CHANNEL_CONTEXT retained for all lines regardless of focus'}
    checks['default_observation_only']={'pass':
        'InpHTFChannelPairs=true' in new and 'InpEnableTesterOrders=false' in new and
        'InpHTFCaptureMoment=W33_HTF_W2_REVERSAL_CONFIRMED' in new and 'InpReadableLabels=false' in new and
        'CHANNEL_PAIR_VIEW_V1' in new and '3322261032' in new}
    checks['paired_selection_and_coincident_alias']={'pass':all(token in select for token in [
        'W33HTFChannelPair(lines[i],lines[j],at,tolerance)', 'W33HTFSameGeometry(lines[nearest],lines[base],tolerance)',
        'ArrayResize(selected,extra?3:2)', 'selected[n++]=base;selected[n]=parallel', 'if(!focus)',
        'base.third_known_at>at', 'base.known_at>at || parallel.known_at>at']) and
        'merged_focus_line_id=' in ob and 'focus_line_id=' in ob,
        'scope':'at most nearest plus one valid matched pair; no channel manufactured; focus alias retained in detail'}
    checks['native_sources_verified_before_draw']={'pass':
        ob.index('verified[pick]=VerifySources')<ob.index('m_wave_view.Capture(') and
        'pair_failed && StringFind(line.kind,"CHANNEL_")==0' in ob and
        'CopyRates(_Symbol,line.tf,source_at,1,bar)' in ob,
        'scope':'source-point audit code wired, default ON; no v197 runtime source checks executed'}
    checks['static_source_and_shared_pair_evidence']={'pass':
        'ObjectMove(' not in view and 'm_source_keys[slot]+=source_key' in view and
        'line.channel_parallel && shared_channel_evidence' in view and
        'source_a-=line.channel_direction*line.channel_width' in view and
        'source candle OPEN times' in view and 'snapshot_stage=' in view,
        'scope':'fixed captions and common A/B/C evidence; no tick-driven layout; visual review pending'}
    checks['causal_signal_snapshot_and_prospective_breaks']={'pass':
        'W33HTFShouldCapture(m_capture_moment,event)' in ob and 'W33Setup setup=event.setup;datetime at=event.at;' in ob and
        'frozen.captured_at<=bar.time' in ob and 'bar.closed_at<=frozen.expires' in ob and
        'WAVE1_EXTENSION_STARTED' in ob and ob.index('ObserveChartClose(now);')<ob.index('m_core[frame].Feed(bar)')}
    checks['no_order_decisions_in_new_observation_code']={'pass':not re.search(
        r'\b(?:OrderSend|OrderSendAsync|OrderCheck|PositionClose|Plan|MarkOrderSubmitted|FinishUnordered)\s*\(',ob+view+select)}
    calls=[arguments(ob,m.end()) for m in re.finditer(r'FileWrite\(',ob)]
    counts={handle:[len(v)-1 for v in calls if v[0]==handle] for handle in ['m_file','m_points_file']}
    checks['csv_29_15_preserved']={'pass':sorted(counts['m_file'])==[29,29] and sorted(counts['m_points_file'])==[15,15], 'counts':counts}
    input_names=set(re.findall(r'input\s+\w+\s+(Inp\w+)\s*=',new))
    for label,pattern in [('A','0'),('B','1')]:
        path=f'presets/wave33/Wave33HTFChannelSnapshot_v197_{label}_DIAGNOSTIC.set'
        values=dict(line.split('=',1) for line in read(path).splitlines() if '=' in line)
        required={'InpPattern':pattern,'InpHTFChannelPairs':'true','InpHTFCaptureMoment':'1',
            'InpHTFSourceLinks':'true','InpHTFVerifySourcePoints':'true','InpReadableLabels':'false',
            'InpEnableTesterOrders':'false','InpMagic':'3322261032'}
        checks[f'preset_{label}']={'pass':set(values)<=input_names and all(values.get(k)==v for k,v in required.items()),
                                 'unknown_inputs':sorted(set(values)-input_names),'required':required}
    fixture_count=len(re.findall(r'\bW33HTFChannelCheck\(',fixtures))-1
    checks['synthetic_fixtures_wired']={'pass':fixture_count>=14 and 'W33HTFRunChannelSelectionTests()!=0' in new,
        'fixture_checks_in_source':fixture_count,'native_execution':False}
    shared=[observer,display,policy,tests,'mql/Include/Wave33Visual/HTFStructureCore.mqh',
            'mql/Include/Wave33Visual/HTFSnapshotTiming.mqh','mql/Include/Wave33Visual/HTFSnapshotTimingTests.mqh']
    for name,source,logname,dependencies in [
        ('ea',target,'ea.log',[target]+shared),
        ('selection_tests','mql/Scripts/tests/Wave33HTFChannelSelectionTests.mq5','channel_selection_tests.log',
         ['mql/Scripts/tests/Wave33HTFChannelSelectionTests.mq5',policy,tests,'mql/Include/Wave33Visual/HTFStructureCore.mqh']),
    ]:
        log=QA/'compile'/logname;binary=(ROOT/source).with_suffix('.ex5')
        text=log.read_text(encoding='utf-16') if log.exists() else ''
        result=next((line for line in text.splitlines() if line.startswith('Result:')),'')
        newest=max((ROOT/p).stat().st_mtime_ns for p in dependencies)
        fresh=binary.exists() and log.exists() and min(binary.stat().st_mtime_ns,log.stat().st_mtime_ns)>=newest
        checks['compile_'+name]={'pass':'Result: 0 errors, 0 warnings' in result and fresh,'result':result,
            'source':source,'binary':binary.relative_to(ROOT).as_posix(),'binary_sha256':sha(binary) if binary.exists() else '',
            'fresh_for_sources':fresh,'native_execution':False}
    failed=[key for key,v in checks.items() if not v['pass']]
    result={'status':'FAIL' if failed else 'STATIC_BUILD_PASS','checks':checks,'failed':failed,
            'mt5_backtest_started':False,'native_runtime_executed':False,'native_test_execution':'NOT_EXECUTED',
            'visual_review':'PENDING','trade_parity_replay':'NOT_EXECUTED','profitability_or_filter_adoption':'NOT_CLAIMED'}
    (QA/'build/source_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':result['status'],'checks':len(checks),'failed':failed},indent=2))
    raise SystemExit(bool(failed))


if __name__=='__main__':main()
