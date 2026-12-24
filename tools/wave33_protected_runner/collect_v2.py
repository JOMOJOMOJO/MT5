"""Archive four completed native passes after user resume; never start MT5."""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import math
import re
import shutil

from common import ROOT, RUN, load, put, lp, sha, rows, read_text

latest = RUN / 'latest.json'
state = load(latest)
assert state['status'] in ['LAUNCHED_AWAIT_USER_RESUME', 'PARTIALLY_LAUNCHED_AWAIT_USER_RESUME', 'RESULTS_COLLECTED']
out, common = lp(state['output']), lp(state['common_files'])
assert sha(out / 'deployment.json') == state['deployment_sha256']
deployment = load(out / 'deployment.json')
for name, digest in deployment['files_sha256'].items():
    assert sha(out / 'frozen' / name) == digest, name


def config_values(path):
    # Native MQL Config has exactly key + free-text value, but FILE_CSV does
    # not quote semicolons within a value. Rejoin only this known2-field schema;
    # leave every original byte and every numeric gate unchanged.
    import csv
    with path.open(encoding='utf-8-sig', newline='') as stream:
        data = list(csv.reader(stream, delimiter=';'))
    assert data and data[0] == ['parameter', 'value']
    values = {}
    for row in data[1:]:
        assert len(row) >= 2 and row[0] and row[0] not in values, 'Malformed/duplicate config key'
        values[row[0]] = ';'.join(row[1:])
    return values


def cutoff_milliseconds(value):
    # Preserve the tester's naive broker epoch convention without inheriting
    # the execution host's local timezone offset.
    return int(datetime.strptime(value, '%Y.%m.%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp() * 1000)


def copy_original(source, target, metadata):
    digest = sha(source)
    if target.exists():
        assert sha(target) == digest, 'Never overwrite different archived evidence'
    else:
        shutil.copyfile(source, target)
    assert sha(target) == digest
    return dict(metadata, file=str(target).removeprefix('\\\\?\\'), source=str(source), sha256=digest)


ready, initial_payloads, warnings, boundaries, risk_edges = [], [], [], [], []
for job in state['jobs']:
    assert job['status'] in ['LAUNCHED_AWAIT_USER_RESUME', 'RESULTS_COLLECTED']
    runtime = lp(job['runtime'])
    logs = sorted(set((runtime / 'logs').glob('*.log')) | set((runtime / 'Tester/logs').glob('*.log')) |
                  set((runtime / 'Tester').glob('Agent-*/logs/*.log')))
    assert logs, 'Native journals missing'
    tester = '\n'.join(read_text(path) for path in (runtime / 'Tester/logs').glob('*.log'))
    combined = '\n'.join(read_text(path) for path in logs)
    assert re.search(r'optimization finished, total passes 2\b', tester, re.I), job['id']
    assert not re.search(r'stopped by user', tester, re.I), 'User stop is not completion'
    for marker, count in [('RELATIVE_COST_RISK_TEST_SUMMARY', 48), ('WAVE1_CAP_TEST_SUMMARY', 46), ('REWARD_RATIO_TEST_SUMMARY', 54)]:
        assert len(re.findall(marker + rf' checks={count} failures=0', combined)) >= 2, (job['id'], marker)
    assert len(re.findall(r'PROTECTED_RUNNER_TEST_SUMMARY tests=48 failures=0', combined)) >= 2, 'Protected48 pure checks missing'
    marker = deployment.get('native_test_marker')
    if marker:
        count = int(deployment['native_test_checks'])
        counter = deployment.get('native_test_counter', 'tests' if marker == 'PROTECTED_RUNNER_TEST_SUMMARY' else 'checks')
        assert len(re.findall(re.escape(marker) + rf' {re.escape(counter)}={count} failures=0', combined)) >= 2
    assert not re.search(r'INIT_[A-Z_]*(?:FAILED|MISMATCH)|RELATIVE_COST_CONTRACT_INVALID', combined)
    configs = sorted(common.glob(job['tag'] + '*_config.csv'))
    assert len(configs) == 2, 'Exactly two original experiment passes required'
    modes = {}
    for path in configs:
        cfg = config_values(path)
        assert cfg['ea_version'] == '2.07'
        enabled = cfg['protect_and_run'] in ['1', 'true']
        mode = 'on' if enabled else 'off'
        assert mode not in modes and cfg['optimization'] == '1'
        for key in ['reduce_high_relative_cost_risk', 'cap_tp_at_wave1', 'tester_orders']:
            assert cfg[key] in ['1', 'true'], key
        for key in ['scale_out', 'step_sl', 'extend_tp_to_wave1', 'exit_on_opposite_wave1', 'close_before_weekend',
                    'skip_choppy_wave1', 'skip_prior_level_retest', 'skip_h1_low_efficiency', 'h1_breakout_wait']:
            assert cfg[key] in ['0', 'false'], key
        assert abs(float(cfg['relative_cost_threshold']) - .0305) < 1e-14
        assert abs(float(cfg['high_relative_cost_multiplier']) - .5) < 1e-14
        assert abs(float(cfg['reward_r']) - 1) < 1e-12 and abs(float(cfg['max_hold_hours']) - 24) < 1e-12
        assert cfg['cost_contract_shared_status'] in ['CREATED', 'MATCH']
        tag = path.name.removesuffix('_config.csv')
        sources = set(common.glob(tag + '*.csv'))
        safe = re.sub('[^A-Za-z0-9_-]', '_', tag[:80])
        policy = common / (safe + '_h1efficiency_policy_tests.csv')
        assert policy.exists()
        sources.add(policy)
        required = ['events', 'raw_deals', 'daytrade', 'upper_bars', 'lower_bars', 'wave1_cap', 'cost_contract', 'relative_cost_risk', 'protected_runner', 'protected_runner_end']
        assert all((common / (tag + '_' + name + '.csv')).is_file() for name in required)
        contract = rows(common / (tag + '_cost_contract.csv'))
        assert contract and contract[0]['phase'] == 'INIT' and contract[-1]['phase'] == 'END'
        assert all(row['status'] == 'MATCH' and row['sticky_drift'] in ['0', 'false'] for row in contract)
        assert {row['fingerprint'] for row in contract} == {cfg['cost_contract_initial_fingerprint']}
        assert {row['payload'] for row in contract} == {cfg['cost_contract_initial_payload']}
        initial_payloads.append(cfg['cost_contract_initial_payload'])
        risk = rows(common / (tag + '_relative_cost_risk.csv'))
        assert risk
        for row in risk:
            if row['phase'] not in ['SIZE_READY', 'ORDER_SEND', 'FILL', 'EXIT']:
                continue
            ratio, scale = float(row['ratio']), float(row['scale'])
            base, effective = float(row['base_budget']), float(row['effective_budget'])
            assert base > 0 and effective > 0 and abs(effective - base * scale) < 1e-7
            if abs(ratio - .0305) < 1e-12:
                risk_edges.append({'window': job['id'], 'mode': mode, 'setup_id': row['setup_id'], 'ratio': ratio, 'scale': scale})
            else:
                assert scale == (.5 if ratio > .0305 else 1), (mode, row['setup_id'])
            assert abs(ratio - float(row['request_spread_points']) / float(row['request_risk_points'])) < 1e-10
            if row['phase'] == 'SIZE_READY':
                expected = round(math.floor(min(effective / float(row['one_lot_loss']), float(row['volume_max'])) / float(row['volume_step']) + 1e-9) * float(row['volume_step']), 8)
                assert abs(float(row['volume']) - expected) < 1e-9
                assert float(row['volume']) >= float(row['volume_min'])
        deals = rows(common / (tag + '_raw_deals.csv'))
        assert deals
        positions, cash = {}, Decimal(0)
        late_fill_ids = set()
        cutoff = cutoff_milliseconds(job['entry_cutoff'])
        assert int(cfg['entry_cutoff_msc']) == cutoff
        assert abs(float(cfg['protected_step_r']) - .5) < 1e-12
        for row in deals:
            entry, volume = row['entry'], Decimal(row['volume'])
            assert entry in ['DEAL_ENTRY_IN', 'DEAL_ENTRY_OUT', 'DEAL_ENTRY_OUT_BY'] and volume > 0
            if entry == 'DEAL_ENTRY_IN':
                if int(row['time_msc']) >= cutoff:
                    # A pre-cutoff submitted order may settle later; inspect
                    # its ORDER event instead of pretending it was submitted
                    # at the later fill timestamp.
                    late_fill_ids.add(row['setup_id'])
                    boundaries.append({'window': job['id'], 'mode': mode, 'kind': 'FILL_AT_OR_AFTER_ENTRY_CUTOFF', **row})
            commission, fee = Decimal(row['commission']), Decimal(row['fee'])
            assert abs(commission - (-Decimal(6) * volume if entry == 'DEAL_ENTRY_IN' else Decimal(0))) <= Decimal('0.00500001')
            assert abs(fee) <= Decimal('0.00000001')
            net = sum(Decimal(row[key]) for key in ['profit', 'commission', 'swap', 'fee'])
            cash += net
            p = positions.setdefault(row['position_id'], {'volume_in': Decimal(0), 'volume_out': Decimal(0), 'net': Decimal(0), 'setup_ids': set(), 'exit_deals': 0})
            p['volume_in' if entry == 'DEAL_ENTRY_IN' else 'volume_out'] += volume
            p['net'] += net
            p['setup_ids'].add(row['setup_id'])
            if entry != 'DEAL_ENTRY_IN':
                p['exit_deals'] += 1
                if re.search(r'end of test|test end|tester', row.get('comment', ''), re.I):
                    boundaries.append({'window': job['id'], 'mode': mode, 'kind': 'NATIVE_TEST_END_COMMENT', **row})
        assert all(len(p['setup_ids']) == 1 for p in positions.values())
        if late_fill_ids:
            import csv
            order_times = {}
            with (common / (tag + '_events.csv')).open(encoding='utf-8-sig', newline='') as stream:
                for event in csv.DictReader(stream, delimiter=';'):
                    if event['setup_id'] in late_fill_ids and event['event_type'] == 'ORDER':
                        order_times[event['setup_id']] = cutoff_milliseconds(event['order_sent_at'])
            assert set(order_times) == late_fill_ids
            assert all(value < cutoff for value in order_times.values()), 'New order request at/after cutoff'
        unsettled = []
        for position, p in positions.items():
            assert p['volume_out'] <= p['volume_in'], 'Exit volume exceeds actual fill'
            if p['volume_in'] != p['volume_out']:
                item = {'window': job['id'], 'mode': mode, 'kind': 'UNSETTLED_AT_NATIVE_TEST_END', 'position_id': position,
                        'setup_id': next(iter(p['setup_ids'])), 'volume_in': str(p['volume_in']), 'volume_out': str(p['volume_out'])}
                unsettled.append(item)
                boundaries.append(item)
        protected = rows(common / (tag + '_protected_runner.csv'))
        if enabled:
            assert protected, 'Enabled protected policy audit missing'
        end_rows = rows(common / (tag + '_protected_runner_end.csv'))
        assert len(end_rows) == 1, 'Exactly one native end snapshot required'
        end = end_rows[0]
        assert int(end['cutoff_msc']) == cutoff
        assert (end['enabled'] in ['1', 'true']) == enabled
        end_flags = {key: int(float(end[key])) for key in ['owned_open_positions', 'unsettled_entry_records', 'pending_sl_records',
                     'pending_close_records', 'tester_forced_exit_deals', 'censored_records']}
        if any(end_flags.values()):
            boundaries.append({'window': job['id'], 'mode': mode, 'kind': 'NATIVE_END_CENSOR_FLAGS', 'flags': end_flags, 'snapshot': end})
        # Preserve end snapshots verbatim; source schema is frozen in deployment.
        # They can reveal positions forced/unfinished at the test boundary even
        # when broker deal conservation appears flat.
        for row in protected:
            phase = row.get('phase', row.get('event', ''))
            if 'END' in phase or 'CENSOR' in phase:
                boundaries.append({'window': job['id'], 'mode': mode, 'kind': 'PROTECTED_POLICY_END_SNAPSHOT', 'snapshot': row})
        bars = {name: sha(common / (tag + '_' + name + '.csv')) for name in ['lower_bars', 'upper_bars']}
        modes[mode] = {'tag': tag, 'config': cfg, 'source': sources, 'bars': bars, 'positions': len(positions), 'net_cash': str(cash),
                       'cost_rows': len(contract), 'risk_rows': len(risk), 'protected_rows': len(protected),
                       'unsettled_positions': len(unsettled), 'end_flags': end_flags, 'shared_status': cfg['cost_contract_shared_status']}
    assert set(modes) == {'off', 'on'} and modes['off']['bars'] == modes['on']['bars']
    assert {arm['shared_status'] for arm in modes.values()} == {'CREATED', 'MATCH'}
    runtime_after, source_after = {}, {}
    for name, digest in job['cache_sha256'].items():
        runtime_after[name] = sha(runtime / name)
        source_after[name] = sha(lp(job['source_runtime']) / name)
        assert runtime_after[name] == digest == source_after[name], 'Frozen source/runtime cache changed'
    ready.append((job, modes, logs, runtime_after, source_after))
assert len(set(initial_payloads)) == 1, 'Observed cost contract differs among fixed comparison passes'

manifest, completion = [], []
for job, modes, logs, runtime_after, source_after in ready:
    runtime, job_out = lp(job['runtime']), lp(job['output'])
    private = read_text(lp(job['ini']))
    login = re.search(r'(?m)^Login=(\d+)\s*$', private)[1]
    for mode, arm in modes.items():
        destination = job_out / mode / 'source'
        destination.mkdir(parents=True, exist_ok=True)
        for source in sorted(arm['source']):
            manifest.append(copy_original(source, destination / source.name, {'window': job['id'], 'mode': mode, 'kind': 'source'}))
        completion.append({'window': job['id'], 'mode': mode, 'tag': arm['tag'], 'positions': arm['positions'],
            'native_realized_cash_from_logged_deals': arm['net_cash'], 'unsettled_positions': arm['unsettled_positions'],
            'cost_contract_common': True, 'fee_profile': 'FLAT6_ENTRY0_EXIT_USD_CENT_ROUNDING_MATCH',
            'policy_audit_rows': arm['protected_rows'], 'native_profit_acceptance': 'PENDING_POSITION_AND_BOUNDARY_ATTRIBUTION'})
        completion[-1]['native_end_flags'] = arm['end_flags']
    native = job_out / 'native'
    native.mkdir(exist_ok=True)
    reports = [p for p in runtime.glob(job['tag'] + '*') if p.suffix.lower() in ['.xml', '.htm', '.html']]
    assert reports, 'Native report missing'
    for index, source in enumerate(list(logs) + reports):
        text = read_text(source).replace(login, '[REDACTED_ACCOUNT]')
        text = re.sub(r'\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b', '[REDACTED_IP]', text)
        text = re.sub(r'''(?i)(encoding\s*=\s*["'])utf-16''', r'\1utf-8', text)
        target = native / (source.name if source.suffix.lower() in ['.xml', '.htm', '.html'] else f'journal_{index:02}.log')
        if target.exists():
            assert target.read_text(encoding='utf-8') == text
        else:
            target.write_text(text, encoding='utf-8')
        manifest.append({'window': job['id'], 'mode': 'native', 'source': str(source), 'source_sha256': sha(source),
                         'file': str(target).removeprefix('\\\\?\\'), 'sha256': sha(target)})
        for line in text.splitlines():
            # Keep real-data defects and broker rejection text. A mode banner
            # "generating based on real ticks" is not itself a defect.
            if re.search(r'real ticks (?:absent|discarded)|all the real ticks discarded|not matched|mismatch|Market closed|last prices absent', line, re.I):
                warnings.append({'window': job['id'], 'journal': target.name, 'line': line})
    put(job_out / 'cache_after.json', {'runtime_cache_sha256': runtime_after, 'parent_source_cache_sha256': source_after})
    job['status'] = 'RESULTS_COLLECTED'
put(out / 'result_manifest.json', manifest)
put(out / 'native_completion.json', completion)
put(out / 'boundary_observations.json', boundaries)
put(out / 'risk_boundary_observations.json', risk_edges)
put(out / 'data_quality_warnings.json', warnings)
put(out / 'data_quality_limits.json', {'user_accepts_existing_data_for_comparison': True, 'pure_real_tick_certified': False,
    'historical_cost_fidelity_established': False, 'previously_viewed_windows': True,
    'source': 'Same frozen continuation2025/H2 cache; known generated/discarded/mismatched history remains.',
    'no_data_repair_or_result_based_exclusions': True})
state['status'] = 'RESULTS_COLLECTED'
state['collected_at_utc'] = datetime.now(timezone.utc).isoformat()
state['native_performance'] = 'FOUR_NATIVE_PASSES_COLLECTED; POSITION_AND_BOUNDARY_ATTRIBUTION_PENDING'
state['boundary_observation_count'] = len(boundaries)
put(out / 'status.json', state)
put(latest, state)
print(__import__('json').dumps({'status': state['status'], 'passes': len(completion), 'boundary_observations': len(boundaries), 'native_or_tester_launched': False}))
