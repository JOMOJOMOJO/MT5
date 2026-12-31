"""Reuse R06's exact translation boundary with adversarial multi-poll inputs."""
import csv
import subprocess
import sys

from synthetic import HERE, T, TF, fixtures, decisions, require

sys.path.insert(0,str(HERE.parent/"entry_qa"))
import model


def source():
    prefix = (model.HERE/"fixture.cs").read_text()
    translated = model.translated()
    require(translated.startswith(prefix), "R06 boundary")
    return (HERE/"poll.cs").read_text()+translated[len(prefix):]


def encode(ticks):
    result = []
    for tick in ticks:
        data = [str(tick.at)]
        for f,r in zip(TF,tick.replies):
            x = [f,r.current,-1 if r.negative else len(r.rows)]
            for row in r.rows:
                x.extend(row)
            data.append(",".join(map(str,x)))
        result.append("/".join(data))
    return "|".join(result)


def current(scenarios):
    cmd = ("$ErrorActionPreference='Stop';$s=[Console]::In.ReadToEnd().Split('!DATA!');"
           "Add-Type -TypeDefinition $s[0];[Poll20]::Run($s[1])")
    data = "\n".join(encode(ticks) for *_,ticks in scenarios)
    run = subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",cmd],
                         input=source()+"!DATA!"+data, text=True, capture_output=True,timeout=45)
    if run.returncode:
        raise RuntimeError(run.stderr)
    batches = run.stdout.strip().split("#")[1:]
    require(len(batches) == len(scenarios), "scenario count")
    for case, block in zip(scenarios,batches):
        rows = [tuple(map(int,line.split(","))) for line in block.strip().splitlines()]
        clocks = [row for row in rows if not row[1]]
        require([r[0] for r in clocks] == [x.at for x in case[-1]], "missing clock")
        accepted = [row[:-1] for row in rows if row[1] and row[-1]]
        yield accepted,clocks


def sequence(trace):
    return " ".join(f"{at-T}/{f//60}@{t+f-T}" for at,f,t,*_ in trace)


def decision_text(event):
    kind,end,at = event
    return kind if not at else f"{kind}@{end-T}/{at-T}"


def first(cases, runs):
    yield ["case","d","trace","decision","read_H1_M15_M5_M1","poll"]
    for (name,d,age,expected,_), (trace,clocks) in zip(cases,runs):
        event,_ = decisions(d,age,expected=="pair",trace)
        yield [name,d,sequence(trace),decision_text(event),
               " ".join("/".join(str(x-T) for x in c[2:6]) for c in clocks),
               "".join(str(c[-1]) for c in clocks)]


if __name__=="__main__":
    cases = list(fixtures())
    csv.writer(sys.stdout,lineterminator="\n").writerows(first(cases,current(cases)))
