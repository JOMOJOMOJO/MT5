# 実験台帳 W33-R26-A　新Bの正式監視と逆Cの採否

028d4e11から[6人工系列を事前固定](../../reports/qa/w33_wataame_abc_26/PLAN.md)。[R25](2027-01-01-wataame-unsent.md) は新規同方向Bと逆Cを別々の後続として与えた。[R11](../../reports/qa/w33_wataame_connected_11/PLAN.md)と[R12](../../reports/qa/w33_wataame_confirmed_12/README.md)は既存の採用seedを条件にした。今回の追加はM1から上位足を作り、同じ列のA→B→CでBがCの起点を作り得るかを検証すること。[接続仕様](2026-10-25-wave33-connected-pair-and-label-plan.md)と[確定競合](2026-10-31-wave33-opposite-conflict-v200.md)を分ける。原仕様の選択・実装採用は保留。

## 結果

1e889851→8e3c909d は初回6系列BLOCK。f3709532→9addffad は追加2系列でB改訂の手計算差0→1がありBLOCK。出力は双方とも別プロセスで一致。[保存経路と検算](../../reports/qa/w33_wataame_abc_26/README.md)では、比較側の延長後BだけにCが接続し、同じCを維持しつつ正式Bに既存規則も適用することは論理的に両立しない。機械判定は上書きしない。実機・採用BLOCK。上限8系列で終了。[引継ぎ](../../docs/devlog/2027-01-01-wataame-abc.md)。
