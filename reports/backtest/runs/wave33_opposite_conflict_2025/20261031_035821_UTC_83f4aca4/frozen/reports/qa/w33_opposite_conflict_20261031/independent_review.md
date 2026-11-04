# Wave33 v2.00 逆方向①競合・独立静的レビュー

対象：`Wave33OppositeConflictVerifier.mq5`、`OppositeConflictEngine.mqh`、`OppositeConflict.mqh`、`OppositeConflictTests.mqh`。2026-10-31に旧v1.99 EA・共有Engineとの差分を確認した。レビュー担当はEAやテスターを起動していない。

## 判定

静的レビュー上の未解決事項なし。コンパイル成功・native実行成功・年間の収益改善をこのレビューで保証しない。

- EAの28個のトップレベル関数のうち23個が旧v1.99と文字列一致する。変更は `RunInputHash`、`MergeExecution`、`HandleSignal`、`Config`、`OnInit`。`Plan`、`SubmitFixedOrder`、`PositionBusy`、`Drain`、`FeedClosed`、`OnTick`、`OnTradeTransaction`、既存の決済ヘルパーは維持されている。
- 新しいResolverは、受理された下位足の両方向 `Trigger` と両方向 `LowerStructure` の更新後に1回実行される。上位足Feedだけで先に取り消さず、同時刻の下位足失効を先に反映する。
- 対称な純粋判定は全条件を検証してから双方を無効化する。旧接続専用の共有端点・取消理由フィールドを捏造しない。旧接続除外も別に残る。
- 同一Feed内で先に生成された `SIGNAL` は観測として残すが、競合で無効となった場合は `HandleSignal` 冒頭で注文計画・レコード作成前に遮断する。通常の遅い `MarkOrderSubmitted` ガードも残る。
- `MergeExecution` は新競合理由の `INVALIDATED` 状態を保存済みレコードで上書きしない。
- 初回レビューで、注文拒否後に一時submittedフラグが解除される点を指摘した。修正後の `m_order_ever_submitted` は `MarkOrderSubmitted(true)` でのみ立ち、false解除や `MarkExecution` では消えない。新候補の `Create` と `Reset` で初期化し、Searchの同方向観測用仮候補への差替え前後では保存・復元する。新競合Resolverだけが一時フラグとのORを読み、旧接続判定・旧注文APIの条件は変えていない。したがって追加設定OFF時の売買分岐には影響しない。
- 76項目の純粋MQLテストを読んだ。対称性、同時known、無効候補・延長追跡・未固定、注文済み・保有・約定、時刻とsourceの未来混入、銘柄/TF不一致、同方向/同ID、不成立時の無変更、既存接続ルールとの独立を含む。76項目はソースの項目数であり、native実行済みを意味しない。
- `protected_before.json` の119ファイルを再照合し、既存EA・Include・プリセットの変更なしを確認した。

## 残る検証

コンパイルは別のビルド記録を参照すること。このレビュー時点ではnativeテスト、実チャートの視認性、年間OFF/ON比較、取消・保護の実台帳帰属は未確認。特に発注試行ガードのCreate/Search/Resetへの配線は静的確認であり、76項目の純粋関数テストだけではEngine配線のnative実行を証明しない。既存2025年は新OOSではなく、収益性や運用への採用判断は年間の結果と費用・データ品質監査後に分けて行う。
