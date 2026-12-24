# v2.03 cap-only：独立コードレビュー

判定：**PASS_PRELAUNCH_WITH_NATIVE_PENDING**。設計・最終sourceを独立担当が読み取りで照合。重大な問題なし。rootでコンパイルを実施し、native実行・収益性は未確認。

- OFFは元v2.01のPlan・発注・約定後TP再調整を維持。ORDER/FILL sidecarは受動記録で、Emit順や売買状態を変えない。
- ONは全経路で既知①の固定価格と実約定基準1Rを比較し、近い方へ短縮。元SL・risk金額・数量計算を変更せず、後の①やspreadで再計算しない。
- fillで固定目標を跨いでも価格を保持し、実行可能Bid/Ask到達時だけ市場決済。broker TP一致でも到達なら処理を続け、pending・残量のguardを維持。
- 新しいW1_CAP_*のPlan拒否時はONだけ未発注laneを終了するよう修正。OFFの扱いは保持。
- 全DEAL_INのFILL_SNAPSHOT/FILL_OFFで、次OnTick前に決済しても実約定基準目標を保存。
- cap helperは両方向・buffer・tick丸め・OFF値保持・延長禁止・fill変更/通過・無効値を検査。コンパイル成功だけでnative helper成功とは扱わない。

終了後の必須照合はOFFの旧RR1実約定347件、ONの①目標/元SL不変、未発注・broker拒否、全dealの費用後cashとR、後続新規/消失入口、24h・打切り。2025は既検討で新OOSではない。

最終レビューsource SHAは[JSON](independent_review.json)へ保存する。[固定PLAN](../../optimization/wave33_w1_cap_2025/PLAN.md)。
