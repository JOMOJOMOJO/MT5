"""Offline audit only. Never connects to MT5. See PLAN.md before opening key.csv."""
import argparse
import csv
import hashlib
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
TAG = "w33both_935a8e01"
RUN = ROOT / "reports/backtest/runs/wave33_wataame_h1_01" / TAG
OUT = ROOT / "reports/backtest/analysis/wave33_wataame_structure_01"
FMT = "%Y.%m.%d %H:%M:%S"
SEED = 332527
PAD = 30  # 20 stops + 10 extra, zero spread floor
if not __debug__:
    raise RuntimeError("Assertions required")


def pts(x):
    return round(float(x) * 100)


def stamp(t):
    return datetime.fromtimestamp(int(t), timezone.utc).strftime(FMT) if t else ""


def epoch(t):
    return int(datetime.strptime(t, FMT).replace(tzinfo=timezone.utc).timestamp()) if t else 0


class Bars:
    def __init__(self, path, period):
        frame = pd.read_csv(path, sep=";")
        self.t, self.k = [pd.to_datetime(frame[s], format=FMT).to_numpy("datetime64[s]").astype("int64")
                          for s in ("bar_time", "known_at")]
        assert (np.diff(self.t) > 0).all() and (np.diff(self.k) >= 0).all()
        assert (self.k >= self.t + period).all()
        self.o, self.h, self.l, self.c = np.rint(frame[["open", "high", "low", "close"]].values.T * 100).astype("int64")
        self.high, self.low = self.piv(self.h), self.piv(-self.l)
        self.period = period

    @staticmethod
    def piv(v):
        ok = np.zeros(len(v), bool)
        ok[2:-2] = v[2:-2] > np.maximum.reduce([v[:-4], v[1:-3], v[3:-1], v[4:]])
        return ok

    def idx(self, t):
        i = self.t.searchsorted(t)
        assert self.t[i] == t, stamp(t)
        return i

    def price(self, i, d):
        return self.h[i] if d == 1 else self.l[i]

    def confirmed(self, i, d, until):
        # Do not inspect the pivot flag if either right bar is still unavailable.
        if i < 2 or i + 2 >= len(self.t) or self.k[i + 2] > until:
            return 0
        return self.k[i + 2] if (self.high if d == 1 else self.low)[i] else 0

    def prior(self, start, j, d):
        # Called only once j is a known W2 swing. Reset at an unordered H/L.
        legs = []
        for i in range(self.t.searchsorted(start), j + 1):
            if self.high[i] and self.low[i]:
                legs.clear()
            elif self.high[i] or self.low[i]:
                side = 1 if self.high[i] else -1
                if legs and self.high[legs[-1]] == self.high[i]:
                    if side * (self.price(i, side) - self.price(legs[-1], side)) > 0:
                        legs[-1] = i
                else:
                    legs.append(i)
        return legs[-2] if len(legs) >= 2 and legs[-1] == j else None


def histories(path):
    keep = set('''WAVE1_BREAK WAVE1_PEAK_CONFIRMED WAVE1_EXTENDED_CONFIRMED
        WAVE2_EXTREME FIB_TOUCH LOWER_STRUCTURE_CONFIRMED LOWER_STRUCTURE_LOST
        SIGNAL INVALIDATE SKIP ORDER FILL'''.split())
    rows = defaultdict(list)
    with path.open("rb") as f:
        names = next(f).decode("utf-8-sig").strip().split(";")
        for line in f:
            if line.split(b";", 2)[1].strip(b'"').decode() in keep:
                values = next(csv.reader([line.decode()], delimiter=";"))
                assert len(names) == len(values)
                e = SimpleNamespace(**dict(zip(names, values)))
                rows[e.setup_id].append(e)
    return rows


def fraction(d, peak, sl, entry):
    return d * (peak - entry) / (d * (entry - sl)) if d * (entry - sl) > 0 else None


def at_close(m, when, last, d, peak, extreme):
    # Last observed M1 close, no actual quote implied. Do not consume bars beyond decision.
    i = min(last, m.k.searchsorted(when, side="right") - 1)
    assert m.k[i] <= when
    return fraction(d, peak, extreme - d * PAD, m.c[i])


def trace(m, u, events, kind, trade, deal, history):
    e = next(x for x in events if x.event_type == ("INVALIDATE" if kind == "expired" else "SIGNAL"))
    d = 1 if e.direction == "LONG" else -1
    t = epoch(e.event_at)
    bar = epoch(e.first_progress_bar_time or "") if kind == "expired" else epoch(e.trigger_bar_time)
    end = m.idx(bar)
    assert m.k[end] == t and m.c[end] == pts(e.first_progress_price if kind == "expired" else e.pivot_trigger_price)
    a, b = epoch(e.wave1_peak_time), epoch(e.wave2_extreme_time)
    k1, k2 = epoch(e.wave1_peak_known_at), epoch(e.wave2_extreme_known_at)
    start, fib = epoch(e.wave2_start_time), epoch(e.fib_touch_known_at)
    p, w = pts(e.wave1_peak_price), pts(e.wave2_extreme_price)
    i, j = u.idx(a), m.idx(b)
    assert u.confirmed(i, d, t) == k1 and u.price(i, d) == p
    assert start == a + 300 and start <= b <= bar and m.price(j, -d) == w
    assert k2 == max(k1, m.k[j]) <= t and k1 <= fib <= t
    assert d * w == min(d * m.price(slice(m.t.searchsorted(start), end + 1), -d))
    win = np.flatnonzero(m.price(slice(m.t.searchsorted(a), m.t.searchsorted(start)), d) == p)
    assert len(win) and epoch(e.upper_break_level_known_at) <= epoch(e.upper_break_bar_time)
    assert epoch(e.wave1_start_known_at) <= epoch(e.upper_break_bar_time)
    w1_minutes = "|".join(stamp(m.t[m.t.searchsorted(a) + z]) for z in win)
    live = None
    changes = 0
    changes2 = []
    for x in events:
        if x is e:
            break
        when = epoch(x.event_at)
        assert when <= t
        typ = x.event_type
        if typ in ("WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED", "LOWER_STRUCTURE_LOST"):
            live = None
        elif typ == "LOWER_STRUCTURE_CONFIRMED":
            live = x
            changes += 1
            if x.lower_wave2_time == e.wave2_extreme_time and x.wave1_peak_time == e.wave1_peak_time:
                changes2.append(x)
        if typ in ("WAVE2_EXTREME", "FIB_TOUCH", "LOWER_STRUCTURE_CONFIRMED", "LOWER_STRUCTURE_LOST"):
            # A batch of older retracement bars may become observable at once.
            # Keep original sequence. These snapshots are not executable quotes.
            xp, xw = pts(x.wave1_peak_price), pts(x.wave2_extreme_price)
            assert epoch(x.wave2_extreme_time) <= when and epoch(x.wave1_peak_known_at) <= when
            history.append((e.setup_id, when, typ, x.wave1_revision, xp, x.wave2_extreme_time, xw,
                            pts(x.trigger_line_price) if typ == "LOWER_STRUCTURE_CONFIRMED" else None,
                            at_close(m, when, end, d, xp, xw)))
    assert any(x.event_type == "WAVE2_EXTREME" and x.wave2_extreme_time == e.wave2_extreme_time
               and x.event_at == e.wave2_extreme_known_at for x in events)
    assert any(x.event_type in ("WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED")
               and x.event_at == e.wave1_peak_known_at for x in events)
    assert epoch(e.wave1_start_time) <= epoch(e.wave1_start_known_at)
    assert m.k[m.idx(epoch(e.fib_touch_at))] <= fib
    assert t >= k1 and e.wave1_peak_fixed == "1"
    # On an expired trigger bar the EA invalidates BEFORE appending its new pivots.
    before = min(t - 1, bar) if kind == "expired" else bar
    swing = m.confirmed(j, -d, before)
    ready2 = max(swing, k2, fib) if swing else 0
    method, pos = "none", "none"
    line = lt = lk = line_swing = 0
    if live:
        assert live.lower_pivot_times == e.lower_pivot_times and live.lower_wave2_time == e.wave2_extreme_time
        simple = live.lower_recognition == "SIMPLE_REACTION_BREAK"
        times = [int(v) for v in live.lower_pivot_times.split("|")]
        prices = [pts(v) for v in live.lower_pivot_prices.split("|")]
        dirs = [-d, d] if simple else [1, 1, -1, -1]
        seen = []
        for tm, price, side in zip(times, prices, dirs, strict=True):
            pi = m.idx(tm)
            pk = m.confirmed(pi, side, t)
            assert pk and m.price(pi, side) == price
            seen.append(pk)
        n = 1 if simple or d == 1 else 3
        lt, line, line_swing = times[n], prices[n], seen[n]
        lk = epoch(live.event_at)
        assert max(k1, *seen) == epoch(e.trigger_known_at) <= lk <= t
        assert pts(e.trigger_line_price) == line
        method = "simple" if simple else "four"
        pos = "pre" if lt < b else "post"
        assert lt != b
    assert kind == "expired" or (live and lk <= bar and ready2 and ready2 <= bar
                                 and d * (m.c[end] - line) > 0 >= d * (m.c[end - 1] - line))
    if live and lk <= bar:
        eligible = range(m.t.searchsorted(max(lk, fib)), end)
        assert not any(d * (m.c[z] - line) > 0 >= d * (m.c[z-1] - line) for z in eligible)
    prior = m.prior(start, j, d) if swing else None
    anchor = m.price(prior, d) if prior is not None else 0
    if method == "four" and lk <= bar:
        assert anchor and anchor == prices[n if pos == "pre" else n - 1]
        assert m.t[prior] == times[n if pos == "pre" else n - 1]
    # Distinguish historical closes, fresh actionable crosses and price at decision.
    since = range(j, end + 1)
    through = [z for z in since if anchor and d * (m.c[z] - anchor) > 0]
    fresh = [z for z in through if m.t[z] >= ready2 and d * (m.c[z - 1] - anchor) <= 0]
    if kind == "expired":
        assert d * (m.c[end] - p) > 0 and epoch(e.fib_touch_at) < bar
        if live:
            assert not (d * (m.c[end] - line) > 0 >= d * (m.c[end-1] - line))
    if not live:
        label = "no_line"
    elif not anchor or lk > bar:
        label = "unknown"
    elif d * (m.c[end] - anchor) <= 0:
        label = "not_beyond"
    else:
        label = "short_room" if at_close(m, t, end, d, p, w) < 1 else "room"
    rec = dict(setup=e.setup_id, period=int(e.event_at[:4]) - int(e.event_at[5:7] != "12"),
               side=e.direction, kind=kind, method=method, pos=pos, reason=e.lower_unmet_reason if kind == "expired" else "",
               ai=label, origin=e.wave1_start_time, origin_pt=pts(e.wave1_start_price),
               origin_known=e.wave1_start_known_at, break_anchor=e.upper_break_level_time, break_anchor_seen=e.upper_break_level_known_at, break_pt=pts(e.upper_break_level),
               break_bar=e.upper_break_bar_time, break_known=e.upper_break_confirmed_at,
               revision=e.wave1_revision, peak_bar=stamp(a), peak_pt=p, peak_m1=w1_minutes,
               peak_m1_seen="|".join(stamp(m.k[m.t.searchsorted(a) + z]) for z in win),
               peak_bar_seen=stamp(u.k[i]), peak_known=stamp(k1), fib_bar=e.fib_touch_at, fib_seen=stamp(fib),
               w2_bar=stamp(b), w2_pt=w, w2_bar_seen=stamp(m.k[j]), w2_seen=stamp(k2),
               w2_at_cutoff=stamp(m.confirmed(j, -d, t)), w2_swing=stamp(swing), ready2=stamp(ready2), structure_count=changes,
               first_structure=changes2[0].event_at if changes2 else "",
               first_line_pt=pts(changes2[0].trigger_line_price) if changes2 else None,
               revisions2=len(changes2), line_bar=stamp(lt), line_pt=line or None, line_swing=stamp(line_swing), active_at=stamp(lk),
               prior_bar=stamp(m.t[prior]) if anchor else "", prior_pt=anchor or None,
               prior_swing=stamp(m.k[prior + 2]) if anchor else "",
               beyond_ever=bool(through) if anchor else None, fresh_prior=stamp(m.k[fresh[0]]) if fresh else "",
               fresh_prior_bar=stamp(m.t[fresh[0]]) if fresh else "",
               fresh_prior_upper=fraction(d, p, w-d*PAD, m.c[fresh[0]]) if fresh else None,
               trigger_bar=stamp(bar), prev_close_pt=m.c[end-1], close_pt=m.c[end], decision=stamp(t),
               elapsed_s=t-b, wait_w1_s=max(k1-m.k[j], 0), wait_line_s=lk-k2 if live else None,
               wait_cross_s=t-lk if live else None, gap_count=sum(np.diff(m.t[m.t.searchsorted(a):end + 1]) > 60),
               upper_before_decision=fraction(d, p, w-d*PAD, m.c[end-1]) if k2 <= bar else None,
               tick_window="mixed" if a >= epoch("2024.06.24 00:00:00") else "generated_or_transition",
               upper_at_seen=at_close(m, k2, end, d, p, w), upper_at_ready=at_close(m, ready2, end, d, p, w) if ready2 else None,
               upper_at_line=at_close(m, lk, end, d, p, w) if live else None,
               upper_at_decision=at_close(m, t, end, d, p, w),
               upper_min_cross=fraction(d, p, w - d * PAD, line + d) if live else None)
    if fresh:
        # A running extreme exists by the open of the cross bar. No earlier
        # lower low / higher high could have replaced it in this prefix.
        assert d*w == min(d*m.price(slice(m.t.searchsorted(start), fresh[0]+1), -d))
        assert m.k[j+2] <= m.t[fresh[0]] and k2 <= m.t[fresh[0]]
    if kind != "expired":
        spread, entry, sl = round(float(e.spread_points)), pts(e.entry_price), pts(e.sl_price)
        assert sl == w - d * (PAD + spread)
        ask = spread if d > 0 else 0
        def margin(price):
            return d * (p + sl - 2 * price)
        assert e.signal_at == stamp(bar + 60)
        rec["signal_close"] = e.signal_at
        assert e.signal_known_at == e.event_at
        assert (margin(entry) >= 0) == (kind == "filled")
        rec.update(spread=spread, plan_pt=entry, sl_pt=sl, plan_r=fraction(d, p, sl, entry),
                   bid_close_ref_r=fraction(d, p, sl, m.c[end] + ask),
                   margin_close=margin(m.c[end] + ask), margin_tick=margin(line + d),
                   margin_quote=margin(line + d + ask), margin_plan=margin(entry),
                   margin_prior_tick=margin(anchor + d) if anchor else None,
                   margin_prior_quote=margin(anchor + d + ask) if anchor else None)
    if trade is not None:
        order = next(x for x in events if x.event_type == "ORDER")
        assert order.event_at == e.event_at and pts(order.entry_price) == entry == pts(deal.price)
        assert t * 1000 <= deal.time_msc < (t + 1) * 1000
        rec.update(net_r=trade.net_r, profit=trade.profit, tp=trade.tp, order_at=order.event_at,
                   order_pt=pts(order.entry_price), fill_ms=deal.time_msc, fill_pt=pts(deal.price),
                   fill_r=fraction(d, p, pts(order.sl_price), pts(deal.price)))
    return rec


def sample(df):
    def score(key, prefix="pick"):
        return hashlib.sha256(f"{SEED}|{prefix}|{key}".encode()).hexdigest()
    picks = []
    for i in range(6):
        pool = df[(df.period == 2023 + i // 2) & (df.side == ("LONG" if i % 2 == 0 else "SHORT"))]
        for kind, num in (("filled", i), ("filled", i+1), ("room", i+1), ("room", i+2), ("expired", i)):
            base = pool[(pool.kind == kind) & ~pool.setup.isin(picks)]
            if kind == "expired":
                chosen = base[(base.method != "none") == bool(i % 2)]
            else:
                method, pos = [("four", "pre"), ("four", "post"), ("simple", "post")][num % 3]
                chosen = base[(base.method == method) & (base.pos == pos)]
            picks.append(min((base if chosen.empty else chosen).setup, key=score))
    assert len(set(picks)) == 30
    selected = df.set_index("setup").loc[sorted(picks, key=lambda k: score(k, "show"))].reset_index()
    selected.insert(0, "case", [f"C{i+1:02d}" for i in range(30)])
    return selected


def save(out, df, history, m, files):
    def write(frame, name):
        frame.to_csv(out / name, index=False, lineterminator="\n", float_format="%.8g")
    df["stage"] = ""
    q = df.kind == "room"
    df.loc[q, "stage"] = np.select([
        df.upper_min_cross[q] < 1, df.margin_tick[q] < 0, df.margin_quote[q] < 0,
        df.margin_close[q] < 0], ["floor", "sl_pad", "ask", "close"], default="plan")
    e = df.kind == "expired"
    d = np.where(df.side == "LONG", 1, -1)
    df.loc[e, "stage"] = np.select([
        (df.method == "none")[e], ((df.close_pt - df.line_pt) * d > 0)[e]],
        ["inactive", "already_beyond"], default="not_beyond")
    assert Counter(df.stage[q]) == {"floor":674, "sl_pad":14, "ask":25, "close":160, "plan":5}
    assert Counter(df.stage[e]) == {"inactive":198, "already_beyond":18, "not_beyond":10}
    early = df[(df.fresh_prior_upper >= 1) & (df.fresh_prior < df.decision)].copy()
    early["before_first_line"] = early.first_structure.eq("") | (early.first_structure > early.fresh_prior_bar)
    write(early[["setup", "period", "side", "kind", "method", "ready2", "prior_pt", "fresh_prior_bar",
                 "fresh_prior", "fresh_prior_upper", "first_structure", "before_first_line", "decision",
                 "net_r"]], "earlier.csv")
    picked = sample(df)
    assert (picked.groupby(["period", "side"]).size() == 5).all()
    assert Counter(picked.kind) == {"room":12, "filled":12, "expired":6}
    write(picked[["case", "setup", "period", "side", "kind", "method", "pos", "ai"]], "key.csv")
    write(df, "cases.csv")
    h = pd.DataFrame(history, columns="setup seen_s event revision peak_pt w2_bar w2_pt line_pt upper_close_r".split())
    h["seen_s"] = h.seen_s.map(stamp)
    write(h.rename(columns={"seen_s": "observed"}), "updates.csv")
    group = df.groupby(["period", "side", "kind", "method", "pos"])
    stats = group.agg(n=("setup", "size"), avg_net_r=("net_r", "mean"), wins=("tp", "sum"),
                      median_seconds=("elapsed_s", "median"), median_wait_line=("wait_line_s", "median"),
                      median_wait_cross=("wait_cross_s", "median"), n_prior=("prior_pt", "count")).reset_index()
    stats.loc[stats.kind != "filled", "wins"] = np.nan
    write(stats, "groups.csv")
    with (out / "inputs.sha256").open("w", encoding="utf8", newline="\n") as hashes:
        for path in files:
            with path.open("rb") as f:
                print(hashlib.file_digest(f, "sha256").hexdigest(), path.name, file=hashes)
    charts(out, m, picked)


def chart(m, row):
    """M1 overview + detail. Only render closed bars in the decision prefix."""
    end = m.idx(epoch(row.trigger_bar))
    cutoff = epoch(row.decision)
    assert m.k[end] == cutoff
    start = max(0, m.t.searchsorted(min(epoch(row.origin), epoch(row.break_anchor))) - 12)
    peak = m.idx(epoch(row.peak_m1.split("|")[0]))
    w2 = m.idx(epoch(row.w2_bar))
    d = 1 if row.side == "LONG" else -1
    boundary = (row.peak_pt + row.w2_pt - d * PAD) / 2
    parts = ['<svg viewBox="0 0 1080 495" role="img" aria-label="判定までのM1">']
    for lo, y0, height in [(start, 12, 150), (max(start, peak-6), 196, 270)]:
        detail = y0 == 196
        prices = [row.peak_pt, row.w2_pt, boundary] if detail else [row.break_pt, row.origin_pt]
        high = max(m.h[lo:end+1].max(), *prices)
        low = min(m.l[lo:end+1].min(), *prices)
        dx = 1020 / (end - lo + 1)
        def xx(i):
            return 28 + (i - lo + .5) * dx
        def yy(price):
            return y0 + 8 + (height - 16) * (high - price) / (high - low)
        def coord(i, price):
            return f"{xx(i):.1f},{yy(price):.1f}"
        def level(price, color, known, idx=None, dash=""):
            first = max(lo, m.t.searchsorted(epoch(known)))
            if idx is not None:
                parts.append(f'<circle cx="{xx(idx):.1f}" cy="{yy(price):.1f}" r="4" fill="{color}"/>')
            if first <= end:
                parts.append(f'<path d="M{coord(first, price)}H1048" stroke="{color}" stroke-width="2" '
                             f'stroke-dasharray="{dash or "none"}"/>')
        parts.append(f'<rect x="28" y="{y0}" width="1020" height="{height}" fill="#101f30"/>')
        bodies = {True: [], False: []}
        wicks = {True: [], False: []}
        for i in range(lo, end+1):
            if i > lo and m.t[i] - m.t[i-1] > 60:
                parts.append(f'<path stroke="#91a7bc" stroke-dasharray="2 5" d="M{xx(i)-dx/2:.1f},{y0}v{height}"/>')
            up = m.c[i] >= m.o[i]
            wicks[up].append(f"M{coord(i, m.l[i])}V{yy(m.h[i]):.1f}")
            bodies[up].append(f"M{coord(i, m.o[i])}V{yy(m.c[i]):.1f}")
        for up, color in [(True, "#64dbc0"), (False, "#f98d82")]:
            for path, width in [(wicks[up], 1), (bodies[up], min(10, .62 * dx))]:
                parts.append(f'<path d="{"".join(path)}" stroke="{color}" stroke-width="{width:.1f}"/>')
        parts.append(f'<text x="30" y="{y0+height+18}">M1 × {end-lo+1}</text>')
        if detail:
            level(row.peak_pt, "#75aeff", row.peak_known, peak)
            level(row.w2_pt, "#e8a977", row.w2_seen, w2)
            level(boundary, "#c7d2de", row.w2_seen, dash="3 6")
            if row.line_bar:
                level(row.line_pt, "#59d9ff", row.active_at, m.idx(epoch(row.line_bar)))
            if row.prior_bar:
                level(row.prior_pt, "#ffce58", row.ready2, m.idx(epoch(row.prior_bar)), "7 5")
        else:
            level(row.break_pt, "#9f95fa", row.break_anchor_seen)
            origin = m.t.searchsorted(epoch(row.origin))
            parts.append(f'<path d="M{coord(origin, row.origin_pt)}L{coord(peak, row.peak_pt)}" '
                         'stroke="#75aeff" stroke-width="2" opacity=".8"/>')
    return "".join(parts) + "</svg>"


def charts(out, m, picked):
    page = ["""<!doctype html><html lang="ja"><meta charset="utf-8"><title>③初動の目視レビュー</title>
<style>
body{background:#091522;color:#f2f6fb;font:15px/1.5 system-ui;margin:auto;max-width:1100px}
article{padding:12px 18px;break-after:page}h2{font-size:20px;margin:0 0 6px}p{margin:5px 0}
svg{width:100%;fill:#adbed1;font:13px system-ui}small{color:#b6c6d9}nav{padding:14px}
a{color:#89d7ff;padding:4px;display:inline-block}b{font-weight:600}
@media print{nav{display:none}body{print-color-adjust:exact}article{break-inside:avoid} @page{size:A4 landscape;margin:10mm}}
</style><nav id="top">判定時点までの確定足のみ。白点線はスプレッド0、最小SL余白での1R限界。買いは下、売りは上に余地。<br>"""]
    for case in picked.case:
        page.append(f'<a href="#{case}">{case}</a>')
    page.append("</nav>")
    for row in picked.itertuples():
        def lag(t):
            return f"{(epoch(t)-epoch(row.decision))/60:g}分" if t else "—"
        page.append(f'<article id="{row.case}"><h2>{row.case}　{"買い" if row.side == "LONG" else "売り"}'
                    '　①の起点から判定まで　／　下段は②周辺の拡大</h2>')
        page.append('<p><b style="color:#9f95fa">紫 ①突破基準</b>　<b style="color:#75aeff">青 ①</b>　'
                    '<b style="color:#e8a977">橙 ②極値</b>　<b style="color:#59d9ff">水色 現行線</b>　'
                    '<b style="color:#ffce58">黄破線 ②直前の起点候補</b>　白点線 1R限界</p>')
        page.append(chart(m, row))
        page.append(f'<p>判定を0分として　①確定 {lag(row.peak_known)}　②極値認識 {lag(row.w2_seen)}　'
                    f'②ピボット・押し認識済み {lag(row.ready2)}　現行線成立 {lag(row.active_at)}</p>')
        page.append('<small>点は極値の足。水平線は認識後の足から表示。重なる場合は黄と水色の交互。'
                    '縦点線は足の間隔が1分超。①の斜線は認識後の振り返り。人間未確認。</small>'
                    '<p>□ 線未成立　□ 起点突破が未確認　□ 突破確認・値幅不足　□ 突破確認・余地あり　□ 不明　'
                    '<a href="#top">一覧</a></p></article>')
    page.append("</html>")
    (out / "blind.html").write_text("\n".join(page) + "\n", encoding="utf8", newline="\n")
    sheet = pd.DataFrame({"case": picked.case})
    for name in ["wave1", "wave2", "prior", "line", "room", "judgement", "notes"]:
        sheet[name] = ""
    sheet.to_csv(out / "blank.csv", index=False, lineterminator="\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--logs", type=Path)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    logs = args.logs or Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"
    out = args.out
    if out.resolve() != OUT.resolve() and out.exists() and any(out.iterdir()):
        raise RuntimeError("Use an empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    files = [logs / (TAG + "_" + key + ".csv") for key in ("lower_bars", "upper_bars", "events", "cost_contract")]
    files += [RUN / "both_positions.csv", RUN / (TAG + "_raw_deals.csv")]
    m, u = Bars(files[0], 60), Bars(files[1], 300)
    contract = pd.read_csv(files[3], sep=";")
    assert set(contract.status) == {"MATCH"} and contract.fingerprint.nunique() == 1
    assert "stops_level=20|freeze_level=0" in contract.payload.iloc[0]
    trades = {x.setup: x for x in pd.read_csv(files[4]).itertuples()}
    deals = {x.setup_id: x for x in pd.read_csv(files[5], sep=";").itertuples() if x.entry == "DEAL_ENTRY_IN"}
    assert trades.keys() == deals.keys()
    rows, history = [], []
    for key, seq in histories(files[2]).items():
        if key in trades:
            kind = "filled"
        elif any(x.reason == "INITIAL_MOVE_MISSED" for x in seq):
            kind = "expired"
        elif any(x.event_type == "SKIP" and x.reason.startswith("WAVE1_ROOM_TOO_SMALL") for x in seq):
            kind = "room"
        else:
            continue
        try:
            rows.append(trace(m, u, seq, kind, trades.get(key), deals.get(key), history))
        except Exception:
            print(key, kind)
            raise
    df = pd.DataFrame(rows)
    assert Counter(df.kind) == {"filled": 524, "room": 878, "expired": 226}
    assert df[df.kind == "filled"].groupby("period").size().to_dict() == {2023:153, 2024:169, 2025:202}
    assert set(df.period) == {2023, 2024, 2025}
    assert df.setup.is_unique and df.net_r.count() == 524
    print(df.groupby(["kind", "method", "pos"]).size())
    save(out, df, history, m, files)


if __name__ == "__main__":
    main()
