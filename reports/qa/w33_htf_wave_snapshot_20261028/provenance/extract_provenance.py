"""Read-only extraction of one v1.94 H1 line; writes only beside this script.

The MT5 run may still be active. All hashes below describe the captured bytes
at extraction time, not an assertion that the original files stay unchanged.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path


DEST = Path(__file__).resolve().parent
BASE = Path(r"C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\Common\Files")
TAG = "wave33_htf_breakout_v194_1735689600_397439578"
LINE_ID = "34503E62B0595B98"
SOURCE_NAMES = {
    "config": TAG + "_config.csv",
    "htf": TAG + "_htf_structure.csv",
    "m15": TAG + "_upper_bars.csv",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def capture(path: Path) -> tuple[list[str], dict]:
    before = path.stat()
    data = path.read_bytes()
    after = path.stat()
    text = data.decode("utf-8-sig")
    lines = text.splitlines()
    if data and not data.endswith((b"\n", b"\r")):
        raise RuntimeError(f"Incomplete last physical line at extraction: {path}")
    meta = {
        "absolute_path": str(path.resolve()),
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "captured_size_bytes": len(data),
        "captured_sha256": digest(data),
        "before": {"size_bytes": before.st_size, "mtime_ns": before.st_mtime_ns,
                   "mtime_utc": datetime.fromtimestamp(before.st_mtime, timezone.utc).isoformat()},
        "after": {"size_bytes": after.st_size, "mtime_ns": after.st_mtime_ns,
                  "mtime_utc": datetime.fromtimestamp(after.st_mtime, timezone.utc).isoformat()},
        "stat_unchanged_during_capture": (before.st_size, before.st_mtime_ns) ==
                                         (after.st_size, after.st_mtime_ns),
        "warning": "Source may change after capture; retained extracts are the fixed evidence.",
    }
    return lines, meta


def write_csv(name: str, header: list[str], rows: list[list]) -> None:
    with (DEST / name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    captured = {key: capture(BASE / name) for key, name in SOURCE_NAMES.items()}
    sources = {key: value[1] for key, value in captured.items()}
    config_lines = captured["config"][0]
    config_keys = {
        "ea_version", "symbol", "upper_tf", "lower_tf", "resolved_run_tag",
        "htf_structure", "htf_tf1", "htf_tf2", "htf_swing_left", "htf_swing_right",
        "htf_labels", "htf_source_links", "htf_focus_view", "htf_chart_breaks",
    }
    config_rows = []
    config = {}
    for number, raw in enumerate(config_lines[1:], 2):
        key, _, value = raw.partition(";")
        if key in config_keys:
            config_rows.append([number, key, value])
            config[key] = value
    assert config["symbol"] == "USDJPY" and config["ea_version"] == "1.94"
    assert config["upper_tf"] == "PERIOD_M15" and config["lower_tf"] == "PERIOD_M5"
    assert config["htf_tf1"] == "PERIOD_H1"
    assert config["htf_swing_left"] == config["htf_swing_right"] == "2"
    write_csv("config_extract.csv", ["source_physical_row", "parameter", "value"], config_rows)

    htf_lines = captured["htf"][0]
    htf_header = next(csv.reader([htf_lines[0]], delimiter=";"))
    assert len(htf_header) == 29 and htf_header[25:] == [
        "detail", "evaluated_tf", "evaluated_bar_closed_at", "policy"]
    selectors = {
        ("LINE_AVAILABLE", "2025.01.13 23:00:00"),
        ("CHART_CLOSE_BREAK_DOWN", "2025.01.13 23:41:00"),
        ("CLOSE_BREAK_DOWN", "2025.01.14 00:00:00"),
    }
    normalized = []
    malformed = []
    raw_extract = ["SOURCE=" + sources["htf"]["absolute_path"],
                   "SOURCE_CAPTURE_SHA256=" + sources["htf"]["captured_sha256"],
                   "HEADER_PHYSICAL_ROW=1", htf_lines[0]]
    for number, raw in enumerate(htf_lines[1:], 2):
        fields = next(csv.reader([raw], delimiter=";"))
        if len(fields) < 29:
            continue
        if fields[4] != LINE_ID or (fields[0], fields[1]) not in selectors:
            continue
        # v1.94 did not quote semicolons inside detail. For these selected
        # events the last three columns are unambiguous and independently
        # expected. Preserve the raw bytes separately before normalizing.
        fixed = fields[:25] + [";".join(fields[25:-3])] + fields[-3:]
        assert len(fixed) == 29 and fixed[-1] == "OBSERVATION_ONLY"
        assert fixed[3] == "PERIOD_H1" and fixed[5] == "TREND_LOW"
        normalized.append([number] + fixed)
        malformed.append({"source_physical_row": number, "event": fields[0],
                          "observed_at": fields[1], "expected_columns": 29,
                          "actual_split_columns": len(fields),
                          "extra_columns": len(fields) - 29,
                          "restored_detail": fixed[25],
                          "normalized_tail": fixed[26:]})
        raw_extract += [f"PHYSICAL_ROW={number};RAW_SPLIT_COLUMNS={len(fields)}", raw]
    assert len(normalized) == len(selectors)
    normalized.sort(key=lambda row: row[0])
    write_csv("htf_line_extract.csv", ["source_physical_row"] + htf_header, normalized)
    (DEST / "v194_raw_excerpt.txt").write_text("\n".join(raw_extract) + "\n", encoding="utf-8")
    (DEST / "v194_column_shift.json").write_text(json.dumps(malformed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    m15_lines = captured["m15"][0]
    m15_header = next(csv.reader([m15_lines[0]], delimiter=";"))
    assert m15_header == ["symbol", "tf", "bar_time", "closed_at", "known_at", "open", "high", "low", "close"]
    buckets = {}
    m15_extract = []
    for number, raw in enumerate(m15_lines[1:], 2):
        fields = next(csv.reader([raw], delimiter=";"))
        if len(fields) != 9:
            continue
        row = dict(zip(m15_header, fields))
        if not ("2025.01.13 13:00:00" <= row["bar_time"] < "2025.01.13 23:00:00"):
            continue
        assert row["symbol"] == "USDJPY" and row["tf"] == "PERIOD_M15"
        hour = row["bar_time"][:13] + ":00:00"
        buckets.setdefault(hour, []).append((number, row))
        m15_extract.append([number, hour] + fields)
    assert len(buckets) == 10 and len(m15_extract) == 40
    write_csv("m15_support_rows.csv", ["source_physical_row", "h1_bucket"] + m15_header, m15_extract)
    aggregates = []
    h1_lows = {}
    for hour, rows in sorted(buckets.items()):
        rows.sort(key=lambda item: item[1]["bar_time"])
        expected = [hour[:14] + minute + ":00" for minute in ["00", "15", "30", "45"]]
        actual = [row["bar_time"] for _, row in rows]
        assert actual == expected
        for _, row in rows:
            assert (datetime.strptime(row["closed_at"], "%Y.%m.%d %H:%M:%S") -
                    datetime.strptime(row["bar_time"], "%Y.%m.%d %H:%M:%S")).total_seconds() == 900
        low = min(Decimal(row["low"]) for _, row in rows)
        high = max(Decimal(row["high"]) for _, row in rows)
        h1_lows[hour] = low
        aggregates.append([hour, len(rows), True, rows[0][1]["open"], str(high), str(low),
                           rows[-1][1]["close"], "|".join(str(n) for n, _ in rows)])
    write_csv("h1_from_m15.csv", ["h1_open_at", "m15_count", "complete_00_15_30_45",
              "open", "high", "low", "close", "source_physical_rows"], aggregates)

    anchor_times = ["2025.01.13 15:00:00", "2025.01.13 20:00:00"]
    anchor_prices = [Decimal("156.911"), Decimal("157.295")]
    pivot_checks = []
    hours = sorted(h1_lows)
    for at, price in zip(anchor_times, anchor_prices):
        i = hours.index(at)
        neighbours = hours[i-2:i] + hours[i+1:i+3]
        assert len(neighbours) == 4 and h1_lows[at] == price
        assert all(price < h1_lows[t] for t in neighbours)
        pivot_checks.append({"pivot_at": at, "price": str(price), "strict_low_pass": True,
                             "neighbours": [{"at": t, "low": str(h1_lows[t])} for t in neighbours]})
    start = datetime.strptime(anchor_times[0], "%Y.%m.%d %H:%M:%S")
    span_seconds = Decimal(5 * 3600)
    calculations = []
    for at, expected_price in [("2025.01.13 23:00:00", "157.525400000000"),
                               ("2025.01.13 23:41:00", "157.577880000000"),
                               ("2025.01.14 00:00:00", "157.602200000000")]:
        elapsed = Decimal(int((datetime.strptime(at, "%Y.%m.%d %H:%M:%S") - start).total_seconds()))
        value = anchor_prices[0] + (anchor_prices[1]-anchor_prices[0]) * elapsed / span_seconds
        assert value == Decimal(expected_price)
        calculations.append({"at": at, "elapsed_seconds_from_point1": str(elapsed),
                             "line_price": str(value), "matches_logged_price": True})
    result = {"line_id": LINE_ID, "config": config, "source_captures": sources,
              "selected_htf_physical_rows": [row[0] for row in normalized],
              "pivot_checks": pivot_checks, "geometry": {
                  "formula": "156.911 + (157.295 - 156.911) * (at - 2025.01.13 15:00:00 seconds) / 18000",
                  "price_change_per_hour": "0.0768", "calculations": calculations},
              "limits": ["M15 aggregation verifies recorded low values; a separate native H1 OHLC export was not available.",
                         "M1 down-cross event is retained from the source log; prior M1 close/tick path was not independently replayed.",
                         "v1.94 detail has unquoted semicolons; normalization of selected rows is explicit and raw excerpts are retained.",
                         "Source logs may still change; evidence is the fixed small extracts, not the later mutable originals."]}
    (DEST / "evidence.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows_text = ", ".join(str(row[0]) for row in normalized)
    note = f"""# H1安値TLの出所照合（v1.94）

対象は USDJPY、2025年1月13日夜〜14日0時、線ID `{LINE_ID}`。画面の見た目から推測せず、対応する実行ログから照合した。

## 元データと固定証拠

元ログ絶対パス・捕捉時SHA256・サイズ・mtime（UTC/ナノ秒）・前後statは [evidence.json](evidence.json) の `source_captures` に記録。元ログは実行中に伸び得るため、固定証拠はこのフォルダの小さい抽出ファイルと [extract_manifest.json](extract_manifest.json) のSHA256を使う。全ログのコピーはしていない。

- HTF元ログ: `{sources['htf']['absolute_path']}`
- 設定元ログ: `{sources['config']['absolute_path']}`
- M15元ログ: `{sources['m15']['absolute_path']}`

抽出した物理行はHTF {rows_text}。[htf_line_extract.csv](htf_line_extract.csv) には行番号と正規化した29列を残した。セミコロン区切りが崩れた原文は [v194_raw_excerpt.txt](v194_raw_excerpt.txt)、29列との差は [v194_column_shift.json](v194_column_shift.json) を参照。

## シンボル・時間足・スイング定義

[config_extract.csv](config_extract.csv) で EA 1.94、symbol=USDJPY、構造上位足M15/下位足M5、環境認識TF1=H1、左右2本を確認した。画面がM1でも環境線の元TFはH1であり、HTFイベントの `evaluated_tf` 末尾列でもM1観測とH1確定を区別できる。`htf_source_links=false` により元2点を結ぶ補助線は初期表示されていなかった。

ソースは `mql/Include/Wave33Visual/HTFStructureBreakObserver.mqh:252-268` でネイティブの指定TFの確定足をCopyRatesから取得し、`HTFStructureCore.mqh:159-178` で左右2本と厳密比較、同94-114で直近2つの同種スイングを選ぶ。M1安値をH1と呼んでいる処理ではない。

## どの2点か

| 点 | H1足の開始時刻 | 安値 | EAが確定を知った時刻 |
|---|---|---:|---|
| A | 2025.01.13 15:00 | 156.911 | 2025.01.13 18:00 |
| B | 2025.01.13 20:00 | 157.295 | 2025.01.13 23:00 |

線が利用可能になったのは23:00。色付きの線はその後の延長だけを表示し、A/B自体はM1画面の左側/下側にある。色線の左端を新しい安値と解釈してはいけない。

H1独立エクスポートは無かったため、同runのM15を各時間帯4本ずつ集計して値を確認した。[m15_support_rows.csv](m15_support_rows.csv) は物理行番号付き40本、[h1_from_m15.csv](h1_from_m15.csv) は10本のH1相当値。すべて00/15/30/45分がそろい、各M15の長さ900秒も検査した。

- 13〜17時の安値: 157.221 / 156.925 / **156.911** / 157.104 / 157.310。
- 18〜22時の安値: 157.464 / 157.307 / **157.295** / 157.481 / 157.608。
- Aの実際の最安値を含むM15は物理736行（15:15）、Bは物理755行（20:00）。

どちらも左右各2本より安値が低い。したがって既定の確定H1安値定義に一致する。元H1足の開始時刻と、M15で最安値を付けた15:15を混同しない。

## 延長値と突破記録

`線価格 = 156.911 + (157.295 - 156.911) × (対象時刻 - 15:00 の秒数) / 18000`

傾きは1時間あたり0.0768。計算値は23:00=157.52540、23:41=157.57788、翌00:00=157.60220で、ログと一致する。

- 23:41: M1終値157.556 < 線157.57788。ログイベントは `CHART_CLOSE_BREAK_DOWN`、H1未確定。
- 翌00:00: H1終値157.447 < 線157.60220。イベントは `CLOSE_BREAK_DOWN`、H1終値での下抜け確認。

M1の前足終値・ティック経路は別途再生していないため、今回の独立照合は線の元2点と幾何計算まで。エントリー優位性や動画との一致を証明する資料ではない。

## CSVの列崩れ

v1.94のheaderは29列だが、detailに含まれる`;`が引用されず余分な列になる。前25列（event〜state）は今回の行では維持される。末尾3列（evaluated_tf/evaluated_bar_closed_at/policy）を保持し、その間をdetailとして結合して抽出CSVを正規化した。元文・元列数・復元方法を残しており、元ログは変更していない。

## 再現

`python reports/qa/w33_htf_wave_snapshot_20261028/provenance/extract_provenance.py`

元ファイルは読み取りのみ。書込みはスクリプト自身のフォルダのみ。元ログが更新された場合、捕捉ハッシュと抽出manifestが変わる。MT5・EA・テストスクリプトは起動しない。
"""
    (DEST / "証拠.md").write_text(note, encoding="utf-8")
    artifact_files = [p for p in sorted(DEST.iterdir()) if p.is_file() and p.name != "extract_manifest.json"]
    manifest = {"created_at_utc": datetime.now(timezone.utc).isoformat(),
                "artifacts": [{"file": p.name, "size_bytes": p.stat().st_size,
                               "sha256": digest(p.read_bytes())} for p in artifact_files]}
    (DEST / "extract_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"destination": str(DEST), "htf_rows": len(normalized),
                      "m15_rows": len(m15_extract), "h1_hours": len(aggregates),
                      "selected_physical_rows": [r[0] for r in normalized],
                      "column_counts": [r["actual_split_columns"] for r in malformed],
                      "artifact_count": len(artifact_files) + 1}, ensure_ascii=False))


if __name__ == "__main__":
    main()
