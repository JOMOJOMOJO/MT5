# Wave33 v1.94：M1でも上位足ラインの突破を追える表示

新EA：[Wave33HTFBreakoutVerifier.mq5](../../mql/Experts/Wave33HTFBreakoutVerifier.mq5)。コンパイル済EX5も同じ場所に生成。旧v1.93のEA・observer・presetは変更しない。

旧版は最大12本の環境線を細い背景線で表示し、突破はCSVへ記録するだけだった。M1では、現在の価格と線の位置、突破した時刻、判定時間足が見分けにくかった。本版は表示を絞り、突破印を加える。売買条件・TP/SL・部分利確・段階SLの変更は行わない。

## 見方

|表示|意味|
|---|---|
|金色の太線＋H1高値TLなど|第1環境足の注目線。初期H1|
|空色の太線＋H4安値TLなど|第2環境足の注目線。初期H4|
|「価格上／価格下／付近」|直近の描画時点でのBidと線の位置。突破を意味しない|
|水色の小さい上矢印＋`M1↑ H1高値TL 未確定`|M1終値はH1の線を上抜けた。そのM1突破だけでH1確定とは扱わない|
|紫の小さい下矢印＋`M1↓ H1高値TL 未確定`|M1終値の下抜けのみ|
|緑の大きい上矢印＋`H1↑確定 高値TL`|H1終値での上抜けを確認|
|赤の大きい下矢印＋`H4↓確定 安値TL`|H4終値での下抜けを確認|
|突破印の近くの短い太線|当時の判定線を固定した区間。後の高安更新で差し替えない|
|`+1`など|同じ足・環境時間足・方向・段階で複数の線を突破。全線IDはツールチップとCSVへ|

**突破印は発注印ではない。** 通常のENTRYと区別する。H1/H4で確定しても、取引を許可したり収益を保証したりする条件は追加していない。

「未確定」はそのM1観測時点の区別。過去のH1方向をすべて未確認とする意味ではない。過去の小さい印は、後からH1が確定しても当時の説明として残し、H1の印を別途追加する。

[表示説明図](../../reports/qa/w33_htf_breakout_20261028/display_guide_synthetic.png)は架空データの模式図。MT5の実画面・描画検証・取引成績の証拠ではない。色と配置の意図を示す。

## 表示の初期設定

- `InpHTFFocusView=true`：各環境時間足で、現在価格に最も近い斜め線を1本選んで表示する。トレンドライン・チャネルを優先し、斜線がない場合は水平線を使う。同じ距離ならトレンドラインを優先。これは表示の選択であり、売買に使う線の選定ではない。
- Focusでは水平線だけの突破印は省略する。全線の位置・突破はCSVへ残す。水平線の突破印も見たい場合はFocusをfalseにする。
- `InpHTFLabels=true`：線の種類と価格の上下を短く表示。既存の①②・ENTRYと共通の文字配置処理に渡し、画面内の重なりを避ける。左上の固定パネルは追加しない。
- `InpHTFSourceLinks=false`：元の高安コネクタを通常非表示。元の日時・価格は線のツールチップとCSVで追える。必要時にtrueへ。
- `InpHTFChartBreaks=true`：表示チャートの確定終値による突破を観測する。M1ならM1、M5ならM5。環境足以上の時間足で表示している場合は、その環境足に対する先行突破は判定しない。
- `InpHTFBreakMarkers=true`：新しい突破印を表示。
- `InpHTFBreakHistory=8`：直近8グループの突破印を保持。古い順に入れ替える。勝ち・負けによる選別はしない。CSVは全イベントを残す。1～64へ変更可能。
- 有効線・突破時の凍結線は両側無限延長をしない。通常は現行の環境線だけ描画し、過去線の増殖を抑える。

Focusの選択は価格やスイング更新で変わる。過去の突破印は新しい注目線から独立し、当時の線ID・形状のまま残る。文字の配置変更は論理上の矢印・線の時刻を変更しない。実機での混雑時の読みやすさは目視確認待ち。

## MT5での確認

1. テスターで`dev\mql\Experts\Wave33HTFBreakoutVerifier`を選ぶ。旧`Wave33HTFStructureVerifier`とは別のEA。
2. M5×M1ならチャートM1にして、[B診断preset](../../presets/wave33/Wave33HTFBreakout_v194_B_DIAGNOSTIC.set)を読み込む。M15×M5はチャートM5と[A診断preset](../../presets/wave33/Wave33HTFBreakout_v194_A_DIAGNOSTIC.set)。
3. ビジュアルON、短い期間から確認する。両presetは注文OFF。旧presetの読込後は新しいFocus・Labels・SourceLinks・Markers設定を確認する。
4. 小さいM1の印と、大きいH1/H4の印の時刻・線を比較する。小さい印だけで終わる例も含める。ヒゲが抜けても終値が戻れば、そのヒゲだけで突破印は出さない。
5. 線・印へマウスを合わせると、線ID、基点時刻、既知時刻、判定足の終了時刻を確認できる。重複突破の詳細もツールチップにまとめる。

通常口座の発注禁止、テスター内のみの注文ON/OFFは継承。注文ONでの既存版との取引一致は今回実行していない。

## 時刻とCSV

M1の判定を先に行い、その後H1/H4の新しい高安を公開する。判定するM1足の開始までに既知だった線だけを使う。起動時には突破を遡及せず、観測・履歴が連続しない区間を跨いだ突破を作らない。矢印はEAが知った時刻に置く。

出力はCommon\Filesの`*_htf_structure.csv`。本版は29列。旧27列から`evaluated_tf`、`evaluated_bar_closed_at`を追加した。

- `source_tf`：線の元の時間足（H1/H4）。
- `source_close_at`：その線の元の時間足で、観測時点までに利用できた直近の足の終了時刻。M1観測はHTF更新前の値を使う。
- `evaluated_tf`：実際に突破を判定した足。新しいCHART_CLOSE_BREAK_*ではM1/M5など。
- `evaluated_bar_closed_at`：実際の判定足の終了時刻。
- `observed_at`：EAがその情報を処理した時刻。終了時刻と区別する。

`CHART_CLOSE_BREAK_UP/DOWN`は先行観測、既存の`CLOSE_BREAK_UP/DOWN`は元時間足の終値による確認。`CHART_SOURCE_GAP`では突破を断定しない。CSVの現行列数を確認して読み込む。

## 確認状況

EA・共有判定テストScriptのコンパイルは0 errors / 0 warnings。既存ソース・EX5・presetのハッシュ保護、売買Plan・シグナル処理・元時間足の判定との静的比較、独立read-onlyレビューを実施。

共有MQLの合成fixtureは43チェック。M1対H1、上抜け下抜け、ヒゲだけ、後から作った線、ギャップ、傾斜線の時刻別価格、許容幅、不正入力を含む。**コンパイル済みだが実行していない。MT5/EA/Scriptの起動、ネイティブ目視、発注一致、年間の成績比較は未実施。**

詳細：[QA](../../.company/qa/2026-10-28-wave33-htf-breakout.md)、[静的監査結果](../../reports/qa/w33_htf_breakout_20261028/source_audit.json)。座標変換・矢印の実装資料：[ChartTimePriceToXY](https://www.mql5.com/en/docs/chart_operations/charttimepricetoxy)、[OBJ_ARROW](https://www.mql5.com/en/docs/constants/objectconstants/enum_object/obj_arrow)。
