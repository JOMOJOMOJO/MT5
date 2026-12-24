# Wave33 v2.03 ①手前へのTP短縮のみ・準備QA

状態：**BUILD_REVIEW_PASS / NATIVE_PENDING / NOT_ADOPTED**。静的凍結判定は[deployment.json](../../reports/qa/w33_w1_cap_20261104/deployment.json)を正とし、native結果は未確認。

[固定PLAN](../../reports/optimization/wave33_w1_cap_2025/PLAN.md)、[仕様](../../docs/validation/wave33-wave1-cap-native-v203.md)、[旧診断](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/README.md)。

新規 `Wave33Wave1CapVerifier` はv2.01の注文方式を継承し、cap boolだけを追加する。Plan・注文直前・約定後再調整で同じ目標方針を使う。既知①・bufferを注文時に固定し、SLとrisk分母を保持。部分利確・追従・逆①決済・TP延長はOFF。

必要な証跡は[専用QA](../../reports/qa/w33_w1_cap_20261104/)に置く。protected_beforeは旧211資産、raw compileログはbuild/ea_compile.logとbuild/tests_compile.log。独立レビュー・静的照合・依存sourceと実行ファイルのmanifestを保存して起動前に再照合する。

nativeのhelper成功・費用後損益・対照再現は起動後の別ゲート。ユーザー再開まで収集せず、完了後にOFFの元347件再現とONの新規/消失入口まで確認する。現段階で収益性や通常EA採用を認定しない。

EAと検査scriptは各0 errors/0 warningsでコンパイル成功。MetaEditorプロセスの戻り値1に対し、元ログのResultと生成EX5を照合して成功を判断した。独立レビューはPASS_PRELAUNCH_WITH_NATIVE_PENDING。追加46と元RR54のhelper検査はOnInitで実行する構成で、native成功はまだ確認していない。元211資産のSHAは静的照合で再確認する。
