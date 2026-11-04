"""Report/link/source completion checks. Never launches MT5."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,re
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_winner_features_20261027'

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()

def main():
 checks=[]
 def check(name,ok):checks.append(dict(name=name,passed=bool(ok)))
 v=json.loads((BASE/'multiyear/verification.json').read_text());s=json.loads((BASE/'multiyear/screen_audit.json').read_text())
 p=json.loads((BASE/'paths/audit.json').read_text());f=json.loads((BASE/'features/verification.json').read_text())
 check('vectorized_and_cell_audit',v['status']=='PASS_WITH_MEASUREMENT_AND_EXPLORATORY_LIMITS' and v['checks']==31552 and not v['failures'])
 check('feature_screen',s['entries']==1127 and s['continuous_features']==93 and s['categorical_features']==7 and s['selected_both_years_point_floor_above_BE']==0)
 check('path_labels',p['unique_entries']==1127 and p['self_tests']==10)
 check('current_feature_audit',f['status']=='PASS' and f['checks']==2291)
 combo=json.loads((BASE/'combination/audit.json').read_text())
 check('combination_fixed_model',combo['no_hyperparameter_search'] and combo['serialized_tree_walk_checks']==3381 and not any(q['both_year_lower_above_gross_be'] for q in combo['decisions']))
 check('combination_source',combo['source_sha256']==sha(BASE/'multiyear/features_with_labels.csv'))
 raw=json.loads((BASE/'inventory/v180_2023_2024_freeze.json').read_text());frozen=json.loads((BASE/'inventory/cohort_manifest.json').read_text())
 for label,item in frozen['source'].items():
  digest=sha(ROOT/item['path']);check('frozen:'+label,digest==item['sha256']==raw['source'][label]['sha256'])
 for file in ['features.csv','labels_wide.csv','registry.csv']:
  target=BASE/('paths' if file=='labels_wide.csv' else 'multiyear')/file
  check('screen_input:'+file,sha(target)==s['source_sha256'][file])
 docs=[BASE/'README.md',BASE/'PLAN.md',BASE/'COMBINATION_PLAN.md',ROOT/'docs/devlog/2026-10-28-wave33-winner-feature-research.md',ROOT/'knowledge/experiments/2026-10-28-wave33-winner-features-no-promotion.md',ROOT/'content/seeds/2026-10-28-winning-patterns-need-another-year.md',ROOT/'.company/qa/2026-10-28-wave33-winner-features.md']
 pending={BASE/'completion_audit.json',BASE/'artifact_manifest.json'}
 for doc in docs:
  check('doc:'+doc.name,doc.exists())
  for target in re.findall(r'\]\(([^)]+)\)',doc.read_text(encoding='utf-8')):
   if target.startswith(('http:','https:','#')):continue
   path=(doc.parent/target.split('#')[0]).resolve();check('link:'+doc.name+':'+target,path.is_file() or path in pending)
 scripts=list((ROOT/'tools/wave33_visual').glob('winner_*.py'))+list(BASE.rglob('*.py'))
 for script in scripts:
  compile(script.read_text(encoding='utf-8-sig'),str(script),'exec');check('syntax:'+script.name,True)
 # The previous frozen diagnosis, its tools, and its original artifacts remain unchanged.
 old=json.loads((ROOT/'reports/backtest/analysis/wave33_regime_diagnosis_20261027/artifact_manifest.json').read_text())
 for rel,item in old['files'].items():check('prior_result:'+rel,sha(ROOT/rel)==item['sha256'])
 # All-cell retrospective check remains descriptive, not candidate re-selection.
 a=pd.read_csv(BASE/'multiyear/all_three_year_consistency.csv')
 check('no_three_year_positive_single_cell',not ((a.years==3)&(a.min_actual_mean_r>0)).any())
 failed=[x for x in checks if not x['passed']]
 result=dict(status='COMPLETE_DIAGNOSTIC_NO_NEW_RULE_ADOPTED' if not failed else 'FAIL',verified_at_utc=datetime.now(timezone.utc).isoformat(),
  user_facing_date='2026-10-28 Asia/Tokyo',checks=len(checks),failures=failed,entries=1127,
  same_version_label_strategy_settings_archive_entries=1027,different_version_current_entries=100,
  years={'2020':353,'2023':301,'2024':373,'2025JanMar':100},features_new=100,all_fixed_cells=14328,
  full_vectorized_path_checks=v['independent_vectorized_barrier_comparisons'],cell_and_source_checks=v['checks'],current_feature_checks=f['checks'],
  no_EA_or_preset_changes=True,no_MT5_launch=True,new_rules_adopted=[],existing_h1_er_default='OFF',
  combination_tree_walk_checks=3381,
  visual_inspected=['multiyear/frozen_candidates.png','features/realized_winner_descriptions.png','combination/fixed_trees.png'],
  limitations=v['not_passed'],check_details=checks)
 (BASE/'completion_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 files=set(p for p in BASE.rglob('*') if p.is_file() and p.name!='artifact_manifest.json' and '__pycache__' not in p.parts)|set(docs)|set(scripts)
 manifest={p.relative_to(ROOT).as_posix():{'size':p.stat().st_size,'sha256':sha(p)} for p in sorted(files)}
 (BASE/'artifact_manifest.json').write_text(json.dumps({'files':manifest,'excludes':['artifact_manifest.json itself','__pycache__'],'note':'frozen raw files included; no external publication/staging authorized'},ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in result.items() if k!='check_details'},ensure_ascii=False))
 if failed:raise SystemExit(1)

if __name__=='__main__':main()
