"""Offline causal port of HTFStructureCore; no terminal or tester invocation.

This is a bounded reconstruction from exported lower bars, not native H1/H4
history. Incomplete source buckets are dropped, never fabricated. Native
geometry comparison exposes missing warm-up/partial-session discrepancies.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "reports/backtest/analysis/wave33_htf_channels_20261028/reconstructed"
FORMAT = "%Y.%m.%d %H:%M:%S"
COMMON = Path(r"C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\Common\Files")
SOURCES = ROOT / "reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json"
FEATURES = ROOT / "reports/backtest/analysis/wave33_regime_diagnosis_20261027/all_features.csv"


def epoch(value: str) -> int:
    if not value:
        return 0
    return int(datetime.strptime(value, FORMAT).replace(tzinfo=timezone.utc).timestamp())


def stamp(value: int | float) -> str:
    return datetime.fromtimestamp(value, timezone.utc).strftime(FORMAT) if value else ""


def capture_csv(path: Path, delimiter: str = ";") -> tuple[list[dict], dict]:
    raw = path.read_bytes()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=delimiter))
    if any(None in row for row in rows):
        raise ValueError(f"Malformed CSV (unescaped delimiter): {path}")
    return rows, {"path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "rows": len(rows)}


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@dataclass(frozen=True)
class Bar:
    time: int
    closed_at: int
    known_at: int
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Pivot:
    time: int
    known_at: int
    price: float
    is_high: bool


@dataclass(frozen=True)
class Line:
    kind: str
    tf: str
    t1: int
    t2: int
    p1: float
    p2: float
    known_at: int
    origin1_known_at: int
    origin2_known_at: int
    third_time: int = 0
    third_known_at: int = 0
    third_price: float = 0.0
    channel_width: float = 0.0
    channel_direction: int = 0
    channel_parallel: bool = False

    def value(self, at: int | float) -> float:
        if self.t1 == self.t2:
            return self.p1
        return self.p1 + (self.p2 - self.p1) * (at - self.t1) / (self.t2 - self.t1)

    def identifier(self) -> str:
        # Deliberately independent of MQL hash encoding; geometry+provenance key.
        payload = asdict(self)
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:20]


class HTFCore:
    """Faithful sequence/geometry port; Confirm -> Trim -> Rebuild ordering."""

    def __init__(self, tf: str, seconds: int, left: int = 2, right: int = 2, history: int = 256):
        self.tf, self.seconds = tf, seconds
        self.left, self.right, self.history = left, right, history
        self.bars: list[Bar] = []
        self.pivots: list[Pivot] = []
        self.lines: list[Line] = []

    def make_line(self, kind: str, first: Pivot, second: Pivot) -> Line:
        return Line(kind, self.tf, first.time, second.time, first.price, second.price,
                    max(first.known_at, second.known_at), first.known_at, second.known_at)

    def feed(self, bar: Bar) -> None:
        assert bar.closed_at - bar.time == self.seconds and bar.known_at >= bar.closed_at
        assert all(math.isfinite(v) and v > 0 for v in (bar.open, bar.high, bar.low, bar.close))
        assert bar.low <= bar.open <= bar.high and bar.low <= bar.close <= bar.high
        if self.bars:
            assert bar.time > self.bars[-1].time and bar.known_at >= self.bars[-1].known_at
        self.bars.append(bar)
        candidate = len(self.bars) - 1 - self.right
        if candidate >= self.left:
            window = self.bars[candidate - self.left:candidate + self.right + 1]
            selected = self.bars[candidate]
            known = max(b.known_at for b in window)
            other = [b for j, b in enumerate(window) if j != self.left]
            # Equal neighbors suppress the tied type; outside candle may be both.
            if all(selected.high > b.high for b in other):
                self.pivots.append(Pivot(selected.time, known, selected.high, True))
            if all(selected.low < b.low for b in other):
                self.pivots.append(Pivot(selected.time, known, selected.low, False))
        self.bars = self.bars[-self.history:]
        oldest = self.bars[0].time
        self.pivots = [p for p in self.pivots if p.time >= oldest]
        self.rebuild()

    def rebuild(self) -> None:
        self.lines = []
        pairs: dict[bool, list[Pivot]] = {}
        for high in (True, False):
            pair = [p for p in self.pivots if p.is_high == high][-2:]
            pairs[high] = pair
            if not pair:
                continue
            side = "HIGH" if high else "LOW"
            self.lines.append(self.make_line("HORIZONTAL_" + side, pair[-1], pair[-1]))
            if len(pair) == 2:
                self.lines.append(self.make_line("TREND_" + side, *pair))
        highs, lows = pairs[True], pairs[False]
        rising = len(lows) == 2 and lows[1].price > lows[0].price
        falling = len(highs) == 2 and highs[1].price < highs[0].price
        if rising and (not falling or lows[1].time >= highs[1].time):
            self.add_channel(lows[0], lows[1], 1)
        elif falling:
            self.add_channel(highs[0], highs[1], -1)

    def add_channel(self, first: Pivot, second: Pivot, direction: int) -> None:
        assert direction * (second.price - first.price) > 0 and second.time > first.time
        base = self.make_line("CHANNEL_BASE", first, second)
        candidates = []
        for point in self.pivots:
            if point.is_high != (direction > 0) or not first.time <= point.time <= second.time:
                continue
            width = direction * (point.price - base.value(point.time))
            if math.isfinite(width) and width > 0:
                candidates.append((width, point.time, point))
        if not candidates:
            return
        width, _, third = max(candidates, key=lambda item: (item[0], item[1]))
        base = replace(base, third_time=third.time, third_known_at=third.known_at,
                       third_price=third.price, channel_width=width, channel_direction=direction,
                       known_at=max(base.known_at, third.known_at))
        parallel = replace(base, kind="CHANNEL_PARALLEL", channel_parallel=True,
                           p1=base.p1 + direction * width, p2=base.p2 + direction * width)
        if parallel.p1 > 0 and parallel.p2 > 0:
            self.lines.extend((base, parallel))


def lower_bars(rows: list[dict]) -> list[Bar]:
    bars = [Bar(epoch(r["bar_time"]), epoch(r["closed_at"]), epoch(r["known_at"]),
                *(float(r[k]) for k in ("open", "high", "low", "close"))) for r in rows]
    assert len({b.time for b in bars}) == len(bars), "duplicate lower bar times"
    return sorted(bars, key=lambda b: b.time)


def aggregate(bars: list[Bar], seconds: int) -> tuple[list[Bar], list[dict]]:
    step = bars[0].closed_at - bars[0].time
    assert seconds % step == 0 and all(b.closed_at - b.time == step for b in bars)
    groups: dict[int, list[Bar]] = defaultdict(list)
    for bar in bars:
        groups[bar.time // seconds * seconds].append(bar)
    complete: list[Bar] = []
    audit = []
    for start, group in sorted(groups.items()):
        expected = list(range(start, start + seconds, step))
        times = [b.time for b in group]
        ok = times == expected
        known = max(start + seconds, *(b.known_at for b in group))
        audit.append({"bar_time": stamp(start), "closed_at": stamp(start + seconds),
                      "known_at": stamp(known), "expected_lower_bars": len(expected),
                      "observed_lower_bars": len(group), "complete": ok,
                      "missing_lower_bars": len(set(expected) - set(times))})
        if ok:
            complete.append(Bar(start, start + seconds, known, group[0].open,
                                max(b.high for b in group), min(b.low for b in group), group[-1].close))
    assert all(b.known_at >= b.closed_at for b in complete)
    return complete, audit


def replay_snapshots(bars: list[Bar], seconds: int, queries: list[int]) -> dict[int, tuple[list[Line], dict]]:
    core = HTFCore("PERIOD_H1" if seconds == 3600 else "PERIOD_H4", seconds)
    answer = {}
    index = 0
    for at in sorted(set(queries)):
        while index < len(bars) and bars[index].known_at <= at:
            assert bars[index].closed_at <= at
            core.feed(bars[index])
            index += 1
        answer[at] = (list(core.lines), {"source_bars_fed": index, "retained_source_bars": len(core.bars),
                                      "known_pivots": len(core.pivots),
                                      "first_source_bar": stamp(bars[0].time) if index else "",
                                      "last_source_bar": stamp(core.bars[-1].time) if core.bars else "",
                                      "last_source_known_at": stamp(core.bars[-1].known_at) if core.bars else ""})
    return answer


def core_checks() -> dict:
    # These are offline mirror checks, not MQL execution or complete parity proof.
    core = HTFCore("PERIOD_H1", 3600)
    for i, (high, low) in enumerate([(10, 5), (11, 4), (15, 2), (11, 4), (10, 5)]):
        start = 3600 * (i + 1)
        core.feed(Bar(start, start + 3600, start + 3600, (high + low) / 2, high, low, (high + low) / 2))
    assert [(p.is_high, p.price, p.known_at) for p in core.pivots] == [(True, 15, 21600), (False, 2, 21600)]
    core.pivots = [Pivot(3600, 10800, 100, False), Pivot(7200, 14400, 112, True), Pivot(10800, 18000, 104, False)]
    core.rebuild()
    base = next(l for l in core.lines if l.kind == "CHANNEL_BASE")
    parallel = next(l for l in core.lines if l.kind == "CHANNEL_PARALLEL")
    assert base.channel_direction == 1 and base.channel_width == 10
    assert parallel.value(7200) == 112 and parallel.p1 - base.p1 == 10
    # Falling high base has its parallel below, rather than an unsigned offset.
    core.pivots = [Pivot(3600, 10800, 112, True), Pivot(7200, 14400, 100, False), Pivot(10800, 18000, 108, True)]
    core.rebuild()
    base = next(l for l in core.lines if l.kind == "CHANNEL_BASE")
    parallel = next(l for l in core.lines if l.kind == "CHANNEL_PARALLEL")
    assert base.channel_direction == -1 and base.channel_width == 10
    assert parallel.value(7200) == 100 and parallel.p1 - base.p1 == -10
    return {"offline_synthetic_checks": "PASS", "native_MQL_tests_executed": False}


def compare_native(out: Path) -> dict:
    tag = "wave33_htf_wave_snapshot_v195"
    native, hmeta = capture_csv(COMMON / f"{tag}_htf_structure.csv")
    raw, bmeta = capture_csv(COMMON / f"{tag}_lower_bars.csv")
    bars = lower_bars(raw)
    contexts = [r for r in native if r["event"] == "SIGNAL_LINE_CONTEXT"]
    comparisons, coverage = [], []
    for tf, seconds in (("PERIOD_H1", 3600), ("PERIOD_H4", 14400)):
        source, audit = aggregate(bars, seconds)
        write_csv(out / f"native_usdjpy_{tf}_aggregation.csv", audit)
        queries = sorted({epoch(r["observed_at"]) for r in contexts if r["source_tf"] == tf})
        snapshots = replay_snapshots(source, seconds, queries)
        by_query = defaultdict(list)
        for row in contexts:
            if row["source_tf"] == tf:
                by_query[epoch(row["observed_at"])].append(row)
        for at in queries:
            generated, state = snapshots[at]
            for row in by_query[at]:
                kind = row["line_kind"]
                matching_kind = [l for l in generated if l.kind == kind]
                native_t1, native_t2 = epoch(row["point1_at"]), epoch(row["point2_at"])
                p1, p2 = float(row["geometry1_price"]), float(row["geometry2_price"])
                exact = [l for l in matching_kind if l.t1 == native_t1 and l.t2 == native_t2 and
                         abs(l.p1 - p1) <= 1e-8 and abs(l.p2 - p2) <= 1e-8 and
                         abs(l.channel_width - float(row["channel_width"])) <= 1e-8 and
                         l.third_time == epoch(row["third_at"])]
                first = source[0].time if source else 0
                native_source_times = [native_t1, native_t2] + ([epoch(row["third_at"])] if row["third_at"] else [])
                predates = any(t < first for t in native_source_times)
                match = exact[0] if exact else None
                status = "MATCH_GEOMETRY" if match else ("NATIVE_SOURCES_BEFORE_EXPORTED_WARMUP" if predates else "DIFFERENT_AVAILABLE_HISTORY_OR_GEOMETRY")
                nearest = matching_kind[0] if matching_kind else None
                comparisons.append({"setup_id": row["setup_id"], "at": stamp(at), "source_tf": tf,
                    "line_kind": kind, "native_line_id": row["line_id"], "comparison": status,
                    "native_available_at": row["line_available_at"],
                    "replay_available_at": stamp(match.known_at) if match else "",
                    "availability_matches": match is not None and match.known_at == epoch(row["line_available_at"]),
                    "native_t1": stamp(native_t1), "native_t2": stamp(native_t2), "native_p1": p1, "native_p2": p2,
                    "replay_t1": stamp(nearest.t1) if nearest else "", "replay_t2": stamp(nearest.t2) if nearest else "",
                    "replay_p1": nearest.p1 if nearest else "", "replay_p2": nearest.p2 if nearest else "",
                    "level_error": abs(match.value(at) - float(row["line_price"])) if match else "",
                    **state})
        coverage.append({"source_tf": tf, "complete_source_bars": len(source), "observed_source_buckets": len(audit),
                         "dropped_incomplete_source_buckets": sum(not r["complete"] for r in audit),
                         "first_complete_at": stamp(source[0].time), "last_complete_at": stamp(source[-1].time)})
    write_csv(out / "native_geometry_comparison.csv", comparisons)
    counts = Counter(r["comparison"] for r in comparisons)
    max_error = max((r["level_error"] for r in comparisons if r["level_error"] != ""), default=None)
    return {"input": {"htf_structure": hmeta, "lower_bars": bmeta}, "coverage": coverage,
            "comparison_counts": dict(counts), "native_line_rows": len(comparisons),
            "geometry_match_max_price_error": max_error,
            "availability_matches": sum(r["availability_matches"] for r in comparisons),
            "interpretation": "Geometry agreement where complete exported coverage permits; unavailable pre-start/native partial-session bars are not fabricated. Differences are not automatically port defects."}


def reconstruct_xau(out: Path) -> dict:
    manifest = json.loads(SOURCES.read_text(encoding="utf-8"))
    features, fmeta = capture_csv(FEATURES, ",")
    assert len(features) == 100
    ledger_keys = ["run", "sample_id", "setup_id", "direction", "fill_at", "exit_at", "fill_msc", "exit_msc",
                   "entry_price", "initial_sl", "original_risk_price", "initial_volume", "initial_risk_money",
                   "net_cash", "net_r", "price_profit", "commission", "swap", "fee", "exit_reason", "exit_deals", "partial", "entry_month"]
    ledger = [{key: row[key] for key in ledger_keys} for row in features]
    for row in ledger:
        assert row["run"] in manifest and float(row["original_risk_price"]) > 0
        assert abs(abs(float(row["entry_price"]) - float(row["initial_sl"])) - float(row["original_risk_price"])) < 1e-7
        assert abs(float(row["net_cash"]) / float(row["initial_risk_money"]) - float(row["net_r"])) < 1e-9
        row["closed"] = True
        row["censored"] = "CENSORED" in row["exit_reason"] or "TEST_END" in row["exit_reason"]
        row["outcome"] = "WIN" if float(row["net_r"]) > 0 else ("LOSS" if float(row["net_r"]) < 0 else "FLAT")
        row["entry_at"] = row["fill_at"]
        row["exit_at"] = row["exit_at"]
    write_csv(out / "trade_ledger.csv", ledger)
    lines_out, state_out, sources = [], [], {}
    for run, run_manifest in manifest.items():
        info = run_manifest["source"]["lower_bars"]
        source_path = ROOT / info["path"]
        raw, metadata = capture_csv(source_path)
        assert metadata["sha256"] == info["sha256"]
        bars = lower_bars(raw)
        sources[run] = {"lower_bars": metadata, "source_clock": run_manifest["source_clock"],
                        "tick_limit": run_manifest["tick_limit"], "source_timeframe": "PERIOD_M1"}
        subset = [r for r in ledger if r["run"] == run]
        for tf, seconds in (("PERIOD_H1", 3600), ("PERIOD_H4", 14400)):
            source, audit = aggregate(bars, seconds)
            write_csv(out / f"{run}_{tf}_aggregation.csv", audit)
            # Millisecond fill comparisons are retained downstream; knowledge is
            # second-granularity, so no fact newer than floor(fill_msc/1000).
            queries = [int(r["fill_msc"]) // 1000 for r in subset]
            snapshots = replay_snapshots(source, seconds, queries)
            sources[run][tf] = {"complete_source_bars": len(source), "observed_source_buckets": len(audit),
                               "dropped_incomplete_source_buckets": sum(not r["complete"] for r in audit),
                               "first_complete_at": stamp(source[0].time), "last_complete_at": stamp(source[-1].time)}
            for row in subset:
                at = int(row["fill_msc"]) // 1000
                lines, state = snapshots[at]
                direction = 1 if row["direction"] == "LONG" else -1
                entry, risk = float(row["entry_price"]), float(row["original_risk_price"])
                state_out.append({"run": run, "sample_id": row["sample_id"], "setup_id": row["setup_id"],
                                  "source_tf": tf, "entry_at": stamp(at), "line_count": len(lines),
                                  "diagonal_count": sum(l.kind.startswith(("TREND_", "CHANNEL_")) for l in lines),
                                  "has_channel": any(l.kind == "CHANNEL_BASE" for l in lines), **state})
                for line in lines:
                    assert line.known_at <= at and max(line.origin1_known_at, line.origin2_known_at, line.third_known_at) <= at
                    level = line.value(at)
                    if level <= 0:
                        continue
                    slope = (line.p2 - line.p1) / (line.t2 - line.t1) if line.t2 > line.t1 else 0
                    source_role = "HIGH" if line.kind.endswith("HIGH") else ("LOW" if line.kind.endswith("LOW") else "CHANNEL")
                    sourceshift = line.channel_direction * line.channel_width if line.channel_parallel else 0
                    lines_out.append({"run": run, "sample_id": row["sample_id"], "setup_id": row["setup_id"],
                        "direction": row["direction"], "entry_at": stamp(at), "fill_msc": row["fill_msc"], "exit_msc": row["exit_msc"],
                        "entry_price": entry, "original_risk_price": risk, "net_r": row["net_r"], "outcome": row["outcome"],
                        "source_tf": tf, "line_kind": line.kind, "kind": line.kind, "line_id": line.identifier(),
                        "snapshot_at": stamp(at), "known_at": line.known_at, "line_available_at": stamp(line.known_at),
                        "t1": line.t1, "t2": line.t2, "p1": line.p1, "p2": line.p2,
                        "point1_at": stamp(line.t1), "point2_at": stamp(line.t2),
                        "point1_price": line.p1 - sourceshift, "point2_price": line.p2 - sourceshift,
                        "point1_known_at": stamp(line.origin1_known_at), "point2_known_at": stamp(line.origin2_known_at),
                        "geometry1_price": line.p1, "geometry2_price": line.p2,
                        "third_at": stamp(line.third_time), "third_known_at": stamp(line.third_known_at), "third_price": line.third_price,
                        "line_at_entry": level, "room_r": direction * (level - entry) / risk,
                        "slope_trade_r_per_hour": direction * slope * 3600 / risk,
                        "side_at_entry": "ABOVE" if entry > level else ("BELOW" if entry < level else "AT_LINE"),
                        "source_role": source_role, "channel_direction": line.channel_direction, "channel_width": line.channel_width,
                        "channel_parallel": line.channel_parallel, "geometry_source": "COMPLETE_LOWER_BAR_RECONSTRUCTION"})
    write_csv(out / "entry_lines.csv", lines_out)
    write_csv(out / "entry_coverage.csv", state_out)
    summary = {"features_input": fmeta, "source_manifest": str(SOURCES.relative_to(ROOT)), "input": sources,
               "positions": len(ledger), "net_r": sum(float(r["net_r"]) for r in ledger),
               "net_cash": sum(float(r["net_cash"]) for r in ledger), "entry_line_rows": len(lines_out),
               "causality": "All aggregate constituent closes/known_at <= fill second; strict complete buckets; 2-left/2-right pivots; 256-source-bar retention; fixed entry geometry; no native HTF history supplied.",
               "limitations": ["Exported warm-up is short; unavailable entry contexts stay in denominator.",
                   "Missing session bars are not imputed. This differs from native partial-source candles.",
                   "Broker source clock is unverified; epoch is arithmetic, not a claim of UTC origin.",
                   "Jan and Feb-Mar use separate accounts and replay warm-up; neither is out of sample.",
                   "The existing 100-position sample is not pooled with the unrelated USDJPY 17 positions."]}
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    result = {"method": "OFFLINE_COMPLETE_BUCKET_CORE_REPLAY", "native_terminal_started": False,
              "core_source": "mql/Include/Wave33Visual/HTFStructureCore.mqh", "core_checks": core_checks(),
              "native_crosscheck": compare_native(args.output), "xau_reconstruction": reconstruct_xau(args.output)}
    (args.output / "replay_manifest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"native": result["native_crosscheck"]["comparison_counts"],
                      "xau_positions": result["xau_reconstruction"]["positions"],
                      "xau_lines": result["xau_reconstruction"]["entry_line_rows"]}, indent=2))


if __name__ == "__main__":
    main()
