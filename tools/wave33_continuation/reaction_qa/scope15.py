"""R15. Immutable upstream inputs. Read approved historical files only."""
import sys
import csv
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
SHADOW=HERE.parent/"shadow_qa"
sys.path.insert(0,str(SHADOW))
import contract as prior
from contract import c,ROOT,check,epoch,read,sha,digest,write,MODEL
from observe import sealed as previous_seal
OUT=ROOT/"reports/qa/w33_wataame_reaction_15"
LOCAL=OUT/"local"
OLD=ROOT/"reports/backtest/analysis/wave33_wataame_structure_01"
SIX=ROOT/"reports/qa/w33_wataame_entry_06"
RUN=c.FOLDERS["inside"]
TOTAL={"room":878,"filled":524,"expired":226,"A":171,"H1":47}


def manifest():
    previous_seal()
    paths=[OUT/"PLAN.md",OUT/"manifest.md",HERE/"scope15.py",OLD/"inputs.sha256",
           OLD/"cases.csv",SIX/"cases.csv",HERE.parent/"wataame_structure.py",
           HERE.parent/"entry_qa/audit.py",*sorted(SHADOW.glob("*.py")),
           *sorted(prior.OUT.glob("*.csv")),c.OUT/"model.csv",c.OUT/"whole.csv",c.OUT/"additional.csv",
           c.OUT/"hashes.csv",c.OUT/"seal.csv",c.OUT/"sources.csv",c.OUT/"frozen.csv",
           MODEL/"OppositeConflictEngine.mqh",MODEL/"Room.mqh",ROOT/"mql/Experts/Wave33Current.mq5"]
    for mod,names in (("replay_qa","engine compare tape controls"),("added_qa","adapter trial evaluate reproduce"),
                      ("confirmed_qa","phases judge"),("connected_qa","grade")):
        paths.extend(HERE.parent/mod/(key+".py") for key in names.split())
    result=[dict(source=p.relative_to(ROOT).as_posix(),mode="utf8_lf",sha=digest(p.read_text(encoding="utf8"))) for p in paths]
    hashes={name:val for val,name in (line.split() for line in (OLD/"inputs.sha256").read_text().splitlines())}
    for p in [c.path("inside",k) for k in ("events","upper_bars","lower_bars","cost_contract")]+[RUN/(c.TAGS["inside"]+"_raw_deals.csv")]:
        check(sha(p)==hashes[p.name],"archive drift "+p.name)
        result.append(dict(source=p.name,mode="raw",sha=hashes[p.name]))
    check("InpSLExtraPoints=10.0" in (RUN/"inputs.set").read_text(encoding="utf-8-sig").splitlines(),"pad")
    with c.path("inside","cost_contract").open(encoding="utf-8-sig",newline="") as fp:
        fingerprints=set()
        for row in csv.DictReader(fp,delimiter=";"):
            fingerprints.add(row["fingerprint"])
            check(row["status"]=="MATCH" and "stops_level=20|freeze_level=0" in row["payload"],"contract")
            spec=dict(v.split("=",1) for v in row["payload"].split("|") if "=" in v)
            check(float(spec["point"])==float(spec["tick_size"])==0.01,"scale")
        check(len(fingerprints)==1,"contract count")
    return result


def guard():
    check(read(OUT/"manifest.csv")==manifest(),"pre-registration drift")


if __name__=="__main__":
    write(OUT,"manifest",manifest())
