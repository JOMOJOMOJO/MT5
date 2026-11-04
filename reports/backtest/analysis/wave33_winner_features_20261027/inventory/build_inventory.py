"""Read-only Wave33 archive inventory. Never starts an MT5 process."""
from pathlib import Path
import csv, json, hashlib, collections, datetime, subprocess

ROOT = Path.cwd()
OUT = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/inventory'
COMMON = Path(r'C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\Common\Files')
TERMINAL = ROOT.parents[2]
OUT.mkdir(parents=True, exist_ok=True)

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''): h.update(b)
    return h.hexdigest()

def decode(b):
    if b.startswith((b'\xff\xfe', b'\xfe\xff')): return b.decode('utf-16')
    return b.decode('utf-8-sig', errors='replace')

def location(path):
    try: return path.relative_to(ROOT).as_posix()
    except ValueError: return str(path)

def sidecar(config, suffix):
    if config.name == 'config.csv': return config.with_name(suffix + '.csv')
    return config.with_name(config.name[:-len('config.csv')] + suffix + '.csv')

def bounds(path):
    if not path.exists(): return {}
    with path.open('rb') as f:
        head = f.read(16384)
        f.seek(max(0, path.stat().st_size-16384)); tail=f.read()
    lines=decode(head).splitlines(); last=decode(tail).splitlines()
    if len(lines)<2: return dict(size=path.stat().st_size, empty=True)
    sep=';' if ';' in lines[0] else ','
    header=next(csv.reader([lines[0]], delimiter=sep))
    first=next(csv.reader([lines[1]], delimiter=sep))
    final=next(csv.reader([last[-1]], delimiter=sep))
    ti=header.index('bar_time') if 'bar_time' in header else (header.index('time') if 'time' in header else 0)
    # Only timestamp/symbol/tf metadata is retained. No OHLC is consumed for features.
    return dict(size=path.stat().st_size, first_bar_time=first[ti] if len(first)>ti else '',
                last_bar_time=final[ti] if len(final)>ti else '',
                first_symbol=first[0] if first else '', tf=first[1] if len(first)>1 else '')

paths=[ROOT / p for p in subprocess.check_output(['rg','--files','reports'], text=True).splitlines()
       if ('wave33' in p.lower() or 'w33' in p.lower()) and p.lower().endswith('config.csv')]
paths += [p for p in COMMON.glob('*config.csv') if 'wave33' in p.name.lower() or 'w33' in p.name.lower()]
configs=[]
for p in paths:
    rows=list(csv.reader(decode(p.read_bytes()).splitlines(), delimiter=';'))
    c={r[0]:r[1] for r in rows[1:] if len(r)>1}
    b=bounds(sidecar(p, 'lower_bars'))
    end=b.get('last_bar_time','')
    row=dict(config_path=location(p), config_sha256=digest(p), config_bytes=p.stat().st_size,
             version=c.get('ea_version',c.get('version','')), symbol=c.get('symbol',''),
             upper_tf=c.get('upper_tf',''),lower_tf=c.get('lower_tf',''),
             tag=c.get('resolved_run_tag',''),tester_orders=c.get('tester_orders',''),
             reward_r=c.get('reward_r',''),
             half_at_1r=c.get('daytrade_partial_at_1r',c.get('partial_exit_enabled','')),
             max_hold_hours=c.get('max_holding_hours',c.get('maximum_holding_hours','')),
             lower_bars_path=location(sidecar(p,'lower_bars')) if b else '', **b,
             holdout_payload_not_scanned=end.startswith('2026'),
             events_path=location(sidecar(p,'events')) if sidecar(p,'events').exists() else '')
    configs.append(row)

fields=list(dict.fromkeys(k for row in configs for k in row))
with (OUT/'archive_configs.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(configs)

# Common Files is a unique run-tag index; copies under reports are retained separately above.
common_rows=[r for r in configs if str(COMMON) in r['config_path']]
for r in common_rows:
    first=r.get('first_bar_time',''); last=r.get('last_bar_time','')
    r['range_years']=','.join(str(y) for y in range(int(first[:4]),int(last[:4])+1)) if first[:4].isdigit() and last[:4].isdigit() else ''
    r['event_counts']={}
    # Relevant additional years only; avoid re-counting all engineering traces and sealed 2026.
    if r['range_years'] and any(y in r['range_years'].split(',') for y in ('2016','2018','2023','2024')) and not r['holdout_payload_not_scanned']:
        ep=Path(r['events_path'])
        if ep.exists():
            with ep.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.DictReader(f,delimiter=';')
                k='event' if 'event' in (reader.fieldnames or []) else 'event_type'
                counts=collections.Counter(row.get(k,'') for row in reader)
            r['event_counts']={k:v for k,v in counts.items() if k in ['WAVE1_BREAK','SIGNAL','ORDER','FILL','EXIT','TEST_END']}
            r['events_sha256']=digest(ep)

native=[]
bases=TERMINAL/'bases'
for server in ['Bybit-Live','XMTrading-MT5 3']:
    for symbol in ['XAUUSD+','USDJPY','EURUSD','GBPUSD','AUDUSD','USDCAD','USDCHF']:
        for kind, ext in [('history','hcc'),('ticks','tkc')]:
            d=bases/server/kind/symbol
            if not d.exists(): continue
            for p in sorted(d.glob('*.'+ext)):
                native.append(dict(server=server,symbol=symbol,kind=kind,name=p.name,
                                   path=str(p),size=p.stat().st_size,
                                   holdout=int(p.stem[:4])>=2026 if p.stem[:4].isdigit() else None,
                                   payload_read=False,coverage_verified=False))
with (OUT/'native_cache_metadata.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(native[0]));w.writeheader();w.writerows(native)

existing=ROOT/'reports/research/entry_candidates/data_20261014/dataset_manifest.json'
data=json.loads(existing.read_text(encoding='utf-8'))
bar_sources=[]
for s in data['sources']:
    if s['year']>=2026: continue
    p=Path(s['path'])
    bar_sources.append(dict(**s, exists=p.exists(), price_broker=data['source_broker_server'],
                            wave33_entries=False, feature_payload_read=False))

summary=dict(status='PASS_READ_ONLY_METADATA_INVENTORY',scope='Wave33 reports configs + Common Files configs + explicit native cache metadata + existing USDJPY bar manifest',
             config_files=len(configs), common_unique_run_tags=len(common_rows),
             common_runs=common_rows, native_metadata_files=len(native),
             archived_usdjpy_bars=bar_sources, usd_manifest_sha256=digest(existing),
             no_mt5_launch=True,no_strategy_change=True,no_holdout_2026_payload_analysis=True,
             caveat='Same file hashes or same year/version entries are not independent samples. Native cache filenames prove existence only, not complete or exportable history.')
(OUT/'manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(config_files=len(configs),common_runs=len(common_rows),native_cache_files=len(native),
                     additional_runs=[{k:r[k] for k in ['tag','version','symbol','upper_tf','lower_tf','first_bar_time','last_bar_time','event_counts']} for r in common_rows if r['event_counts']]),ensure_ascii=False,indent=2))
