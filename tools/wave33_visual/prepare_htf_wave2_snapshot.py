"""Generate isolated v1.96 from v1.95. Never starts MT5 or a tester job."""
from pathlib import Path
import difflib
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'reports/qa/w33_htf_wave2_snapshot_20261028'
BASE = ROOT / 'mql/Experts/Wave33HTFWaveSnapshotVerifier.mq5'
TARGET = ROOT / 'mql/Experts/Wave33HTFWave2SnapshotVerifier.mq5'


def main():
    QA.mkdir(parents=True, exist_ok=True)
    original = BASE.read_text(encoding='utf-8-sig')
    text = original
    changes = []

    def replace(a, b):
        nonlocal text
        assert text.count(a) == 1, a
        text = text.replace(a, b)
        changes.append(a)

    replace('#property version "1.95"', '#property version "1.96"')
    replace('#property description "Wave33 static HTF snapshots at blue W1; native A/B provenance; v192 trading baseline."',
            '#property description "Wave33 static HTF snapshots at W2 reversal confirmation; native A/B provenance; v192 trading baseline."')
    replace('#include "../Include/Wave33Visual/HTFWaveSnapshotObserver.mqh"',
            '#include "../Include/Wave33Visual/HTFWave2SnapshotObserver.mqh"\n#include "../Include/Wave33Visual/HTFSnapshotTimingTests.mqh"')
    replace('input bool InpHTFStructure=true;', 'input bool InpHTFStructure=true;\ninput W33HTFSnapshotMoment InpHTFCaptureMoment=W33_HTF_W2_REVERSAL_CONFIRMED; // ② reversal SIGNAL, never backdated to its extreme.')
    replace('input ulong InpMagic=3322261030;', 'input ulong InpMagic=3322261031;')
    replace('input string InpRunTag="wave33_htf_wave_snapshot_v195";', 'input string InpRunTag="wave33_htf_wave2_snapshot_v196";')
    replace('CWave33HTFWaveObserver g_htf;', 'CWave33HTFWave2Observer g_htf;')
    anchor='value+="|WAVE1_FROZEN_STATIC_V1|"+(string)InpHTFWaveSnapshotHistory+"|"+(string)InpHTFVerifySourcePoints;'
    replace(anchor, anchor+'\n   value+="|WAVE_SNAPSHOT_MOMENT_V2|"+(string)InpHTFCaptureMoment;')
    replace('FileWrite(file,"ea_version","1.95")', 'FileWrite(file,"ea_version","1.96")')
    replace('FileWrite(file,"htf_marker_policy","only frozen Wave1 lines; latest snapshot per direction; stop on setup end or fixed display horizon; no entry filter");',
            'FileWrite(file,"htf_marker_policy","only frozen selected-stage lines; latest snapshot per direction; stop on setup end, extension start or fixed display horizon; no entry filter");')
    replace('FileWrite(file,"htf_capture_events","WAVE1_PEAK_CONFIRMED or WAVE1_EXTENDED_CONFIRMED; same publication as blue W1; snapshot immutable");', '''FileWrite(file,"htf_capture_moment",EnumToString(InpHTFCaptureMoment));
   FileWrite(file,"htf_capture_stage",W33HTFSnapshotStageLabel(InpHTFCaptureMoment));
   FileWrite(file,"htf_capture_events",InpHTFCaptureMoment==W33_HTF_W2_REVERSAL_CONFIRMED?
      "SIGNAL at actual event.at; W2 frozen by lower reversal; includes later rejected entries; no extreme-time backdating":
      "WAVE1_PEAK_CONFIRMED or WAVE1_EXTENDED_CONFIRMED at actual event.at");
   FileWrite(file,"htf_focus_reference",InpHTFCaptureMoment==W33_HTF_W2_REVERSAL_CONFIRMED?
      "signal entry reference; fallback W2 extreme if quote unavailable; all lines logged":"W1 peak; all lines logged");''')
    replace('"v195: 29 columns with explicit CSV quoting; source point audit in separate 15-column CSV"',
            '"v196: 29 columns with explicit CSV quoting; source point audit in separate 15-column CSV"')
    replace('int OnInit()\n  {', '''int OnInit()
  {
   if(InpHTFCaptureMoment!=W33_HTF_W1_CONFIRMED && InpHTFCaptureMoment!=W33_HTF_W2_REVERSAL_CONFIRMED)
     {Print("Wave33 HTF invalid capture moment");return INIT_PARAMETERS_INCORRECT;}
   if(MQLInfoInteger(MQL_TESTER) && W33HTFRunSnapshotTimingTests()!=0)
     {Print("INIT_HTF_SNAPSHOT_TIMING_TEST_FAILED");return INIT_FAILED;}''')
    replace('InpHTFBreakHistory,InpHTFWaveSnapshotHistory,InpHTFVerifySourcePoints))',
            'InpHTFBreakHistory,InpHTFWaveSnapshotHistory,InpHTFVerifySourcePoints,InpHTFCaptureMoment))')

    if TARGET.exists():
        assert TARGET.read_text(encoding='utf-8') == text, 'Do not overwrite hand edits'
    else:
        TARGET.write_text(text, encoding='utf-8', newline='\n')
    (QA / 'ea.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True), text.splitlines(True),
        fromfile=BASE.name, tofile=TARGET.name)), encoding='utf-8')
    for suffix in ['Observer', 'Display']:
        old=ROOT / f'mql/Include/Wave33Visual/HTFWaveSnapshot{suffix}.mqh'
        new=ROOT / f'mql/Include/Wave33Visual/HTFWave2Snapshot{suffix}.mqh'
        (QA / f'{suffix.lower()}.patch').write_text(''.join(difflib.unified_diff(
            old.read_text(encoding='utf-8').splitlines(True), new.read_text(encoding='utf-8').splitlines(True),
            fromfile=old.name, tofile=new.name)), encoding='utf-8')
    presets=[]
    for label in ['A', 'B']:
        p=ROOT / f'presets/wave33/Wave33HTFWaveSnapshot_v195_{label}_DIAGNOSTIC.set'
        values=dict(line.split('=',1) for line in p.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
        values.update({'InpHTFCaptureMoment':'1', 'InpMagic':'3322261031',
                       'InpRunTag':f'wave33_htf_wave2_snapshot_v196_{label.lower()}_diag'})
        p=ROOT / f'presets/wave33/Wave33HTFWave2Snapshot_v196_{label}_DIAGNOSTIC.set'
        content='\n'.join(f'{k}={v}' for k,v in values.items())+'\n'
        if p.exists():
            assert p.read_text(encoding='utf-8') == content
        else:
            p.write_text(content, encoding='utf-8', newline='\n')
        presets.append(p.relative_to(ROOT).as_posix())
    metadata={'baseline':BASE.relative_to(ROOT).as_posix(), 'baseline_sha256':hashlib.sha256(BASE.read_bytes()).hexdigest(),
              'target':TARGET.relative_to(ROOT).as_posix(), 'target_sha256':hashlib.sha256(TARGET.read_bytes()).hexdigest(),
              'replacements':len(changes), 'presets':presets, 'trade_filters_added':False, 'native_execution':False}
    (QA / 'build_source.json').write_text(json.dumps(metadata, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    main()
