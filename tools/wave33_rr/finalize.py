"""Close only this frozen RR comparison after independent offline audits."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24"
OUT = BATCH / "analysis"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


s = load(OUT / "summary.json")
i = load(OUT / "independent_accounting.json")
q = load(OUT / "fixed_cohort_audit.json")
g = load(OUT / "integrity_audit.json")
assert i["status"] == "PASS_INDEPENDENT_ACCOUNTING"
assert q["status"] == "PASS_QUOTE_PATH_WITH_NATIVE_RESIDUAL_LIMITATIONS" and not q["errors"]
assert g["status"] == "PASS_WITH_DATA_LIMITATIONS" and not g["errors"]
assert all(i["rr1_prior_v200_on_parity"]["checks"].values())
for arm in ("rr1_0", "rr1_2"):
    a, b = s[arm], i["arms"][arm]["metrics"]
    assert a["n"] == b["positions"] and a["wins"] == b["wins"] and a["losses"] == b["losses"]
    for left, right in [("net_cash", "net_cash"), ("net_r", "net_r"), ("pf_cash", "pf_position_cash")]:
        assert abs(a[left] - b[right]) < 1e-8
    assert a["max_loss_streak"] == b["longest_loss_streak_close_order"]
for k in ("delta_r", "delta_cash"):
    assert abs(s["comparison"][k] - i["attribution"][k]) < 1e-8
protected = load(ROOT / "reports/qa/w33_rr_20261031/protected_before.json")
assert all(sha(ROOT / path) == h for path, h in protected.items())
reasons = pd.read_csv(OUT / "removed_native_reasons.csv")
assert len(reasons) == 1 and reasons.rr1_2_skip_reason.iloc[0] == "SYMBOL_POSITION_BUSY"

a, b, comp = s["rr1_0"], s["rr1_2"], s["comparison"]
monthly = pd.read_csv(OUT / "monthly.csv").pivot(index="entry_month", columns="arm", values="net_r")
lines = ["# Wave33：RR1.0対1.2のMT5最適化結果", "",
         "判定：**実装・会計監査PASS（データ制約あり）／RR1.2の採用は見送り／固定比較終了**。", "",
         "2025年・XAUUSD+・M5→M1、全量TPのみを変更。初期SL・24h・逆①競合取消ON等は固定。[PLAN](../PLAN.md)の2点全探索を実行し、RR値・入口条件・SLを結果を見て追加探索していない。", "",
         "## EA全体の実約定", "", "| 指標 | RR1.0 | RR1.2 |", "|---|---:|---:|"]
for label, left, right in [
    ("取引数", str(a["n"]), str(b["n"])),
    ("勝ち／負け", f'{a["wins"]}／{a["losses"]}', f'{b["wins"]}／{b["losses"]}'),
    ("費用後勝率", f'{a["win_rate"]:.2%}', f'{b["win_rate"]:.2%}'),
    ("費用後R", f'{a["net_r"]:+.4f}R', f'{b["net_r"]:+.4f}R'),
    ("実約定純損益", f'${a["net_cash"]:,.2f}', f'${b["net_cash"]:,.2f}'),
    ("PF（全費用を元positionへ合算）", f'{a["pf_cash"]:.6f}', f'{b["pf_cash"]:.6f}'),
    ("native証拠金DD", f'{a["equity_drawdown_percent_native"]:.4f}%', f'{b["equity_drawdown_percent_native"]:.4f}%'),
    ("最大連敗（決済順）", str(a["max_loss_streak"]), str(b["max_loss_streak"])),
    ("取引あたり費用後期待値", f'{a["mean_r"]:+.5f}R', f'{b["mean_r"]:+.5f}R')]:
    lines.append(f"| {label} | {left} | {right} |")
lines += ["", f'RR1.2の差は**{comp["delta_r"]:+.4f}R／${comp["delta_cash"]:+.2f}**。DDは約1.10ポイント低下したが、年間損益・平均Rは改善せず、最大8連敗も残った。nativeXMLのdeal-sign PFと上表の元position費用込みPFは定義が異なる。', "",
          "## 勝ちがどう変わったか", "",
          "残存346件は入口時刻・価格・元SLが同一。16勝が負けへ変わり、負け→勝ちは0件。出口変更168件、残高経路による数量変更108件。残存群の差は−1.68548R／−$83.67。", "",
          "元の負け1件が、新たな保有時間による`SYMBOL_POSITION_BUSY`で未発注となり、+1.07491R／+$48.79。新規取引0件。合計で−0.61057R／−$34.88へ一致する。旧347行を機械的に延長しただけの結果とは区別する。", "",
          "TPを遠くすると平均利益を増やせても勝率が低下する。49.28%を保ったまま1.2Rを受け取れたわけではない。今回の44.80%は、二値1.2R/−1Rの費用前損益分岐45.45%も下回る。時間決済・費用を含む実判断は上表の純損益/Rで行う。", "",
          "## 同じ347入口を固定したquote経路", "",
          "| 結果 | RR1.0 | RR1.2 |", "|---|---:|---:|", "| TP | 170 | 154 |", "| SL | 175 | 191 |", "| 24h時間決済 | 2 | 2 |", "| 打切り | 0 | 0 |", "",
          "154件のTP→TPで価格Rが+30.95934R増えた一方、16件のTP→SLで−32.42219R。差引−1.46285R。SL175件・時間決済2件のquote経路は不変。これは固定数量・固定入口の価格差であり、EA全体の−0.61057Rとは分母・後続取引・数量経路も異なる。", "",
          "**このquote診断をnative純利益とは扱わない。** RR1の343件は元native出口と一致したが、4件は休場明け付近でquote時刻・価格と実約定が異なり、合計−0.75938Rの残差があった。すべて開始遅延0でも同一millisecond内順序・取引session可否は証明できない。観測quoteの存在は、その価格・時刻のbroker約定を保証しない。変更出口のswap/feeを再計算していない歴史的費用proxyも分離する。[全数と残差4件](fixed_cohort_audit.md)。", "",
          "## 月別の費用後R", "", "| 入口月 | RR1.0 | RR1.2 | 差 |", "|---|---:|---:|---:|"]
for month, row in monthly.iterrows():
    lines.append(f'| {month} | {row.rr1_0:+.4f} | {row.rr1_2:+.4f} | {row.rr1_2-row.rr1_0:+.4f} |')
lines += ["", "1〜3月などは改善した一方、7・9・11月などは悪化。良い月だけRR1.2を選ぶ事後ルールにはしない。53週の記述的ペア再標本化の参考95%区間は、元RR1取引1件あたり差[−0.05219,+0.04377]Rで0をまたぐ。統計的に常に1.2Rが劣ると断定したわけではなく、今回の採用根拠を得られなかったという判定。", "",
          "![実約定R比較](comparison.png)", "",
          "## 完了監査・限定", "",
          "- [独立会計](independent_accounting.md)：両条件13項目と旧RR1再現6項目PASS。RR1の347件は前回v2.00 ONの時刻・価格・数量・個別現金/Rまで再現。",
          "- [実装・native監査](integrity_audit.md)：2pass、各実行Agentの新RR54/観測46/競合76項目失敗0、実約定後の要求RR・元SL不変・全期間のバー・凍結SHAを確認。",
          "- [固定347監査](fixed_cohort_audit.md)：18,076照合、エラー0。入力・時刻・目標丸め・価格R・proxy・全件分母を検査。実約定との4件残差を保持。",
          "- 回収側が銘柄名`+`を正規化したH1テスト名へ追従していなかった点だけ修正。両側45項目失敗0の元CSVは存在し、元名のまま回収。凍結collectorと修正版のSHAをQAへ残し、元CSV変更・テスト再実行はない。",
          "- Model4は純粋リアルティック認定ではない。今回ログは最適化用の縮約で既知の生成/不整合警告を再出力していない。同じHCC/TKC・同一M1/M5の基準年次に生成6分・不整合14分/1,466ticksがあり、この制約を継承する。",
          "- 両側2件は休場をまたいで24hを超える既存仕様。未決済・テスト末強制決済はない。broker時刻のUTC対応は未確定。",
          f'- 既存EA/Include/preset {len(protected)}件のSHA一致。結果を見たEA/設定変更・RR追加・再起動なし。', "",
          "## 判定", "",
          "RR1.0を比較基準として保持し、今回のRR1.2は採用しない。両方赤字なのでRR1.0の収益性を認定したわけではない。2点から最適RRや他銘柄での一般性を主張せず、この固定比較を閉じる。", "",
          "家族目標の正の費用後期待値には未達。RRを遠くするだけの今回案は不足していた。SL・波形・環境等を同じ年の最良値へ一括調整する探索を自動開始しない。新実験は別の事前仮説・範囲・別期間確認で定義する。", "",
          "機械可読：[summary](summary.json)、[取引対応](paired_trades.csv)、[未発注理由](removed_native_reasons.csv)、[固定入口対応](fixed_cohort_pairs.csv)、[月別](monthly.csv)、[方向別](sides.csv)。", ""]
(OUT / "README.md").write_text("\n".join(lines), encoding="utf-8")
completion = dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),
                  status="COMPLETE_PASS_WITH_DATA_LIMITATIONS", engineering="PASS", native_accounting="PASS",
                  rr1_prior_parity="EXACT347_PASS", fixed_cohort="PASS_WITH_FOUR_NATIVE_RESIDUALS_COST_PROXY_ONLY",
                  decision="DO_NOT_PROMOTE_RR1P2_FIXED_COMPARISON_CLOSED", profitability="BOTH_NEGATIVE",
                  delta_r=comp["delta_r"], delta_cash=comp["delta_cash"],
                  root_independent_metrics_reconcile=True, protected_old_assets_unchanged=len(protected),
                  collector_safe_tag_repair_only=True, strategy_or_preset_changed_after_results=False, tester_relaunched=False)
(OUT / "completion_audit.json").write_text(json.dumps(completion, indent=2) + "\n", encoding="utf-8")
for path in (BATCH / "status.json", BATCH.parent / "latest.json"):
    state = load(path)
    assert state["batch"] == BATCH.name and state["status"] == "RESULTS_COLLECTED"
    state["native_performance"] = "ANALYZED_RR1P2_NOT_PROMOTED"
    state["analysis_status"] = completion["status"]
    state["comparison_decision"] = completion["decision"]
    state["analysis_report"] = "analysis/README.md"
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
paths = [p for p in OUT.glob("*") if p.is_file() and p.name != "artifact_manifest.json"]
paths += list((ROOT / "tools/wave33_rr").glob("*.py"))
paths += [ROOT / "tools/wave33_visual/analyze_h1_wait_native.py", ROOT / "reports/qa/w33_rr_20261031/collection_revision.json", ROOT / "reports/qa/w33_rr_20261031/collection_review.md"]
(OUT / "artifact_manifest.json").write_text(json.dumps({p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(paths))}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": completion["status"], "decision": completion["decision"], "artifacts": len(paths)}))
