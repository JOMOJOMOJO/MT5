"""2025 swap sensitivity on recorded fills and lots. No balance-based lot recalculation."""
import csv
import os
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
from xml.etree import ElementTree as ET

here = Path(__file__).resolve().parent
if os.name == 'nt':
    here = Path('\\\\?\\' + str(here))
window = here.parent / 'year2025'
cent = D('0.01')


def read(folder, suffix):
    file, = folder.glob('*_' + suffix + '.csv')
    with file.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=';'))


native = {}
ns = '{urn:schemas-microsoft-com:office:spreadsheet}'
for report in window.glob('arms*/*.xml'):
    rows = [[c.text for c in row.findall(ns+'Cell/'+ns+'Data')] for row in ET.parse(report).findall('.//'+ns+'Table/'+ns+'Row')]
    for values in rows[1:]:
        row = dict(zip(rows[0], values))
        native[int(row['InpResearchArm'])] = D(row['Profit'])

specs, ledgers = [], []
for arm in range(4):
    folder = window / f'arm{arm}/source'
    contract = read(folder, 'cost_contract')
    assert {c['status'] for c in contract} == {'MATCH'} and len({c['payload'] for c in contract}) == 1
    payload = dict(t.split('=', 1) for t in contract[0]['payload'].split('|') if '=' in t)
    assert payload['swap_mode'] == '1' and D(payload['point']) == D(payload['tick_size'])
    assert D(payload['tick_value_loss']) == D(payload['tick_value_profit']) == 1
    specs.append(payload)
    ledgers.append(read(folder, 'raw_deals'))
assert {k for k in specs[0] if len({s[k] for s in specs}) > 1} == {'swap_long', 'swap_short'}

rows = []
for arm, deals in enumerate(ledgers):
    entries = {d['position_id']: d for d in deals if d['entry'] == 'DEAL_ENTRY_IN'}
    exits = [d for d in deals if d['entry'] == 'DEAL_ENTRY_OUT']
    assert len(entries) == len(exits) == len({d['position_id'] for d in exits}) == len(deals) // 2
    totals = {k: sum(D(d[k]) for d in deals) for k in ('profit', 'commission', 'swap', 'fee')}
    net = sum(totals.values())
    assert net == native[arm]
    no_swap = net - totals['swap']
    common = [no_swap, no_swap]
    charged = 0
    for d in exits:
        e = entries[d['position_id']]
        volume = D(e['volume'])
        assert volume == D(d['volume']) and D(e['swap']) == 0
        side = {'DEAL_TYPE_BUY': 'swap_long', 'DEAL_TYPE_SELL': 'swap_short'}[e['type']]
        rate = D(specs[arm][side]).quantize(cent)
        assert abs(volume * rate) > cent
        units = round(D(d['swap']) / (volume * rate))
        assert units >= 0 and abs(units * volume * rate - D(d['swap'])) <= cent / 2
        charged += units > 0
        for k, source_arm in enumerate((0, 2)):
            swap = units * volume * D(specs[source_arm][side]).quantize(cent)
            common[k] += swap.quantize(cent, rounding=ROUND_HALF_UP)
    assert abs(common[arm // 2] - net) <= cent
    rows.append(dict(arm=arm, trades=len(entries), charged_positions=charged, **totals,
                     net_usd=net, booked_net_without_swap=no_swap, net_at_arm0_rates=common[0],
                     net_at_arm2_rates=common[1]))
with (here / 'costs_sensitivity_2025.csv').open('w', encoding='utf-8', newline='') as out:
    writer = csv.DictWriter(out, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
for r in rows:
    print(r['arm'], r['charged_positions'], r['net_at_arm0_rates'], r['net_at_arm2_rates'])
