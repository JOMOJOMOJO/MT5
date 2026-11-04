"""Reconcile independent audits, write the fixed-comparison report; no MT5."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4"
OUT = BATCH / "analysis"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    d = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            d.update(block)
    return d.hexdigest()


summary = load(OUT / "summary.json")
independent = load(OUT / "independent_accounting.json")
integrity = load(OUT / "integrity_audit.json")
assert independent["status"] == "PASS_INDEPENDENT_ACCOUNTING"
assert integrity["status"] == "PASS_WITH_DATA_LIMITATIONS" and not integrity["errors"]
assert all(independent["old_off_parity"]["checks"].values())
for arm in ("off", "on"):
    a, b = summary[arm], independent["arms"][arm]["metrics"]
    assert a["n"] == b["positions"] and a["wins"] == b["wins"] and a["losses"] == b["losses"]
    for left, right in [("net_cash", "net_cash"), ("net_r", "net_r"), ("pf_cash", "pf_position_cash")]:
        assert abs(a[left] - b[right]) < 1e-8
    assert a["max_loss_streak"] == b["longest_loss_streak_close_order"]
assert abs(summary["comparison"]["delta_r"] - independent["attribution"]["delta_r"]) < 1e-8
assert abs(summary["comparison"]["delta_cash"] - independent["attribution"]["delta_cash"]) < 1e-8
protected = load(ROOT / "reports/qa/w33_opposite_conflict_20261031/protected_before.json")
assert all(sha(ROOT / path) == h for path, h in protected.items())

off, on, comp = summary["off"], summary["on"], summary["comparison"]
monthly = pd.read_csv(OUT / "monthly.csv").pivot(index="entry_month", columns="arm", values="net_r")
lines = [
    "# 確定した逆①の双方見送り：2025年年間OFF/ON比較", "",
    "判定：**実装・会計監査PASS（データ制約あり）／小幅改善・年間赤字／採用保留**。", "",
    "XAUUSD+、2025年、M5→M1、固定全数量1R・元SL・24h。[固定計画](../PLAN.md)の追加条件だけを比較した。EA・プリセットは結果を見て変更せず、再テストや閾値探索をしていない。", "",
    "| 指標 | OFF | ON |", "|---|---:|---:|",
    f'| 実取引 | {off["n"]} | {on["n"]} |',
    f'| 勝ち／負け | {off["wins"]}／{off["losses"]} | {on["wins"]}／{on["losses"]} |',
    f'| 勝率 | {off["win_rate"]:.2%} | {on["win_rate"]:.2%} |',
    f'| 全費用後R | {off["net_r"]:+.4f}R | {on["net_r"]:+.4f}R |',
    f'| 純損益 | ${off["net_cash"]:,.2f} | ${on["net_cash"]:,.2f} |',
    f'| PF（全費用を元positionへ合算） | {off["pf_cash"]:.6f} | {on["pf_cash"]:.6f} |',
    '| native証拠金DD | 29.02% | 28.17% |',
    f'| 最大連敗（決済順） | {off["max_loss_streak"]} | {on["max_loss_streak"]} |',
    f'| 取引あたり全費用後期待値 | {off["mean_r"]:+.4f}R | {on["mean_r"]:+.4f}R |', "",
    f'改善は **{comp["delta_r"]:+.4f}R／${comp["delta_cash"]:+.2f}**。1月は−12.3389R→−11.3166Rで依然大きく負け、最大8連敗も残った。この条件で連敗問題を解消できたとはいえない。', "",
    "## どの取引が変わったか", "",
    "| 分類 | 内容 | ON−OFFのR | ON−OFFの現金 |", "|---|---|---:|---:|",
]
for row in comp["attribution"]:
    cat = row["category"]
    if cat == "REMOVED_OFF_POSITION":
        name, detail = "取り消した従来取引", f'{row["n"]}件：負け{row["off_losses"]}・勝ち{row["off_wins"]}'
    elif cat == "ADDED_ON_POSITION":
        name, detail = "新たな取引", f'{row["n"]}件：勝ち{row["on_wins"]}・負け{row["on_losses"]}'
    else:
        name, detail = "残存取引", "345件。入口・元SL・出口は同一"
    lines.append(f'| {name} | {detail} | {row["delta_r"]:+.6f}R | ${row["delta_cash"]:+.2f} |')
lines += ["", "競合14組・28候補を双方取消。そのうちOFFで実取引になった11件すべてを、方向・break確定・①起点のキーでON取消へ対応できた。取消時点はOFFの後のSIGNAL以前だった。元の直列IDだけで対応づけていない。", "",
          "残存345件のうち80件は、取消による残高経路の変化で数量が変わる。現金差−$17.69はこれを含み、R差は−0.000043R。取消後の新規2件を含めない単純行削除は政策効果の全体ではない。", "",
          "## 月と方向", "", "月はエントリー月で集計。小さな差は数量丸め・通貨セント丸めを含む。", "",
          "| 月 | OFF R | ON R | 差 |", "|---|---:|---:|---:|"]
for month, row in monthly.iterrows():
    lines.append(f'| {month} | {row.off:+.4f} | {row.on:+.4f} | {row.on-row.off:+.4f} |')
lines += ["", "LONGは−12.0778R→−9.6831R、SHORTは−3.4531R→−2.3533R。両方向とも改善したが、両方とも赤字。7月は約−0.984R悪化し、月単位で一方向の改善でもない。", "",
          "53週・20,000回のペア週再標本化で、元OFF取引1件あたりの改善+0.00982Rの参考95%区間は[−0.00561,+0.02754]R。0をまたぐ。既検討2025年の依存を残す記述的診断で、新OOSや効果の確証ではない。", "",
          "![年間比較](comparison.png)", "",
          "## 監査と制約", "",
          "- [独立実装・データ監査](integrity_audit.md)：2,340,734照合、エラー0。双方76自己テスト失敗0。取消後ORDER/FILLなし。元点確定knownと行順を照合。",
          "- [独立会計](independent_accounting.md)：各側16項目PASS、旧OFF再現6項目PASS。旧356件の時刻・価格・数量・個別現金/Rまで再現。初期契約値とM1/M5バーも一致。",
          "- nativeは双方71,083,382ticks/353,655M1bars。生成6分、不整合14分・1,466ticksを含むため純粋なリアルティック検証とは認定しない。broker時刻のUTC対応は未確定。",
          "- 両側とも金曜→月曜の2件が約49.17時間。24h到達時が休場の場合は最初の実行可能気配へ延びる既存仕様。未決済・テスト末強制決済はない。",
          "- active/private sticky状態はCSVに直接ないため、凍結source条件とrawイベントprefixの整合確認。SIGNAL生成後遮断の分岐はこの年では0件で、年間のnative実行証明はない。",
          f'- 旧EA/Include/preset {len(protected)}件のSHAを再確認し変更なし。今回の結果によるEA/設定変更・新規起動なし。', "",
          "## 判定と打切り", "",
          "機能は別版に保持し、収益改善条件としての標準採用・実運用への昇格は保留する。今回の閾値・月・銘柄を調整して救済せず、この固定比較を終了する。", "",
          "小幅な負け削減だけでは正の期待値という家族目標に届いていない。①を別定義にする、環境条件を追加する、出口を変えることまでこの結果から正当化しない。新しい実験が必要なら別の固定仮説と未見期間を先に定める。", "",
          "機械可読：[summary](summary.json)、[候補対応](paired_trades.csv)、[取消候補](conflict_candidates.csv)、[月別](monthly.csv)、[方向別](sides.csv)。", ""]
(OUT / "README.md").write_text("\n".join(lines), encoding="utf-8")
completion = dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),
                  status="COMPLETE_PASS_WITH_DATA_LIMITATIONS", engineering="PASS", accounting="PASS",
                  baseline_off_parity="PASS_EXACT356", profitability="BOTH_NEGATIVE", decision="NOT_PROMOTED_FIXED_COMPARISON_CLOSED",
                  delta_r=comp["delta_r"], delta_cash=comp["delta_cash"],
                  protected_existing_files_unchanged=len(protected),
                  strategy_or_presets_modified_after_results=False, tester_relaunched=False,
                  root_independent_metrics_reconcile=True,
                  native_source_sha256=load(OUT / "source_input_hashes.json"))
(OUT / "completion_audit.json").write_text(json.dumps(completion, indent=2) + "\n", encoding="utf-8")
for path in [BATCH / "status.json", BATCH.parent / "latest.json"]:
    state = load(path)
    assert state["batch"] == BATCH.name and state["status"] == "RESULTS_COLLECTED"
    state["native_performance"] = "ANALYZED_NOT_PROMOTED"
    state["analysis_status"] = completion["status"]
    state["comparison_decision"] = completion["decision"]
    state["analysis_report"] = "analysis/README.md"
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
manifest = {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(OUT.glob("*")) if p.is_file() and p.name != "artifact_manifest.json"}
manifest.update({p.relative_to(ROOT).as_posix(): sha(p) for p in sorted((ROOT / "tools/wave33_opposite_conflict").glob("*.py"))})
legacy_reader = ROOT / "tools/wave33_visual/analyze_h1_wait_native.py"
manifest[legacy_reader.relative_to(ROOT).as_posix()] = sha(legacy_reader)
(OUT / "artifact_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": completion["status"], "delta_r": comp["delta_r"], "artifacts": len(manifest)}))
