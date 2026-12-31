"""Synthetic, read-only R21 evidence reducer. Nothing here queries or schedules data."""
import json
from dataclasses import dataclass
from hashlib import sha256

ROWS, BYTES, TAIL = 120000, 16777216, 128


def encode(value):
    return json.dumps(value,ensure_ascii=True,separators=(",",":"),sort_keys=True).encode("ascii")


def lines(data):
    # Hypothetical extensions share R07's budget. Last detail links all records.
    yield encode(["gap",data["gap"]])
    for item in data["queries"]:
        yield encode(["query",item])
    for item in data["evidence"]:
        yield encode(["proof",item])
    yield encode(["complete",len(data["queries"]),len(data["evidence"])])


def capture(data):
    n,used = data["prior_rows"],data["prior_bytes"]
    lost = data["lost"]
    saved = []
    gap = None
    evidence = []
    sealed = False
    for line in lines(data):
        if n>=ROWS or used+len(line)+12>BYTES-TAIL:
            lost+=1
            continue
        n+=1
        used+=len(line)+12
        kind,item,*rest = json.loads(line)
        if kind=="gap":
            gap=item
        elif kind=="query":
            saved.append(item)
        elif kind=="proof":
            evidence.append(item)
        else:
            sealed=item==len(saved) and rest==[len(evidence)]
    return gap,saved,evidence,n,used,lost, bool(data["footer"] and not lost and sealed)


@dataclass(frozen=True)
class Report:
    verdict: str
    reason: str
    missing_at: int | None
    seen: int | None
    accepted: int | None
    attempts: int
    replies: int
    first_query: int | None
    late_query: int | None
    complete: bool
    used_rows: int
    used_bytes: int
    drops: int


def classify(data):
    gap,qs,proofs,n,used,lost,complete = capture(data)
    if not gap:
        return Report("UNKNOWN","no_header",None,None,None,0,0,None,None,False,n,used,lost)
    key,start = gap[:3],gap[3]
    f=key[2]
    end=start+f
    conflicts=set()
    uncertain=set()

    def proven(p,kind):
        if not p or not p.get("body") or not p.get("sha"):
            return None
        b=p["body"]
        if b.get("kind")!=kind or b.get("key")!=key:
            return None
        if sha256(encode(b)).hexdigest()!=p["sha"]:
            conflicts.add("digest")
            return None
        left,right=b.get("period",(None,None))
        if (None in (left,right) or not left<=start<end<=right or not b.get("independent")
                or not b.get("origin") or not b.get("version")
                or not 0<=b.get("issued",-1)<=b.get("available",-1)<=start):
            return None
        if kind=="source":
            if not b.get("immutable") or not all(b.get(k) for k in ("snapshot","revision","stream")):
                return None
        if kind in ("quote","ticks"):
            if not b.get("clock") or b.get("offset") is None:
                return None
        if kind=="quote":
            if (not all(b.get(k) for k in ("dated","dst","holidays","exceptions"))
                    or not isinstance(b.get("open"),bool)):
                return None
        if kind=="ticks" and (not b.get("complete") or not isinstance(b.get("quote_times"),list)):
            return None
        return b

    series=[]
    payloads={}
    ids=set()
    last_id=last_request=-1
    for q in qs:
        i,at=q["id"],q["request"]
        if i in ids or i<=last_id or at<last_request:
            conflicts.add("query_order")
        ids.add(i)
        last_id,last_request=i,at
        if q["key"]!=key:
            continue
        lo,hi,rc=q["start"],q["stop"],q["rc"]
        if rc==-2 or not lo<=start<=hi or at<end:
            continue
        receipt=q["receipt"]
        if receipt is None:
            uncertain.add("missing_clock")
        elif receipt<at:
            conflicts.add("receipt_clock")
        if rc < -1 or len(q["rows"])!=max(rc,0) or hi>at:
            conflicts.add("count_or_window")
        src=proven(q.get("source"),"source")
        has=False
        for t,signature in q["rows"]:
            if not lo<=t<=hi or t%f:
                conflicts.add("row_window")
            if t+f>at:
                continue   # a forming bar can legitimately change
            if not signature:
                uncertain.add("missing_content")
            if src:
                token=(q["source"]["sha"],t)
                if payloads.setdefault(token,signature)!=signature:
                    conflicts.add("same_revision_changed")
            has |= t==start
        accepts=[a for t,a in q["accepted"] if t==start]
        if accepts and (not has or (receipt is not None and min(accepts)<receipt)):
            conflicts.add("accept_clock_or_missing_row")
        series.append((q,src,has,accepts))

    first=series[0][0] if series and not series[0][2] else None
    later=series[1:] if first else []
    arrivals=[q for q,_,has,_ in later if has]
    accepts=[a for _,_,_,times in later for a in times]
    if len(accepts)>1:
        conflicts.add("accepted_twice")
    replies=sum(q["rc"]>=0 for q,_,_,_ in later)
    same=bool(first and series[0][1] and all(src and q["source"]["sha"]==first["source"]["sha"]
                                             for q,src,_,_ in later if q["rc"]>=0))
    first_late=arrivals[0] if arrivals else None
    def result(verdict,reason):
        return Report(verdict,reason,first["request"] if first else None,
                      first_late["receipt"] if first_late else None,min(accepts,default=None),
                      len(later),replies,first["id"] if first else None,
                      first_late["id"] if first_late else None,complete,n,used,lost)

    # A trading calendar cannot prove quote availability.
    quotes=[]
    streams=[]
    for p in proofs:
        kind=p.get("body",{}).get("kind")
        if kind not in ("quote","ticks"):
            continue
        item=proven(p,kind)
        if item is None:
            uncertain.add("insufficient_"+kind)
        elif kind=="quote":
            quotes.append(item)
        else:
            streams.append(item)
    windows={(q["clock"],q["offset"],q["open"]) for q in quotes}
    if len(windows)>1:
        conflicts.add("calendar_dispute")
    off=any(not q["open"] for q in quotes)
    quiet=False
    for clock,offset,opened in windows:
        coverage={any(start<=t<end for t in b["quote_times"]) for b in streams
                  if (b["clock"],b["offset"])==(clock,offset)}
        if len(coverage)>1 or (not opened and True in coverage):
            conflicts.add("tick_dispute")
        if opened and False in coverage:
            quiet=True
    if (off or quiet) and arrivals:
        conflicts.add("observed_bar_vs_absence")
    if conflicts:
        return result("CONFLICT","+".join(sorted(conflicts)))
    if not complete:
        return result("UNKNOWN","incomplete")
    if not first:
        return result("UNKNOWN","no_closed_gap")
    if uncertain:
        return result("UNKNOWN","+".join(sorted(uncertain)))
    if not replies:
        return result("UNKNOWN","no_response" if later else "no_requery")
    if not same:
        return result("UNKNOWN","late_unverified" if arrivals else "source_unknown")
    if arrivals:
        return result("TEMPORARY","same_source_late")
    if off:
        return result("QUOTE_OFF","dated_quote_calendar")
    if quiet:
        return result("NO_QUOTES","independent_complete_ticks")
    return result("UNKNOWN","no_absence_proof")
