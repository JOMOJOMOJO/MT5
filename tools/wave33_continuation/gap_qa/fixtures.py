"""Frozen R21-A artificial observations. No API, no tester, no real price data."""
from copy import deepcopy
from hashlib import sha256
import json

KEY = ("SYN","CLOCK-A",60)
GAP = (*KEY,180)
TEMP, OFF, QUIET, UNK, BAD = "TEMPORARY", "QUOTE_OFF", "NO_QUOTES", "UNKNOWN", "CONFLICT"


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()


def proof(kind, **kwargs):
    # Synthetic independent anchors. Their authenticity is an explicit premise.
    body = dict(kind=kind, key=KEY, period=(120,360), independent=True,
                issued=60, available=60, origin="fixture-"+kind, version=1)
    if kind=="source":
        body.update(snapshot="base", revision=1, stream="s1", immutable=True)
    if kind in ("quote","trade"):
        body.update(open=True, clock="broker-A", offset=7200, dst="winter-v1",
                    holidays="h1", exceptions="e1", dated=True)
    if kind=="ticks":
        body.update(complete=True, quote_times=[], clock="broker-A", offset=7200)
    body.update(kwargs)
    return dict(body=body, sha=digest(body))


def query(i, times, *, rc=None, accept=None, **kwargs):
    at=298+2*i
    q=dict(id=i, key=KEY, request=at, receipt=at, start=180, stop=at,
           current=300, rc=len(times) if rc is None else rc,
           rows=[(t,digest(["v",t])) for t in times],
           accepted=[] if accept is None else [(180,accept)],
           error=None, synchronized=None, source=proof("source"))
    q.update(kwargs)
    return q


def suite():
    out={}
    base=query(1,[],rc=-1,error=4401)
    late=query(2,[180,240,300],accept=303)
    empty=query(2,[])
    opened=proof("quote")
    closed=proof("quote",open=False)
    ticks=proof("ticks")

    def case(name, expected, second=late, evidence=(), *, first=base, extra=(),
             seen=302, accepted=303, **overrides):
        assert name not in out
        queries=[first]+([second] if second else [])+list(extra)
        data=dict(gap=GAP, queries=queries, evidence=list(evidence), footer=True, lost=0,
                  prior_rows=0, prior_bytes=0)
        data.update(overrides)
        out[name]=(deepcopy(data),(expected,seen,accepted))

    def absent(name, expected=UNK, evidence=(), second=empty, **kw):
        case(name,expected,second,evidence,seen=None,accepted=None,**kw)

    case("late_same",TEMP)
    case("late_no_accept",TEMP,query(2,[180]),accepted=None)
    case("late_after_zero",TEMP,first=query(1,[]))
    case("late_third",TEMP,empty,extra=[query(3,[180],accept=305)],seen=304,accepted=305)
    case("later_same_second",TEMP,dict(late,request=300,receipt=300),seen=300)
    case("left_and_right_endpoint",TEMP,query(2,[180],accept=303,stop=180))
    case("repeat_observation",TEMP,extra=[query(3,[180])])
    case("other_snapshot",UNK,dict(late,source=proof("source",snapshot="other")))
    case("other_revision",UNK,dict(late,source=proof("source",revision=2)))
    case("other_stream",UNK,dict(late,source=proof("source",stream="s2")))
    case("unknown_source",UNK,dict(late,source=None))
    case("hash_only",UNK,dict(late,source={"sha":late["source"]["sha"]}))
    case("no_first_anchor",UNK,first=dict(base,source=None))
    case("mutable",UNK,dict(late,source=proof("source",immutable=False)))
    case("short_source_scope",UNK,dict(late,source=proof("source",period=(180,239))))
    case("late_edition",UNK,dict(late,source=proof("source",issued=280)))
    case("late_without_clock",UNK,dict(late,receipt=None),seen=None)
    for i,field in enumerate(("OTHER","CLOCK-B",300)):
        key=list(KEY)
        key[i]=field
        absent(("symbol","server","frame")[i],second=dict(late,key=tuple(key)))
    absent("no_requery",second=None)
    absent("prior_window",second=query(2,[120],start=120,stop=179))
    absent("later_window",second=query(2,[240,300],start=240))
    absent("not_called",second=query(2,[],rc=-2,current=0))
    absent("only_negative",second=query(2,[],rc=-1))
    absent("sync_flag",second=dict(empty,synchronized=True))
    absent("weekend_only",second=dict(empty,weekday="Sunday"))
    absent("elapsed_only",second=query(2,[],request=99999,receipt=99999,current=99960))
    absent("trade_only",evidence=[proof("trade",open=False)])
    absent("quote_off_trade_open",OFF,[closed,proof("trade")])
    absent("quote_on_trade_off",evidence=[opened,proof("trade",open=False)])
    absent("full_tick_cover",QUIET,[opened,ticks])
    absent("tick_boundaries",QUIET,[opened,proof("ticks",quote_times=[179,240])])
    absent("empty_without_quote",evidence=[ticks])
    absent("no_retry_calendar",evidence=[closed],second=None)
    absent("ticks_short",evidence=[opened,proof("ticks",period=(181,240))])
    absent("tick_incomplete",evidence=[opened,proof("ticks",complete=False)])
    absent("tick_not_independent",evidence=[opened,proof("ticks",independent=False)])
    absent("tick_wrong_zone",evidence=[opened,proof("ticks",offset=3600)])
    absent("in_session_tick",evidence=[opened,proof("ticks",quote_times=[180])])
    for name,patch in (("partial",dict(period=(120,239))),("undated",dict(dated=False)),
                       ("dst",dict(dst=None)),("holiday",dict(holidays=None)),
                       ("exception",dict(exceptions=None)),("clock",dict(clock=None)),
                       ("later",dict(issued=301,available=301)),("not_independent",dict(independent=False)),
                       ("missing_hash",{})):
        item=proof("quote",open=False,**patch)
        if not patch:
            item.pop("sha")
        absent("calendar_"+name,evidence=[item])
    absent("calendar_dispute",BAD,[opened,closed])
    absent("calendar_tick_dispute",BAD,[closed,proof("ticks",quote_times=[239])])
    case("late_when_closed",BAD,evidence=[closed])
    case("late_without_ticks",BAD,evidence=[opened,ticks])
    case("hash_dispute",BAD,dict(late,source=dict(late["source"],sha="0"*64)))
    case("count_dispute",BAD,dict(late,rc=2))
    case("duplicate_id",BAD,extra=[dict(late)])
    case("same_row_twice",TEMP,query(2,[180,180,240],accept=303))
    case("different_payload",BAD,extra=[query(3,[180],rows=[(180,digest("other"))])])
    case("accepted_twice",BAD,extra=[query(3,[180],accept=305)])
    case("invalid_accept_time",BAD,dict(late,accepted=[(180,301)]),accepted=301)
    absent("forming_only",second=query(2,[300]))
    absent("first_not_closed",first=query(1,[],request=239,receipt=239,current=180,stop=239))
    case("incomplete",UNK,lost=1)
    case("footer_missing",UNK,footer=False)
    case("conflict_before_loss",BAD,evidence=[closed],lost=1)
    # Equal R07 W projections. Interior start differs at the second response.
    initial=query(1,[60,120,240,300],start=60)
    case("w_late",TEMP,query(2,[60,180,240,300],start=60),first=initial,accepted=None)
    absent("w_still_missing",first=initial,second=query(2,[60,120,240,300],start=60))
    # The same W projection can also carry different provenance.
    case("w_version",UNK,query(2,[60,180,240,300],start=60,source=proof("source",version=2)),
         first=initial,accepted=None)
    for limit in ("rows","bytes"):
        for delta in (-1,0,1):
            case(f"{limit}_{delta}",TEMP if delta<=0 else UNK,boundary=(limit,delta))
    return out
