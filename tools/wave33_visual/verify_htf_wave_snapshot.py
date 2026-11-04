"""Offline source/build/CSV/extract audit. Does not start MT5 or execute MQL."""
from pathlib import Path
import csv
import hashlib
import io
import json
import re
from verify_htf_observer_source import arguments

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'reports/qa/w33_htf_wave_snapshot_20261028'


def main():
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    read=lambda p:(ROOT/p).read_text(encoding='utf-8-sig')
    part=lambda s,a,b:s[s.index(a):s.index(b,s.index(a))]
    old=read('mql/Experts/Wave33HTFBreakoutVerifier.mq5');new=read('mql/Experts/Wave33HTFWaveSnapshotVerifier.mq5')
    observer=read('mql/Include/Wave33Visual/HTFWaveSnapshotObserver.mqh')
    view=read('mql/Include/Wave33Visual/HTFWaveSnapshotDisplay.mqh')
    checks={}
    protected=json.loads((QA/'protected_before.json').read_text())
    changed=[p for p,v in protected.items() if not (ROOT/p).exists() or sha(ROOT/p)!=v]
    checks['old_versions_preserved']={'pass':not changed,'count':len(protected),'changed':changed}
    for name,a,b in [('plan','bool Plan(','bool PositionBusy('),('signal','void HandleSignal(','void Drain('),
                     ('closed_bar_feed','void FeedClosed(','void Panel('),('opposite_exits','void ManageOppositeExits(','void Screenshot(')]:
        checks[f'trade_{name}_unchanged']={'pass':part(old,a,b)==part(new,a,b)}
    checks['blue_wave1_publication_hook']={'pass':'g_htf.WaveEvent(e);g_display.Event(e)' in new and
        'event.event_type=="WAVE1_PEAK_CONFIRMED" || event.event_type=="WAVE1_EXTENDED_CONFIRMED"' in observer}
    checks['static_only_display']={'pass':'DrawFrame(' not in observer and 'ObjectMove(' not in view and
        'input bool InpReadableLabels=false;' in new and 'if(!InpShowInfoPanel)return;' in new and
        'm_prefix="W33SRC_"' in view and 'm_group_at[i]==observed_at' in view}
    checks['frozen_known_time_lifecycle_horizon']={'pass':'m_frozen[n].line=line' in observer and
        'frozen.captured_at<=bar.time' in observer and 'bar.closed_at<=frozen.expires' in observer and
        'm_snapshot_lanes[lane].revision==frozen.revision' in observer}
    checks['native_source_price_and_bar_time_audit']={'pass':'CopyRates(_Symbol,line.tf,source_at,1,bar)' in observer and
        'bar[0].time==source_at' in observer and 'MathAbs(actual-price)<=tolerance' in observer and
        'WAVE1_LINE_SOURCE_UNAVAILABLE' in observer}
    checks['parallel_not_fake_market_pivots']={'pass':'source_a-=line.channel_direction*line.channel_width' in view and
        'source_b-=line.channel_direction*line.channel_width' in view and 'source candle OPEN times' in view}
    checks['display_no_orders']={'pass':not re.search(r'\b(?:OrderSend|OrderSendAsync|OrderCheck|PositionClose|CopyRates|Plan)\s*\(',view)}
    calls=[arguments(observer,m.end()) for m in re.finditer(r'FileWrite\(',observer)]
    counts={handle:[len(a)-1 for a in calls if a[0]==handle] for handle in ['m_file','m_points_file']}
    checks['csv_schema_counts']={'pass':sorted(counts['m_file'])==[29,29] and sorted(counts['m_points_file'])==[15,15], 'counts':counts}
    def cell(value):
        if not any(c in value for c in ';"\r\n'):return value
        return '"'+value.replace('"','""')+'"'
    vectors=['plain','a;b','a"b','a\r\nb','', 'a;b"c\nd','日本語;説明']
    for v in vectors:
        assert next(csv.reader(io.StringIO('guard;'+cell(v)+'\r\n',newline=''),delimiter=';'))==['guard',v]
    with (QA/'provenance/htf_line_extract.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f,delimiter=','))
    production=[r[1:] for r in rows]
    assert all(len(r)==29 for r in production)
    encoded='\r\n'.join(';'.join(cell(v) for v in r) for r in production)+'\r\n'
    assert list(csv.reader(io.StringIO(encoded,newline=''),delimiter=';'))==production
    (QA/'csv_roundtrip.csv').write_text(encoded,encoding='utf-8',newline='')
    checks['csv_roundtrip_offline']={'pass':True,'synthetic_vectors':len(vectors),'real_records':len(production)-1,
        'scope':'same escaping algorithm and real old payloads; not native MQL runtime execution'}
    manifest=json.loads((QA/'provenance/extract_manifest.json').read_text(encoding='utf-8'))
    # Extractor emits a per-artifact manifest; verify all recorded SHA256 values.
    hashes=[]
    for value in manifest.get('artifacts',[]):
        path=QA/'provenance'/value['file']
        hashes.append(path.exists() and sha(path)==value['sha256'])
    checks['frozen_provenance_manifest']={'pass':bool(hashes) and all(hashes),'files':len(hashes)}
    inputs=set(re.findall(r'input\s+\w+\s+(Inp\w+)\s*=',new))
    for label,pattern in [('A','0'),('B','1')]:
        p=ROOT/f'presets/wave33/Wave33HTFWaveSnapshot_v195_{label}_DIAGNOSTIC.set'
        values=dict(line.split('=',1) for line in p.read_text().splitlines() if '=' in line)
        checks[f'preset_{label}']={'pass':set(values)<=inputs and values['InpPattern']==pattern and
            values['InpReadableLabels']=='false' and values['InpEnableTesterOrders']=='false' and values['InpHTFSourceLinks']=='true'}
    log=(QA/'compile/ea.log').read_text(encoding='utf-16')
    result=next((line for line in log.splitlines() if line.startswith('Result:')),'')
    binary=ROOT/'mql/Experts/Wave33HTFWaveSnapshotVerifier.ex5'
    checks['fresh_compile']={'pass':'Result: 0 errors, 0 warnings' in result and binary.exists(),'result':result}
    ok=all(c['pass'] for c in checks.values())
    result={'status':'STATIC_BUILD_CSV_PASS' if ok else 'FAIL','checks':checks,
            'binary_sha256':sha(binary) if binary.exists() else '', 'native_runtime_executed':False,
            'native_visual_review':'PENDING','performance_benchmark':'NOT_MEASURED','trade_parity':'NOT_EXECUTED'}
    (QA/'source_audit.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2));raise SystemExit(0 if ok else 1)


if __name__=='__main__':main()
