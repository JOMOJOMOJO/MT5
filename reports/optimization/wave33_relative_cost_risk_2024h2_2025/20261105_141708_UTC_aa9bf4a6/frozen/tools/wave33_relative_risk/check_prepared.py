"""Last byte-identity and fresh-namespace gate; does not launch any process."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[2]
if not str(ROOT).startswith('\\\\?\\'):ROOT=Path('\\\\?\\'+str(ROOT))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
s=json.loads((ROOT/'reports/optimization/wave33_relative_cost_risk_2024h2_2025/latest.json').read_text(encoding='utf-8-sig'))
assert s['status']=='PREPARED' and s['expected_passes']==4 and s['stop_after_launch']
out=Path('\\\\?\\'+s['output'])
assert sha(out/'deployment.json')==s['deployment_sha256']
d=json.loads((out/'deployment.json').read_text())
for name,h in d['files_sha256'].items():assert sha(out/'frozen'/name)==h,name
common=Path(s['common_files'])
for j in s['jobs']:
 r=Path(j['runtime'])
 assert j['status']=='PREPARED' and j['expected_passes']==2
 assert sha(Path(j['ini']))==j['ini_sha256']
 for name,h in j['artifact_sha256'].items():assert sha(r/name)==h,name
 for name,h in j['cache_sha256'].items():assert sha(r/name)==h,name
 actual={p.relative_to(r/'bases/Bybit-Live/symbols').as_posix():sha(p) for p in (r/'bases/Bybit-Live/symbols').rglob('*') if p.is_file()}
 assert actual==j['symbols_sha256']
 assert not list(common.glob(j['tag']+'*_config.csv')) and not (common/j['shared_guard_name']).exists()
print('READY frozen four passes / two fixed windows; no terminal started')
