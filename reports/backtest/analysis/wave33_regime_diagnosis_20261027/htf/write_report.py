"""Render complete exploratory HTF evidence tables; no selected-cell promotion."""
import csv
import json
import hashlib
import statistics
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fmt(value):
    return f"{float(value):+.3f}" if value not in (None, "") else "NA"


def main():
    features = read("features.csv")
    cells = read("fixed_cells.csv")
    contrasts = read("fixed_contrasts.csv")
    audit = json.loads((HERE / "audit.json").read_text(encoding="utf-8"))
    definitions = json.loads((HERE / "definitions.json").read_text(encoding="utf-8"))
    measurement = {"entries": len(features),
                   "planned_actual_entry_difference_count": sum(float(r["planned_entry"]) != float(r["actual_entry"]) for r in features),
                   "h1_native_vs_aggregate_last_close_time_mismatch": sum(r["h1_native_last_close_at"] != r["h1_last_closed_at"] for r in features),
                   "h1_seed_valid_n": sum(bool(r["h1_close_to_ema20_atr"]) for r in features),
                   "h1_seed_classification_flips": sum((float(r["h1_close_to_ema20_atr"]) >= 1) != (float(r["h1_stretch_firstclose_seed_atr"]) >= 1) for r in features if r["h1_close_to_ema20_atr"]),
                   "h1_seed_max_abs_difference_atr": max(abs(float(r["h1_ema20_seed_difference_atr"])) for r in features if r["h1_close_to_ema20_atr"]),
                   "h1_entry_age_over1h": sum(float(r["h1_age_hours"]) > 1 for r in features),
                   "h4_entry_age_over4h": sum(float(r["h4_age_hours"]) > 4 for r in features),
                   "incomplete_h1_bins": len(read("incomplete_h1.csv")),
                   "incomplete_h4_bins": len(read("incomplete_h4.csv")),
                   "ea_obstacle_tf_counts": dict(Counter(r["ea_nearest_obstacle_tf"] for r in features)),
                   "ea_obstacle_source_counts": dict(Counter(r["ea_nearest_obstacle_source"] for r in features)),
                   "ea_obstacle_beyond_w1_count": sum(r["ea_obstacle_beyond_w1peak"] == "True" for r in features),
                   "stretched_trade_days": len({r["order_at"][:10] for r in features if r["flag_h1_stretched1atr"] == "True"}),
                   "stretch_outer_quartile_overlap": sum(r["flag_h1_stretched1atr"] == "True" and r["flag_h1_outer_quartile24"] == "True" for r in features),
                   "features_sha256": hashlib.sha256((HERE / "features.csv").read_bytes()).hexdigest(),
                   "freshness_sensitivity": {}}
    for state in ("True", "False"):
        cell = [r for r in features if float(r["h1_age_hours"]) <= 1 and r["flag_h1_stretched1atr"] == state]
        measurement["freshness_sensitivity"][state] = {"n": len(cell), "mean_r": statistics.mean(float(r["net_r"]) for r in cell)}
    (HERE / "measurement_audit.json").write_text(json.dumps(measurement, ensure_ascii=False, indent=2), encoding="utf-8")
    out = ["# 上位足環境の横断診断：100件・24個の固定比較", "",
           "2026-10-27。XAUUSD+、v1.92 M5×M1のOFFのみ。1月29件、2月28件、3月43件。入口固定の記述的・探索的分析であり、フィルタを実装したバックテストではない。全100件は39勝61敗、合計−18.490R。月の口座状態は1月/2月でリセットされる。2026 holdoutは使わず、追加MT5実行もしない。", "",
           "## 現時点で比較的説明力のある特徴", "",
           "H1のEMA20から売買方向に1ATR以上離れた入口は、25件（5勝20敗）・平均−0.607R。離れていない73件は平均−0.048R、履歴不足2件。ロングでは上昇済みの高い位置で買う、ショートでは下落済みの低い位置で売る形であり、『上位方向に沿っていれば安全』という説明とは異なる。25件は23日に分散し、1日最大2件。1日ずつ除いても平均との差は−0.636〜−0.513Rに留まる。", "",
           "3か月それぞれと、全期間のロング/ショートそれぞれで悪い。ただし月×方向の6区分では、1月ショート3件が反例で、離れた側−0.363R、離れていない側−0.598R。6区分すべてで再現したとは言えない。離れていない側も全体では赤字で、勝てる条件の発見とは扱わない。", "",
           "もう一つは、直近24本の確定H1レンジで売買方向の外側25%にいる入口。31件・平均−0.511Rに対し、それ以外67件は−0.043R、欠測2件。ただし上の25件中23件がこの31件にも該当する。二つの独立した裏付けではなく、『上位足で既に進んだ位置から追っている』という同じ特徴を測る可能性が高い。", "",
           "入口日単位bootstrap5,000回の平均との差の95%区間は、EMA乖離−0.908〜−0.198R、レンジ外側−0.825〜−0.107R。ただし24条件を眺めた後の点ごとの未調整区間であり、確証や因果推定ではない。月×方向の構成で標準化した差は、それぞれ−0.572R/−0.511R。", "",
           "## 単純な『H1逆行禁止』への反証", "",
           "元EAのH1構造が逆方向だった25件は15勝10敗、平均＋0.341R。その他73件は−0.369R、初期欠測2件。各月および全体の両方向でも逆方向側の方が良い。EAが反転初動を狙うこと、H1の左右2本ピボットには確定遅延があることなどが競合する説明になる。これを『H1逆行だけ取る』に反転させて採用する根拠にはしない。", "",
           "H4構造逆行は平均−0.486R/26件で悪いが、1月では逆行側の方が良く、ロング逆行は3件だけ。H1とH4を同じ方向指標とみなすことも、H4だけなら普遍的に解決すると断定することもできない。", "",
           "## 抵抗・高安の定義と反証", "",
           "既知H1ピボットの売買方向の最寄り水準が1R以内にある44件は−0.159R、それ以外55件は−0.190R、欠測1件。今回の範囲では、単純な近さは負けを分けなかった。①以前の既知H1高値/安値が①終点の5%幅に近い30件も−0.148R、その他69件−0.189Rで、ダブルトップ/ボトム近接だけを主因とする説明を支持しない。", "",
           "元EAのnearest_obstacleは100件すべてで1R以内で、時間足も全100件M5。53件SWING_HIGH・42件SWING_LOW・5件WAVE1で、100件すべて①終点と同値または手前側。『①を超えた先にある抵抗』はこの最寄り線ではない。ユーザーが想定した上位抵抗との定義の違いであり、この線だけでは損益を選別できない。H1/H4の『①以前に観測済み・①終点より先』の候補価格/時刻/距離は、別のraw列 *_prior_beyond_peak_* に保存した。新しい採用閾値は設けていない。", "",
           "## 24条件の全結果", "",
           "TRUEが条件該当。平均Rは費用込み、元ポジション単位。NAは計算不能や履歴不足で、レンジ判定へ置換しない。", "",
           "| 条件 | TRUE件数(勝/負) | TRUE平均R | FALSE件数 | FALSE平均R | NA |", "|---|---:|---:|---:|---:|---:|"]
    for name in definitions:
        t = next(r for r in cells if r["month"] == "ALL" and r["direction"] == "ALL" and r["feature"] == name and r["state"] == "TRUE")
        f = next(r for r in cells if r["month"] == "ALL" and r["direction"] == "ALL" and r["feature"] == name and r["state"] == "FALSE")
        na = next(r for r in cells if r["month"] == "ALL" and r["direction"] == "ALL" and r["feature"] == name and r["state"] == "MISSING")
        out.append(f"| {name} | {t['n']} ({t['wins']}/{t['losses']}) | {fmt(t['mean_r'])} | {f['n']} | {fmt(f['mean_r'])} | {na['n']} |")
    out += ["", "## EMA乖離の月×方向比較（反例を含む）", "",
            "| 月 | 方向 | 該当件数/平均R | 非該当件数/平均R | 差 |", "|---|---|---:|---:|---:|"]
    for r in contrasts:
        if r["feature"] == "h1_stretched1atr" and r["month"] != "ALL" and r["direction"] != "ALL":
            out.append(f"| {r['month']} | {r['direction']} | {r['true_n']}/{fmt(r['mean_r_true'])} | {r['false_n']}/{fmt(r['mean_r_false'])} | {fmt(r['true_minus_false_r'])} |")
    out += ["", "## EMA乖離の勝ち例をすべて残す", "",
            "| ORDER(source時刻) | 方向 | 損益R | EMA20からの距離/ATR | setup_id |", "|---|---|---:|---:|---|"]
    for r in features:
        if r["flag_h1_stretched1atr"] == "True" and float(r["net_r"]) > 0:
            out.append(f"| {r['order_at']} | {r['direction']} | {fmt(r['net_r'])} | {float(r['h1_close_to_ema20_atr']):.3f} | {r['setup_id']} |")
    out += ["", "負け例は各月の最初の該当負けを機械的に掲示する。選んだ3件だけで結論を作らず、全25件と全100件はCSVから追跡できる。", "",
            "| ORDER(source時刻) | 方向 | 損益R | 距離/ATR | H1構造 | setup_id |", "|---|---|---:|---:|---|---|"]
    for month in ("2025-01", "2025-02", "2025-03"):
        r = next(x for x in features if x["month"] == month and x["flag_h1_stretched1atr"] == "True" and float(x["net_r"]) < 0)
        out.append(f"| {r['order_at']} | {r['direction']} | {fmt(r['net_r'])} | {float(r['h1_close_to_ema20_atr']):.3f} | {r['h1_native_log_structure']} | {r['setup_id']} |")
    out += ["", "## 定義・時点・計算上の限界", "",
            "- 基準はORDERイベント直前。planned_entry/planned_slから作る距離は当時の実行計画の幾何であり、実約定後のリスクや将来損益は判定入力に使わない。実約定値は別列に残した。", 
            "- H1のER12と3本終値モメンタムは元EAのnative H1窓を使い、100件すべて独立再計算一致。窓の13本の終値がORDER以前に確定し、対応H1_ER_ENTRY_FILTERイベントがORDERより前のserialであることも確認した。",
            "- EMA・TR・レンジ・ヒゲは、保存M5が1時間12本/4時間48本すべて揃う期間だけで再構成したH1/H4。部分営業足は除くため、native H1/H4 OHLCとの完全一致は保証しない。最新足の時刻・known_at・経過時間を保存した。",
            "- 不完全な集約ビンはH1で4個、H4で67個。入口時の最後のH1確定時刻は100件すべてnative窓の最終確定時刻と一致したが、過去EMA/TR全履歴の一致は未確認。H1の最新確定から1暦時間超は6件、H4は4時間超が18件あり、週末や営業開始直後も含む。H1でこの6件を除いた測定感度でも、乖離24件−0.631R/非乖離68件＋0.010Rだが、これは新しい採用条件ではない。",
            "- JanとFeb-Marの同一銘柄保存M5を過去方向だけに結合。重複M5は0件で、重複部分の価格一致を検査したという証拠はない。元manifestの同一broker前提を継承する。Jan/FebのEA内部状態は結合しない。H1構造のnative_*は各テストのリセットを保持し、h1_context_*は当時既知の過去アーカイブを許す研究用文脈である。",
            "- EMA20/50は最初の20/50終値のSMAをseedとし、それ以降α=2/(period+1)。H1 EMA20初期化を最初の終値seedへ変えた感度確認では、履歴有効98件の1ATR乖離分類に変更0件。nativeキャッシュの過去全量を再現したとの主張はしない。",
            "- ATR14/50はTrueRangeの単純移動平均で、MT5のWilder方式ATRとは異なる。TrueRange=max(H-L,abs(H-prevC),abs(L-prevC))。第1観測足のprevC欠損はH-Lとし、成熟した窓ではこの第1足は含まれない。",
            "- レンジ位置は(entry-minLow24)/(maxHigh24-minLow24)。SHORTは1-position。現在値が過去レンジの外なら0未満/1超をそのまま保持。観測足24本であり、24暦時間とは限らない。",
            "- ①以前の水準はピボット元足時刻<W1start。H1は既に確定済みのnativeイベント、H4は再構成した足の左右2本strict高安（同値は除外）。H4元足を過去位置へ表示しても、右2本の確定・known_at以前に利用しない。",
            "- 24個の固定比較すべてを保存し、最良閾値探索や条件の組合せ採用はしていない。重なり表は相関の説明用で、複合ゲートの提案ではない。",
            "", "## 監査と再現", "",
            f"入力SHA256照合{len(audit['sources_hash_match'])}件、native H1再計算100件、集約のfuture-prefix検査200件、H4ピボットprefix検査100件がPASS。初期H1 EMA20/50は2件、H4 EMA20/50は12件欠測。H1/H4のTR比1.5以上は該当0件で、ボラ拡大仮説はこの固定基準で評価不能。",
            "",
            "```powershell", "python reports/backtest/analysis/wave33_regime_diagnosis_20261027/htf/analyze_htf.py",
            "python reports/backtest/analysis/wave33_regime_diagnosis_20261027/htf/sensitivity.py",
            "python reports/backtest/analysis/wave33_regime_diagnosis_20261027/htf/write_report.py", "```", "",
            "- [全100件の特徴](features.csv)、[定義](definitions.json)、[監査](audit.json)、[測定感度・特徴ハッシュ](measurement_audit.json)",
            "- [全固定セル（月/方向/欠測/勝敗/合計R/PF）](fixed_cells.csv)、[差](fixed_contrasts.csv)",
            "- [全セルの全取引ID](all_cell_members.csv)、[勝敗別連続値分布](continuous_by_outcome.csv)",
            "- [1日除外感度](leave_one_day_out.csv)、[日クラスタbootstrap](day_cluster_bootstrap.csv)、[月×方向標準化](month_direction_standardized.csv)",
            "- [特徴の重なり](descriptive_overlaps.csv)、[集約の時点監査](aggregate_prefix_audit.csv)、[各入口の時点監査](entry_causal_audit.csv)",
            "", "今回の候補仮説は『H1で既に進んだ位置から追う入口』。ただし原因確定・採用・利益の実証は未達。H1逆行を一律禁止、抵抗の単純な距離で一律禁止、という解釈への反証も併記した。"]
    (HERE / "README.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    (HERE / "DEFINITIONS.md").write_text("# 固定比較の定義\n\n全判定はORDER以前の既知情報のみ。EMA/TR等のnative差はREADME参照。\n\n" + "\n".join(f"- `{n}`: {v['definition']}。元列 `{v['source']}`。" for n, v in definitions.items()) + "\n", encoding="utf-8")
    print("HTF report rendered: 100 entries, 24 conditions, all counterexamples retained")


if __name__ == "__main__":
    main()
