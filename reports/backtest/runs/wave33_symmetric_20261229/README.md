# Wave33BothOneR v2.10　売買共通の基準

## 高速化の比較

[基準版](w33both_8560fc01/job.json)と[Fast2](w33both_8db15356/job.json)は完走。[検証結果](w33both_8db15356/comparison.json)は約19.8倍、全740取引の結果一致。再照合コマンドは `python tools/wave33_continuation/compare_poll.py w33both_8db15356`。以降の集計には完走した基準版を使う。

[中断版](../wave33_both_1r_20261228/README.md)と同一の検証用EX5で、戦略入力の差は InpShortMaxAgeMinutes=8 → 0 のみ。買い・売りともM1で山谷4点の転換または②後の最初の確定反応の終値突破。H1・H4の判定は記録・分析用。M5①まで1R以上の余地、全量1R、②の外側に設定した元SL、24時間経過後の最初の決済可能ティックで終了。元のリスク枠は有効証拠金の1%、相対スプレッド3.05%超で半減。初期5,000 USD、XAUUSD+、2023年12月〜2026年11月。実口座発注無効。最適化なし。

3期それぞれの取引数が最低150、理想240に届くか確認する。勝ちとTP到達を区別し、目標55%、費用後平均R、PF、DD、売買別と入口別を評価する。中断版との差は2025年10月27日20時29分までで比較し、全期間とは区別する。[事前の検討](../../analysis/wave33_symmetric_20261229/README.md)で調べたH1未確定、H4中期、H4押し戻りの結果も報告する。同一の市場履歴であり独立した将来検証とは扱わない。

[中断した初回](w33both_1a5f19cd/job.json)の再実行分の[入力](w33both_8560fc01/inputs.set)・[テスター設定](w33both_8560fc01/tester_public.ini)。完走後の回収手順。

```
python tools/wave33_continuation/both_one_r.py --collect-symmetric w33both_8560fc01
python tools/wave33_continuation/symmetric_context.py --reuse --symmetric reports/backtest/runs/wave33_symmetric_20261229/w33both_8560fc01
```
