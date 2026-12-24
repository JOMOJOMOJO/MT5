"""Close the fixed paired diagnostic; preserve native/cost/archive limits."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BATCH = ROOT / "reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f"
OUT = BATCH / "analysis"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


s = load(OUT / "summary.json")
i = load(OUT / "independent_accounting.json")
g = load(OUT / "integrity_audit.json")
r = load(OUT / "archive_recovery.json")
assert i["status"] == "PASS_INDEPENDENT_QUOTE_ACCOUNTING_WITH_LIMITATIONS" and not i["errors"]
assert g["status"] == "PASS_WITH_DATA_AND_ARCHIVE_LIMITATIONS" and not g["errors"]
assert r["recovered"] == 3 and r["unrecovered"] == 3 and not r["compiler_or_tester_reexecuted"]
for mode in ("rr1", "w1"):
    a, b = s[mode], i["arms"][mode]
    assert a["n"] == b["rows"] == 347 and a["outcomes"] == b["outcomes"]
    for left, right in [("price_r", "quote_price_profit_r"), ("historical_cost_proxy_r", "historical_cost_proxy_r"),
                        ("historical_cost_proxy_cash", "historical_cost_proxy_cash")]:
        assert abs(a[left] - b[right]) < 1e-7
    assert a["proxy_wins"] == b["proxy_wins"] and a["proxy_losses"] == b["proxy_losses"]
for name, values in s["comparison"]["groups"].items():
    b = i["entry_defined_groups"][name]
    assert values["n"] == b["n"]
    assert abs(values["delta_price_r"] - b["delta_quote_price_profit_r"]) < 1e-7
protected = load(ROOT / "reports/qa/w33_w1_target_20261102/protected_before.json")
assert all(sha(ROOT / p) == h for p, h in protected.items())
a, b, comp = s["rr1"], s["w1"], s["comparison"]
lines = ["# Wave33：固定1R対①終点手前TPの347件診断", "",
         "判定：**全量①手前TPへの変更は改善せず／短縮群と延長群で効果が逆／価格経路・費用proxy・保存資料の限定あり**。", "",
         "2025年・XAUUSD+、同じ347入口・元SL・数量・24h。[固定PLAN](../PLAN.md)に従い、同じ71,083,382tickを2観測器で追跡した。注文は出していない。価格差と歴史的費用proxyを実約定の純益とは呼ばない。", "",
         "## 全347件の結果", "", "| 指標 | 固定1R | ①終点の手前 |", "|---|---:|---:|"]
for label, x, y in [
    ("全件数／配置不能／打切り", "347／0／0", "347／0／0"),
    ("TP／SL／時間決済", "170／175／2", "176／168／3"),
    ("価格差R（費用前）", f'{a["price_r"]:+.4f}R', f'{b["price_r"]:+.4f}R'),
    ("歴史的費用proxy R", f'{a["historical_cost_proxy_r"]:+.4f}R', f'{b["historical_cost_proxy_r"]:+.4f}R'),
    ("同proxy金額", f'${a["historical_cost_proxy_cash"]:,.2f}', f'${b["historical_cost_proxy_cash"]:,.2f}'),
    ("同proxy勝ち／負け", f'{a["proxy_wins"]}／{a["proxy_losses"]}', f'{b["proxy_wins"]}／{b["proxy_losses"]}'),
    ("同proxy勝率", f'{a["proxy_win_rate"]:.2%}', f'{b["proxy_win_rate"]:.2%}'),
    ("同proxy最大連敗（観測決済順）", str(a["proxy_max_loss_streak"]), str(b["proxy_max_loss_streak"]))]:
    lines.append(f"| {label} | {x} | {y} |")
lines += ["", f'差は**{comp["delta_price_r"]:+.4f}R**。この組合せをそのまま全件へ使う採用根拠は得られなかった。勝ち数と連敗数が改善しても、合計Rは悪化した。', "",
          "①目標の平均予定RRは1.2257だが、実際に勝った群の利幅は小さい。歴史的費用proxyの平均勝ちは+0.9160R、平均負け幅は1.0297R。勝率50.72%だけではプラスにならない。予定RRの全件平均を、勝った取引の実現利益幅へ置き換えて計算しない。", "",
          "## 入口で決まる延長・短縮群", "", "| 群 | 件数 | 固定1Rとの差・価格R | 何が変わったか |", "|---|---:|---:|---|"]
for key, label, detail in [("SHORTEN", "①が近いのでTPを短縮", "元SL33件がTPへ"),
                           ("EXTEND", "①が遠いのでTPを延長", "元TP26件がSL、別1件が時間決済へ"),
                           ("SAME", "目標が同じ", "差なし")]:
    row = comp["groups"][key]
    lines.append(f'| {label} | {row["n"]} | {row["delta_price_r"]:+.4f}R | {detail} |')
lines += ["", "短縮群190件の改善+13.6634Rを、延長群156件の悪化−15.7298Rが上回った。群は元入口で既知の目標位置から決まり、勝敗を見て分類したものではない。ただし群の結果を見て後から選んだ新ルールの優位性は、独立に検証できていない。", "",
          "元SL→TPは33件、元TP→SLは26件。TP到達数と費用込み勝ち数は同じではない。元の歴史的swapが大きい1件などでは、TPでもproxyがマイナスになる。この点は全件で保持した。", "",
          "![比較](comparison.png)", "",
          "## 検証の範囲と限定", "",
          "- 同一入口/SL/数量/リスク金額/既知①/ORDER spreadを全347件で照合。①はsignal以前に確定し、保有中に目標を引き直していない。",
          "- [独立会計](independent_accounting.md)：15,983照合、計算エラー0。延長/短縮/同じ群の全数と移行を独立集計し、root集計へ一致。",
          "- [実装・データ監査](integrity_audit.md)：27,609照合、データ/計算エラー0。113項目のnative helper成功、注文0、全tick/入力/結果の整合性を確認。",
          "- 基準RR1の全347件は前回observerと結果・決済時刻・価格・損益まで一致。元nativeとは343件一致し、休場明け付近4件に合計−0.75938Rの残差がある。quoteが存在してもbrokerの約定可能時刻/価格は保証できない。",
          "- 出口が変わった202件では新しいswap/feeを推定していない。過去費用を使うproxyを、変更戦略の実費用込み純益と扱わない。",
          "- 全件固定なので、通常EAの後続入口・複利数量・broker TP最小距離等による新しい採否は再現していない。",
          "- 2025年は既検討で新OOSではない。生成/不整合の既知データ制約を維持する。53週の参考再標本化区間も0をまたぎ、効果の確証ではない。",
          "- 保存資料に欠落：凍結予定24ファイル中6ファイルが見つからず、同一SHAの元EA.ex5・検査script.ex5・presetを3件回復した。元コンパイルログ3件は欠落のまま明示し、原ログからの再証明はしていない。[回復記録](archive_recovery.json)。元manifest・結果CSVは変更せず、コンパイル/テスターも再実行していない。",
          f'- 既存EA/Include/preset {len(protected)}件のSHAは不変。', "",
          "## 判定と次の候補", "",
          "『近ければ短縮、遠ければ延長』を組み合わせた全量①TPは、この診断から採用しない。基準1Rも赤字の参考値であり、収益性を認定したものではない。", "",
          "次に絞る候補は『1Rより遠くへ延長せず、①が近い時だけTPを短縮』。目標をmin（固定1R、既知①手前）とする一要因だが、これは今回の群別結果を見て得た次の仮説であり、採用済みではない。新しい費用と後続入口を含むnative動作・別期間の固定確認を事前に定める必要がある。今回の終了後に新ルール実装・追加起動・閾値探索は行っていない。", "",
          "[summary](summary.json)、[全347対応](paired_paths.csv)、[移行](migrations.csv)、[月/群](monthly_groups.csv)、[独立対応](independent_paired.csv)。", ""]
(OUT / "README.md").write_text("\n".join(lines), encoding="utf-8")
completion = dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),
                  status="COMPLETE_WITH_DATA_AND_ARCHIVE_LIMITATIONS", decision="DO_NOT_ADOPT_COMBINED_W1_TARGET",
                  next_hypothesis="CAP_AT_W1_WITHOUT_EXTENSION_NOT_TESTED_AS_NEW_STRATEGY",
                  quote_accounting="PASS", actual_native_strategy_profit="NOT_ESTABLISHED_NO_ORDERS",
                  delta_price_r=comp["delta_price_r"], delta_historical_cost_proxy_r=comp["delta_historical_cost_proxy_r"],
                  group_deltas={k: v["delta_price_r"] for k, v in comp["groups"].items()},
                  root_independent_reconcile=True, protected_assets_unchanged=len(protected),
                  missing_original_compile_logs=3, byte_identical_archive_items_recovered=3,
                  original_manifest_or_source_results_modified=False, tester_or_compiler_reexecuted=False,
                  new_strategy_or_parameters_changed_after_results=False)
(OUT / "completion_audit.json").write_text(json.dumps(completion, indent=2) + "\n", encoding="utf-8")
for path in (BATCH / "status.json", BATCH.parent / "latest.json"):
    state = load(path)
    assert state["batch"] == BATCH.name and state["status"] == "RESULTS_COLLECTED"
    state["native_performance"] = "DIAGNOSTIC_ANALYZED_COMBINED_W1_NOT_ADOPTED"
    state["analysis_status"] = completion["status"]
    state["comparison_decision"] = completion["decision"]
    state["analysis_report"] = "analysis/README.md"
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
paths = [p for p in OUT.glob("*") if p.is_file() and p.name != "artifact_manifest.json"]
paths += list((ROOT / "tools/wave33_w1_target").glob("*.py"))
(OUT / "artifact_manifest.json").write_text(json.dumps({p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(set(paths))}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": completion["status"], "delta_price_r": comp["delta_price_r"], "artifacts": len(paths)}))
