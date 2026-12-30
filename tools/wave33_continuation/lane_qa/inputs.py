"""Only the four pre-registered, period-limited Wave33 exports. No MT5 API."""
import csv
import hashlib
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
RUN=ROOT/"reports/backtest/runs"
OUT=ROOT/"reports/backtest/analysis/wave33_wataame_lanes_08"
TAGS=dict(base="8db15356",A="70363541",AB="70363542",inside="935a8e01")
TAGS={k:"w33both_"+v for k,v in TAGS.items()}
OLD=RUN/"wave33_maturity_20261229"
CURRENT=RUN/"wave33_wataame_h1_01"
FOLDERS={k:(RUN/"wave33_symmetric_20261229" if k=="base" else CURRENT if k=="inside" else OLD)/v
         for k,v in TAGS.items()}
SAME="ACTIVE_SETUP_SAME_DIRECTION"
BUSY="SYMBOL_POSITION_BUSY"
FILTER={"W2_LATE_WEAK","W1_BEYOND_H1_24","W1_BEYOND_H1_INSIDE"}
OPP={"CONNECTED_OPPOSITE_W1_BOTH","OPPOSITE_CONFIRMED_W1_CONFLICT","CONNECTED_OPPOSITE_W1_CANDIDATE"}
KEEP=set(("WAVE1_BREAK WAVE1_PEAK_CONFIRMED WAVE1_EXTENSION_STARTED WAVE1_EXTENDED_CONFIRMED "
          "FIB_TOUCH LOWER_STRUCTURE_CONFIRMED LOWER_STRUCTURE_LOST SIGNAL MATURITY_CHECK H1_PREORDER "
          "SKIP ORDER FILL INVALIDATE EXIT COMPLETED OPPOSITE_W1_CONFLICT TEST_END").split())
WANTED={k.encode() for k in KEEP}


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def settings(arm):
    folder=FOLDERS[arm]
    params={}
    for file in ("inputs.set","tester_public.ini"):
        for s in (folder/file).read_text(encoding="utf-8-sig").splitlines():
            if s and not s.startswith(";") and "=" in s:
                k,v=s.split("=",1)
                require(k not in params,k)
                params[k]=v
    require(params.pop("InpRunTag")==TAGS[arm] and
            params.pop("InpMaturityArm","0")==str(list(TAGS).index(arm)),arm)
    for k in ("Expert","ExpertParameters","Report","Port"):
        params.pop(k)
    return params


@dataclass
class Event:
    row:int
    t:str
    kind:str
    sid:str
    why:str
    peer:str
    rev:str
    peak_at:str
    peak_value:str
    peak_known:str
    trigger:str


@dataclass
class Wave:
    sid:str
    key:tuple
    seen:str
    seq:list=field(default_factory=list)
    peer:str=""
    owner:str=""
    held:str=""
    stage:str=""
    rev:str=""
    start_ms:int=0
    end_ms:int=0

    def at(self,kind):
        return next((e for e in self.seq if e.kind==kind),None)

    @property
    def end(self):
        return next((e for e in self.seq if e.kind in ("INVALIDATE","COMPLETED","TEST_END")
                     or (e.kind=="SKIP" and e.why==SAME)),None)

    @property
    def outcome(self):
        if self.start_ms:
            return "TRADE"
        skip=self.at("SKIP")
        return skip.why if skip else (self.end.why or self.end.kind if self.end else "OPEN")


def read(cm,arm,inputs):
    tag=TAGS[arm]
    files={k:cm/f"{tag}_{k}.csv" for k in ("lower_bars","upper_bars","events","raw_deals")}
    meta={"arm":arm,"tag":tag}
    for k,path in files.items():
        meta[k]=sha(path)
    meta["sizes"]=sha(cm/(tag+"_relative_cost_risk.csv"))
    if arm!="base":
        require(meta["raw_deals"]==sha(FOLDERS[arm]/files["raw_deals"].name),arm+" deals")
    for k in ("inputs.set","tester_public.ini"):
        meta[k]=sha(FOLDERS[arm]/k)
    require(settings(arm)==settings("inside"),arm+" settings")
    inputs.append(meta)
    waves={}
    stream=[]
    with files["events"].open("rb") as f:
        head=next(f).decode("utf-8-sig").strip().split(";")
        for i,b in enumerate(f,2):
            event_type=b.split(b";",2)[1].strip(b'"')
            require(not event_type.endswith(b"FINISH_REJECTED"),(arm,i,"finish rejected"))
            if event_type not in WANTED:
                continue
            cells=next(csv.reader([b.decode()],delimiter=";",strict=True))
            require(len(head)==len(cells),i)
            r=dict(zip(head,cells))
            t,k,sid=r["event_at"],r["event_type"],r["setup_id"]
            require("2023.12.01"<=t<"2026.12.01",i)
            if k=="WAVE1_BREAK":
                key=(r["direction"],r["wave1_start_time"],str(Decimal(r["wave1_start_price"]).normalize()),
                     r["upper_break_level_time"],str(Decimal(r["upper_break_level"]).normalize()),r["upper_break_bar_time"])
                require(sid not in waves and all(key) and key[3]<key[1]<key[5]<t,(arm,i,"key"))
                waves[sid]=Wave(sid,key,t)
            # No financial result, closing outcome or exit reason is retained.
            why=r["reason"].split(" ",1)[0] if k in ("INVALIDATE","SKIP","COMPLETED") else ""
            e=Event(i,t,k,sid,why,r["connected_opposite_setup_id"],r["wave1_revision"],
                    r["wave1_peak_time"],r["wave1_peak_price"],r["wave1_peak_known_at"],r["trigger_bar_time"])
            require(sid in waves,(arm,i,k))
            stream.append(e)
            waves[sid].seq.append(e)
    meta["rows"]=i-1
    with files["raw_deals"].open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f,delimiter=";"):
            w=waves[r["setup_id"]]
            t=int(r["time_msc"])
            require(1701388800000<=t<1796083200000,"scope")
            if r["entry"]=="DEAL_ENTRY_IN":
                require(not w.start_ms,w.sid)
                w.start_ms=t
            else:
                require(r["entry"]=="DEAL_ENTRY_OUT" and w.start_ms<=t and not w.end_ms,w.sid)
                w.end_ms=t
    return waves,stream
