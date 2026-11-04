# Wave33 v2.02：固定347入口の1R対①手前TP

ユーザーの「検証してみて」に基づく、[①手前TP案](../../../../knowledge/experiments/2026-11-02-wave33-adaptive-wave1-tp-proposal.md)の一比較。過去のRR1.2最適化とは別の、固定された価格目標の仮説として扱う。

## 固定する内容

- 新規`Wave33Wave1TargetDiagnostic` v2.02。2025年・XAUUSD+・M1・Model4・Bybit履歴時刻。既検討年で新OOSではない。
- 前回RR1実約定347件の入口時刻/価格・元SL・数量・金額リスクを同じCSVへ凍結する。①は元SIGNAL以前に確定済み、spreadは元ORDERで既知。全347件を分母に残す。
- 1回のnativeテスターで、同じOnTickを2つの観測器へ渡す。基準は全量固定1R、比較はLONG①高値−buffer／SHORT①安値＋buffer。bufferは既存値max（追加10points、元ORDER spread、1tick）を維持し、①内側へtick丸めする。保有中の新しい①でTPを動かさない。
- 初回元約定から24h。SL、数量、分割、建値、追従、低RRの見送り、buffer最適化などを同時に変えない。
- 目標を利益側へ置けない場合は`NOT_PLACEABLE_TARGET`として残す。打切りや配置不能を隠さず、勝手な除外・1R fallbackで分母を変えない。

## 結果の意味

このEAは注文を出さない。観測されたBid/AskでTP/SL/24h先着と価格Rを計測する**固定入口のquote経路診断**。元SL後の反発を勝ちへ戻さない。①手前でTPを延長する群、短縮する群、同じ群を事前の位置関係で分けて、失う勝ち・救う負け・利幅の変化を記録する。

quoteの存在は、その時刻/価格のbroker約定可能性を保証しない。前回1R観測の4件は休場明け付近で元native約定との残差があり、今回も基準1Rと旧観測・元nativeの残差を照合する。開始遅延0でも同一millisecond内順序の一致は証明できない。24h到達中に取引可能でない場合の実約定との違いも残す。

`OrderCalcProfit`による価格差と、元の手数料/swap/feeを使う`net_cost_proxy`を記録する。出口変更時の新しいswap/feeは再計算していないため、これを実約定の費用後純益とは呼ばない。後続入口・複利数量まで変わるEA全体の効果もこの診断では証明しない。

## データ凍結と起動

`prepare.ps1`は[deployment](../../../qa/w33_w1_target_20261102/deployment.json)の`BUILD_STATIC_PASS_NATIVE_PENDING`と全SHA、3入力、23列347件のCSV、①known≤signal≤元約定の順序を確認する。

HCC/TKC15件とterminal/metatesterは前回RR比較の凍結SHAに厳密照合する。銘柄DBは、変化し得る完了後runtimeではなく、v2.00実行前のstatusと元audit JSONに記録された名前/件数/メタデータ/SHAへ照合する。保存済みseedの現在の全銘柄フォルダを新runtimeへ凍結し、コピー前後・準備中の同一性も確認する。元DBの実行後変化が契約へ無害とは推測せず、初期native契約値は実行後に確認する。

専用runtime `D:\CodexMT5Wave33W1Target`、port39780。Optimization0・Model4・2025.01.01〜2026.01.01・M1・5000USD/lev100。deposit等はテスター環境の再現用で、注文リスク設定ではない。localのみ、remote/cloud・通常EA・DLL・ライブ注文は無効。private口座設定は専用runtimeだけに置き、repoには公開ini・入力・ハッシュを残す。FILE_COMMONコホートも一意な名前でコピーし、既存を上書きしない。

通常`scripts/backtest.ps1`の待機/監視ではなく、ユーザーの指示に合わせ専用`launch.ps1 -Execute`でHidden起動する。PIDと`LAUNCHED_AWAIT_USER_RESUME`を書いて直ちに戻り、ユーザーの終了連絡までポーリング・回収・解析・追加起動をしない。

## 終了連絡後

`collect_results.ps1`は専用terminal終了後だけ使用する。全期間のTest passed、RR54項目/W1目標59項目失敗0、configのtester1/optimization0/注文0、両モード全347ID・mode・打切り/配置不能の会計を確認する。2モードの観測tick数71,083,382・最終有効tickが旧RR基準と一致することも要求する。0取引のnative帳票は正常で、MT5が帳票を省略した場合もquote streamとnative完了が主証跡となる。

元CSVを変更せず回収し、nativeログ/帳票の口座情報を除去する。生成/不整合等の警告は保持し、Model4やキャッシュ存在だけで純粋なリアルティック検証と認定しない。結論は固定1Rからの勝敗入替・延長群/短縮群・全347件の価格Rと費用proxy・不明/打切り・元native残差に基づく。最良RRや他入力の追加探索はこの比較に含めない。
