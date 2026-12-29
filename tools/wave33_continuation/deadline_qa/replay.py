"""Translate selected fixed-variant MQL bodies for an in-memory C# state model."""
from pathlib import Path
import argparse
import re
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
CORE=ROOT/"mql/Experts/Wave33Current.mq5"
STOPS=ROOT/"mql/Include/Wave33Visual/DayTradePartialStops.mqh"
OUTPUT=ROOT/"reports/qa/w33_wataame_deadline_05/model.csv"


def method(path,name):
    body=path.read_text(encoding="utf-8-sig")
    head=re.search(r"^(?:void|bool) "+name+r"\(",body,re.M)
    end=body.index("\n  }",head.start())+4
    if name=="AcceptedDeal":
        end=body.index("}",head.start())+1
    text=body[head.start():end]
    text=text.replace("int &","ref int ")
    text=text.replace("ulong &ticket","ref int ticket").replace("&request","request").replace("&result","result")
    text=text.replace("OwnedPosition(i,ticket)","OwnedPosition(i,ref ticket)")
    text=re.sub(r"\bconst ","",text)
    text=re.sub(r"\b(ulong|uint|ENUM_ORDER_STATE|ENUM_DEAL_ENTRY)\b","int",text)
    text=text.replace("MathMax(","Math.Max(").replace("MathRound(","Math.Round(")
    text=re.sub(r"\b(Mql\w+) (\w+);",r"\1 \2=new \1();",text)
    text=re.sub(r"ZeroMemory\(\w+\);","",text)
    text=text.replace("bool sent=OrderSend(cancel,response)","bool canceled=OrderSend(cancel,response)")
    text=text.replace('(sent?"accepted "','(canceled?"accepted "')
    return text.replace("int ticket;if","int ticket=0;if")


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--save",action="store_true")
    args=cli.parse_args()
    code=(HERE/"adapter.cs").read_text(encoding="utf8")
    names=[(CORE,["TickPositionRange","OwnedPosition","AcceptedDeal"]),
           (STOPS,["DayTradeReconcile","DayTradeRequestResult","ManageDayTradeTimeExits","DayTradeAfterDeal"])]
    definitions="\n".join(method(p,k) for p,methods in names for k in methods)
    source=code.replace("// SOURCE",definitions)
    command="$ErrorActionPreference='Stop'; Add-Type -TypeDefinition ([Console]::In.ReadToEnd()); [DeadlineModel]::Run()"
    result=subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",command],
                          input=source.encode(),stdout=subprocess.PIPE,check=True)
    blob=result.stdout.replace(b"\r\n",b"\n")
    if args.save:
        with OUTPUT.open("xb") as fp:
            fp.write(blob)
    else:
        assert OUTPUT.read_bytes()==blob
    print("PASS",len(blob.splitlines())-1,"offline cases, NOT native MT5")


if __name__=="__main__":
    main()
