"""Last frozen identity/namespace gate; does not start or monitor MT5."""
from pathlib import Path
from common import ROOT, RUN, load, lp, sha, tree

state = load(RUN / 'latest.json')
assert state['status'] == 'PREPARED' and state['expected_passes'] == 4 and state['optimization'] == 1
assert state['single_changed_parameter'] == 'InpProtectAndRun' and state['stop_after_launch']
out = lp(state['output'])
assert sha(out / 'deployment.json') == state['deployment_sha256']
deployment = load(out / 'deployment.json')
assert deployment['qa_status'] == 'BUILD_STATIC_PASS_NATIVE_PENDING'
for name, digest in deployment['files_sha256'].items():
    assert sha(out / 'frozen' / name) == digest, name
common = Path(state['common_files'])
assert len(state['jobs']) == 2
for job in state['jobs']:
    runtime = lp(job['runtime'])
    assert job['status'] == 'PREPARED' and job['expected_passes'] == 2
    assert len(job['inputs']) == 86 and job['inputs']['InpProtectAndRun'] == 'false||false||0||true||Y'
    assert job['inputs']['InpReduceHighRelativeCostRisk'] == 'true'
    assert job['inputs']['InpEntryCutoff'] == job['entry_cutoff']
    assert [key for key, value in job['inputs'].items() if value.endswith('||Y')] == ['InpProtectAndRun']
    assert sha(lp(job['ini'])) == job['ini_sha256']
    for name, digest in job['artifact_sha256'].items():
        assert sha(runtime / name) == digest, name
    for name, digest in job['cache_sha256'].items():
        assert sha(runtime / name) == digest, name
        assert not Path(name).name.startswith('2026')
    assert tree(runtime / 'bases/Bybit-Live/symbols') == job['symbols_sha256']
    assert not list(common.glob(job['tag'] + '*_config.csv'))
    assert not (common / job['shared_guard_name']).exists()
print('READY four frozen protected-runner passes; no terminal started')
