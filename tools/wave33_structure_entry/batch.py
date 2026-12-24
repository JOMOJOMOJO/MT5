"""Prepare two isolated portable MT5 windows, launch until start is proven, or collect XML after completion."""
import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


def long_path(path):
    path = str(path)
    return Path("\\\\?\\" + path) if os.name == "nt" and not path.startswith("\\\\?\\") else Path(path)


ROOT = long_path(Path(__file__).resolve().parents[2])
BASE = ROOT / "reports/optimization/wave33_structure_entry_2024h2_2025"
REFERENCE = ROOT / "reports/optimization/wave33_nested_entry_2024h2_2025/20261127_153459_UTC_122ad8f5"
SYMBOLS = Path("D:/CodexMT5Wave33H1Wait/20261029_050414_UTC_c2978fbf/off/bases/Bybit-Live/symbols")
EA = "Wave33StructureEntryComparison"


def plain(path):
    return str(path).removeprefix("\\\\?\\")


def read(path):
    data = path.read_bytes()
    return data.decode("utf-16") if data.startswith((b"\xff\xfe", b"\xfe\xff")) else data.decode("utf-8-sig")


def load(path):
    return json.loads(read(path))


def save(path, state):
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def record(state):
    save(BASE / state["batch"] / "status.json", state)
    save(BASE / "latest.json", state)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_verified(sources, dest, digest):
    for src in sources:
        if src.is_file() and sha(src) == digest:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            if sha(dest) == digest:
                return plain(src)
            raise OSError(f"Copy hash mismatch: {dest}")
    raise ValueError(f"No matching reference file for {dest.name} ({digest})")


def prepare():
    if (BASE / "latest.json").exists():
        previous = load(BASE / "latest.json")
        if previous["status"] not in ("XML_COLLECTED", "ANALYSIS_COMPLETE"):
            print(f"Existing batch {previous['batch']}: {previous['status']}")
            return
    nested = load(REFERENCE / "status.json")
    protected = load(long_path(nested["previous_off_reference"]) / "status.json")
    source = ROOT / f"mql/Experts/{EA}.mq5"
    binary = source.with_suffix(".ex5")
    compile_log = ROOT / "reports/qa/w33_structure_entry_20261202/compile.log"
    if not re.search(r"Result:\s+0 errors,\s+0 warnings", read(compile_log)):
        raise RuntimeError("A clean MetaEditor build is required")
    if binary.stat().st_mtime_ns < max(source.stat().st_mtime_ns, (source.parent / "Wave33Current.mq5").stat().st_mtime_ns):
        raise RuntimeError("Compile the up-to-date comparison EA first.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    token = uuid.uuid4().hex[:8]
    batch = f"{stamp}_UTC_{token}"
    out = BASE / batch
    out.mkdir(parents=True)
    runtime_root = Path("D:/CodexMT5Wave33StructureEntry") / batch
    runtime_root.mkdir(parents=True)
    deployment = {}
    for path in [binary, source, source.parent / "Wave33Current.mq5", compile_log, long_path(Path(__file__).resolve())]:
        rel = path.relative_to(ROOT).as_posix()
        deployment[rel] = sha(path)
        copy_verified([path], out / "frozen" / rel, deployment[rel])
    jobs = []
    for old in nested["jobs"]:
        window = old["id"]
        ancestor, = [a for a in protected["jobs"] if a["id"] == window]
        seed, fallback = Path(old["runtime"]), Path(ancestor["runtime"])
        runtime, job_out = runtime_root / window, out / window
        job_out.mkdir()
        digests, sources = {}, {}
        for name in ("terminal64.exe", "metatester64.exe"):
            digests[name] = ancestor["artifact_sha256"][name]
            sources[name] = copy_verified([seed / name, fallback / name], runtime / name, digests[name])
        for name, digest in old["cache_sha256"].items():
            digests[name] = digest
            sources[name] = copy_verified([seed / name, fallback / name], runtime / name, digest)
        for name, digest in old["symbols_sha256"].items():
            rel = "bases/Bybit-Live/symbols/" + name
            digests[rel] = digest
            sources[rel] = copy_verified([SYMBOLS / name, seed / rel, fallback / rel], runtime / rel, digest)
        for name in ("accounts.dat", "servers.dat"):
            rel = "config/" + name
            copy_verified([seed / rel], runtime / rel, sha(seed / rel))
        login = re.search(r"(?m)^Login=(\d+)\s*$", read(seed / "config/common.ini")).group(1)
        if not re.search(r"(?m)^Server=Bybit-Live\s*$", read(seed / "config/common.ini")):
            raise ValueError("Unexpected server")
        private = f"[Common]\nLogin={login}\nServer=Bybit-Live\nProxyEnable=0\nCertInstall=0\nKeepPrivate=0\nNewsEnable=0\n"
        code = {"year2024h2": "24", "year2025": "25"}[window]
        port = {"24": 41800, "25": 41600}[code]
        tag = f"w33se_{stamp}_{token[:4]}_{code}"
        profile = runtime / "MQL5/Profiles/Tester" / f"{tag}.set"
        baseline = REFERENCE / window / "inputs.set"
        baseline_digest = next(v for k,v in old["files_sha256"].items() if k.endswith(".set"))
        if sha(baseline) != baseline_digest:
            raise ValueError("Reference SET changed")
        inputs = dict(line.split("=", 1) for line in read(baseline).splitlines() if line and not line.startswith(";"))
        if inputs.pop("InpLowerRecognition") != "2" or inputs.pop("InpWaitForNestedM1") != "false||false||0||true||Y":
            raise ValueError("Unexpected archived recognition inputs")
        inputs.update(InpRunTag=tag, InpResearchArm="0||0||1||3||Y")
        if inputs["InpEntryCutoff"] != old["entry_cutoff"] or [k for k,v in inputs.items() if v.endswith("||Y")] != ["InpResearchArm"]:
            raise ValueError("Unexpected parameter search")
        profile.parent.mkdir(parents=True)
        profile.write_text("".join(f"{k}={v}\n" for k,v in inputs.items()), encoding="ascii")
        shutil.copyfile(profile, job_out / "inputs.set")
        original = read(REFERENCE / window / "tester_public.ini")
        public = "\n".join(original.splitlines()) + "\n"
        for k, val in dict(Expert=EA + ".ex5", ExpertParameters=profile.name, Port=str(port), Report=tag + ".xml").items():
            public, count = re.subn(r"(?m)^" + k + r"=[^\r\n]*", lambda m: f"{k}={val}", public)
            if count != 1:
                raise ValueError(f"Unexpected tester configuration: {k}")
        for expected in ("Optimization=1", "Symbol=XAUUSD+", "Period=M1", "Model=4", "AllowLiveTrading=0",
                         "UseLocal=1", "UseCloud=0", "UseRemote=0", "ShutdownTerminal=1"):
            if expected not in public.splitlines():
                raise ValueError(expected)
        ini = runtime / (tag + ".ini")
        ini.write_text(private + public, encoding="ascii")
        (runtime / "config/common.ini").write_text(private + public.split("[Tester]")[0], encoding="ascii")
        (job_out / "tester_public.ini").write_text(public, encoding="ascii")
        ex5 = runtime / f"MQL5/Experts/{EA}.ex5"
        copy_verified([binary], ex5, sha(binary))
        for path in [ex5, profile, ini]:
            digests[path.relative_to(runtime).as_posix()] = sha(path)
        jobs.append(dict(id=window, start=old["start"], end=old["end"], entry_cutoff=old["entry_cutoff"],
                         output=plain(job_out), runtime=str(runtime), ini=str(ini), tag=tag, port=port,
                         expected_passes=4, status="PREPARED", hashes=digests, reference_sources=sources))
    state = dict(batch=batch, output=plain(out), status="PREPARED", jobs=jobs, expected_passes=8,
                 prior=plain(REFERENCE), frozen_sha256=deployment,
                 arms=["old_simple", "old_four", "new_simple", "new_four"], optimized_input="InpResearchArm")
    record(state)
    print(plain(out))


def journal_proof(job):
    journals = list((Path(job["runtime"]) / "Tester/logs").glob("*.log"))
    for journal in sorted(journals, reverse=True):
        try:
            lines = read(journal).splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        started = any("complete optimization started" in line for line in lines)
        expected = EA + ".ex5 on XAUUSD+,M1 from " + job["start"]
        if started and any(expected in line and job["end"] in line for line in lines):
            return str(journal)
    return None


def launch(state):
    lock = BASE / state["batch"] / "launch.lock"
    with lock.open("x") as handle:
        handle.write(str(os.getpid()))
    try:
        state = load(BASE / state["batch"] / "status.json")
        for job in state["jobs"]:
            if job["status"] == "PREPARED":
                runtime = Path(job["runtime"])
                for name, digest in job["hashes"].items():
                    if sha(runtime / name) != digest:
                        raise ValueError(f"Prepared file changed: {name}")
                for port in range(job["port"], job["port"] + min(128, os.cpu_count() or 8)):
                    with socket.socket() as sock:
                        sock.bind(("127.0.0.1", port))
                startup = subprocess.STARTUPINFO()
                startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startup.wShowWindow = subprocess.SW_HIDE
                process = subprocess.Popen([str(runtime / "terminal64.exe"), "/portable", "/config:" + job["ini"]],
                    cwd=runtime, startupinfo=startup, creationflags=subprocess.DETACHED_PROCESS,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                job.update(process_id=process.pid, status="PROCESS_STARTED")
                state["status"] = "STARTING"
                record(state)
        until = time.monotonic() + 50
        while True:
            for job in state["jobs"]:
                if job["status"] == "PROCESS_STARTED":
                    path = journal_proof(job)
                    if path:
                        job.update(status="OPTIMIZATION_STARTED", tester_journal=path)
            if all(j["status"] == "OPTIMIZATION_STARTED" for j in state["jobs"]):
                state["status"] = "LAUNCHED_AWAIT_USER_RESUME"
                record(state)
                break
            if time.monotonic() >= until:
                record(state)
                raise RuntimeError("Startup not yet confirmed in both journals. Re-run launch to recheck existing processes.")
            time.sleep(0.4)
        print(json.dumps([(j["id"], j["process_id"], j["status"]) for j in state["jobs"]]))
    finally:
        lock.unlink()


def collect(state):
    ns = {"s": "urn:schemas-microsoft-com:office:spreadsheet"}
    for job in state["jobs"]:
        path = Path(job["runtime"]) / (job["tag"] + ".xml")
        rows = ET.parse(path).findall(".//s:Row", ns)
        values = [[cell.text for cell in row.findall("s:Cell/s:Data", ns)] for row in rows]
        column = values[0].index("InpResearchArm")
        names = ("W33_OLD_W1_ALLOW_SIMPLE", "W33_OLD_W1_FOUR_PIVOTS",
                 "W33_STRUCTURAL_W1_ALLOW_SIMPLE", "W33_STRUCTURAL_W1_FOUR_PIVOTS")
        identifiers = {name: str(i) for i,name in enumerate(names)}
        arms = {identifiers.get(row[column], row[column]) for row in values[1:]}
        if len(values) != 5 or arms != {"0", "1", "2", "3"}:
            raise ValueError(f"Incomplete four-arm XML: {job['id']}")
        digest = sha(path)
        dest = long_path(job["output"]) / path.name
        if dest.exists() and sha(dest) != digest:
            raise ValueError(f"Archived XML differs: {dest}")
        copy_verified([path], dest, digest)
        job.update(status="XML_COLLECTED", report_sha256=digest)
    state["status"] = "XML_COLLECTED"
    record(state)
    print("Collected all eight native XML passes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "launch", "collect"])
    action = parser.parse_args().action
    if action == "prepare":
        prepare()
    else:
        state = load(BASE / "latest.json")
        if action == "launch":
            if state["status"] not in ("PREPARED", "STARTING"):
                parser.error("Launch requires a prepared/starting batch")
            launch(state)
        else:
            collect(state)
