# Wave33：条件付きrisk半減を現行ベースラインへ採用

ユーザーの指定に基づき、既存Verifierを上書きせず `Wave33Current` v2.05と3つの現行presetを追加した。[操作仕様](../validation/wave33-current-v205.md)、[採用QA](../../.company/qa/2026-11-06-wave33-current-adoption.md)、[元の固定比較](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6/analysis/README.md)。

risk半減ON・3.05%・0.5倍、①TP短縮、基準RR1、元SL固定、全量24hを引き継ぐ。銘柄/RR等の研究専用固定と共有費用契約による起動/入口拒否を外し、run別の費用観測へ分離した。新規売買条件やdemo/live注文許可は追加していない。

旧188資料を保護。独立レビューで指摘された可変RRに対する「1R」表記は現行専用includeの文字列だけで修正し、旧includeを維持した。コンパイル0 errors/0 warnings、独立253項目・採用照合246項目成功。MetaEditor終了コード1は原ログ/EX5確認と分けて記録。EAを起動したら停止する既存指示を守り、今回EA/テスターは起動していない。

次の方向は[利益の上積み余地の診断案](../../knowledge/experiments/2026-11-06-wave33-current-baseline-adoption.md)。現状の勝ちを一律TP延長で失わないよう、入口固定で現在TP後の値動きを測る案だけを記録し、追加の出口ルールや閾値探索は実施していない。新しい外向けの実証知見は増えていないため、記事seedは追加せず既存の結果資料を正とする。
