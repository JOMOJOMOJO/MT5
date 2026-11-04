# Wave33 v1.98 H1突破待ち QA

対象：[仕様](../../docs/validation/wave33-h1-breakout-wait-v198.md)、`Wave33H1BreakoutWaitVerifier`。状態は[deployment.json](../../reports/qa/w33_h1_breakout_wait_20261029/deployment.json)が正。ネイティブ比較前の静的/ビルド合格と、ネイティブ動作・利益の合格は別。

- 既存v1.97、共通Engine/既存include、旧プリセット/既存EX5を保護ハッシュで保存し、変更しない。新EAと3純粋ポリシー/テストファイル、新しい実行adapterを追加。
- 新EA/テストScriptをcanonical `scripts/compile.ps1`で対象明示してビルド。専用compile logへ保存。MetaEditor終了コード1でも、fresh EX5とログの`0 errors, 0 warnings`を照合する。
- 純粋ポリシーの63合成テストをOnInit実行。対称性、距離の境界、最寄りを先に選ぶ、線固定、部分足拒否、利用可能時刻、連続性、斜め線の時点投影、重複足、期限/元SL優先など。実行結果は最初のテスター起動後の`H1_WAIT_TEST_SUMMARY checks=63 failures=0`で確認する。未実行を合格に数えない。
- 独立レビューの修正：待機中の偽ENTRY、発注直前のBid/期限/候補の再確認、EngineのCOMPLETEDによる終了、キャンセル元理由、旧半分利確パネル文言。
- H1のネイティブ256確定足、2/2、観測時刻known_at。過去へ線を認識済みとしない。必要履歴が不足すればALLOW_UNAVAILABLEとして記録。H4は診断に限る。
- 通常注文と待機後注文は同じSubmitFixedOrder経路。元SL固定、再数量計算、broker stops/freeze、最小ロット、ポジション所有、MarkOrderSubmittedを確認。待機後は元①余地を再度vetoに使わない。
- 1R全数量TPを最初からbrokerへ送信し、実約定後に再確認。元SLを書き換えない。TP未確認/訂正待ち・約定滑り・訂正前に仮想TPを越えた成行決済を別イベントに残す。
- 実注文はMQL_TESTERのみ。比較は独立portable端末、live trading OFF、OFF/ON同一キャッシュ/実行ファイル/仕様。口座設定を公開物へ出さない。既存端末を停止/変更しない。

固定の2025年1年間でOFF/ONを起動したら、ユーザーが再開するまで成績読取や再試行をしない。データ品質、約定別帰属、全数量1R会計、月別・売買別・連敗、未決待機・テスト末尾打切りは終了後の監査項目。以前に見た2025年なので独立OOSとは主張しない。いまのステータスを収益性/実運用の承認に使わない。
