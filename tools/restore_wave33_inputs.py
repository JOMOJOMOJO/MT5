"""Restore archived Wave33 optimization CSVs to the paths expected by the analysis tools."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile


ROOT = Path(__file__).resolve().parents[1]
if os.name == "nt" and not str(ROOT).startswith("\\\\?\\"):
    ROOT = Path("\\\\?\\" + str(ROOT))
BASE = ROOT / "reports/optimization"
ARCHIVE = BASE / "wave33_archive_20261224"


def restore(item):
    name, expected = item
    target = (ROOT / name).resolve()
    if not target.is_relative_to(BASE.resolve()) or target.suffix != ".csv" or target.parent.name != "source":
        raise ValueError(name)
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise ValueError(name)
    if target.exists():
        with target.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise FileExistsError(f"Local file differs: {name}")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "input.csv"
        with gzip.open(ARCHIVE / (expected + ".csv.gz"), "rb") as src, staged.open("xb") as dest:
            for block in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(block)
                dest.write(block)
        if digest.hexdigest() != expected:
            raise ValueError(f"Archive checksum mismatch: {name}")
        os.link(staged, target)
    return 1


if __name__ == "__main__":
    files = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(3) as pool:
        restored = sum(pool.map(restore, files.items()))
    print(f"Verified {len(files)} files, restored {restored}.")
