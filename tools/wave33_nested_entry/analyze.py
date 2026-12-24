"""Account completed nested-entry passes and match by the original decision."""
import csv
import importlib.util
import re
import shutil
import xml.etree.ElementTree as ET

import pandas as pd

from prepare import ROOT, RUN, put, read, sha
from pathlib import Path
import os
import json


def load(path):
    return json.loads(read(path))


def archive(src, dest):
    src_hash = sha(src)
    if dest.exists():
        assert sha(dest) == src_hash, dest
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    assert sha(dest) == src_hash and sha(src) == src_hash
    return src_hash


def config(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        header, *rows = csv.reader(f, delimiter=';')
    assert header == ['parameter', 'value'] and len({row[0] for row in rows}) == len(rows)
    return {key: ';'.join(value) for key, *value in rows}


spec = importlib.util.spec_from_file_location('native_accounting', ROOT / 'tools/wave33_visual/analyze_h1_wait_native.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
reader.COLS += ['wave2_extreme_time', 'wave2_extreme_price', 'trigger_bar_time', 'trigger_known_at', 'trigger_line_price']
reader.EVENTS += ['NESTED_WAIT_ARMED', 'NESTED_M1_CONFIRMED', 'INVALIDATE']


def origin(row):
    fields = ['direction', 'upper_break_confirmed_at', 'wave1_start_time', 'wave1_start_price',
              'wave1_peak_time', 'wave1_peak_price', 'wave1_revision', 'wave2_extreme_time', 'wave2_extreme_price', 'event_at']
    return '|'.join(str(getattr(row, k)) for k in fields)


def nested_audit(events, signals, source):
    bars = pd.read_csv(source, sep=';', dtype={'bar_time': str}).set_index('bar_time')
    assert bars.index.is_unique
    logs = events.loc[events.event_type.eq('NESTED_M1_CONFIRMED')].set_index('setup_id')
    assert logs.index.is_unique and set(logs.index) == set(signals.setup_id)
    for sig in signals.itertuples():
        key = sig.setup_id
        check = dict(item.split('=', 1) for item in logs.loc[key].reason.split('|'))
        assert logs.loc[key].event_at == sig.event_at
        at = check['cross_bar']
        assert sig.trigger_bar_time == at and sig.trigger_known_at == check['pullback_known']
        assert sig.wave2_extreme_time < check['rebound_at'] < check['pullback_at'] < at
        assert check['rebound_known'] <= check['pullback_known'] <= at < sig.signal_known_at
        idx = bars.index.get_loc(at)
        assert bars.known_at.iloc[idx] == sig.signal_known_at
        direction = 1 if sig.direction == 'LONG' else -1
        assert direction * (float(check['pullback_price']) - float(sig.wave2_extreme_price)) > 0
        peak = float(check['rebound_price'])
        assert peak == float(sig.trigger_line_price)
        assert direction * (bars.close.iloc[idx-1] - peak) <= 0 < direction * (bars.close.iloc[idx] - peak)
        for stem, is_high in [('rebound', direction > 0), ('pullback', direction < 0)]:
            anchor_idx = bars.index.get_loc(check[stem + '_at'])
            assert check[stem + '_known'] == bars.known_at.iloc[anchor_idx + 2]
            price = float(check[stem + '_price'])
            col = bars.high if is_high else bars.low
            assert price == col.iloc[anchor_idx]
            assert all((1 if is_high else -1) * (price - col.iloc[anchor_idx + k]) > 0 for k in (-2, -1, 1, 2))
    return len(logs)


def quality_summary(journal):
    return sorted(set(line.split('\t')[-1] for line in journal.splitlines()
                      if re.search(r'real ticks.*(?:discard|absent|not matched)|ticks.*(?:generated|not matched)|history.*timeout', line, re.I)))


def account(job, batch, previous):
    runtime = Path(job['runtime'])
    report = runtime / (job['tag'] + '.xml')
    if not report.exists():
        return None
    matching_journals = sorted((runtime / 'Tester/logs').glob('*.log'))
    journal = '\n'.join(read(path) for path in matching_journals)
    if not re.search(r'optimization finished, total passes 2\b', journal):
        return None
    ns = {'s': 'urn:schemas-microsoft-com:office:spreadsheet'}
    rows = [[c.text for c in row.findall('s:Cell/s:Data', ns)] for row in ET.parse(report).findall('.//s:Row', ns)]
    parsed = [dict(zip(rows[0], row, strict=True)) for row in rows[1:]]
    native = {('on' if p['InpWaitForNestedM1'] == 'true' else 'off'): p for p in parsed}
    assert len(parsed) == len(native) == 2 and set(native) == {'off', 'on'}
    out = batch / job['id']
    reader.BATCH = out
    common = Path(os.environ['APPDATA']) / 'MetaQuotes/Terminal/Common/Files'
    manifest = {'native/' + report.name: archive(report, out / 'native' / report.name)}
    for path in matching_journals:
        manifest['native/' + path.name] = archive(path, out / 'native' / path.name)
    seen = {}
    for p in common.glob(job['tag'] + '*_config.csv'):
        cfg = config(p)
        mode = 'on' if cfg['wait_for_nested_m1'] == 'true' else 'off'
        assert mode not in seen and cfg['protect_and_run'] == 'false', mode
        seen[mode] = cfg
        tag = p.name.removesuffix('_config.csv')
        for src in common.glob(tag + '_*.csv'):
            rel = f'{mode}/source/{src.name}'
            manifest[rel] = archive(src, out / rel)
    assert set(seen) == set(native)
    config_exceptions = {'resolved_run_tag', 'input_hash', 'wait_for_nested_m1', 'cost_contract_shared_status'}
    config_changes = {key for key in set(seen['off']) | set(seen['on']) if seen['off'].get(key) != seen['on'].get(key)}
    assert config_changes <= config_exceptions and 'wait_for_nested_m1' in config_changes
    put(out / 'source_manifest.json', manifest)
    arms, positions, original, terminal_reasons, fill_reasons = {}, {}, {}, {}, {}
    reader.native_html = lambda arm: {'Total Net Profit:': native[arm]['Profit'], 'Total Trades:': native[arm]['Trades']}
    for mode in ['off', 'on']:
        p, event, signal, _, info, _, raw = reader.extract(mode)
        e = pd.read_csv(reader.source(mode, 'protected_runner_end'), sep=';')
        assert len(e) == 1 and e.end_reason.iloc[0] == 1
        assert e[['owned_open_positions', 'unsettled_entry_records', 'pending_sl_records', 'pending_close_records',
                  'tester_forced_exit_deals', 'censored_records']].eq(0).all().all()
        assert (raw.loc[raw.entry.eq('DEAL_ENTRY_IN'), 'time_msc'] < e.cutoff_msc.iloc[0]).all()
        contract = pd.read_csv(reader.source(mode, 'cost_contract'), sep=';')
        assert contract.phase.iloc[0] == 'INIT' and contract.phase.iloc[-1] == 'END'
        assert contract.fingerprint.nunique() == contract.payload.nunique() == 1
        assert contract.status.eq('MATCH').all() and not contract.sticky_drift.any()
        start_event = 'SIGNAL' if mode == 'off' else 'NESTED_WAIT_ARMED'
        anchor = event.loc[event.event_type.eq(start_event)].copy()
        anchor['origin'] = [origin(row) for row in anchor.itertuples()]
        assert anchor.origin.is_unique and anchor.setup_id.is_unique
        original[mode] = anchor.set_index('origin')
        terminal_reasons[mode] = event.loc[event.event_type.eq('INVALIDATE')].groupby('setup_id').reason.last().to_dict()
        fill_reasons[mode] = event.loc[event.event_type.eq('SKIP')].groupby('setup_id').reason.last().to_dict()
        info['nested_breakouts_checked'] = nested_audit(event, signal, reader.source(mode, 'lower_bars')) if mode == 'on' else 0
        p = p.join(anchor.set_index('setup_id')[['origin', 'event_at']].rename(columns={'event_at': 'original_at'}), on='setup_id')
        assert p.origin.notna().all() and p.origin.is_unique and int(native[mode]['Trades']) == len(p)
        p['target_room_r'] = (p.request_tp - p.entry_price).abs() / p.risk_price
        p.insert(0, 'window', job['id'])
        positions[mode] = p
        arms[mode] = dict(info, equity_dd=float(native[mode]['Equity DD %']), native_pf=float(native[mode]['Profit Factor']),
                          cost_fingerprint=contract.fingerprint.iloc[0], original_candidates=len(anchor))
        if mode == 'off':
            parent = load(previous / 'analysis/summary.json')[job['id']]['off']
            arms[mode]['prior_net_cash'] = parent['net_cash']
            parent_deals = next((previous / job['id'] / 'off/source').glob('*_raw_deals.csv'))
            old = pd.read_csv(parent_deals, sep=';')
            fields = ['time_msc', 'price', 'volume', 'profit', 'commission', 'swap', 'fee']
            arms[mode]['prior_deal_fields_equal'] = {field: old[field].equals(raw[field]) for field in fields}
        p.to_csv(out / (mode + '_positions.csv'), index=False)
    assert arms['on']['cost_fingerprint'] == arms['off']['cost_fingerprint']
    same_bars = {suffix: sha(reader.source('off', suffix)) == sha(reader.source('on', suffix)) for suffix in ['lower_bars', 'upper_bars']}
    assert all(same_bars.values()), (job['id'], same_bars)
    pair = positions['off'].merge(positions['on'], on='origin', how='outer', indicator=True, suffixes=('_off', '_on'), validate='one_to_one')
    a, b = pair.net_cash_off.notna(), pair.net_cash_on.notna()
    pair['category'] = 'both_same_entry'
    pair.loc[a & b & (pair.entry_msc_off.ne(pair.entry_msc_on) | pair.entry_price_off.ne(pair.entry_price_on)), 'category'] = 'both_changed_entry_time'
    pair.loc[a & ~b, 'category'] = 'off_only'
    pair.loc[~a & b, 'category'] = 'on_only'
    pair['delta_cash'] = pair.net_cash_on.fillna(0) - pair.net_cash_off.fillna(0)
    pair['delta_r'] = pair.net_r_on.fillna(0) - pair.net_r_off.fillna(0)
    on_sid = pair.origin.map(original['on'].setup_id)
    pair['on_terminal_reason'] = on_sid.map(terminal_reasons['on'])
    pair['on_skip_reason'] = on_sid.map(fill_reasons['on'])
    pair['on_original_signal_present'] = on_sid.notna()
    pair.to_csv(out / 'matched_positions.csv', index=False)
    comparison = {}
    for label, g in pair.groupby('category'):
        record = dict(n=len(g), off_wins=int(g.net_cash_off.gt(0).sum()), off_losses=int(g.net_cash_off.lt(0).sum()),
                      on_wins=int(g.net_cash_on.gt(0).sum()), on_losses=int(g.net_cash_on.lt(0).sum()),
                      delta_cash=round(g.delta_cash.sum(), 2), delta_r=g.delta_r.sum(),
                      on_terminal_reasons=g.on_terminal_reason.value_counts().to_dict(), on_skip_reasons=g.on_skip_reason.value_counts().to_dict(),
                      win_to_loss=int((g.net_cash_off.gt(0) & g.net_cash_on.lt(0)).sum()),
                      loss_to_win=int((g.net_cash_off.lt(0) & g.net_cash_on.gt(0)).sum()))
        if label == 'both_changed_entry_time':
            record.update(entry_delay_median_minutes=((g.entry_msc_on - g.entry_msc_off) / 60000).median(),
                          original_sl_unchanged=int(g.initial_sl_on.eq(g.initial_sl_off).sum()),
                          risk_width_ratio_median=(g.risk_price_on / g.risk_price_off).median(),
                          tp_room_r_median_off=g.target_room_r_off.median(), tp_room_r_median_on=g.target_room_r_on.median())
        comparison[label] = record
    delta = arms['on']['net_cash'] - arms['off']['net_cash']
    assert abs(sum(item['delta_cash'] for item in comparison.values()) - delta) < .011
    return dict(arms=arms, same_bar_file_bytes=same_bars, delta_cash=round(delta, 2), attribution=comparison,
                config_changes=sorted(config_changes), quality_observations=quality_summary(journal))


def write_report(out, results):
    complete = len(results) == 2
    text = ['# Wave33：M1の押しと再突破を待つ入口の固定比較', '']
    if complete:
        improved = all(r['delta_cash'] > 0 and r['arms']['on']['equity_dd'] <= r['arms']['off']['equity_dd'] for r in results.values())
        text += [('両期間の固定基準を満たしたため、次の検証候補。' if improved else
                  '新方式を採用する事前基準は、両期間で損益改善かつ最大DDが悪化しないこと。今回、その基準に届かなかった。'), '']
    else:
        text += ['2024年後半の結果を照合済み。2025年はテスター完走後に追加する。', '']
    text += ['XAUUSD+、M5→M1、各期間の初期残高は5,000 USD。取引数・勝率・Rは元ポジション単位。損益は手数料・スワップ・費用込み。DDはMT5のエクイティDD。', '',
             '| 期間 | 入口 | 取引数 | 勝率 | 純損益 USD | 平均損益 R | 最大DD | 最大連敗 |',
             '|---|---|---:|---:|---:|---:|---:|---:|']
    labels = {'year2025': '2025年', 'year2024h2': '2024年後半'}
    for window, data in results.items():
        for mode, name in [('off', '現行と同じ入口'), ('on', 'M1の押し待ち')]:
            r = data['arms'][mode]
            text.append(f"| {labels[window]} | {name} | {r['n']} | {r['win_rate']:.2%} | {r['net_cash']:+.2f} | {r['mean_r']:+.4f} | {r['equity_dd']:.2f}% | {r['max_loss_streak']} |")
    for window, data in results.items():
        label = labels[window]
        text += ['', f'## {label}の約定差', '',
                 '| 内訳 | 件数 | 現行の勝・負 | 新方式の勝・負 | 差額 USD | 差R |',
                 '|---|---:|---:|---:|---:|---:|']
        for kind, name in [('both_same_entry', '同じ時刻・価格で約定'), ('both_changed_entry_time', '両方約定・入口変更'),
                           ('off_only', '現行だけ約定'), ('on_only', '新方式だけ約定')]:
            r = data['attribution'].get(kind)
            if r:
                text.append(f"| {name} | {r['n']} | {r['off_wins']}・{r['off_losses']} | {r['on_wins']}・{r['on_losses']} | {r['delta_cash']:+.2f} | {r['delta_r']:+.4f} |")
        delay = data['attribution'].get('both_changed_entry_time')
        if delay:
            text += ['', f"入口の変わった{delay['n']}件は差額{delay['delta_cash']:+.2f} USD。待ち時間中央値は{delay['entry_delay_median_minutes']:.2f}分、元の勝ちから負けへ{delay['win_to_loss']}件、元の負けから勝ちへ{delay['loss_to_win']}件。初期SL価格は{delay['original_sl_unchanged']}件で一致した。②を共通の構造点とし、既存のSL算式は発注時スプレッドも含むため、遅い発注ではSL価格が変わり得る。", '']
        base = data['arms']['off']
        changed = [k for k, equal in base['prior_deal_fields_equal'].items() if not equal]
        text += [f"前回対照の純損益は{base['prior_net_cash']:+.2f} USD。今回対照との約定照合で異なる項目は{'、'.join(changed) or 'なし'}。今回の両方式は銘柄費用指紋 `{base['cost_fingerprint']}` が一致し、期間中の変更なし。M1・M5出力のファイル一致は `{data['same_bar_file_bytes']}`。",
                 '', f"新方式の全{data['arms']['on']['nested_breakouts_checked']}シグナルを確定足の山谷と認識時刻、突破の終値で照合した。両パスの終了時に保有、未決済、テスター末尾の強制決済、打切りは0件。既知のティック品質制約は引き継ぐ。",
                 '', f'[対応全件](../{window}/matched_positions.csv)・[原本ハッシュ](../{window}/source_manifest.json)']
    text += ['', '照合キーは方向・上位足の起点と①終点・リビジョン・②の時刻と価格・元の入口判定時刻。保有状態で後続候補が変化するため、片側だけの約定をすべて直接のフィルター効果とみなさない。取引ごとの初期リスクで割ったRを使い、複利による数量差と価格経路の変化を分けて読む。', '',
             'CSVの `ea_version` に継承元の2.07表記が残っていた。凍結EX5、ソースのバージョン宣言、実行レポートのEA名、`wait_for_nested_m1` の値でv2.08の両パスを照合した。', '', '[集計と見送り理由](summary.json)']
    (out / 'README.md').write_text('\n'.join(text) + '\n', encoding='utf-8')


def main():
    state = load(RUN / 'latest.json')
    batch = RUN / state['batch']
    for rel, digest in state['frozen_sha256'].items():
        assert sha(batch / 'frozen' / rel) == digest, rel
    for job in state['jobs']:
        runtime = Path(job['runtime'])
        for rel, digest in job['files_sha256'].items():
            assert sha(runtime / rel) == digest, rel
    previous = ROOT / Path(state['previous_off_reference']).relative_to(Path(str(ROOT).removeprefix('\\\\?\\')))
    result = {}
    for job in state['jobs']:
        item = account(job, batch, previous)
        if item:
            result[job['id']] = item
    output = batch / 'analysis'
    output.mkdir(exist_ok=True)
    put(output / 'summary.json', result)
    write_report(output, result)
    status = 'COMPLETE' if len(result) == 2 else 'PARTIAL'
    put(output / 'accounting_status.json', dict(status=status, completed_passes=2 * len(result),
                                               windows=list(result), summary='summary.json'))
    print(json.dumps(dict(status=status, windows={w: dict(
        delta_cash=r['delta_cash'],
        arms={m: {k: v[k] for k in ['n', 'win_rate', 'net_cash', 'equity_dd', 'max_loss_streak', 'mean_r']}
              for m, v in r['arms'].items()},
        attribution=r['attribution']) for w, r in result.items()})))


if __name__ == '__main__':
    main()
