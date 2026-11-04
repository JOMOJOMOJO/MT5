"""Consolidate this offline research cycle, preserving existing source assets."""
from pathlib import Path
import json
import hashlib
import re
import datetime
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'reports/backtest/analysis/wave33_wave1_origin_20261030'


def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def records(f):return json.loads(f.to_json(orient='records',double_precision=15))


def main():
    f=pd.read_csv(BASE/'structure/features.csv',keep_default_na=False)
    cells=pd.read_csv(BASE/'structure/fixed_cells.csv',keep_default_na=False)
    contrasts=pd.read_csv(BASE/'structure/fixed_contrasts.csv')
    lifecycle=pd.read_csv(BASE/'lifecycle/features.csv')
    rows=[]
    for (a,b),g in lifecycle.groupby(['h1_direction_at_creation','h1_direction_at_order']):
        rows.append(dict(creation=a,order=b,n=len(g),wins=int(g.net_r.gt(0).sum()),mean_r=g.net_r.mean(),net_r=g.net_r.sum(),extended_n=int(g.extended.sum())))
    pd.DataFrame(rows).to_csv(BASE/'lifecycle/h1_snapshot_transitions.csv',index=False)
    cont=pd.read_csv(BASE/'continuation/target_summary_year_direction_flags.csv',keep_default_na=False)
    cont=cont.loc[cont.price_model.eq('PRIMARY_LONG_BID_SHORT_FIXED_ENTRY_SPREAD_PROXY')&cont.direction.eq('ALL')]
    summary=dict(recorded_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        decision='NO_FILTER_OR_WAVE1_DEFINITION_CHANGE_ADOPTED',native_or_tester_started=False,
        population=dict(current_native=356,archive_separate=1027,total_feature_rows=len(f)),
        definition='Local upper-M5 countertrend negation, not globally-first Elliott impulse',
        lifecycle=load(BASE/'lifecycle/audit.json'),
        native_fixed_cells=records(cells.loc[cells.dataset.eq('native_v198_2025')&cells.scope.eq('ALL')]),
        all_year_six_contrasts=records(contrasts),
        native_continuation=records(cont.loc[cont.year.eq(2025)&cont.feature.isin(['ALL','extended','retest_prior_outer'])]),
        all_24_intervals_include_zero=bool(((contrasts.week_cluster_95_low<=0)&(contrasts.week_cluster_95_high>=0)).all()),
        structural_checks=load(BASE/'independent_structural_audit.json')['total_field_checks'],
        continuation_checks=load(BASE/'continuation_reconciliation.json')['total_checks'],
        strict_fresh_oos=False,ea_modified=False,trendline_work='ON_HOLD_BY_USER',
        conclusion='Wave1 semantics can merge local legs; extension and near-level shape alone do not provide a stable exclusion; endpoint reach and 1R profit are distinct labels')
    (BASE/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    protected=load(ROOT/'reports/qa/w33_htf_human_lines_20261029/protected_before.json')
    protected.update(load(ROOT/'reports/qa/w33_htf_human_lines_20261029/deployment.json')['files_sha256'])
    for path,digest in protected.items():assert sha(ROOT/path)==digest,path
    documents=[BASE/'README.md',BASE/'PLAN.md',BASE/'lifecycle/README.md',BASE/'prior_evidence/README.md',BASE/'continuation/README.md',BASE/'independent_review.md',
        ROOT/'.company/qa/2026-10-30-wave33-wave1-origin.md',ROOT/'docs/devlog/2026-10-30-wave33-wave1-origin.md',
        ROOT/'knowledge/experiments/2026-10-30-wave33-wave1-origin.md',ROOT/'content/seeds/2026-10-30-wave-label-and-profit-label.md']
    checked=0
    for doc in documents:
        text=doc.read_text(encoding='utf-8');assert '\ufffd' not in text,doc
        for link in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',text):
            if '://' in link or link.startswith('#'):continue
            assert (doc.parent/link.split('#')[0]).resolve().exists(),(doc,link)
            checked+=1
    reports={name:load(BASE/name)['status'] for name in ['structure/audit.json','lifecycle/audit.json','independent_structural_audit.json',
        'independent_native_prior_audit.json','independent_summary_audit.json','independent_native_target_geometry.json','continuation/audit.json','continuation_reconciliation.json']}
    assert all('PASS' in status for status in reports.values()),reports
    manifest={str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in BASE.rglob('*') if p.is_file() and p.name not in ['completion_audit.json','artifact_manifest.json']}
    tools=sorted((ROOT/'tools/wave33_visual').glob('*wave1_origin*.py'))
    manifest.update({str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in tools})
    (BASE/'artifact_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    result=dict(status='COMPLETE_OFFLINE_RESEARCH_WITH_DATA_LIMITATIONS',decision=summary['decision'],
        native_or_tester_started=False,ea_modified=False,protected_existing_assets_verified=len(protected),
        documents_checked=len(documents),local_links_verified=checked,research_artifact_hashes=len(manifest),
        population=summary['population'],audits=reports,root_structural_field_checks=summary['structural_checks'],
        continuation_field_checks=summary['continuation_checks'],next_ea_or_test_started=False,
        limitations=['Different-version exits and saved-OHLC reach proxies remain separate','Previously examined years; no fresh OOS','No filter intervention, replacement entries, or counterfactual equity curve'])
    (BASE/'completion_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
