"""Offline source/build audit only; never launches MT5 or executes MQL fixtures."""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "reports/qa/w33_htf_structure_20261028"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def arguments(source, start):
    """Split one MQL call while respecting nested calls and escaped strings."""
    depth, quoted, escaped, parts, begin = 1, False, False, [], start
    for i in range(start, len(source)):
        ch = source[i]
        if quoted:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
            continue
        if ch == '"':
            quoted = True
        elif ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return parts + [source[begin:i].strip()]
        elif ch == ',' and depth == 1:
            parts.append(source[begin:i].strip())
            begin = i + 1
    raise AssertionError("unterminated MQL call")


def main():
    checks = {}
    manifest = json.loads((QA / 'protected_before.json').read_text())
    changed = [p for p, digest in manifest.items()
               if not (ROOT / p).exists() or sha(ROOT / p) != digest]
    checks['protected_hashes'] = {'pass': not changed, 'count': len(manifest), 'changed': changed}
    base = (ROOT / 'mql/Experts/Wave33H1EfficiencyVerifier.mq5').read_text(encoding='utf-8-sig')
    target = (ROOT / 'mql/Experts/Wave33HTFStructureVerifier.mq5').read_text(encoding='utf-8')
    observer = (ROOT / 'mql/Include/Wave33Visual/HTFStructureObserver.mqh').read_text(encoding='utf-8')
    core = (ROOT / 'mql/Include/Wave33Visual/HTFStructureCore.mqh').read_text(encoding='utf-8')
    start, end = 'bool Plan(W33Setup &s,string &why)', 'bool PositionBusy()'
    plan = lambda text: text[text.index(start):text.index(end)]
    checks['baseline_plan_unchanged'] = {'pass': plan(base) == plan(target)}
    checks['observation_not_order_api'] = {'pass': not re.search(r'\b(?:OrderSend|OrderSendAsync|OrderCheck|PositionClose|Plan)\s*\(', observer + core)}
    checks['void_snapshot_not_trade_gate'] = {'pass': 'void Snapshot(' in observer and
        'g_htf.Snapshot(s,TimeCurrent());' in target and target.count('g_htf.') == 4}
    update = observer[observer.index('void Update('):observer.index('void Snapshot(')]
    checks['observe_before_feed_closed_only'] = {'pass':
        update.index('if(was_primed)ObserveBar(frame,bar)') < update.index('m_core[frame].Feed(bar)') and
        'CopyRates(_Symbol,m_tf[frame],1,m_history,rates)' in update and
        'if(line.known_at>bar.time)continue;' in observer}
    checks['finite_rays'] = {'pass': 'OBJPROP_RAY_LEFT,false' in observer and 'OBJPROP_RAY_RIGHT,false' in observer}
    calls = [arguments(observer, m.end()) for m in re.finditer(r'FileWrite\(', observer)]
    field_counts = [len(args) - 1 for args in calls if args[0] == 'm_file']
    checks['csv_header_data_count'] = {'pass': field_counts == [27, 27], 'field_counts': field_counts}
    checks['channel_summary_uses_base_geometry'] = {'pass':
        's.entry_price,channel_low,risk,state' in observer and '"low="+N(lo)+" high="+N(hi)' in observer}
    inputs = set(re.findall(r'input\s+\w+\s+(Inp\w+)\s*=', target))
    for label in ['A', 'B']:
        path = ROOT / f'presets/wave33/Wave33HTFStructure_v193_{label}_DIAGNOSTIC.set'
        preset = dict(line.split('=', 1) for line in path.read_text().splitlines() if '=' in line)
        checks[f'preset_{label}'] = {'pass': set(preset) <= inputs and
            preset['InpEnableTesterOrders'] == 'false' and preset['InpSkipH1LowEfficiency'] == 'false' and
            preset['InpPattern'] == ('0' if label == 'A' else '1')}
    binaries = {}
    for name, log, binary in [
        ('ea', 'ea.log', 'mql/Experts/Wave33HTFStructureVerifier.ex5'),
        ('core_tests', 'core_tests.log', 'mql/Scripts/tests/Wave33HTFStructureTests.ex5')]:
        content = (QA / 'compile' / log).read_text(encoding='utf-16')
        result = next((line for line in content.splitlines() if line.startswith('Result:')), '')
        path = ROOT / binary
        checks[f'compile_{name}'] = {'pass': 'Result: 0 errors, 0 warnings' in result and path.exists(), 'result': result}
        if path.exists():
            binaries[binary] = {'sha256': sha(path), 'bytes': path.stat().st_size}
    all_pass = all(check['pass'] for check in checks.values())
    result = {'status': 'STATIC_BUILD_PASS' if all_pass else 'FAIL', 'checks': checks,
              'binaries': binaries, 'native_tests_executed': False, 'mt5_backtest_started': False,
              'visual_review': 'PENDING', 'baseline_trade_parity': 'PENDING',
              'limitation': 'Source checks and compilation do not establish native fixture PASS, visual agreement, or trading performance.'}
    (QA / 'source_audit.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if all_pass else 1)


if __name__ == '__main__':
    main()
