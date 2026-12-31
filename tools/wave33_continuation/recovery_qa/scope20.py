"""Textual inputs only, including the source translator and fixed synthetic schedule."""
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
QA = ROOT / "reports/qa/w33_wataame_recovery_20"


def manifest():
    sources = [HERE / "fixtures.json", QA / "PLAN.md"]
    for sub, names in (
        ("mql/Experts", "Wave33Current.mq5 Wave33BothOneR.mq5 Wave33MaturityOneR.mq5"),
        ("mql/Include/Wave33Visual", "BarOrder.mqh OppositeConflictEngine.mqh"),
        ("tools/wave33_continuation/entry_qa", "model.py fixture.cs"),
        ("tools/wave33_continuation/confirmed_qa", "phases.py scope.py"),
        ("tools/wave33_continuation/connected_qa", "protocol.py slots.py"),
        ("tools/wave33_continuation/replay_qa", "controls.py tape.py engine.py"),
    ):
        sources.extend(ROOT / sub / name for name in names.split())
    return "".join(sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   + "  " + path.relative_to(ROOT).as_posix() + "\n" for path in sorted(sources))


if __name__ == "__main__":
    print(manifest(), end="")
