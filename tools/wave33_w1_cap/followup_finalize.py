"""Record a bounded entry-risk hypothesis; never claim a new filter backtest."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
OUT = ROOT / 'reports/backtest/analysis/wave33_cap_followup_20261105'
f = pd.read_csv(OUT / 'entry_features.csv')
g = pd.read_csv(OUT / 'feature_groups.csv')
audit = json.loads((OUT / 'feature_audit.json').read_text())
preserve = json.loads((OUT / 'winner_preservation.json').read_text())
components = json.loads((OUT / 'spread_risk_cost_components.json').read_text())
mask = f.spread_over_risk_bin.eq('Q4')
assert len(f) == 347 and int(f.net_cash.gt(0).sum()) == 204 and int(mask.sum()) == 87
assert abs(f.loc[mask, 'net_cash'].sum() + 715.43) < 1e-8
retained = f.loc[~mask]
half = np.where(mask, .5, 1.0)
illustration = {
    'status': 'POST_SELECTION_BOOKKEEPING_ONLY_NOT_NATIVE_BACKTEST',
    'selected_feature': 'ORDER.spread_points / ORDER.risk_points',
    'selected_group': 'highest quartile of all347 entry ratios',
    'cut': audit['label_blind_quartiles']['spread_over_risk'][2],
    'cut_selection': 'quartiles use feature values only; choosing Q4 as candidate is AFTER observing outcomes',
    'full': {'n': 347, 'wins': 204, 'losses': 143, 'cash': float(f.net_cash.sum())},
    'half_weight_high_ratio': {'n': 347, 'wins': 204, 'losses': 143,
                               'cash_reweighted': float((f.net_cash * half).sum()), 'weight': .5},
    'skip_high_ratio': {'n': len(retained), 'wins': int(retained.net_cash.gt(0).sum()),
                        'losses': int(retained.net_cash.lt(0).sum()),
                        'cash_fixed_recorded_sizes': float(retained.net_cash.sum())},
    'limitations': 'Recorded outcomes, costs and original quantity paths held fixed/proportional; no lot-step/min-volume/new entries/equity-size recomputation. No optimal weight established.',
}
assert abs(illustration['half_weight_high_ratio']['cash_reweighted'] - 310.135) < 1e-8
(OUT / 'weighting_illustration.json').write_text(json.dumps(illustration, indent=2) + '\n', encoding='utf-8')

lines = [
    '# Wave33：勝率を残すrisk配分と負け入口の限定診断', '',
    '判定：**研究候補は「入口のspread/SL比率が大きい群のrisk縮小」。未実装・未検証。**', '',
    '[元native結果](../../../optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/README.md)は、'
    '前回対照の費用再現不一致で隔離中。今回も既検討2025年の347件を記述するだけで、正式なfilter採用や収益性の認定ではない。'
    '[診断範囲](PLAN.md)を6系統・23群へ限定し、境界探索・SLTP grid・新しいMT5実行は行っていない。', '',
    '## 今回見つかった入口の違い', '',
    '指標は **発注直前のspread幅÷元SLまでの幅**。両方pointsで割る無次元比率。'
    '例：spread7points・SL幅200pointsなら3.5%、同じspreadでSL幅700pointsなら1%。'
    '入口時に記録済みの値を使い、将来の損益や保有中の最大利益を条件に使わない。', '',
    '| 比率の四分位 | 件数 | 勝ち／負け | 勝率 | 記録済み費用後cash | 前半R | 後半R |',
    '|---|---:|---:|---:|---:|---:|---:|']
for row in g.loc[g.family.eq('spread_over_risk')].itertuples():
    lines.append(f'| {row.group} | {row.n} | {row.wins}／{row.losses} | {row.win_rate:.2%} | ${row.cash:+.2f} | {row.H1_r:+.4f} | {row.H2_r:+.4f} |')
cut = illustration['cut']
lines += ['', f'この年の上位25%は比率{cut:.4%}より大きい87件で、42勝45敗・−715.43ドル。前半53件と後半34件の両方で負。'
          '境界自体は勝敗を使わない四分位だが、Q4を有望な除外/縮小候補として選んだのは結果確認後である。', '',
          '全四分位でspread中央値は7points。SL幅中央値はQ1から679、422.5、293、182pointsと小さくなっている。'
          '単なる絶対spread拡大ではなく、小さな構造SLに対して同じspreadが相対的に重い関係が見える。'
          'ただしQ4はcommission/swap前の価格損益でも−517.71ドル。原因を費用だけに帰属せず、SL幅・通常変動・時間帯/volatility等の代理指標である可能性も残す。', '',
          '## 勝率を維持する数量配分の説明例', '',
          '**以下は同じ年の記録済み結果を選択後に再加重した計算で、新しいバックテストではない。**'
          '取引の時刻・価格・勝敗・数量経路を固定し、損益が数量へ比例する仮定を置いている。', '',
          '| 帳簿上の扱い | 取引数 | 勝率 | 再加重/差引したcash |', '|---|---:|---:|---:|',
          '| 元の記録 | 347 | 58.79% | −$47.58 |',
          '| 高比率87件だけ元数量の半分 | 347 | 58.79%（固定した勝敗） | 約+$310.14 |',
          '| 高比率87件を除く | 260 | 62.31% | +$667.85 |', '',
          '0.5倍は考え方を示す一つの例で、最適倍率ではない。全取引を一律に半分にしても、理想比例計算では−47.58ドルが半分になるだけ。'
          '入口時の特徴によって負の期待値が持続する群を区別できるなら、条件付きの配分変更には研究価値がある。'
          'lot刻み・最小数量・費用・残高による次の数量/入口を再計算した結果ではなく、実EAの利益や勝率維持を保証しない。', '',
          '除外案では45負けと一緒に42勝を失う。TP短縮で救済した33勝のうち29勝は残り、4勝は除外される。'
          '数量縮小なら取引機会を残せる一方、救済勝ち4件の利益も小さくなる。勝率と勝ち件数と利益額を分けて評価する。', '',
          '## 他の特徴と採らない解釈', '',
          '| 方向と既存cap | 件数 | 勝率 | 記録cash | 前半R | 後半R |', '|---|---:|---:|---:|---:|---:|']
for row in g.loc[g.family.eq('side_cap')].itertuples():
    lines.append(f'| {row.group} | {row.n} | {row.win_rate:.2%} | ${row.cash:+.2f} | {row.H1_r:+.4f} | {row.H2_r:+.4f} |')
lines += ['', 'ロング・短縮なし82件は−647.01ドルだが、差の大半は前半に集中する。単純な方向除外より、両半期で不調な相対cost比率を優先候補にする。'
          '両条件を組み合わせた最大利益の探索はしていない。', '',
          '- ①往復度0.5以上233件の損益は−2.12ドル、0.5未満66件は−2.68ドル。今回の残った負けを単純な往復度だけで大きく分離する根拠は乏しい。48件は高安の同時刻順序不明で、ratio0をCLEANとして扱っていない。',
          '- request TPのRや①所要時間は、前半/後半で損益符号が変わる群が多い。今回の最良binへ合わせたTP変更は選ばない。',
          '- M5変動に対し小さいSL群も両半期で弱いが、SLを広げるだけで勝率・RR・利益が同時改善する証拠ではない。',
          '- 現行max_favorable_rは勝ちも含め全347件で0。固定RR経路では更新処理が動かない未計測欄であり、負けが一度もプラスにならなかった証拠ではない。建値/追従の効果には経路順序が必要。',
          '- 旧MFE研究は現在と同じ入口が28件だけで出口方式も異なる。現行347へ転用しない。', '',
          '## 記録と次の一要因', '',
          '6系統の情報はORDER時点に利用可能。chopはOrderSend直前のsnapshotを使い、ATRはknown_atがORDERより厳密に前の14観測M5足を使用。'
          f"ATR窓に非5分間隔のgapを含むものは{audit['atr_windows_with_non5min_gaps']}件あり、14観測足を70分固定とは扱わない。"
          '前半/後半は同じ既検討年の記述で、新OOSではない。', '',
          'ユーザーの「勝率・機会を残したい」という目的なら、次の一要因候補は、**SLTPは維持し、入口の相対costが大きい場合だけriskを小さくする**。'
          '実行時費用の記録/再現を先に解決し、比率の境界とrisk倍率を事前に固定して別期間で確認する必要がある。'
          'まだEAへ実装せず、0.5倍や約3.05%を採用済みの設定値とはしない。', '',
          '[全23群と除外時の勝ち/負け](feature_groups.csv)、[全347入口](entry_features.csv)、[時点監査](feature_audit.json)、'
          '[独立feature inventory](feature_inventory.md)、[独立risk/exit検討](risk_exit_review.md)、[勝ち保全](winner_preservation.json)、'
          '[再加重の仮定](weighting_illustration.json)、[cost構成](spread_risk_cost_components.json)。']
(OUT / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
completion = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
              'status': 'DESCRIPTIVE_DIAGNOSIS_COMPLETE_NOT_VALIDATED_OR_ADOPTED',
              'family_count': 6, 'groups': len(g), 'trades': 347,
              'primary_research_candidate': 'ENTRY_RELATIVE_COST_CONDITIONAL_RISK_REDUCTION_WITH_SAME_SL_TP',
              'selection_after_outcomes': True, 'independent_oos': False,
              'original_control_gate_still_failed': True,
              'ea_or_presets_changed': False, 'native_or_tester_launched': False,
              'weight_or_threshold_optimization': False,
              'halfweight_cash_is_bookkeeping_only': illustration['half_weight_high_ratio']['cash_reweighted']}
(OUT / 'completion_audit.json').write_text(json.dumps(completion, indent=2) + '\n', encoding='utf-8')
artifacts = list(OUT.glob('*')) + [ROOT / 'tools/wave33_w1_cap' / n for n in ['entry_feature_diagnostic.py', 'risk_exit_review.py', 'followup_finalize.py']]
manifest = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(artifacts)
            if p.is_file() and p.name != 'artifact_manifest.json'}
(OUT / 'artifact_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps(completion))
