# Wave33 実験台帳 W33-R15

|項目|記録|
|---|---|
|問い R15-L|同じ波の旧線または同時成立する別方式に余地があり、線変更・優先順位が線位置不足の主な制約になり得るか|
|系譜|親は[構造01](2026-12-29-wataame-structure.md)。[時刻監査06](../../docs/devlog/2026-12-30-wataame-entry-clock.md)で既知時刻と選択時刻を分離。[監視枠14](../../docs/devlog/2026-12-30-wataame-shadow.md)は別仮説として保留|
|重複を避けた範囲|01で検討した未突破140件の一律除外、早期起点突破20件、終値待ちの一律短縮は再試験しない。今回は当時選べた線の推移だけを検証|
|競合説明|初回線が遠い、②更新等の波変更、最低余白、終値進行。それぞれの重複と最初の観測を分離。因果効果は不明|
|対象|1340bd05、探索済みXAUUSD+、M5×M1、2023年12月〜2026年11月。主層1,628、別層218。[費用・品質・未知と反証条件](../../reports/qa/w33_wataame_reaction_15/manifest.md)|
|事前固定|77b2ab37 [計画](../../reports/qa/w33_wataame_reaction_15/PLAN.md)と[入力](../../reports/qa/w33_wataame_reaction_15/manifest.csv)、eca344c6 [対象と時差例](../../reports/qa/w33_wataame_reaction_15/freeze.md)。欠測・未来情報・未説明差1件で経路停止|
|封印|820e793e [予測](../../reports/qa/w33_wataame_reaction_15/seal.csv)と[モデル](../../reports/qa/w33_wataame_reaction_15/model.csv)。実測比較前に固定|
|結果|3c149f86 [照合](../../reports/qa/w33_wataame_reaction_15/verification.csv)と[検算ハッシュ](../../reports/qa/w33_wataame_reaction_15/verification_manifest.csv)。技術PASS。R15-Lは同一波で26/674、必要条件の過半数に届かずFAIL。採用BLOCK|
|反証・再開|[詳細と再現手順](../../reports/qa/w33_wataame_reaction_15/README.md)。同条件での再探索は終了。既存の目視で初回線の妥当性と②更新後の扱いを確認する。別方式の実行可否・独立期間は未確認。新しい変更は別仮説として事前登録|

[作業記録](../../docs/devlog/2026-12-30-wataame-reaction.md)から初回の検査停止・復旧経緯を追える。
