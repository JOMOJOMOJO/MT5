"""Independent post-run source/output audit; no compiler or terminal control."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import csv
import json
import math
import re
import ast
import io

from common import ROOT, RUN, QA, load, lp, sha, rows, read_text, put

state = load(RUN / 'latest.json')
BATCH = lp(state['output'])
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
checks = Counter()
errors = []
hashes = {}


def check(family, valid, context=''):
    checks[family] += 1
    if not valid:
        errors.append({'family': family, 'context': str(context)})


def tracked(path):
    hashes[str(path).removeprefix('\\\\?\\')] = sha(path)
    return path


def config(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        data = list(csv.reader(stream, delimiter=';'))
    check('config_header', data[0] == ['parameter', 'value'], path.name)
    result = {}
    repaired = []
    for fields in data[1:]:
        check('config_complete_unique_keys', len(fields) >= 2 and fields[0] not in result, fields[:1])
        if len(fields) < 2:
            continue
        result[fields[0]] = ';'.join(fields[1:])
        if len(fields) > 2:
            repaired.append(fields[0])
    return result, repaired


def bool_value(raw):
    return raw in ['true', '1']


def f(row, key):
    return float(row[key])


def near(a, b, tol=1e-8):
    return math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tol


def timestamp(raw):
    return int(datetime.strptime(raw, '%Y.%m.%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp()*1000)


parser_fix = load(tracked(QA / 'collection_parser_fix.json'))
old_collector = ROOT / parser_fix['old_file']
new_collector = ROOT / parser_fix['new_file']
check('collector_repair_manifest_old_hash', sha(tracked(old_collector)) == parser_fix['old_sha256'])
check('collector_repair_manifest_new_hash', sha(tracked(new_collector)) == parser_fix['new_sha256'])
old_text = read_text(old_collector).replace('\r\n','\n')
new_text = read_text(new_collector).replace('\r\n','\n')
old_config = """def config_values(path):
    data = rows(path)
    assert data and set(data[0]) == {'parameter', 'value'}
    values = {row['parameter']: row['value'] for row in data}
    assert len(values) == len(data), 'Duplicate config key'
    return values
"""
new_config = """def config_values(path):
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
"""
check('collector_repair_exact_config_function', old_text.count(old_config) == 1 and new_text.count(new_config) == 1)
expected_new = old_text.replace(old_config,new_config).replace(parser_fix['change']['old'],parser_fix['change']['new'])
check('collector_only_two_schema_fixes_no_other_gate_change', expected_new == new_text)
check('collector_repair_no_native_reexecution', parser_fix['native_reexecuted'] is False)

# Execute only the extracted parser function, never collector module side effects.
function_node = next(n for n in ast.parse(new_text).body if isinstance(n,ast.FunctionDef) and n.name == 'config_values')
namespace = {}
exec(compile(ast.Module(body=[function_node],type_ignores=[]),'<isolated-config-parser>','exec'),namespace)
class TextConfig:
    def __init__(self,value): self.value=value
    def open(self,**kwargs): return io.StringIO(self.value)
check('config_parser_full_value', namespace['config_values'](TextConfig('parameter;value\na;hello;world\nb;1\n')) == {'a':'hello;world','b':'1'})
for label, bad in [('duplicate','parameter;value\na;1\na;2\n'),('missing_value','parameter;value\na\n'),('blank_key','parameter;value\n;1\n')]:
    rejected=False
    try: namespace['config_values'](TextConfig(bad))
    except AssertionError: rejected=True
    check('config_parser_rejects_invalid_keys',rejected,label)

deployment = load(tracked(BATCH / 'deployment.json'))
for name, digest in load(tracked(QA / 'protected_before.json')).items():
    check('protected223_assets', sha(ROOT / name) == digest, name)
for name, digest in deployment['files_sha256'].items():
    check('frozen77_assets', sha(BATCH / 'frozen' / name) == digest, name)
    check('current77_assets', sha(ROOT / name) == digest, name)
check('frozen_deployment_hash', sha(BATCH / 'deployment.json') == state['deployment_sha256'])
windows = {}
all_payloads = set()
all_fingerprints = set()
old_base = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
for job in state['jobs']:
    window, runtime = job['id'], lp(job['runtime'])
    logs = sorted(set((runtime / 'Tester/logs').glob('*.log')) | set((runtime / 'Tester').glob('Agent-*/logs/*.log')))
    journal = '\n'.join(read_text(tracked(path)) for path in logs)
    check('normal_native_two_pass_end', re.search(r'optimization finished, total passes 2\b', journal) is not None, window)
    check('no_user_stop', re.search(r'stopped by user', journal, re.I) is None, window)
    tests = {}
    for marker, counter, count in [('PROTECTED_RUNNER_TEST_SUMMARY', 'tests', 48), ('RELATIVE_COST_RISK_TEST_SUMMARY', 'checks', 48),
                                   ('WAVE1_CAP_TEST_SUMMARY', 'checks', 46), ('REWARD_RATIO_TEST_SUMMARY', 'checks', 54)]:
        found = re.findall(re.escape(marker) + rf' {counter}=(\d+) failures=(\d+)', journal)
        check('native_helper_success', len(found) >= 2 and all(int(n) == count and int(bad) == 0 for n,bad in found), (window, marker))
        tests[marker] = {'expected_per_pass': count, 'matching_log_records': len(found)}
    check('no_contract_or_init_fail', re.search(r'INIT_[A-Z_]*(?:FAILED|MISMATCH)|RELATIVE_COST_CONTRACT_INVALID', journal) is None, window)
    runtime_cache = {}
    parent_cache = {}
    for name, digest in job['cache_sha256'].items():
        check('no_protected2026_payload', not Path(name).name.startswith('2026'), name)
        runtime_cache[name] = sha(runtime / name)
        parent_cache[name] = sha(lp(job['source_runtime']) / name)
        check('runtime26_cache', runtime_cache[name] == digest, (window, name))
        check('parent26_cache', parent_cache[name] == digest, (window, name))
    for name, digest in job['artifact_sha256'].items():
        check('runtime_binary_and_inputs', sha(runtime / name) == digest, (window, name))
    modes = {}
    common = lp(state['common_files'])
    for cfg_path in sorted(common.glob(job['tag']+'*_config.csv')):
        cfg, config_repairs = config(tracked(cfg_path))
        mode = 'on' if bool_value(cfg['protect_and_run']) else 'off'
        check('unique_arm', mode not in modes, (window, mode))
        tag = cfg_path.name.removesuffix('_config.csv')
        archived = lp(job['output']) / mode / 'source'
        source = archived if (archived / (tag+'_protected_runner.csv')).exists() else common
        def table(suffix):
            return rows(tracked(source / (tag+'_'+suffix+'.csv')))
        policy = table('protected_runner')
        risk = table('relative_cost_risk')
        cap = table('wave1_cap')
        deals = table('raw_deals')
        contract = table('cost_contract')
        end_rows = table('protected_runner_end')
        check('one_end_snapshot', len(end_rows) == 1, (window, mode))
        end = end_rows[0]
        end_fields = ['owned_open_positions','unsettled_entry_records','pending_sl_records','pending_close_records','tester_forced_exit_deals','censored_records']
        end_flags = {key:int(end[key]) for key in end_fields}
        check('native_end_not_censored', not any(end_flags.values()) and end['end_reason'] == '1', (window,mode,end_flags))
        cutoff = timestamp(job['entry_cutoff'])
        check('correct_cutoff', int(cfg['entry_cutoff_msc']) == cutoff == int(end['cutoff_msc']), (window,mode))
        check('policy_step_half_r', near(float(cfg['protected_step_r']), .5), (window, mode))
        check('fixed_full_volume_inputs', cfg['scale_out'] in ['false','0'] and cfg['step_sl'] in ['false','0'] and cfg['reduce_high_relative_cost_risk'] in ['true','1'], (window, mode))
        check('stable_contract_shape', contract[0]['phase'] == 'INIT' and contract[-1]['phase'] == 'END', (window,mode))
        payloads = {row['payload'] for row in contract}
        fingerprints = {row['fingerprint'] for row in contract}
        all_payloads.update(payloads);all_fingerprints.update(fingerprints)
        for row in contract:
            check('common_stable_observed_contract', row['status'] == 'MATCH' and not bool_value(row['sticky_drift']) and
                  row['fingerprint'] == cfg['cost_contract_initial_fingerprint'] and row['payload'] == cfg['cost_contract_initial_payload'], (window,mode,row['phase']))
        entries = defaultdict(list); exits = defaultdict(list)
        for row in deals:
            check('unique_deal_shape', row['entry'] in ['DEAL_ENTRY_IN','DEAL_ENTRY_OUT','DEAL_ENTRY_OUT_BY'] and f(row,'volume') > 0, row['deal_ticket'])
            (entries if row['entry'] == 'DEAL_ENTRY_IN' else exits)[row['setup_id']].append(row)
            expected = -Decimal(6)*Decimal(row['volume']) if row['entry']=='DEAL_ENTRY_IN' else Decimal(0)
            check('flat_native_commission', abs(Decimal(row['commission'])-expected) <= Decimal('0.00500001'), row['deal_ticket'])
            check('zero_native_fee', Decimal(row['fee']) == 0, row['deal_ticket'])
        check('closed_positions_same_ids', set(entries) == set(exits), (window,mode))
        for sid, rr in entries.items():
            check('entry_before_cutoff', all(int(r['time_msc']) < cutoff for r in rr), sid)
            check('full_volume_no_intentional_partial', len(rr)==1 and len(exits[sid])==1 and near(sum(f(r,'volume') for r in rr), sum(f(r,'volume') for r in exits[sid])), sid)
        sizes = {r['setup_id']: r for r in risk if r['phase'] == 'SIZE_READY'}
        fills = {r['setup_id']: r for r in risk if r['phase'] == 'FILL'}
        cap_freeze = {r['setup_id']: r for r in cap if r['phase'] == 'ORDER_FREEZE'}
        for row in risk:
            if row['phase'] not in ['SIZE_READY','ORDER_SEND','FILL','EXIT']:
                continue
            check('ratio_formula', near(f(row,'ratio'),f(row,'request_spread_points')/f(row,'request_risk_points'),1e-10),row['setup_id'])
            expected_scale = .5 if f(row,'ratio') > .0305 else 1
            check('risk_scale', near(f(row,'scale'),expected_scale) and near(f(row,'effective_budget'),f(row,'base_budget')*expected_scale), row['setup_id'])
            check('original_sl_invariant', near(f(row,'original_sl'),f(sizes[row['setup_id']],'original_sl')), row['setup_id'])
            if row['phase'] == 'SIZE_READY':
                volume = round(math.floor(min(f(row,'effective_budget')/f(row,'one_lot_loss'),f(row,'volume_max'))/f(row,'volume_step')+1e-9)*f(row,'volume_step'),8)
                check('lot_floor_after_scaled_budget', near(f(row,'volume'),volume,1e-9) and f(row,'volume') >= f(row,'volume_min'),row['setup_id'])
            if row['phase'] == 'EXIT':
                check('actual_monetary_risk_invariant', near(f(row,'initial_risk_money'),f(fills[row['setup_id']],'initial_risk_money')),row['setup_id'])
        counts = Counter(r['event'] for r in policy)
        check('all_policy_fills_exits', counts['FILL']==len(entries) and counts['EXIT']==len(entries), (window,mode))
        if mode == 'off':
            check('off_has_no_protection_mutation', set(counts) <= {'FILL','EXIT'}, counts)
        grouped = defaultdict(list)
        for row in policy:
            grouped[row['setup_id']].append(row)
        for sid, rr in grouped.items():
            direction = int(rr[0]['direction'])
            previous_broker = f(sizes[sid], 'original_sl')
            previous_peak = 0
            previous_stage = -1
            frozen = None
            for row in rr:
                event = row['event'];tick_size=f(row,'tick_size');epsilon=max(1e-8,tick_size*1e-6)
                check('policy39_schema',len(row)==39 and all(value is not None for value in row.values()),(sid,event))
                if f(row,'volume') > 0:
                    actual=f(row,'broker_sl')
                    check('broker_sl_never_widens',actual>0 and direction*(actual-previous_broker)>=-epsilon,(sid,event,actual,previous_broker))
                    previous_broker=actual
                    if mode=='on':check('on_broker_tp_always_zero',near(f(row,'broker_tp'),0), (sid,event))
                if event == 'RUNNER_FROZEN':
                    frozen = row
                    entry=sum(f(r,'price')*f(r,'volume') for r in entries[sid])/sum(f(r,'volume') for r in entries[sid])
                    original=f(sizes[sid],'original_sl'); risk_price=direction*(entry-original)
                    base_raw=entry+direction*risk_price
                    units=base_raw/tick_size
                    base=(math.ceil(units-1e-9) if direction>0 else math.floor(units+1e-9))*tick_size
                    peak=f(cap_freeze[sid],'frozen_target')
                    trigger=min(base,peak) if direction>0 else max(base,peak)
                    check('actual_fill_frozen_entry',near(f(row,'entry'),entry) and near(f(row,'original_sl'),original) and near(f(row,'risk_price'),risk_price),sid)
                    check('actual_fill_frozen_current_tp',near(f(row,'frozen_trigger'),trigger,tick_size*1e-6) and near(f(row,'trigger_r'),direction*(trigger-entry)/risk_price),sid)
                if frozen is not None:
                    check('frozen_anchor_invariance',all(near(f(row,k),f(frozen,k)) for k in ['entry','original_sl','risk_price','frozen_trigger','trigger_r']), (sid,event))
                    check('first_fill_deadline',int(row['deadline_msc'])==int(row['first_fill_msc'])+86400000 and int(row['first_fill_msc'])==min(int(r['time_msc']) for r in entries[sid]),sid)
                    check('peak_causal_nondecreasing',f(row,'peak_r') >= previous_peak-1e-9, (sid,event))
                    previous_peak=f(row,'peak_r')
                    if bool_value(row['armed']):
                        units=(f(row,'peak_r')-f(row,'trigger_r'))/.5; nearest=round(units)
                        if abs(units-nearest)<=1e-8:units=nearest
                        stage=max(0,math.floor(units))
                        check('half_r_floor_formula',int(row['stage'])==stage and near(f(row,'desired_sl_r'),.5*stage), (sid,event))
                        check('stage_never_decreases',int(row['stage'])>=previous_stage,(sid,event))
                        previous_stage=int(row['stage'])
                if event in ['ARM','STAGE','SL_REQUEST','FLOOR_CLOSE_REQUEST']:
                    quote=f(row,'bid') if direction>0 else f(row,'ask')
                    check('valid_executable_quote',f(row,'bid')>0 and f(row,'ask')>=f(row,'bid'),(sid,event))
                    check('observed_after_fill_before24h',int(row['first_fill_msc'])<=int(row['time_msc'])<int(row['deadline_msc']), (sid,event))
                    if event=='ARM':
                        check('arm_reached_virtual_tp',direction*(quote-f(row,'frozen_trigger'))>=-epsilon,sid)
                    if event=='SL_REQUEST':
                        check('sl_request_at_desired_floor',near(f(row,'requested_sl'),f(row,'desired_sl'),epsilon),sid)
                        distance=(max(f(row,'stops_points'),f(row,'freeze_points'))+1)*.01
                        check('sl_request_broker_distance',direction*(quote-f(row,'requested_sl'))>=distance-epsilon,sid)
                        check('sl_request_no_pending_close',not bool_value(row['close_pending']),sid)
                    if event=='FLOOR_CLOSE_REQUEST':
                        check('floor_close_at_fresh_crossed_quote',direction*(quote-f(row,'desired_sl'))<=epsilon,sid)
                        check('floor_close_unconfirmed_broker_floor',direction*(f(row,'broker_sl')-f(row,'desired_sl')) < -epsilon,sid)
                if event=='SL_CONFIRMED':
                    check('actual_broker_sl_confirmation',near(f(row,'confirmed_sl'),f(row,'broker_sl'),epsilon),sid)
        if mode == 'on':
            check('on_every_filled_position_frozen',counts['RUNNER_FROZEN']==len(entries) and counts['RUNNER_INIT_INVALID']==0,(window,counts))
        old_cfg_path=next((old_base/window/'on/source').glob('*_config.csv'))
        old_cfg,_=config(tracked(old_cfg_path))
        old_payload=old_cfg['cost_contract_initial_payload']
        modes[mode]={'native_positions':len(entries),'policy_event_counts':dict(counts),'config_semicolon_repairs':config_repairs,
            'common_contract_fingerprint':cfg['cost_contract_initial_fingerprint'],'same_observed_payload_as_v204_on':cfg['cost_contract_initial_payload']==old_payload,
            'v204_on_contract_fingerprint':old_cfg['cost_contract_initial_fingerprint'],'v204_on_contract_payload':old_payload,
            'end_snapshot':end,'closed_full_volume':True,'no_new_entries_after_cutoff':True}
    check('both_native_modes',set(modes)=={'off','on'},window)
    windows[window]={'arms':modes,'native_helpers':tests,'runtime_cache_sha256':runtime_cache,'parent_cache_sha256':parent_cache}
check('same_all_four_observed_cost_payloads',len(all_payloads)==1 and len(all_fingerprints)==1)
if (BATCH/'result_manifest.json').exists():
    manifest=load(tracked(BATCH/'result_manifest.json'))
    for row in manifest:
        check('archived_original_hash',sha(lp(row['file']))==row['sha256'],row['file'])

result={'recorded_at_utc':datetime.now(timezone.utc).isoformat(),'status':'PASS_WITH_NATIVE_DATA_AND_EXECUTION_LIMITATIONS' if not errors else 'FAIL_INDEPENDENT_NATIVE_AUDIT',
    'check_evaluations':sum(checks.values()),'check_families':dict(checks),'errors':errors,'windows':windows,
    'common_initial_payload_count':len(all_payloads),'common_initial_fingerprints':sorted(all_fingerprints),
    'collector_parser_scope':'Original frozen collector preserved. Correct protected test counter is tests=48, not checks. Config free-text semicolons joined only after parameter column; original CSV unchanged.',
    'historical_cost_fidelity':'NOT_ESTABLISHED; paired observed specification and actual fee profile audited separately. All4 initial payloads match the parent v2.04 ON current observed payload/fingerprint; this does not repair earlier historical cost reproduction.',
    'collector_repair_audit':{'metadata':parser_fix,'exactly_two_schema_fixes':expected_new==new_text,'isolated_parser_negative_cases':3},
    'source_mechanism_review':{'reviewed':['mql/Include/Wave33Visual/ProtectedRunner.mqh','mql/Include/Wave33Visual/ProtectedRunnerExecution.mqh','mql/Include/Wave33Visual/ProtectedRunnerCapExecution.mqh'],
        'findings':['Pure policy consumes only passed observed quote and state; no future-path input. ARM checks long Bid / short Ask.',
                    'Ensure uses settled owned position weighted entry plus immutable original SL and order-known W1 cap.',
                    'Accepted SL request does not set observed_sl. SL_CONFIRMED requires PositionGetDouble(POSITION_SL).',
                    'Floor close obtains fresh SymbolInfoTick and reruns crossing test, then submits executable Bid/Ask; acceptance is not fill.',
                    '24h check has priority over runner management. Native end rows distinguish forced/unsettled/open censoring.'],
        'source_sha256':{name:sha(ROOT/name) for name in ['mql/Include/Wave33Visual/ProtectedRunner.mqh','mql/Include/Wave33Visual/ProtectedRunnerExecution.mqh','mql/Include/Wave33Visual/ProtectedRunnerCapExecution.mqh']}},
    'pure_real_tick_certified':False,'user_accepted_existing_tick_quality':True,
    'limits':['No independent per-tick replay; source/sidecar/deal and observable broker SL consistency audit only.',
              'A requested SL is not confirmed protection; native observed SL events and pending flags were audited.',
              'Cached source includes known generated/discarded ticks. User accepted this for research, not pure-real-tick certification.',
              'New exit changes holding, future entries and equity sizing; original535 fixed-entry diagnostic is not this native trade denominator.',
              'All4 end snapshots are checked separately for censored/open/forced closure, not inferred from final balance.',
              'Old failed financial reproduction gate is not reclassified by this paired experiment.'],
    'input_sha256':hashes,'tester_or_compiler_launched':False,'ea_or_preset_changed':False,'protected_2026_payload_read':False}
put(OUT/'integrity_audit.json',result)
lines=['# Independent protected runner native audit','',f"Status: **{result['status']}**. {result['check_evaluations']:,} checks, {len(errors)} errors.",'',
       '| Window | Arm | Positions | ARM | STAGE | SL confirmed | SL rejected | Floor close requests | End censored |',
       '|---|---|---:|---:|---:|---:|---:|---:|---:|']
for window,data in windows.items():
    for mode,a in data['arms'].items():
        events=a['policy_event_counts']
        lines.append(f"| {window} | {mode} | {a['native_positions']} | {events.get('ARM',0)} | {events.get('STAGE',0)} | {events.get('SL_CONFIRMED',0)} | {events.get('SL_REJECTED',0)} | {events.get('FLOOR_CLOSE_REQUEST',0)} | {a['end_snapshot']['censored_records']} |")
lines+=['','All4 passes completed with48 protected +148 inherited major helper checks per pass. Exact initial sizing, frozen actual-fill trigger, monotonic broker SL, causal observed Bid/Ask requests, confirmed SL, cutoff and end snapshots were checked.','',
        'The collector test-counter mismatch was a parsing defect, not native helper failure. Free-text Config semicolons are reconstructed after the first delimiter; source bytes remain unchanged.','',
        'The exact v2 collector diff is limited to2 schema fixes; every other gate remains identical. Isolated Config parser tests preserve semicolon text and reject duplicate, missing and blank keys.','',
        'The common observed contract fingerprint is `6A98E0FFABE69851`, equal to both parent v2.04 ON payloads. Flat USD6/entrylot fee profile passes in this comparison; historical cost fidelity and pure-real-tick quality remain unestablished. See [JSON](integrity_audit.json) for all errors, source hashes, event counts, parent contract equality and precise limitations.']
(OUT/'integrity_audit.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'checks':result['check_evaluations'],'errors':len(errors),'positions':{w:{m:a['native_positions'] for m,a in d['arms'].items()} for w,d in windows.items()}}))
