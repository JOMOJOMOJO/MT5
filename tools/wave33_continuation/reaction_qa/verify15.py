"""Read-only aggregate check by default. --private also requires the approved frozen archives."""
import argparse
import csv
from collections import Counter
from io import StringIO
import subprocess
import sys

import scope15
from scope15 import OUT, LOCAL, HERE, SHADOW, TOTAL, read, check, digest


def confirm(folder, name, rows, fields=None):
    path = folder/(name+".csv")
    if folder == LOCAL and not path.exists():
        from controls import output
        output(folder, name, rows, fields)
        return
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields or list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    check(path.read_text(encoding="utf8") == buf.getvalue(), "drift "+name)


def inventory():
    for folder in (HERE, OUT):
        paths = sorted(folder.glob("*.py" if folder == HERE else "*.csv"))
        for p in paths:
            if p.name != "verification_manifest.csv":
                yield dict(name=p.name, sha=digest(p.read_text(encoding="utf8")))


def report():
    check(list(inventory()) == read(OUT/"verification_manifest.csv"), "release drift")
    v, = read(OUT/"verification.csv")
    c, = read(OUT/"cuts.csv")
    seal, = read(OUT/"seal.csv")
    counts = read(OUT/"counts.csv")
    check(v["n"] == c["n"] == seal["n"] == "1846" and v["events"] == "51099", "scope")
    check(v["failed"] == c["diff"] == seal["issues"] == "0" and v["late"] == "2", "QA")
    check(c["cuts"] == c["mutated"] == "7124", "prefix")
    totals = {(r["group"],r["stratum"]):int(r["n"]) for r in counts}
    expected = dict(TOTAL, all=1846, primary=1628, filters=218,
                    floor=674, sl_pad=14, ask=25, close=160, plan=5)
    check(len(totals)==len(counts) and {g:n for (g,s),n in totals.items() if s=="total"}==expected,"groups")
    for key in ("floor","sl_pad","ask","close","plan"):
        check(int(v[key])==expected[key],"rung")
    parts = Counter()
    for r in read(OUT/"constraints.csv"):
        key = r["group"],r["stratum"]
        parts[key] += int(r["n"])
        check(int(r["base"]) == totals[key], "stratum")
    check(parts == totals, "constraints")
    bins = Counter()
    for r in read(OUT/"geometry.csv"):
        bins[r["group"],r["point"]] += int(r["n"])
    check(bins == {(g,p):n for g,n in expected.items() for p in
                   ("initial","end_pure","end_pad","close_floor")}, "geometry")
    cross = read(OUT/"crosscheck.csv")
    check({r["group"]:int(r["n"]) for r in cross} == expected, "crosscheck")
    f, = [r for r in counts if r["group"]=="floor" and r["stratum"]=="total"]
    verdict = "PASS" if 2*int(f["prior_or_alt"])>int(f["n"]) else "FAIL"
    print("Aggregate integrity PASS. R15-L", verdict, f["prior_or_alt"], "/", f["n"],
          "Adoption BLOCK. Aggregate checks do not verify private observations.")


def stage(name):
    sys.path.insert(0, str(HERE))
    scope15.write = confirm
    if name == "freeze":
        import population
        population.freeze()
    elif name == "predict":
        import project
        if not (LOCAL/"projection.jsonl").exists():
            project.predict()
        project.inputs()
        project.sealed()
    elif name == "cuts":
        import cuts15
        cuts15.cuts()
    elif name == "compare":
        import assess
        assess.verify()
    elif name == "results":
        import classify15
        import audit15
        classify15.main()
        audit15.main()
    else:
        raise ValueError(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--private",action="store_true")
    parser.add_argument("--stage",choices=("freeze","predict","cuts","compare","results"))
    args = parser.parse_args()
    report()
    if args.stage:
        stage(args.stage)
    elif args.private:
        LOCAL.mkdir(exist_ok=True)
        for script in ([HERE/"test15.py"],[SHADOW/"verify_shadow.py","--stage","predict"],
                       [SHADOW.parent/"added_qa/reproduce.py","--reuse-cuts"]):
            subprocess.run([sys.executable,"-B",*script],check=True)
        for s in ("freeze","predict","cuts","compare","results"):
            subprocess.run([sys.executable,"-B",__file__,"--stage",s],check=True)
        print("Private comparison PASS")
