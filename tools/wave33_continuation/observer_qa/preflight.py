"""Review only. No terminal discovery, file deployment, environment changes or launch."""
import json
from source import ROOT, check, require

QA=ROOT/"reports/qa/w33_wataame_observer_07"
BASE=ROOT/"reports/backtest/runs/wave33_wataame_h1_01/w33both_935a8e01"
GATES=("isolated_machine","no_secrets","network_denied","history_closed",
       "input_identity","symbol_costs","exclusive_agent","build_verified","scope_approved")


def review(evidence):
    require(set(evidence)==set(GATES),"unexpected or missing gate")
    pending=[]
    for gate in GATES:
        item=evidence[gate]
        require(set(item)=={"status","basis"} and item["status"] in ("UNKNOWN","BLOCKED","REVIEWED")
                and isinstance(item["basis"],str) and item["basis"].strip(),"invalid gate "+gate)
        if item["status"]!="REVIEWED":
            pending.append(gate)
    return pending


def public_inputs():
    data={}
    for file in ("inputs.set","tester_public.ini"):
        for line in (BASE/file).read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.startswith(";"):
                k,v=line.split("=",1)
                require(k not in data,"ambiguous public settings")
                data[k]=v
    expected=dict(Expert="Wave33MaturityOneR.ex5",Symbol="XAUUSD+",Period="M1",
                  FromDate="2023.12.01",ToDate="2026.12.01",Model="4",ExecutionMode="0",
                  UseCloud="0",UseRemote="0",UseLocal="1",Optimization="0",Visual="0",
                  InpMaturityArm="3",InpEnableTesterOrders="true",InpMaxHoldHours="24.0",
                  InpScaleOut="false",InpStepSL="false",InpMinWave1RoomR="1.0",
                  InpRewardR="1.0",InpRiskPercent="1.0",InpSLExtraPoints="10.0")
    for k,v in expected.items():
        require(data.get(k)==v,k+" baseline mismatch")


if __name__=="__main__":
    check()
    public_inputs()
    pending=review(json.loads((QA/"gates.json").read_text(encoding="utf-8")))
    print("DRY_RUN_ONLY",("STOP "+",".join(pending)) if pending else "MANUAL_REVIEW_ONLY")
    # Even a fully annotated checklist cannot attest network isolation or grant execution.
    raise SystemExit(2 if pending else 3)
