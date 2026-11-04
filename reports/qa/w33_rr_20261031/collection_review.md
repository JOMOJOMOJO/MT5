# RR2条件最適化：回収時のH1テストCSV参照名の独立確認

対象batch：`20261031_092044_UTC_bcc2fa24`。読取調査のみでEA・テスター再起動、元CSVやEAの変更を行っていない。

## 判定

`_h1efficiency_policy_tests.csv`は欠測ではない。最適化で付いた銘柄名`XAUUSD+`を、凍結済みH1テスト用の`W33H1EffSafeTag`が`XAUUSD_`へ正規化する。そのため実ファイル名には`XAUUSD__<hash>`が含まれる。一方、collectorは通常CSVと同じ未正規化`XAUUSD+_<hash>`を要求していた。

凍結版と現行`H1EfficiencyTests.mqh`のSHA256は一致。正規化は先頭80文字を対象に、ASCII英数字/underscore/hyphenだけを保持し、それ以外をunderscoreへ置換する既存仕様である。最適化時にテストを省略する分岐はない。

## 実ファイル

- RR1.2の元tag：`w33rr_20261031_092044_6c5b35_XAUUSD+_4676D77F239EA881_0`
- RR1.0の元tag：`w33rr_20261031_092044_6c5b35_XAUUSD+_998E35BB95A6B7C9_0`
- 両方の対応する正規化済みH1テストCSVに`SUMMARY;PASS;45;0`が存在。
- 両CSVのSHA256：`79ed876dfddb5776e0e40812b04f954a8c7859a6ede53189b66d7bd5c8cbce67`。
- 実行Agent39760と39761のログには、それぞれ`REWARD_RATIO_TEST_SUMMARY checks=54 failures=0`、`FIXED_ENTRY_RR_TEST_SUMMARY checks=46 failures=0`、`OPPOSITE_CONFLICT_TEST_SUMMARY checks=76 failures=0`が存在。待機Agent39762〜39765には同テスト出力がなく、これを実行passと数えない。

## 回収側の修正案

既存と同じ正規化関数からH1テストCSV名を導出し、passごとのsourcesへその実在ファイルを明示的に加える。元ファイルをrenameしたり、H1テストのPASS要求を取り除いたりする必要はない。通常CSVのprefixは従来どおり元tagを使い、H1テストだけの例外として元名と導出名の対応を保存する。再テストは不要。

なおConfig CSVの自由文には引用されていないsemicolonが含まれるため、Pythonで値を取り込む場合は各行の先頭列をキー、残り列をsemicolonで結合した文字列を値とする。RR/version/tagなどの機械判定値の列は2列で、今回のH1名ずれとは別の既存serialization制約である。

本確認は回収名と自己テスト実行の証跡のみを保証する。年間native損益、固定347件、TP反映、全期間バー等は別途監査が必要。
