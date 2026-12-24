"""Re-run the fixed 2x2 comparison as four sequential, two-pass native optimizations."""
import argparse
import csv
from datetime import datetime, timezone
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET

from batch import BASE, EA, copy_verified, journal_proof, load, long_path, plain, read, record, sha


ORIGINAL = "20261202_000658_UTC_f65a5783"
NAMES = ("W33_OLD_W1_ALLOW_SIMPLE", "W33_OLD_W1_FOUR_PIVOTS",
         "W33_STRUCTURAL_W1_ALLOW_SIMPLE", "W33_STRUCTURAL_W1_FOUR_PIVOTS")
FILES = ("config", "cost_contract", "events", "raw_deals", "h1_breakout_wait", "upper_bars", "lower_bars")
COMMON = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"
ERROR = re.compile(r"not enough memory|out of memory|memory allocation (?:error|failed)|array out of range|critical runtime error", re.I)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def prepare():
    latest = load(BASE / "latest.json")
    if latest.get("retry_of") == ORIGINAL:
        print(plain(BASE / latest["batch"]))
        return
    if latest["batch"] != ORIGINAL:
        raise RuntimeError("Unexpected latest batch; supply the intended reference before scheduling a retry")
    old = load(BASE / ORIGINAL / "status.json")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    token = uuid.uuid4().hex[:8]
    batch = f"{stamp}_UTC_{token}"
    out = BASE / batch
    out.mkdir(parents=True)
    runtime_base = Path("D:/CodexMT5Wave33StructureEntry") / batch
    jobs = []
    frozen = dict(old["frozen_sha256"])
    for name, digest in frozen.items():
        copy_verified([BASE / ORIGINAL / "frozen" / name], out / "frozen" / name, digest)
    rel = "tools/wave33_structure_entry/retry.py"
    frozen[rel] = sha(Path(__file__))
    copy_verified([Path(__file__)], out / "frozen" / rel, frozen[rel])
    for prior in sorted(old["jobs"], key=lambda item: item["id"]):
        window = prior["id"]
        seed = Path(prior["runtime"])
        code = {"year2024h2": "24", "year2025": "25"}[window]
        folder = out / window
        archives, tags, shards = [], [], []
        old_output = long_path(prior["output"])
        prior_ini = Path(prior["ini"])
        if sha(prior_ini) != prior["hashes"][prior_ini.name]:
            raise ValueError("Original startup INI hash changed")
        old_set = old_output / "inputs.set"
        ini_text = "\n".join(read(prior_ini).splitlines()) + "\n"
        public_text = "\n".join(read(old_output / "tester_public.ini").splitlines()) + "\n"
        if not ini_text.endswith(public_text):
            raise ValueError("Public and private reference INI differ")
        settings = dict(x.split("=", 1) for x in read(old_set).splitlines() if x)
        if sha(old_set) != prior["hashes"]["MQL5/Profiles/Tester/" + prior["tag"] + ".set"]:
            raise ValueError("Reference SET mismatch")
        if settings["InpResearchArm"] != "0||0||1||3||Y":
            raise ValueError("Original preset is not 4-way full enumeration")
        for start in (0, 2):
            pair = f"arms{start}{start+1}"
            port = 42300 + 100 * (len(jobs) * 2 + start // 2)
            tag = f"w33sr_{stamp[2:8]}_{stamp[-6:]}_{token[:4]}_{code}{start}"
            runtime = runtime_base / window / pair
            target = folder / pair
            target.mkdir(parents=True)
            hashes = {}
            for name, digest in prior["hashes"].items():
                if name.endswith((".ini", ".set")):
                    continue
                candidates = []
                source = prior["reference_sources"].get(name)
                if source:
                    candidates.append(Path(source))
                if name.endswith(EA + ".ex5"):
                    candidates.append(out / "frozen/mql/Experts" / (EA + ".ex5"))
                candidates.append(seed / name)
                copy_verified(candidates, runtime / name, digest)
                hashes[name] = digest
            for name in ("accounts.dat", "servers.dat"):
                src = seed / "config" / name
                copy_verified([src], runtime / "config" / name, sha(src))
            conf = dict(settings, InpRunTag=tag, InpResearchArm=f"{start}||{start}||1||{start+1}||Y")
            profile = runtime / "MQL5/Profiles/Tester" / (tag + ".set")
            profile.parent.mkdir(parents=True)
            profile.write_text("".join(f"{k}={v}\n" for k,v in conf.items()), encoding="ascii")
            shutil.copyfile(profile, target / "inputs.set")
            public = public_text.replace(prior["tag"], tag)
            public, count = re.subn(r"(?m)^Port=\d+$", f"Port={port}", public)
            if count != 1:
                raise ValueError("Port not found")
            ini = runtime / (tag + ".ini")
            private = ini_text[:-len(public_text)]
            ini.write_text(private + public, encoding="ascii")
            (runtime / "config/common.ini").write_text(private + public.split("[Tester]")[0], encoding="ascii")
            (target / "tester_public.ini").write_text(public, encoding="ascii")
            for f in (ini, profile):
                hashes[f.relative_to(runtime).as_posix()] = sha(f)
            archives.append(f"{window}/{pair}/{tag}.xml")
            tags.append(tag)
            shards.append(dict(arms=[start, start+1], status="PREPARED", tag=tag, runtime=str(runtime),
                               output=plain(target), ini=str(ini), start=prior["start"], end=prior["end"],
                               port=port, expected_passes=2, hashes=hashes))
        jobs.append(dict(id=window, start=prior["start"], end=prior["end"], entry_cutoff=prior["entry_cutoff"],
                         expected_passes=4, output=plain(folder), xml_parts=archives, source_tags=tags, shards=shards))
    state = dict(batch=batch, output=plain(out), status="PREPARED", retry_of=ORIGINAL, expected_passes=8,
                 old_runtimes=[x["runtime"] for x in old["jobs"]], jobs=jobs,
                 optimized_input="InpResearchArm", arms=old["arms"], frozen_sha256=frozen,
                 schedule="One portable terminal and one two-pass enumeration at a time")
    record(state)
    print(plain(out))


def paths_in_use():
    # Limit matching to native images by full path. A recycled PID or an interactive MT5 is unrelated.
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
        "Get-Process -Name terminal64,metatester64 -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
        capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return {Path(x.strip()).parent for x in result.stdout.decode(errors="replace").splitlines() if x.strip()}


def hidden(args, cwd):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    return subprocess.Popen(args, cwd=cwd, startupinfo=startup, creationflags=subprocess.DETACHED_PROCESS,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def take_lock(folder):
    handle = (folder / "worker.lock").open("a+b")
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle


def locked(folder):
    handle = take_lock(folder)
    if handle is None:
        return True
    handle.close()
    return False


def archive(src, target):
    digest = sha(src)
    if not target.exists():
        copy_verified([src], target, digest)
    elif sha(target) != digest:
        raise ValueError(f"Frozen output differs: {target}")
    return digest


def finalize(job, shard):
    runtime = Path(shard["runtime"])
    reports = list((runtime / "Tester/logs").glob("*.log"))
    if not any(re.search(r"optimization finished, total passes 2\b", read(p)) for p in reports):
        raise RuntimeError(f"{shard['tag']}: missing successful two-pass native journal")
    for journal in reports + list((runtime / "Tester").glob("Agent-*/logs/*.log")):
        with journal.open(encoding="utf-16", errors="replace") as stream:
            for line in stream:
                if ERROR.search(line):
                    raise RuntimeError(f"{journal}: {line[:250].strip()}")
    native = runtime / (shard["tag"] + ".xml")
    ns = {"s": "urn:schemas-microsoft-com:office:spreadsheet"}
    rows = [[c.text for c in r.findall("s:Cell/s:Data", ns)] for r in ET.parse(native).findall(".//s:Row", ns)]
    col = rows[0].index("InpResearchArm")
    number = lambda x: NAMES.index(x) if x in NAMES else int(x)
    if sorted(number(x[col]) for x in rows[1:]) != shard["arms"]:
        raise RuntimeError(f"{native}: incomplete native passes")
    hashes = {}
    folder = long_path(job["output"])
    output = long_path(shard["output"])
    hashes[native.name] = archive(native, output / native.name)
    configs = list(COMMON.glob(shard["tag"] + "_*_config.csv"))
    recorded = []
    for cfg in configs:
        with cfg.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, delimiter=";")
            next(rows)
            values = {k: v for k,v,*_ in rows}
        arm = number(values["research_arm"])
        recorded.append(arm)
        prefix = cfg.name.removesuffix("_config.csv")
        if arm not in shard["arms"] or values["resolved_run_tag"] != prefix:
            raise RuntimeError("Unexpected arm or tag")
        dest = folder / f"arm{arm}/source"
        for suffix in FILES:
            name = f"{prefix}_{suffix}.csv"
            hashes[(dest / name).relative_to(folder).as_posix()] = archive(COMMON / name, dest / name)
    if sorted(recorded) != shard["arms"]:
        raise RuntimeError(f"{shard['tag']}: incomplete Common Files config set")
    shard.update(status="COMPLETED", finished_at=now(), hashes_output=hashes)


def run_worker(batch):
    folder = BASE / batch
    handle = take_lock(folder)
    if not handle:
        return
    state = load(folder / "status.json")
    shard = None
    try:
        if state["status"] in ("XML_COLLECTED", "ANALYSIS_COMPLETE", "FAILED"):
            return
        state.update(status="WAITING_FOR_PRIOR_TERMINALS", worker_pid=os.getpid(), worker_started_at=now())
        record(state)
        old = {Path(p) for p in state["old_runtimes"]}
        while old & paths_in_use():
            time.sleep(3)
        for job in state["jobs"]:
            for shard in job["shards"]:
                if shard["status"] == "COMPLETED":
                    continue
                runtime = Path(shard["runtime"])
                if shard["status"] == "PREPARED":
                    for name, digest in shard["hashes"].items():
                        if sha(runtime / name) != digest:
                            raise ValueError(f"Changed frozen input: {name}")
                    proc = hidden([str(runtime / "terminal64.exe"), "/portable", "/config:" + shard["ini"]], runtime)
                    shard.update(status="STARTING", process_id=proc.pid, started_at=now())
                    state.update(status="RUNNING_SERIAL", active_tag=shard["tag"])
                    record(state)
                while runtime in paths_in_use():
                    if shard["status"] == "STARTING":
                        journal = journal_proof(shard)
                        if journal:
                            shard.update(status="OPTIMIZATION_STARTED", tester_journal=journal)
                            record(state)
                    time.sleep(2)
                finalize(job, shard)
                record(state)
        state.update(status="XML_COLLECTED", finished_at=now(), active_tag=None)
        record(state)
    except Exception as error:
        if shard:
            shard["status"] = "FAILED"
        state.update(status="FAILED", failure=str(error), failed_at=now())
        record(state)
        raise
    finally:
        handle.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "launch", "resume", "status", "worker"])
    parser.add_argument("--batch")
    args = parser.parse_args()
    if args.action == "prepare":
        return prepare()
    batch = args.batch or load(BASE / "latest.json")["batch"]
    folder = BASE / batch
    state = load(folder / "status.json")
    if state.get("retry_of") != ORIGINAL:
        raise ValueError("First prepare the isolated serial retry")
    if args.action == "worker":
        return run_worker(batch)
    if args.action in ("launch", "resume") and state["status"] not in ("XML_COLLECTED", "ANALYSIS_COMPLETE", "FAILED"):
        if not locked(folder):
            hidden([sys.executable, str(Path(__file__).resolve()), "worker", "--batch", batch], Path.cwd())
            until = time.monotonic() + 10
            while not locked(folder) and time.monotonic() < until:
                time.sleep(0.1)
            if not locked(folder):
                raise RuntimeError("Background worker failed to acquire its run lock")
    state = load(folder / "status.json")
    print(json.dumps(dict(batch=batch, status=state["status"], worker_active=locked(folder),
                          active=state.get("active_tag"), failure=state.get("failure"),
                          shards=[(s["tag"], s["status"]) for job in state["jobs"] for s in job["shards"]])))


if __name__ == "__main__":
    main()
