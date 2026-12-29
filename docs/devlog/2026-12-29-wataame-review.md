# ③初動の匿名レビューを追加

[前段](2026-12-29-wataame-structure.md)の `5015268c` から、既存ログに基づく[目視用HTML](../../reports/backtest/analysis/wave33_wataame_review_02/review.html)を作成した。Aは早い起点突破の全30件。Bは遠い簡易線、終値待ち不足、既存対照を抽出した別の30件。優先は結果を使わず3期×売買の6件に絞った。判定は143時点、人間の回答は未収集。

[結果と再現手順](../../reports/backtest/analysis/wave33_wataame_review_02/README.md)に抽出と制約を記録。分境界より遅く認識した2時点で初回の始点検査が失敗し、判明済みの範囲だけで算出するよう修正した。5点の再生成とChromeでの模擬回答を確認。元の1,628件・EAは変更なし。MT5と実取引は使用していない。

次の担当者はHTMLだけを開き、優先6件の初回回答を取得してから[判定上の注意](../../knowledge/experiments/2026-12-29-wataame-review.md)と照合する。人間の記入内容は共有前に取り扱いを確認する。観測専用EAの実装は別相談。
