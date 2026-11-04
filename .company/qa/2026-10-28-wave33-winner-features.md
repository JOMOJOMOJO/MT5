# Wave33 勝ち特徴研究QA

対象は[主報告](../../reports/backtest/analysis/wave33_winner_features_20261027/README.md)。旧版2020/2023/2024の1,027件と現行2025年100件を分離。入口・元SL・24hのOHLC経路を用い、Ask未保存・入口分・同足先後・欠損を明示した。

原本ハッシュ、ORDER前closed/known、2020だけの分位境界、全14,328セル、選定9セルの不変性、別実装のベクトル化経路、674件のDecimal cash/Rとイベント順を検算する。[検算結果](../../reports/backtest/analysis/wave33_winner_features_20261027/multiyear/verification.json)、[完了監査](../../reports/backtest/analysis/wave33_winner_features_20261027/completion_audit.json)。

追加固定計画で100特徴の最大2段判定木も1種類・3RR実行し、2020のみで学習、2023/2024で葉の選び直しなし。状態配列の別walkerと3,381予測が一致。単独結果を見た後の追加探索で、新cleanOOSではない。

判定は診断保存・条件採用未達。新しいEA条件なし、preset変更なし、追加MT5なし。native tick、旧EX5同一性、費用込み反実仮想EA、cleanOOS、利益、実運用のPASSは出さない。全複合モデルや全通貨適用の成績まで検証したとはしない。
