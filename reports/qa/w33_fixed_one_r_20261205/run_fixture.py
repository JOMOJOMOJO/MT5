"""Execute the production room/TP arithmetic without starting an MT5 terminal."""
import csv
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
INCLUDE = ROOT / "mql/Include/Wave33Visual"
REFERENCE = ROOT / "reports/optimization/wave33_structure_entry_2024h2_2025/20261204_005628_UTC_3c7cca59"


def adapted_mql(name):
    data = (INCLUDE / name).read_bytes()
    print(f"{name}: {hashlib.sha256(data).hexdigest()}", flush=True)
    body = re.sub(r"^#.*$", "", data.decode("utf-8-sig"), flags=re.MULTILINE)
    body = re.sub(r"\bconst\s+", "", body).replace("W33Setup &s", "Setup s")
    body = re.sub(r"\b(double|string) &(\w+)", r"ref \1 \2", body)
    body = re.sub(r"^bool W33", "static bool W33", body, flags=re.MULTILINE)
    return body.replace("datetime ", "long ")


HOST = """
using System;
using System.Globalization;
class Setup {
 public int direction;
 public double entry_price, sl_price, wave1_peak_price, wave1_room_price, wave1_room_r;
 public bool wave1_peak_fixed, wave1_room_rejected;
 public long wave1_peak_known_at;
}
class Check {
 static bool MathIsValidNumber(double x) { return !double.IsInfinity(x) && !double.IsNaN(x); }
 static double NormalizeDouble(double x, int digits) { return Math.Round(x, digits, MidpointRounding.AwayFromZero); }
 static double MathAbs(double x) { return Math.Abs(x); }
 static double MathMax(double x, double y) { return Math.Max(x,y); }
 static double MathRound(double x) { return Math.Round(x, MidpointRounding.AwayFromZero); }
 static double MathFloor(double x) { return Math.Floor(x); }
 static double MathCeil(double x) { return Math.Ceiling(x); }
"""

DRIVER = """
 static void Main() {
  CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
  for (string line; (line=Console.ReadLine())!=null; ) {
   string[] f=line.Split('\t');
   var s=new Setup { direction=int.Parse(f[0]),entry_price=double.Parse(f[1]),sl_price=double.Parse(f[2]),
     wave1_peak_price=double.Parse(f[3]),wave1_peak_fixed=bool.Parse(f[4]),wave1_peak_known_at=long.Parse(f[5]) };
   double target=0; string reason="";
   if(!W33RewardTarget(s.entry_price,s.sl_price,s.direction,1.0,double.Parse(f[7]),int.Parse(f[8]),ref target))
    throw new Exception("Invalid fixture trade geometry");
   bool pass=W33CheckFixedOneRRoom(s,target,long.Parse(f[6]),ref reason);
   if(pass==s.wave1_room_rejected) throw new Exception("gate and ledger disagree");
   Console.WriteLine((pass?"pass":reason)+"\\t"+target.ToString("R"));
  }
 }
}
"""


def main():
    cases = []
    for side in (-1, 1):
        entry, sl, exact = 100, 100 - side, 100 + side
        for label, apex, fixed, known_at, expected in (
            ("one tick short", exact-side*.01, True, 10, "WAVE1_ROOM_TOO_SMALL"),
            ("equality; former cap buffer would shorten", exact, True, 10, "pass"),
            ("room beyond one R", exact+side, True, 10, "pass"),
            ("future endpoint", exact, True, 11, "WAVE1_APEX_UNAVAILABLE"),
            ("unfixed endpoint", exact, False, 10, "WAVE1_APEX_UNAVAILABLE"),
            ("missing endpoint", exact, True, 0, "WAVE1_APEX_UNAVAILABLE"),
        ):
            cases.append((f"{side} {label}", [side, entry, sl, apex, fixed, known_at, 10, .01, 2], expected, exact))
        # A fresh quote before submission must be checked again. The SL remains fixed on a fill.
        cases.append((f"{side} adverse quote", [side, entry+side*.25, sl, exact, True, 10, 10, .25, 2],
                      "WAVE1_ROOM_TOO_SMALL", exact+side*.50))
        cases.append((f"{side} weighted fill, outward tick", [side, entry+side*.0625, sl, exact+side*2, True, 10, 10, .25, 2],
                      "pass", exact+side*.25))
    cases.extend([("one decimal-price tick", [1, 2000.13, 2000.12, 2000.14, True, 10, 10, .01, 2], "pass", 2000.14),
                  ("five-digit price", [1, 150.00004, 150.00003, 150.00005, True, 10, 10, .00001, 5], "pass", 150.00005)])
    boundary_count = len(cases)
    archived = {}
    for window in ("year2024h2", "year2025"):
        with (REFERENCE / window / "positions.csv").open(encoding="utf-8-sig") as stream:
            rows = [row for row in csv.DictReader(stream) if row["arm"] == "3"]
        archived[window] = len(rows)
        for row in rows:
            side = 1 if row["direction"] == "LONG" else -1
            # Independent integer-cent oracle on these archived two-decimal XAUUSD+ fills.
            entry, stop, apex = [round(float(row[k])*100) for k in ("entry_price", "initial_sl", "wave1_peak_price")]
            target = 2*entry-stop
            expected = "pass" if side*(apex-target) >= 0 else "WAVE1_ROOM_TOO_SMALL"
            cases.append((window, [side, entry/100, stop/100, apex/100, True, 10, 10, .01, 2], expected, target/100))
    source = HOST + adapted_mql("RewardRatio.mqh") + adapted_mql("Room.mqh") + DRIVER
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    with tempfile.TemporaryDirectory() as tmp:
        cs, exe = Path(tmp)/"fixture.cs", Path(tmp)/"fixture.exe"
        cs.write_text(source, encoding="utf-8")
        subprocess.run([str(compiler), "/nologo", "/out:"+str(exe), str(cs)], check=True)
        inputs = "".join("\t".join(map(str, values)) + "\n" for _, values, _, _ in cases)
        results = subprocess.run([str(exe)], input=inputs, text=True, capture_output=True, check=True).stdout.splitlines()
    assert len(results) == len(cases)
    passes = dict.fromkeys(archived, 0)
    for (label, values, expected, target), actual in zip(cases, results):
        gate, actual_target = actual.split("\t")
        assert gate == expected and abs(float(actual_target)-target) < 1e-9, (label, values, actual, expected, target)
        if label in passes and gate == "pass":
            passes[label] += 1
    assert passes == {"year2024h2": 63, "year2025": 166}
    print(f"Boundary and fill cases passed: {boundary_count}/{boundary_count}")
    for window, total in archived.items():
        print(f"{window}: {passes[window]}/{total} eligible; TP/decision agree with integer-cent oracle on {total}/{total}")
    print("Offline arithmetic and archived-fill replay only; no MT5 execution or chart rendering.")


if __name__ == "__main__":
    main()
