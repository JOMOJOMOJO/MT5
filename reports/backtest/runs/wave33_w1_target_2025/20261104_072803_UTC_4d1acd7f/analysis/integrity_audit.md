# v2.02 固定347件・独立実装/データ監査

判定：**PASS_WITH_DATA_AND_ARCHIVE_LIMITATIONS**。27,609照合、データ/数学エラー0、証拠保管の不足に該当する照合8。

- 凍結manifest24件のうち21件が存在しSHA一致。元の欠落6件中3件は元SHAと同一のバイナリ/SETから回復、元compile log3件は欠落のまま。archive_recovery.json参照。再コンパイル/テスター再実行なし。
- 実行バイナリ/設定・回収証拠・既存140資産のSHA一致。欠落以外に凍結/現行ファイルのSHA相違なし。
- native全期間、71,083,382ticks/353,655bars、54+59項目失敗0。注文送信sourceなし・native注文ログなし・残高5000のまま。
- 両方式347件・62列。入口/SL/数量/リスク金額/①known/bufferを元入力へ全数照合。延長156・短縮190・同じ1。
- Decimalによる独立の内側丸め、目標・価格R・金額R・歴史的費用proxyを確認。全数決着、配置不能・打切りなし。
- 基準RR1は前回observerの347件のoutcome/時刻/価格/損益まで一致。元nativeとの差4件・合計−0.75938Rを継承。

## 限定

- Three original compile logs are absent; fresh compilation with zero warnings is not established by this archive. Native executed113 helper checks all pass. Three original binary/preset omissions recovered byte-identically are explicitly recorded in archive_recovery.json
- Quote prices are not assured broker-executable, especially during session reopening
- All347 activation lags0 still do not establish intra-millisecond execution order
- Changed-exit swap/fee are not recomputed; historical-cost proxy not native counterfactual netprofit
- No orders sent: native report0trades is expected; later entries/compounding of a full strategy are not represented
- Previously viewed2025 and identical data inherits known generated6minutes/mismatch14minutes limitations

## 証拠保管の不足

```json
[
  {
    "check": "frozen artifact hash",
    "detail": "reports/qa/w33_w1_target_20261102/build/ea_compile.log"
  },
  {
    "check": "current implementation artifact hash",
    "detail": "reports/qa/w33_w1_target_20261102/build/ea_compile.log"
  },
  {
    "check": "frozen artifact hash",
    "detail": "reports/qa/w33_w1_target_20261102/build/ea_compile_final.log"
  },
  {
    "check": "current implementation artifact hash",
    "detail": "reports/qa/w33_w1_target_20261102/build/ea_compile_final.log"
  },
  {
    "check": "frozen artifact hash",
    "detail": "reports/qa/w33_w1_target_20261102/build/pure_tests_compile.log"
  },
  {
    "check": "current implementation artifact hash",
    "detail": "reports/qa/w33_w1_target_20261102/build/pure_tests_compile.log"
  },
  {
    "check": "archived compile proof available",
    "detail": "ea_compile_final.log"
  },
  {
    "check": "archived compile proof available",
    "detail": "pure_tests_compile.log"
  }
]
```
