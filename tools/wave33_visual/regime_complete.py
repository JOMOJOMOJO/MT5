"""Read-only archive integrity and report completion checks; never launches MT5."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASE = REPO / 'reports/backtest/analysis/wave33_regime_diagnosis_20261027'
CHECKS: list[dict] = []


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def readj(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path: Path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def check(name: str, passed: bool, detail=None):
    CHECKS.append({'name': name, 'passed': bool(passed), 'detail': detail})


def hash_map(label: str, manifest: dict, base: Path):
    for rel, expected in manifest.items():
        path = base / rel
        check(f'{label}:{rel}', path.is_file() and sha(path) == expected)


def main():
    source_manifest = readj(BASE / 'source_manifest.json')
    source_count = 0
    for run, meta in source_manifest.items():
        for name, item in meta['source'].items():
            path = REPO / item['path']
            check(f'source:{run}:{name}', path.is_file() and sha(path) == item['sha256'])
            source_count += 1
    protected = readj(REPO / 'reports/qa/w33_h1eff_20261027/protected_before.json')
    hash_map('protected_prior', protected, REPO)
    deployment_path = REPO / 'reports/backtest/runs/wave33_h1er_2025febmar/20261027_013515_UTC_d6dba4c3/deployment.json'
    deployment = readj(deployment_path)['files_sha256']
    hash_map('deployment_repo', deployment, REPO)
    hash_map('deployment_frozen', deployment, deployment_path.parent / 'frozen')
    # Previous completion manifests identify the archived results used here.
    for meta in source_manifest.values():
        oldbase = REPO / meta['base']
        oldaudit = readj(oldbase / 'completion_audit.json')
        frozen_results = oldaudit.get('analysis_files_sha256', oldaudit.get('artifacts_sha256', {}))
        if frozen_results:
            hash_map(f'previous_report:{oldbase.name}', frozen_results, oldbase)

    primary = rows(BASE / 'entries.csv')
    pmap = {r['sample_id']: r for r in primary}
    check('100_unique_OFF_entries', len(primary) == len(pmap) == 100 and all(r['arm'] == 'off' for r in primary))
    check('100_outcomes', sum(float(r['net_r']) > 0 for r in primary) == 39 and sum(float(r['net_r']) < 0 for r in primary) == 61)
    check('primary_year_2025', all(r['fill_at'].startswith('2025.') for r in primary))
    check('primary_sum_r', math.isclose(sum(float(r['net_r']) for r in primary), -18.4896452496, abs_tol=1e-8))
    consolidation = readj(BASE / 'consolidation_audit.json')
    for folder in ['htf', 'structure', 'core']:
        path = BASE / folder / 'features.csv'
        check(f'{folder}:features_hash_matches_consolidation', sha(path) == consolidation['source_hashes'][folder])
        child = rows(path)
        check(f'{folder}:exact_100_IDs', len(child) == 100 and set(r['sample_id'] for r in child) == set(pmap))
        check(f'{folder}:outcomes_same_as_primary', all(math.isclose(float(r['net_r']), float(pmap[r['sample_id']]['net_r']), abs_tol=1e-10) for r in child))
    combined = rows(BASE / 'all_features.csv')
    check('combined_100_IDs', len(combined) == 100 and set(r['sample_id'] for r in combined) == set(pmap))
    check('combined_417_columns', len(combined[0]) == 417)
    cells = rows(BASE / 'all_fixed_cells.csv')
    contrast = rows(BASE / 'all_fixed_contrasts.csv')
    check('47_conditions_1692_cells', len(contrast) == 47 and len(cells) == 1692)
    check('none_Holm47_below_005', all(float(r['holm47_p']) >= .05 for r in contrast))
    independent = readj(BASE / 'review/consolidation_independent_audit.json')
    check('independent_review', independent['status'] == 'PASS_WITH_EXPLORATORY_LIMITS' and independent['weighted_beta_independent_lstsq_checks'] == 818 and independent['holm47_independent_match'])
    check('consolidation_reviewed_script_unchanged', sha(REPO / 'tools/wave33_visual/regime_consolidate.py') == independent['reviewed_script_sha256'])
    htf = readj(BASE / 'htf/audit.json')
    check('htf_native_and_prefix_audits', htf['native_h1_er_matches'] == 100 and htf['aggregation_prefix_checks'] == 200 and htf['h4_pivot_prefix_checks'] == 100)
    structure = readj(BASE / 'structure/audit.json')
    check('structure_known_and_chop_audits', structure['future_input_count'] == 0 and structure['native_chop_matches'] == 100)
    core = readj(BASE / 'core/audit.json')
    check('core_closed_and_known_audits', core['entries'] == 100 and core['all_availability_checks_pass'])
    sequence = readj(BASE / 'sequence/audit.json')
    check('sequence_execution_audit', sequence['status'] == 'PASS' and sequence['checks'] == 42512 and not sequence['failures'])
    seqfinal = readj(BASE / 'sequence/final_audit.json')
    hash_map('sequence_final', seqfinal['files_sha256'], BASE / 'sequence')
    annual_ext = readj(BASE / 'structure/annual_extension/audit.json')
    annual_h1 = readj(BASE / 'structure/annual_h1_direction/audit.json')
    check('annual_distinct_2020_v180', annual_ext['count'] == 353 and annual_ext['entry_year'] == 2020 and annual_ext['version'] == '1.80' and annual_ext['native_cash_r_matches'] == 353)
    check('annual_H1_labels', annual_h1['entries'] == 353 and annual_h1['label_rebuild_mismatches'] == 0)
    hash_map('annual_extension_inputs', annual_ext['inputs'], REPO)
    hash_map('annual_H1_inputs', annual_h1['input_sha256'], REPO)

    manifest = rows(BASE / 'cases/manifest.csv')
    check('16_unique_case_IDs', len(manifest) == 16 and len({r['sample_id'] for r in manifest}) == 16)
    for row in manifest:
        check(f"case:{row['case']}", row['sample_id'] in pmap and (BASE / 'cases' / row['file']).is_file() and math.isclose(float(row['net_r']), float(pmap[row['sample_id']]['net_r']), abs_tol=1e-10))
    render = readj(BASE / 'render_audit.json')
    check('visual_limits_recorded', render['case_count'] == 16 and render['future_gray_separated'] and render['not_native_screenshots'])

    docs = [BASE / 'README.md',
            REPO / 'docs/devlog/2026-10-27-wave33-regime-diagnosis.md',
            REPO / 'knowledge/backtests/2026-10-27-wave33-regime-diagnosis.md',
            REPO / 'content/seeds/2026-10-27-losing-streak-vs-entry-phase.md',
            REPO / '.company/qa/2026-10-27-wave33-regime-diagnosis.md']
    # Completion and artifact manifests are written below, after all checks.
    pending = {BASE / 'completion_audit.json', BASE / 'artifact_manifest.json'}
    for path in docs:
        check(f'doc:{path.relative_to(REPO)}', path.is_file())
        for rel in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8')):
            if rel.startswith(('http:', 'https:', '#')):
                continue
            target = (path.parent / rel.split('#')[0]).resolve()
            check(f'link:{path.name}:{rel}', target.is_file() or target in pending)
    scripts = sorted(set((REPO / 'tools/wave33_visual').glob('regime_*.py')) | set(BASE.rglob('*.py')))
    for path in scripts:
        compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec')
        check(f'python_syntax:{path.relative_to(REPO)}', True)

    failures = [r for r in CHECKS if not r['passed']]
    result = {
        'status': 'PASS_WITH_DATA_AND_EXPLORATORY_LIMITATIONS' if not failures else 'FAIL',
        'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'checks': len(CHECKS), 'failures': failures,
        'source_files_hash_matched': source_count,
        'protected_prior_files_hash_matched': len(protected),
        'deployment_repo_and_frozen_files_hash_matched_each': len(deployment),
        'entries': 100, 'wins': 39, 'losses': 61, 'flags': 47, 'fixed_cells': 1692,
        'native_year': 2025, 'native_months': ['2025-01', '2025-02', '2025-03'],
        'old_year_not_pooled': 2020, 'case_images': 16,
        'additional_mt5_runs_started': 0, 'ea_or_setting_changes': False,
        'new_filters_adopted': [], 'existing_h1_er_default': 'OFF',
        'visual_inspection': ['diagnostic_overview.png', 'cases/case_16.png'],
        'visual_scope': 'archived candle reconstruction; not native MT5 screenshot QA',
        'limits': ['100 fixed OFF entries, exploratory and prior-mined',
                   'Holm47 does not cover all previous or continuous exploration',
                   'permutation exchangeability and day resampling do not preserve multi-day regimes',
                   'Jan and Feb have separate account starts',
                   'Feb-Mar20 minutes substituted ticks, pure realtick gate unpassed',
                   'H1/H4 proxies from complete M5 bars; native OHLC/ATR/EMA equivalence unproven',
                   '2020 archives use other exits and generated ticks; no independent pooled replication',
                   'no causal, profitable, OOS, video agreement, demo or live pass'],
        'check_details': CHECKS,
    }
    (BASE / 'completion_audit.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    files = sorted(p for p in BASE.rglob('*') if p.is_file() and p.name != 'artifact_manifest.json' and '__pycache__' not in p.parts)
    extras = docs[1:] + scripts
    artifacts = {str(p.relative_to(REPO)).replace('\\', '/'): {'size': p.stat().st_size, 'sha256': sha(p)} for p in sorted(set(files + extras))}
    (BASE / 'artifact_manifest.json').write_text(json.dumps({'files': artifacts, 'excludes': ['artifact_manifest.json itself', '__pycache__'], 'source': 'completion_audit.json'}, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in ['check_details', 'limits']}, ensure_ascii=False))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
