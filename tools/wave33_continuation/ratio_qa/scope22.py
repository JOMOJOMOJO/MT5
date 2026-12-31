"""Freeze synthetic vectors, previous QA and implementation only."""
from pathlib import Path
from hashlib import sha256
import json
from fixtures22 import inputs,SIZES

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
QA=ROOT/"reports/qa/w33_wataame_ratio_22"
MQL=ROOT/"mql/Include/Wave33Visual"


def manifest():
    paths=[QA/"PLAN.md",HERE/"fixtures22.py",ROOT/"mql/Experts/Wave33Current.mq5",
           ROOT/"tools/wave33_relative_risk/qa.py",
           ROOT/"reports/optimization/wave33_relative_cost_risk_2024h2_2025/PLAN.md",
           ROOT/"reports/backtest/analysis/wave33_wataame_lanes_08/README.md"]
    paths.extend(MQL/(k+".mqh") for k in (
        "RelativeCostRisk","RelativeCostRiskTests","CurrentCapExecution","DayTradePartialExecution"))
    data=json.dumps([inputs(),SIZES],sort_keys=True,separators=(",",":")).encode()
    return "".join(sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()+
                   "  "+p.relative_to(ROOT).as_posix()+"\n" for p in paths)+sha256(data).hexdigest()+"  artificial\n"


if __name__=="__main__":
    print(manifest(),end="")
