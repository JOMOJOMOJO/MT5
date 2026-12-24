# Wave33 全535利確後経路・結果QA

**OUTPUT_INTEGRITY_PASS_WITH_LIMITATIONS / PURE_REAL_TICK_FAIL / NO_EXIT_ADOPTION**。

[結果と原本](../../reports/backtest/runs/wave33_continuation_2024h2_2025/20261106_102011_UTC_4ac30f07/analysis/README.md)。2期間正常終了、36境界テスト各pass成功、全535行・3745目標行、注文0。native出口535件のquote時刻/価格は一致。1件の49.17h後TPは厳密24hへ含めず、203/108到達として保持。

利確後の最高到達中央値1.97R/2.59Rだが元SL再訪162/203・85/108。利益保護の研究余地はあるが、一律延長は採用しない。現行EA/設定変更、新しいnative実行なし。

新たにH2原ログの実tick破棄29472/180916分・9whole daysが確認された。2025も不在6分/破棄14分。日別累計/複数journalを重複加算せず、期間summaryの価格不一致1297/4113971ticksを採用する。旧warning抽出が期間summaryを取りこぼすため、別parserで補い、元資料は保持。品質不合格を工学PASSで相殺しない。
