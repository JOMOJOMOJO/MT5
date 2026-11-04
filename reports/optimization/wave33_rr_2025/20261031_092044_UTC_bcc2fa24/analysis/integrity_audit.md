# Wave33 v2.01 RR2条件の独立実装・データ監査

判定：**PASS_WITH_DATA_LIMITATIONS**。7,209照合、エラー0。MT5の起動・再テスト・元証跡の変更なし。

- 凍結82artifactと回収41artifactのSHAを照合。旧130 EA/Include/presetも不変。collectorの正規化名修正だけは旧/新SHAを既知の変更記録と照合した。
- 入力80、RRだけの2条件全探索。native XMLに1.0/1.2の2行。両実行AgentでRR54/観測46/競合76の失敗0、H1は各passの正規化済みCSV45項目失敗0。
- M1/M5の全CSVは両条件と旧v2.00 ONでbyte一致。初期契約/build11項目も旧nativeと一致。
- 全FILLの実約定を原dealで加重平均し、元SLと要求RRから独立に丸めたTPがbroker確認イベントと一致。入口/確認/出口のSLも元値を保持。

| 条件 | 実FILL/TP確認/EXIT | native原deal純益 | 実際の確認RR範囲 |
|---|---:|---:|---:|
| rr1_0 | 347 | $-672.83 | 1.00000000〜1.00000000 |
| rr1_2 | 346 | $-707.71 | 1.20000000〜1.20754717 |

RRは利益側ティック丸めで指定値以上になることがある。1.2が1Rへ戻された実装ではない。

## 限定

- 2025 was previously examined; no new OOS or forward proof
- Native optimization journals do not reprint generated/mismatched-minute warnings; fixed source/bar identity inherits baseline6generated/14mismatch/1466ticks qualification
- Both observer summaries record71083382observed ticks; this is not pure-real-tick certification
- Initial11contract/build fields match oldnative; post-terminal symbolDB mutation remains unexplained and is not declared harmless
- SL unchanged assertion is for all observed execution snapshots plus frozen source; private broker-state history is not separately captured
- Fixed347 quote/costproxy outcome audit is separate; no broker-fill equivalence claimed here

元sourceと会計の独立結果は別に参照する。詳細な検査名・件数・元XML値はintegrity_audit.jsonを正とする。
