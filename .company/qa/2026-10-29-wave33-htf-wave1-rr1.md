# Wave33 H1/H4・①の元点関係・固定1:1 QA

判定：`PASS_OFFLINE_WITH_MEASUREMENT_LIMITS / NO_FILTER_PROMOTION`。

ユーザーの指示に従い、部分利確を評価から除き、既存入口・初期SLを固定した全数量±1R・24時間のH1/H4診断を実施。[主報告](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/README.md)、[仕様](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/protocol.md)。EA、プリセット、売買条件の変更はなし。新規EA/テスター起動なし。起動済みの一致する端末からの元足参照読取のみあり。

- 完全M1集計系統：[監査](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/audit.json)。11,917線、実元点26,818照合、平行線1,492件、30ポジション×H1/H4×6特徴360照合、1,127固定1Rラベル再計算。
- ネイティブ元足感度系統：[監査](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_sensitivity/audit.json)。12,050線、実元点27,134照合、平行線1,517件、同360特徴と1,127ラベル一致。144集計、48推論、2020候補SHAを別実装で照合。
- [参照照合](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_sensitivity/reference_comparison.csv)：8つのrun×TFの重複完全足の生時刻・全OHLC100%一致、価格誤差0。時計補正なし。実UTCは未検証。
- [入口後の監査](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_sensitivity/postentry/audit.json)：413取引×時間足/369ポジション。部分入口足・最終到達足を横断/接触判定から除外。未来の再横断なしを入口条件にしない。保存元データ・選抜SHA不変。
- 図：[定義](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/channel_definition.png)、[年別](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_summary.png)、[8例](../../reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/cases/index.html)。実元足A/B/CとM1の①を別パネルにし、全画像を表示確認。保存データによる図でありMT5ネイティブ表示QAではない。

H4は完全240本方式で短いセッションの約3分の1が除かれていた。別感度系統で短いセッション・初期256本を含めた結果、H4チャネル分類653/1,127件が変化。現在の履歴改訂とknown_at代理の制約を明示。EA内の元足処理や線描画を検証・修正したと主張しない。

主系統の2020候補はNONE。感度系統はH1先1R線ありを2020で固定したが、2023/24とも不合格。H1①付近線の弱さは補助仮説、H4の近さは年で反転。閾値・特徴量の救済選抜をしない。既に調べた年を未使用OOSと呼ばない。

収益性、他銘柄一般化、現在EAの複数年成績、実Ask/費用/ティック執行、v1.97のネイティブ表示・速度QAは未合格/未実施のまま。このQAをデモ/ライブ承認に使わない。
