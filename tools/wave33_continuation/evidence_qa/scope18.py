"""Constants for a fictitious consistency exercise. No external evidence loader."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "reports/qa/w33_wataame_evidence_18"
OLD = HERE.parent / "observer_qa"
FILES = (OLD/"preflight.py", OLD/"source.py",
         ROOT/"reports/qa/w33_wataame_observer_07/gates.json",
         ROOT/"mql/Experts/Wave33EntryObserver.mq5",
         ROOT/"mql/Include/Wave33Visual/EntryObserver.mqh")
CASE = "fiction-18"
BOX = "fiction-box-X"
WHEN = "2001-01-08T12:00:00Z"
PERIOD = ["2001-01-01T00:00:00Z", "2001-01-03T00:00:00Z"]
WINDOW = ["2001-01-08T10:00:00Z", "2001-01-08T13:00:00Z"]
MATERIAL = {
    "isolated_machine": {"layout": "toy-separated"},
    "no_secrets": {"inventory": "toy-empty"},
    "network_denied": {"boundary": "toy-closed"},
    "history_closed": {"period": PERIOD, "symbol": "TOY"},
    "input_identity": {"source": "toy-ticks", "claim": "toy-tick-match", "sample": [1, 3, 2]},
    "symbol_costs": {"symbol": "TOY", "fee_units": 7, "swap_units": -2, "conversion": "unit"},
    "exclusive_agent": {"slot": "toy-only"},
    "build_verified": {"editor": "toy-b1", "agent": "toy-b1", "terminal": "toy-b1", "object": "toy-text"},
    "scope_ref": {"binding": CASE, "marker": "NO_AUTHORITY"},
}


def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def file_hash(p):
    return hashlib.sha256(p.read_text(encoding="utf8").encode()).hexdigest()


def document(name, x):
    with (OUT/name).open("x", encoding="utf8", newline="") as fp:
        json.dump(x, fp, sort_keys=True, ensure_ascii=False, indent=2)
        fp.write("\n")


def load(name):
    return json.loads((OUT/name).read_text(encoding="utf8"))


def manifest():
    return dict(origin="6542d21538fd1bc93e825f68aa5adb9a083edae6", experiment=CASE,
                environment=BOX, as_of=WHEN, interval=PERIOD, review_window=WINDOW,
                materials=MATERIAL, digest={k:digest(v) for k,v in MATERIAL.items()},
                frozen={p.relative_to(ROOT).as_posix():file_hash(p)
                        for p in (*FILES, HERE/"scope18.py", OUT/"PLAN.md")})


def require(ok, why):
    if not ok:
        raise ValueError(why)


if __name__ == "__main__":
    document("manifest.json", manifest())
