# Wave33 protected runner 独立ソースレビュー

状態：**PASS_INDEPENDENT_PROTECTED_RUNNER_SOURCE_REVIEW**。281照合、エラー0。native実行・コンパイルはこのreviewerでは行っていない。

全量の仮想TP到達→建値→0.5R刻みの希望SLを確認。元SL・risk・fill時刻は固定、LONG Bid/SHORT Askで判定する。希望floor割れは新quoteでclose要求し、broker確認前の保護を主張しない。floor/time決済は未確定SLを待たず優先でき、close pending後は新SLを送らない。

OFFのPlan・FeedClosed・tester guard・fill risk block・cap adapter本文は維持。86入力、最適化はbool一つ。新旧費用契約や保有による入口集合の変化は終了後の会計課題とする。

ONの誤った固定SL・TP文字列は修正済み。native強制終了コメント・未完positionはCENSOREDへ区別し、金額そのものは原本へ保持する。費用後BE・勝率維持・収益性は認定しない。

根拠：[JSON](independent_review.json)。既知データ制約はユーザー指定で維持。通常EA・既存結果・設定は変更していない。
