"""Parse deduplicated period quality summaries, without rewriting raw evidence."""
import re

from common import RUN, load, lp, put, sha

state = load(RUN / 'latest.json')
batch = lp(state['output'])
result = {}
for job in state['jobs']:
    summaries, evidence, hashes = {}, {}, {}
    daily = set()
    for path in sorted((lp(job['output']) / 'native').glob('*.log')):
        hashes[path.name] = sha(path)
        for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
            if 'XAUUSD+ :' not in line:
                continue
            message = line[line.index('XAUUSD+ :'):].strip()
            if re.search(r'\d{4}\.\d{2}\.\d{2} 23:59.*(?:real ticks absent|real ticks discarded|tick prices mismatch)', message):
                daily.add(re.search(r'\d{4}\.\d{2}\.\d{2}', message)[0])
            if not re.search(r'\d{4}\.\d{2}\.\d{2} 00:00 - \d{4}\.\d{2}\.\d{2} 00:00', message):
                continue
            if not re.search(r'absent for|discarded for|not matched', message):
                continue
            evidence.setdefault(message, {'journal': path.name, 'line': number, 'message': message})
    patterns = {
        'real_tick_absent_minutes': r'real ticks absent for (\d+) minutes of (\d+) total minute bars',
        'real_tick_discarded_minutes': r'real ticks discarded for (\d+) minutes of (\d+) total minute bars',
        'real_tick_discarded_whole_days': r'real ticks discarded for (\d+) whole days',
        'volume_mismatch_bars': r'tick volumes not matched for (\d+) minute bars',
        'price_mismatch_ticks': r'tick prices of (\d+) ticks not matched for (\d+) minute bars',
        'last_prices_absent_bars_bid_used': r'last prices absent for (\d+) minute bars, bid prices used',
    }
    for key, pattern in patterns.items():
        values = {tuple(int(v) for v in m.groups()) for line in evidence for m in [re.search(pattern, line)] if m}
        assert len(values) <= 1, (job['id'], key, values)
        if values:
            value = next(iter(values))
            summaries[key] = value[0]
            if key in ['real_tick_absent_minutes', 'real_tick_discarded_minutes']:
                assert summaries.get('total_minute_bars', value[1]) == value[1]
                summaries['total_minute_bars'] = value[1]
            if key == 'price_mismatch_ticks':
                summaries['price_mismatch_bars'] = value[1]
    assert summaries['real_tick_discarded_minutes'] > 0
    summaries['discarded_minutes_fraction_of_period_bars'] = summaries['real_tick_discarded_minutes'] / summaries['total_minute_bars']
    result[job['id']] = {'pure_real_tick_gate': 'FAIL_NATIVE_REAL_TICKS_ABSENT_OR_DISCARDED', **summaries,
        'daily_issue_dates': sorted(daily), 'deduplicated_period_evidence': list(evidence.values()),
        'journal_sha256': hashes, 'counting_policy': 'Use period summary once; do not add duplicate tester/core logs or daily cumulative tick counters.',
        'bid_fallback_scope': 'Missing Last prices with Bid used is separate from invalid/unavailable Bid/Ask quotes.',
        'result_scope': 'Cached/reconstructed quote-path description, not historical-market execution proof.'}
put(batch / 'analysis/native_data_quality.json', result)
print(__import__('json').dumps({w: {k:a[k] for k in ['pure_real_tick_gate','real_tick_absent_minutes','real_tick_discarded_minutes','price_mismatch_ticks','total_minute_bars']} for w,a in result.items()}))
