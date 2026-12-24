# Wave33 cap後のrisk・負け入口診断 QA

判定：**DESCRIPTIVE_DIAGNOSIS_COMPLETE / NOT_VALIDATED_OR_ADOPTED**。

[診断PLAN](../../reports/backtest/analysis/wave33_cap_followup_20261105/PLAN.md)、[結果](../../reports/backtest/analysis/wave33_cap_followup_20261105/README.md)、[監査](../../reports/backtest/analysis/wave33_cap_followup_20261105/feature_audit.json)、[完了記録](../../reports/backtest/analysis/wave33_cap_followup_20261105/completion_audit.json)。

- 対象347件・204勝143敗、6系統・23群を保持。元のcontrol経済的再現FAIL、2025既検討、生成/不整合tick等の限定は解除しない。
- 入口値はORDER時点。anchor既知<=ORDER、chop snapshotの評価時刻==ORDER、path既知<=ORDERを確認。ATRはknownがORDERより厳密に前のM5 SMA14(TR)。gapのある観測窓を連続70分と解釈しない。
- 欠測を隠さず、chop同時高安順序不明48件はUNKNOWN。MFEの全0は未計測で、負けが有利に動かなかったラベルではない。
- spread/SL四分位は入口値だけで構成。Q4を候補として選んだのは結果確認後で、新OOSや事前登録比較とは呼ばない。全23群を保存し、良い群だけを提示しない。
- Q4除外の42勝損失/45敗除去、救済勝ち4件損失/29件維持を照合。数量半分の例は0.5だけで、倍率探索をしない。再加重・差引の金額をnative filter成績へ言い換えない。
- 独立担当がデータ取得時点・全347coverage・risk/exit解釈・Q4集計を確認した。旧資料の不適合cohortや未計測MFEを転用しない。

次の研究候補はSLTPを維持した入口相対costによるrisk縮小の一要因。費用条件を再現可能にし、境界/倍率を先に固定した別期間比較を経るまで実装・正式採用しない。今回EA・preset変更、追加テスター実行、最適化はしていない。
