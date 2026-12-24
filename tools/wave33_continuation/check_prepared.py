"""Last frozen no-order gate; does not launch/monitor a process."""
from common import ROOT, RUN, load, lp, sha, tree

state = load(RUN / 'latest.json')
assert state['status'] == 'PREPARED' and state['expected_passes'] == 2 and state['expected_rows'] == 535
assert state['optimization'] == 0 and state['orders_sent'] == 0 and state['stop_after_launch']
out = lp(state['output'])
assert sha(out / 'deployment.json') == state['deployment_sha256']
assert sha(out / 'cohort_manifest.json') == state['cohort_manifest_sha256']
deployment = load(out / 'deployment.json')
assert deployment['status'] == 'BUILD_STATIC_INDEPENDENT_REVIEW_PASS'
for name, digest in deployment['files_sha256'].items():
    assert sha(out / 'frozen' / name) == digest, name
common = lp(state['common_files'])
for job in state['jobs']:
    runtime = lp(job['runtime'])
    assert job['status'] == 'PREPARED' and job['expected_passes'] == 1
    assert set(job['inputs']) == {'InpCohortFile', 'InpRunTag', 'InpMaxHours'}
    assert job['inputs'] == {'InpCohortFile': job['cohort']['file_common_name'], 'InpRunTag': job['tag'], 'InpMaxHours': '24.0'}
    assert sha(lp(job['ini'])) == job['ini_sha256']
    for name, digest in job['artifact_sha256'].items():
        assert sha(runtime / name) == digest, name
    for name, digest in job['cache_sha256'].items():
        assert sha(runtime / name) == digest, name
    assert tree(runtime / 'bases/Bybit-Live/symbols') == job['symbols_sha256']
    assert sha(lp(job['cohort']['file_common_path'])) == job['cohort']['sha256']
    for suffix in ['continuation', 'targets', 'summary', 'config']:
        assert not (common / (job['tag'] + '_' + suffix + '.csv')).exists(), 'Stale output namespace'
print('READY two frozen no-order jobs /535 rows; no terminal started')
