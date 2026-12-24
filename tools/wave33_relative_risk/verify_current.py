"""Check adoption/build parity only. This never executes an EA or a tester."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
OUT = ROOT / 'reports/qa/w33_current_20261106'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


checks = []


def check(name, valid):
    checks.append({'check': name, 'passed': bool(valid)})
    assert valid, name


for name, digest in load(OUT / 'protected_before.json').items():
    check('protected:' + name, sha(ROOT / name) == digest)
generation = load(OUT / 'generation.json')
source_path = ROOT / generation['source']
source = source_path.read_text(encoding='utf-8-sig')
original = (ROOT / 'mql/Experts/Wave33RelativeCostRiskVerifier.mq5').read_text(encoding='utf-8-sig')
reconstructed = source
for replacement in reversed(generation['source_replacements']):
    check('unique declared replacement:' + replacement['new'][:70], reconstructed.count(replacement['new']) == 1)
    reconstructed = reconstructed.replace(replacement['new'], replacement['old'])
check('all source differences exactly declared', reconstructed == original)
check('tester context predicate unchanged', 'return W33TesterContextAllowed((bool)MQLInfoInteger(MQL_TESTER),(bool)MQLInfoInteger(MQL_OPTIMIZATION),InpAllowTesterBatchRuns);' in source)
check('new order entry still tester guarded', 'if(!TesterExecutionContext())reason="TESTER_ONLY_ORDER_GUARD";' in source)
check('risk reduction is default ON', 'input bool InpReduceHighRelativeCostRisk=true;' in source)
check('cap is default ON', 'input bool InpCapTPAtWave1=true;' in source)
check('default RR remains1', 'input double InpRewardR=1.0;' in source)
check('no current cost entry veto', 'if(!W33CostObserve(' not in source and 'COST_CONTRACT_DRIFT' not in source)
cap = (ROOT / 'mql/Include/Wave33Visual/CurrentCapExecution.mqh').read_text(encoding='utf-8-sig')
for new, old in [('WAVE33_CURRENT_CAP_EXECUTION_MQH', 'WAVE33_WAVE1_CAP_EXECUTION_MQH'),
                 ('no base-RR fallback', 'no1R fallback'), (' baseRequestedRR=', ' base1R='),
                 ('cap(actual-fill requestedRR,immutable knownW1)', 'cap(actual-fill1R,immutable knownW1)')]:
    cap = cap.replace(new, old)
check('cap executable logic unchanged; only audit strings differ', cap == (ROOT / 'mql/Include/Wave33Visual/Wave1CapExecution.mqh').read_text(encoding='utf-8-sig'))
observer = (ROOT / 'mql/Include/Wave33Visual/CurrentCostObservation.mqh').read_text(encoding='utf-8-sig')
check('no shared cost lock/file guard in current observer', 'FILE_READ|FILE_WRITE' not in observer and 'INIT_SHARED_COST' not in observer and 'FileReadString' not in observer)
check('incomplete cost metadata only observed', 'W33CostObserve("INIT");return true;' in observer)
check('no broker specification mutation', not re.search(r'CustomSymbolSet|SymbolSelect|SymbolSet', observer))
inputs = set(re.findall(r'^input\s+\w+\s+(Inp\w+)\s*=', source, re.M))
check('84 input interface retained', len(inputs) == 84)


def preset(p):
    lines = [line for line in p.read_text(encoding='utf-8-sig').splitlines() if line and not line.startswith(';')]
    values = dict(line.split('=', 1) for line in lines)
    check('no duplicate preset inputs:' + p.name, len(lines) == len(values))
    check('complete preset inputs:' + p.name, set(values) == inputs)
    return values


ref = preset(ROOT / 'presets/wave33/Wave33RelativeCostRisk_v204_B_ON.set')
for name in generation['presets']:
    p = ROOT / name
    values = preset(p)
    allowed = {'InpMagic', 'InpRunTag'}
    if 'VISUAL' in p.name:
        allowed |= {'InpDraw', 'InpHTFDraw'}
    if '_A_' in p.name:
        allowed |= {'InpPattern'}
    differences = {key for key in values if values[key] != ref[key]}
    check('preset only declared identity/display/pattern changes:' + p.name, differences <= allowed)

raw_log = (OUT / 'ea_compile.log').read_bytes()
log = raw_log.decode('utf-16') if raw_log.startswith((b'\xff\xfe', b'\xfe\xff')) else raw_log.decode('utf-8-sig')
check('fresh native compiler0errors0warnings', re.search(r'Result:\s+0 errors,\s+0 warnings', log) is not None)
binary = source_path.with_suffix('.ex5')
check('EX5 exists after source edit', binary.is_file() and binary.stat().st_mtime >= source_path.stat().st_mtime)
binary_hash = sha(binary)
deployments = {binary.relative_to(ROOT).as_posix(): binary_hash}
terminal_root = Path(os.environ['APPDATA']) / 'MetaQuotes/Terminal'
for directory in terminal_root.iterdir():
    if not directory.is_dir() or directory.name == 'Common':
        continue
    candidate = directory / 'MQL5/Experts/dev/mql/Experts/Wave33Current.ex5'
    if candidate.is_file():
        check('synced binary:' + directory.name, sha(candidate) == binary_hash)
        deployments[str(candidate)] = binary_hash

review = load(OUT / 'independent_review.json')
check('independent current source review complete', review['status'] == 'PASS_INDEPENDENT_SOURCE_REVIEW' and not review['errors'])
check('independently reviewed final source', review['current_source_sha256'] == sha(source_path))
check('independently reviewed final cap adapter', review['current_cap_execution_sha256'] == sha(ROOT / 'mql/Include/Wave33Visual/CurrentCapExecution.mqh'))
check('independently reviewed final cost observer', review['current_cost_observation_sha256'] == sha(ROOT / 'mql/Include/Wave33Visual/CurrentCostObservation.mqh'))
artifacts = [source_path, binary, ROOT / 'mql/Include/Wave33Visual/CurrentCostObservation.mqh',
             ROOT / 'mql/Include/Wave33Visual/CurrentCapExecution.mqh', OUT / 'ea_compile.log', OUT / 'generation.json',
             OUT / 'protected_before.json', OUT / 'independent_review.json', OUT / 'independent_review.md']
artifacts += [ROOT / name for name in generation['presets']]
result = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(), 'status': 'BUILD_STATIC_INDEPENDENT_REVIEW_PASS',
          'software_adoption': 'USER_AUTHORIZED_CURRENT_BASELINE', 'version': '2.05',
          'check_count': len(checks), 'checks': checks, 'compiled': {'errors': 0, 'warnings': 0},
          'new_native_backtest_executed': False, 'normal_chart_orders_enabled': False,
          'historical_profitability_verdict': 'UNCHANGED;2024H2 still negative; current adapter not natively retested',
          'binary_deployments': deployments, 'files_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in artifacts}}
(OUT / 'adoption_verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result[key] for key in ['status', 'check_count', 'compiled', 'new_native_backtest_executed']}))
