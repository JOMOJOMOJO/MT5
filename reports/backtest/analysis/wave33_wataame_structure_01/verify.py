"""Verify the published stage-1 tables and blind deck without MT5 or private logs."""
from pathlib import Path
import sys
from xml.etree import ElementTree

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "tools/wave33_continuation"))
from wataame_structure import RUN, sample  # noqa: E402


def verify():
    df = pd.read_csv(HERE / "cases.csv")
    key = pd.read_csv(HERE / "key.csv")
    g = pd.read_csv(HERE / "groups.csv")
    changes = pd.read_csv(HERE / "updates.csv")
    assert df.setup.is_unique and len(df) == 1628
    assert df.groupby(["period", "kind"]).size().unstack()[["filled", "room", "expired"]].values.tolist() == [
        [153, 321, 85], [169, 280, 83], [202, 277, 58]]
    assert (df.peak_known <= df.w2_seen).all() and (df.w2_bar_seen <= df.w2_seen).all()
    assert (df.w2_seen <= df.decision).all() and (df.peak_bar_seen <= df.peak_known).all()
    assert (df.break_anchor_seen <= df.break_bar).all() and (df.origin_known <= df.break_bar).all()
    assert len(changes) == 25285 and set(changes.setup) == set(df.setup)
    assert (changes.observed <= changes.setup.map(df.set_index("setup").decision)).all()
    active = df[df.method != "none"]
    assert (active.line_swing <= active.active_at).all()
    assert (active.active_at <= active.trigger_bar).all()
    assert (active.w2_swing <= active.trigger_bar).all()
    earlier = df[df.fresh_prior.notna()]
    assert (earlier.ready2 <= earlier.fresh_prior_bar).all()
    assert (earlier.prior_swing <= earlier.fresh_prior_bar).all()
    assert (earlier.fresh_prior <= earlier.decision).all()
    early = earlier[(earlier.fresh_prior_upper >= 1) & (earlier.fresh_prior < earlier.decision)]
    assert early.kind.value_counts().to_dict() == {"filled":21, "room":38, "expired":1}
    pick = pd.read_csv(HERE / "earlier.csv")
    assert list(pick.setup) == list(early.setup)
    pre = pick[pick.before_first_line]
    assert pre.kind.value_counts().to_dict() == {"filled":10, "room":19, "expired":1}
    assert (pre.first_structure.isna() | (pre.first_structure > pre.fresh_prior_bar)).all()
    f = df[df.kind == "filled"]
    p = pd.read_csv(RUN / "both_positions.csv").set_index("setup").loc[f.setup]
    assert len(p) == 524 and np.allclose(p.net_r, f.net_r) and np.allclose(p.profit, f.profit)
    assert abs(f.profit.sum() - 1383.62) < 1e-6 and f.tp.sum() == 280
    assert (f.fill_pt == f.order_pt).all() and (f.plan_pt == f.order_pt).all()
    assert df.loc[df.kind != "filled", ["net_r", "profit", "tp", "fill_pt"]].isna().all().all()
    post = f[(f.method == "four") & (f.pos == "post")]
    not_through = post[post.beyond_ever == False]  # noqa: E712
    assert len(post) == 158 and len(not_through) == 140 and (not_through.margin_prior_tick < 0).sum() == 88
    assert f[~f.setup.isin(not_through.setup)].groupby("period").size().tolist() == [122,115,147]
    r = df[df.kind == "room"]
    assert r.stage.value_counts().to_dict() == dict(floor=674, sl_pad=14, ask=25, close=160, plan=5)
    assert r[r.margin_quote >= 0].groupby("period").size().tolist() == [47,57,61]
    assert (r.margin_plan < 0).all() and (f.margin_plan >= 0).all()
    ex = df[df.kind == "expired"]
    assert ex.stage.value_counts().to_dict() == dict(inactive=198, already_beyond=18, not_beyond=10)
    idx = ["period", "side", "kind", "method", "pos"]
    by = df.groupby(idx)
    gs = g.set_index(idx).sort_index()
    assert by.size().equals(gs.n)
    assert np.allclose(by.net_r.mean(), gs.avg_net_r, equal_nan=True)
    assert sample(df)[list(key)].equals(key)
    blank = pd.read_csv(HERE / "blank.csv")
    assert blank.case.equals(key.case) and blank.iloc[:,1:].isna().all().all()
    html = (HERE / "blind.html").read_text(encoding="utf8")
    assert html.count("<article ") == len(key) == 30
    assert not any(word in html for word in ["W33_", "profit", "net_r", "filled", "expired", "2024.", "2025.",
                                              "2026.", "2023.", "script", "NaN", "nan,", "http:"])
    for case, article in zip(key.case, html.split("<article ")[1:], strict=True):
        assert article.startswith(f'id="{case}"')
        svg = ElementTree.fromstring("<svg " + article.split("<svg ")[1].split("</svg>")[0] + "</svg>")
        assert len(svg.findall("rect")) == 2
    print("PASS 1628 cases, 25285 updates, 524 net outcomes, 30 blind charts. No tick-path or human audit.")


if __name__ == "__main__":
    verify()
