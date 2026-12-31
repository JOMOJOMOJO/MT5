"""Offline preregistration. No terminal or production log input."""
from hashlib import sha256
from pathlib import Path
import json

from fixtures import cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
QA = ROOT / "reports/qa/w33_wataame_quote_24"


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def manifest():
    for path in (QA/"PLAN.md", HERE/"fixtures.py", HERE/"scope24.py",
                 ROOT/"mql/Experts/Wave33Current.mq5",
                 ROOT/"mql/Experts/Wave33MaturityOneR.mq5",
                 *(ROOT/"mql/Include/Wave33Visual"/(name+".mqh") for name in
                   ("CurrentCapExecution", "MaturityFilter", "RelativeCostRiskAudit", "Ledger"))):
        yield digest(path.read_text(encoding="utf-8-sig")) + "  " + path.relative_to(ROOT).as_posix()
    yield digest(json.dumps(list(cases()), sort_keys=True, separators=(",", ":"))) + "  expanded-fixtures"


if __name__ == "__main__":
    print("\n".join(manifest()))
