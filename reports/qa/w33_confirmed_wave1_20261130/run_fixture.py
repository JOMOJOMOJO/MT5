"""Execute the MQL tracker and its MQL fixtures via a syntax-only .NET Framework host."""
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
INCLUDE = HERE.parents[2] / "mql/Include/Wave33Visual"


def adapt(name):
    """Preserve control flow, arithmetic, fixture inputs and assertions from the two MQH files."""
    path = INCLUDE / name
    data = path.read_bytes()
    print(f"{name} sha256={hashlib.sha256(data).hexdigest()}", flush=True)
    code = re.sub(r"^#.*$", "", data.decode("utf-8-sig"), flags=re.MULTILINE)
    code = re.sub(r"\bconst\s+", "", code)
    code = code.replace(") const", ")")
    code = code.replace("private:", "").replace("public:", "")
    for method in ("CWave33StructuralBreak", "Reset", "Update", "Price", "Begin", "Bar", "Search", "Shape"):
        code = re.sub(rf"^(   )((?:(?:bool|double|void) )?{method}\()", r"\1public \2", code, flags=re.MULTILINE)
    code = code.replace("(void)", "()").replace("datetime", "long")
    if name.endswith("Tests.mqh"):
        code = code.replace("   W33Pivot level,origin;", "   public W33Pivot level,origin;")
        code = code.replace("void W33StructuralBreakTestCheck", "class Tests : Runtime {\nstatic void W33StructuralBreakTestCheck")
        code = code.replace("int W33RunStructuralBreakTests()", "public static int Main()")
        code += "\n}\n"
    code = code.replace("class CWave33StructuralBreak\n", "class CWave33StructuralBreak : Runtime\n")
    code = code.replace("class CWave33StructuralBreakFixture\n", "class CWave33StructuralBreakFixture : Runtime\n")
    code = re.sub(r"MqlRates &(\w+)\[\]", r"MqlRates[] \1", code)
    code = re.sub(r"MqlRates (\w+)\[\];", r"MqlRates[] \1 = new MqlRates[0];", code)
    code = code.replace("MqlRates &bar", "MqlRates bar")
    code = re.sub(r"W33Pivot &(h1|h2|l1|l2)\b", r"W33Pivot \1", code)
    code = re.sub(r"(int|W33Pivot) &(\w+)", r"ref \1 \2", code)
    code = re.sub(r"Pivot\((m_(?:older|newer)(?:High|Low)),", r"Pivot(ref \1,", code)
    code = code.replace("m_bars,level,origin)", "m_bars,ref level,ref origin)")
    code = code.replace(",checks,failures)", ",ref checks,ref failures)")
    code = re.sub(r"ArraySize\((\w+)\)", r"\1.Length", code)
    code = code.replace("ArrayResize(m_bars,", "Array.Resize(ref m_bars,")
    code = code.replace("ZeroMemory(p)", "p=new W33Pivot()").replace("ZeroMemory(b)", "b=new MqlRates()")
    code = re.sub(r"(CWave33StructuralBreak(?:Fixture)?) (\w+);", r"\1 \2 = new \1();", code)
    return re.sub(r"^ +};$", "   }", code, flags=re.MULTILINE)


def main():
    source = """
using System;
class Runtime {
    public const int PERIOD_M5 = 5;
    public static void Print(params object[] values) { Console.WriteLine(string.Concat(values)); }
}
struct MqlRates { public long time; public double open, high, low, close; }
struct W33Pivot { public int tf; public long time, known_at; public double price; public bool is_high; }
""" + adapt("Wave1StructuralBreak.mqh") + adapt("Wave1StructuralBreakTests.mqh")
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    with tempfile.TemporaryDirectory() as folder:
        host = Path(folder) / "fixture.cs"
        binary = host.with_suffix(".exe")
        host.write_text(source, encoding="utf-8")
        subprocess.run([csc, "/nologo", "/warn:4", "/warnaserror+", "/out:" + str(binary), host], check=True)
        subprocess.run([binary], check=True)


if __name__ == "__main__":
    main()
