"""Prefix of the staged model. No reference labels. Reset only at fully empty boundaries."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from scope import LOCAL,OUT,write,check,sealed
from phases import Dual,PHASES
from forecast import admissions,stream,line
from prefix import snapshot


def state(x):
    # Includes all Owner fields, submission flags, clock, Lane data and event histories.
    return sha256(snapshot(x)+repr((x.last_upper,x.exit_seen,x.cases,x.gates,
                                   x.rivals,x.frame)).encode()).digest()


def replay(seq,n):
    x=Dual()
    for i in range(n):
        x.consume(seq[i])
    return state(x)


def mutate(action):
    kind,b=action
    if kind=="external":
        k,t,event,args=b
        return kind,(k,t+1,event,tuple(-value for value in args))
    if kind=="bar" or kind in PHASES:
        return kind,replace(b,h=b.h+1000,l=b.l/2)
    return action


def segment(seq,expected,totals,roll):
    cuts=set()
    for i,(kind,b) in enumerate(seq):
        if kind in PHASES or kind in ("seed","external"):
            totals[kind]+=1
            cuts.update((i,i+1))
    if not cuts:
        return
    totals["segments"]+=1
    last_bar=max((i for i,a in enumerate(seq) if a[0] in ("begin","bar")),default=-1)
    last_ex=max((i for i,a in enumerate(seq) if a[0]=="external"),default=-1)
    altered=list(map(mutate,seq))
    x=Dual()
    for i in range(len(seq)+1):
        if i in cuts:
            totals["cuts"]+=1
            truth=state(x)
            roll.update(truth)
            if replay(seq[:i],i)!=truth:
                totals["cut_diff"]+=1
            if max(last_bar,last_ex)>=i:
                # Remaining stages of a started bar still refer to the already known bar.
                j=i
                while j<len(seq) and seq[j][0] in PHASES[1:]:
                    j+=1
                totals["mutated"]+=1
                totals["future_bar"]+=int(last_bar>=i)
                if replay(seq[:j]+altered[j:],i)!=truth:
                    totals["mutation_diff"]+=1
                if last_ex>=i:
                    totals["execution_both"]+=1
                    if replay(seq[:i]+[a for a in seq[i:] if a[0]!="external"],i)!=truth:
                        totals["deletion_diff"]+=1
            else:
                totals["cut_only"]+=1
        if i<len(seq):
            x.consume(seq[i])
    for k,o in x.results.items():
        check(line(x,k,o)==expected.pop(k),"segment drift "+k)


def main():
    sealed()
    expected={json.loads(s)["key"]:s for s in (LOCAL/"sealed.jsonl").read_text().splitlines()}
    totals=Counter(cut_diff=0,mutation_diff=0,deletion_diff=0)
    roll=sha256()
    seq=[]
    x=Dual()
    for a in stream(admissions(),[],Counter()):
        kind,b=a
        if kind=="bar" and not (x.slots or x.recent or x.exit_seen):
            if len(seq)>1:
                segment(seq,expected,totals,roll)
            seq=[]
            if x.results or x.i:
                x=Dual()
        if kind=="bar" and b.tf==60 and not x.slots and not x.exit_seen:
            continue
        if kind=="bar" and b.tf==60 and len(x.slots)==2:
            seq.extend((name,b) for name in PHASES)
        else:
            seq.append(a)
        x.consume(a)
    segment(seq,expected,totals,roll)
    check(not expected and totals["seed"]==4035,"coverage")
    write(OUT,"prefix",[dict(**totals,sha=roll.hexdigest())])
    print(totals)


if __name__=="__main__":
    main()
