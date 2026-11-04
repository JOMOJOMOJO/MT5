"""Offline audit. Compilation/static PASS is not native runtime or visual PASS."""
from pathlib import Path
import hashlib
import json
import re
from verify_htf_observer_source import arguments

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_htf_breakout_20261028'


def main():
    checks={}
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    manifest=json.loads((QA/'protected_before.json').read_text())
    changed=[p for p,v in manifest.items() if not (ROOT/p).exists() or sha(ROOT/p)!=v]
    checks['preserved_sources_binaries_presets']={'pass':not changed,'count':len(manifest),'changed':changed}
    read=lambda name:(ROOT/name).read_text(encoding='utf-8-sig')
    base=read('mql/Experts/Wave33HTFStructureVerifier.mq5')
    target=read('mql/Experts/Wave33HTFBreakoutVerifier.mq5')
    old=read('mql/Include/Wave33Visual/HTFStructureObserver.mqh')
    new=read('mql/Include/Wave33Visual/HTFStructureBreakObserver.mqh')
    display=read('mql/Include/Wave33Visual/HTFBreakoutDisplay.mqh')
    policy=read('mql/Include/Wave33Visual/HTFBreakoutPolicy.mqh')
    part=lambda s,a,b:s[s.index(a):s.index(b,s.index(a))]
    checks['trade_plan_unchanged']={'pass':part(base,'bool Plan(','bool PositionBusy(')==part(target,'bool Plan(','bool PositionBusy(')}
    checks['signal_handling_unchanged']={'pass':part(base,'void HandleSignal(','void FeedClosed(')==part(target,'void HandleSignal(','void FeedClosed(')}
    checks['source_crossing_semantics_unchanged']={'pass':part(old,'void ObserveBar(','public:')==part(new,'void ObserveBar(','public:').replace('         m_break_view.Event(line,bar,direction,true);\n','')}
    checks['source_retest_unchanged']={'pass':part(old,'void Retests(','void ObserveBar(')==part(new,'void Retests(','void ObserveBar(')}
    checks['signal_snapshot_unchanged']={'pass':part(old,'void Snapshot(','void Close(')==part(new,'void Snapshot(','void Close(')}
    update=part(new,'void Update(','void Snapshot(')
    checks['chart_cross_before_htf_publication']={'pass':update.index('ObserveChartClose(now)')<update.index('m_core[frame].Feed(bar)')}
    chart=part(new,'void ObserveChartClose(','void RememberBreak(')
    checks['bootstrap_gaps_and_causal_availability']={'pass':'if(first)return;' in chart and
        'previous_observed_close!=bar.time' in chart and 'rates[0].time+seconds!=bar.time' in chart and
        'line.known_at>bar.time' in policy and 'previous_closed_at!=bar.time' in policy and
        'bar.known_at<bar.closed_at' in policy}
    checks['view_never_orders_or_queries_history']={'pass':not re.search(r'\b(?:OrderSend|OrderSendAsync|OrderCheck|PositionClose|CopyRates|Plan)\s*\(',display+policy)}
    checks['frozen_bounded_visuals']={'pass':'m_marks[slot].line=line' in display and 'slot<m_limit' in display and
        'm_marks[i].serial<m_marks[slot].serial' in display and 'OBJPROP_RAY_LEFT,false' in display and 'OBJPROP_RAY_RIGHT,false' in display}
    checks['shared_label_layout_dirtied']={'pass':'g_display.Layout(g_htf.TakeLayoutDirty())' in target and
        'm_prefix=prefix+"BREAK_"' in display and 'm_prefix=prefix+"HTF_"' in new}
    calls=[arguments(new,m.end()) for m in re.finditer(r'FileWrite\(',new)]
    counts=[len(args)-1 for args in calls if args[0]=='m_file']
    checks['csv_29_columns_and_tf_separation']={'pass':counts==[29,29] and
        '"evaluated_tf","evaluated_bar_closed_at"' in new and 'T(source_last_closed)' in new,
        'field_counts':counts}
    inputs=set(re.findall(r'input\s+\w+\s+(Inp\w+)\s*=',target))
    for label,pattern in [('A','0'),('B','1')]:
        p=ROOT/f'presets/wave33/Wave33HTFBreakout_v194_{label}_DIAGNOSTIC.set'
        values=dict(line.split('=',1) for line in p.read_text().splitlines() if '=' in line)
        checks[f'preset_{label}']={'pass':set(values)<=inputs and values['InpEnableTesterOrders']=='false' and
            values['InpPattern']==pattern and values['InpHTFFocusView']=='true' and values['InpHTFSourceLinks']=='false'}
    binaries={}
    for name,log,binary in [('ea','ea.log','mql/Experts/Wave33HTFBreakoutVerifier.ex5'),
                            ('policy','policy_tests.log','mql/Scripts/tests/Wave33HTFBreakoutPolicyTests.ex5')]:
        content=(QA/'compile'/log).read_text(encoding='utf-16')
        result=next((line for line in content.splitlines() if line.startswith('Result:')),'')
        path=ROOT/binary
        checks[f'compile_{name}']={'pass':'Result: 0 errors, 0 warnings' in result and path.exists(),'result':result}
        if path.exists():binaries[binary]={'sha256':sha(path),'bytes':path.stat().st_size}
    fixtures=read('mql/Include/Wave33Visual/HTFBreakoutPolicyTests.mqh').count('W33HTFBreakTestCheck(')-1
    ok=all(c['pass'] for c in checks.values())
    result={'status':'STATIC_BUILD_PASS' if ok else 'FAIL','checks':checks,'binaries':binaries,
            'shared_synthetic_checks':fixtures,'native_tests_executed':False,'native_visual_review':'PENDING',
            'mt5_or_ea_started':False,'trade_parity':'NOT_EXECUTED',
            'preview':'Synthetic schematic only; not an MT5 screenshot or market/trade evidence.'}
    (QA/'source_audit.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if ok else 1)


if __name__=='__main__':
    main()
