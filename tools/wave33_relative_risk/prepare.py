"""Freeze two risk-only windows. This command never starts a terminal."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import shutil
import uuid

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
RUN = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025'
QA = ROOT / 'reports/qa/w33_relative_risk_20261105'
SEED = Path('D:/CodexMT5Wave33H1Wait/20261029_050414_UTC_c2978fbf/off')
DATA = ROOT.parents[2]
PARENT = Path('D:/CodexMT5Wave33RelativeRisk')


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def tree(p):
    return {x.relative_to(p).as_posix(): sha(x) for x in sorted(p.rglob('*')) if x.is_file()}


latest = RUN / 'latest.json'
assert not latest.exists(), 'Do not replace any prepared or active experiment pointer'
dep = load(QA / 'deployment.json')
assert dep['qa_status'] == 'BUILD_STATIC_PASS_NATIVE_PENDING'
for name, digest in dep['files_sha256'].items():
    assert sha(ROOT / name) == digest, name
settings = dict(line.split('=', 1) for line in (ROOT / 'presets/wave33/Wave33RelativeCostRisk_v204_B_OPT.set').read_text().splitlines() if line)
assert len(settings) == 84
assert [k for k,v in settings.items() if v.endswith('||Y')] == ['InpReduceHighRelativeCostRisk']
assert settings['InpRelativeCostThreshold'] == '0.0305' and settings['InpHighRelativeCostMultiplier'] == '0.5'
assert settings['InpCapTPAtWave1'] == 'true' and settings['InpFixedEntryRRAudit'] == 'false'
ref = load(ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/status.json')
pre = ROOT / 'reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4'
old = load(pre / 'status.json')
assert old['symbol_snapshot_audit']['database_files'] == load(pre / 'symbol_snapshot_audit.json')['database_files']
seed_symbols = SEED / 'bases/Bybit-Live/symbols'
symbol_hashes = tree(seed_symbols)
db = {k:v for k,v in symbol_hashes.items() if Path(k).name.startswith('symbols-') and k.endswith('.dat')}
expected_db = {x['name'].lstrip('\\/').replace('\\','/'): x['sha256'] for x in old['symbol_snapshot_audit']['database_files']}
assert db == expected_db, 'Seed must match PRE-v200 frozen symbol database bytes'
seed_exes = {n: sha(SEED/n) for n in ['terminal64.exe', 'metatester64.exe']}
for name,h in seed_exes.items():
    assert h == ref['job']['artifact_sha256'][name]
identity = (SEED/'config/common.ini').read_text(encoding='ascii')
server = re.search(r'(?m)^Server=(.+)$', identity)[1].strip()
login = re.search(r'(?m)^Login=(\d+)\s*$', identity)[1]
assert server == 'Bybit-Live'
windows = [dict(id='year2025', start='2025.01.01', end='2026.01.01', code='25', port=39800,
                source=SEED, years=[2024,2025], months=['202412']+[f'2025{m:02}' for m in range(1,13)]),
           dict(id='year2024h2', start='2024.07.01', end='2025.01.01', code='24', port=39810,
                source=DATA, years=[2023,2024], months=[f'2024{m:02}' for m in range(6,13)])]
all_sources = {}
for w in windows:
    base = w['source']/f'bases/{server}'
    paths = {f'history/{y}.hcc':base/f'history/XAUUSD+/{y}.hcc' for y in w['years']}
    paths.update({f'ticks/{m}.tkc':base/f'ticks/XAUUSD+/{m}.tkc' for m in w['months']})
    hashes = {k:sha(v) for k,v in paths.items()}
    if w['id'] == 'year2025':
        assert hashes == ref['job']['cache_sha256'], 'Original2025 cache set changed'
    all_sources[w['id']] = (paths, hashes)
assert shutil.disk_usage(Path.cwd().anchor).free > 5 << 30
assert shutil.disk_usage('D:/').free > sum(p.stat().st_size for paths,_ in all_sources.values() for p in paths.values()) + (2 << 30)
stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
token = uuid.uuid4().hex[:8]
batch = stamp+'_UTC_'+token
out = RUN/batch
runtime_root = PARENT/batch
assert not out.exists() and not runtime_root.exists()
out.mkdir(parents=True)
jobs = []
for w in windows:
    runtime = runtime_root/w['id']
    for part in ['config','MQL5/Experts','MQL5/Profiles/Tester']:
        (runtime/part).mkdir(parents=True,exist_ok=True)
    for name in seed_exes:
        shutil.copyfile(SEED/name, runtime/name)
    for name in ['accounts.dat','servers.dat']:
        shutil.copyfile(SEED/'config'/name, runtime/'config'/name)
    target_symbols = runtime/f'bases/{server}/symbols'
    shutil.copytree(seed_symbols,target_symbols)
    assert tree(target_symbols) == symbol_hashes
    paths, hashes = all_sources[w['id']]
    cache_runtime = {}
    for key,p in paths.items():
        kind,name = key.split('/')
        dest = runtime/f'bases/{server}/{kind}/XAUUSD+' / name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dest)
        assert sha(dest) == hashes[key]
        cache_runtime[dest.relative_to(runtime).as_posix()] = hashes[key]
    binary = runtime/'MQL5/Experts/Wave33RelativeCostRiskVerifier.ex5'
    shutil.copyfile(ROOT/'mql/Experts/Wave33RelativeCostRiskVerifier.ex5',binary)
    tag = 'w33rel_'+stamp+'_'+token[:4]+'_'+w['code']
    assert len(tag) <= 30
    values = dict(settings,InpRunTag=tag)
    set_name = tag+'.set'
    set_path = runtime/'MQL5/Profiles/Tester'/set_name
    set_path.write_text(''.join(k+'='+v+'\n' for k,v in values.items()),encoding='ascii')
    job_out = out/w['id'];job_out.mkdir()
    shutil.copyfile(set_path,job_out/'inputs.set')
    disabled = '[Experts]\nEnabled=0\nAllowLiveTrading=0\nAllowDllImport=0\n'
    private = f'[Common]\nLogin={login}\nServer={server}\nProxyEnable=0\nCertInstall=0\nKeepPrivate=0\nNewsEnable=0\n'
    public = disabled+f'''[Tester]
Expert=Wave33RelativeCostRiskVerifier.ex5
ExpertParameters={set_name}
Symbol=XAUUSD+
Period=M1
Model=4
ExecutionMode=0
Optimization=1
OptimizationCriterion=0
ForwardMode=0
FromDate={w['start']}
ToDate={w['end']}
Deposit=5000
Currency=USD
Leverage=100
UseLocal=1
UseRemote=0
UseCloud=0
Port={w['port']}
Visual=0
ReplaceReport=0
ShutdownTerminal=1
Report={tag}.xml
'''
    ini = runtime/(tag+'.ini')
    ini.write_text(private+public,encoding='ascii')
    (runtime/'config/common.ini').write_text(private+disabled,encoding='ascii')
    (job_out/'tester_public.ini').write_text(public,encoding='ascii')
    artifacts = {p.relative_to(runtime).as_posix():sha(p) for p in [runtime/'terminal64.exe',runtime/'metatester64.exe',binary,set_path]}
    jobs.append(dict(id=w['id'],status='PREPARED',runtime=str(runtime),output=str(job_out).removeprefix('\\\\?\\'),tag=tag,
                     ini=str(ini),ini_sha256=sha(ini),port=w['port'],start=w['start'],end=w['end'],inputs=values,
                     artifact_sha256=artifacts,cache_sha256=cache_runtime,symbols_sha256=symbol_hashes,
                     shared_guard_name='w33rrisk_contract_'+tag+'.txt',expected_passes=2))
for paths,hashes in all_sources.values():
    assert all(sha(p)==hashes[k] for k,p in paths.items()), 'Source changed during freeze'
assert tree(seed_symbols) == symbol_hashes
for name,h in dep['files_sha256'].items():
    assert sha(ROOT/name) == h, name
    dest=out/'frozen'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
    assert sha(dest)==h
shutil.copyfile(QA/'deployment.json',out/'deployment.json')
shutil.copyfile(RUN/'PLAN.md',out/'PLAN.md')
state=dict(status='PREPARED',batch=batch,output=str(out).removeprefix('\\\\?\\'),jobs=jobs,optimization=1,expected_passes=4,
           single_changed_parameter='InpReduceHighRelativeCostRisk',threshold=.0305,multiplier=.5,
           symbol='XAUUSD+',source_server=server,deployment_sha256=sha(QA/'deployment.json'),
           common_files=str(Path(os.environ['APPDATA'])/'MetaQuotes/Terminal/Common/Files'),
           control_policy='NEW_PAIRED_OBSERVED_COST_CONTRACT_NOT_OLD_FINANCIAL_GATE_RECLASSIFICATION',
           historical_cost_fidelity='NOT_ESTABLISHED',stop_after_launch=True,auto_analysis=False,
           native_performance='NOT_RUN',coverage='cache files frozen;2024H2 native coverage pending; no pure-real-tick claim',
           previous2025_bars=ref['baseline_bars_sha256'])
save(out/'status.json',state);save(latest,state)
print(json.dumps({'status':'PREPARED','batch':batch,'jobs':[(j['id'],j['expected_passes']) for j in jobs],'terminal_started':False}))
