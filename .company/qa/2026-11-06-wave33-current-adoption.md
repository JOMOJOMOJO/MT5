# Wave33Current v2.05 採用QA

**USER_AUTHORIZED_SOFTWARE_ADOPTION / BUILD_STATIC_INDEPENDENT_REVIEW_PASS / CURRENT_NATIVE_RUN_PENDING**。

ユーザーの「いったん今のが一番いいのでEAに反映してほしい」を受け、[現行版](../../docs/validation/wave33-current-v205.md)を追加した。直前の[結果QA](2026-11-06-wave33-relative-risk-results.md)の採用保留は当時の判定として保持する。今回のユーザー指定によるソフトウェア採用と、収益性・OOS・live認定を分ける。

[照合結果](../../reports/qa/w33_current_20261106/adoption_verification.json)、[独立レビュー](../../reports/qa/w33_current_20261106/independent_review.md)、[ビルド](../../reports/qa/w33_current_20261106/ea_compile.log)。旧188資料不変、独立253項目・採用照合246項目成功、0 errors/0 warningsでEX5生成・同期SHA一致。

v2.04 ONの数量/SLTP/管理計算を保持。標準risk半減ON、cap ON、RR1、元SL固定、全量、24h。研究用の銘柄/RR固定と共有費用vetoを外し、費用はrun別観測のみへ変更。broker費用の強制固定や無条件の他銘柄成績認定はしない。通常チャートの注文許可は追加しない。

今回新しいnative実行は行っていない。旧4pass・全535取引の証拠と現行版のソース/ビルド整合を区別する。2024H2の赤字・既検討期間・tick/歴史的費用の制約は未解決。
