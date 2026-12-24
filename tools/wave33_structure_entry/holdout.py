"""Prepare and start the frozen two-arm Wave33 comparison on 2026 H1. No background analysis."""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import time
import uuid

from batch import BASE, EA, ROOT, SYMBOLS, copy_verified, journal_proof, load, long_path, plain, read, save, sha
from retry import COMMON, finalize, hidden, now, take_lock


REFERENCE = BASE / "20261204_005628_UTC_3c7cca59"
OUTPUT = ROOT / "reports/optimization/wave33_structure_entry_holdout"
MARKET = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/2FA8A7E69CED7DC259B1AD86A247F675/bases/Bybit-Live"
DATES = (date(2026, 1, 1), date(2026, 7, 1), date(2026, 7, 3))


def market_files(start, end):
    for year in range(start.year - 3, end.year + 1):
        yield f"history/XAUUSD+/{year}.hcc"
    month = (start.replace(day=1) - timedelta(days=1)).replace(day=1)
    while month < end:
        yield f"ticks/XAUUSD+/{month:%Y%m}.tkc"
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def normalized(path):
    return "\n".join(read(path).splitlines()) + "\n"


def record(state):
    save(OUTPUT / state["batch"] / "status.json", state)
    save(OUTPUT / "latest.json", {"batch": state["batch"], "status": state["status"]})


def prepare(args):
    if (args.start, args.cutoff, args.end) != DATES:
        raise ValueError("Dates differ from the prespecified 2026 H1 window")
    zipped = args.market_source.resolve()
    if zipped.name.lower() != "bybit-live":
        raise ValueError("Expected a Bybit-Live broker archive")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    handle = take_lock(OUTPUT)
    if handle is None:
        raise RuntimeError("Another holdout preparation is active")
    with handle:
        if (OUTPUT / "latest.json").exists():
            previous = load(OUTPUT / "latest.json")
            print(plain(OUTPUT / previous["batch"]))
            return
        reference = load(REFERENCE / "status.json")
        historical, = [j for j in reference["jobs"] if j["id"] == "year2025"]
        old, = [s for s in historical["shards"] if s["arms"] == [0, 1] and s["status"] == "COMPLETED"]
        seed = Path(old["runtime"])
        prior = long_path(old["output"])
        profile_key = f"MQL5/Profiles/Tester/{old['tag']}.set"
        if sha(prior / "inputs.set") != old["hashes"][profile_key] or sha(Path(old["ini"])) != old["hashes"][Path(old["ini"]).name]:
            raise ValueError("Original fixed settings changed")
        public = normalized(prior / "tester_public.ini")
        original = normalized(Path(old["ini"]))
        if not original.endswith(public) or not public.startswith("[Experts]\n"):
            raise ValueError("Private/public tester INI mismatch")
        private = original[:-len(public)]
        values = dict(row.split("=", 1) for row in normalized(prior / "inputs.set").splitlines() if row)
        if values["InpResearchArm"] != "0||0||1||1||Y" or [k for k,v in values.items() if v.endswith("||Y")] != ["InpResearchArm"]:
            raise ValueError("Source is not the frozen 0,1 two-pass preset")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        token = uuid.uuid4().hex[:8]
        batch = f"{stamp}_UTC_{token}"
        tag = f"w33ho_{stamp}_{token[:4]}"
        runtime = Path("D:/CodexMT5Wave33Holdout") / batch
        folder = OUTPUT / batch / "year2026h1"
        folder.mkdir(parents=True)
        runtime.mkdir(parents=True)
        hashes, data = {}, {}
        for rel, digest in old["hashes"].items():
            if rel not in ("terminal64.exe", "metatester64.exe", f"MQL5/Experts/{EA}.ex5") and "/symbols/" not in rel:
                continue
            choices = [seed / rel]
            if "/symbols/" in rel:
                choices = [SYMBOLS / Path(rel).name, *choices, zipped / "symbols" / Path(rel).name]
            if rel.endswith(".ex5"):
                choices.append(REFERENCE / "frozen/mql/Experts" / (EA + ".ex5"))
            copy_verified(choices, runtime / rel, digest)
            hashes[rel] = digest
        for rel in market_files(args.start, args.end):
            src = zipped / rel
            if not src.is_file() or src.stat().st_size == 0:
                raise ValueError(f"Missing history coverage: {rel}")
            try:
                digest = sha(src)
            except PermissionError:
                if args.history_cache is None or not rel.endswith(".hcc"):
                    raise
                cache = args.history_cache.resolve()
                if cache.name.lower() != "bybit-live":
                    raise ValueError("Expected a Bybit-Live history cache")
                src = cache / rel
                digest = sha(src)
            name = "bases/Bybit-Live/" + rel
            copy_verified([src], runtime / name, digest)
            hashes[name] = digest
            data[name] = {"source": str(src), "size": src.stat().st_size, "sha256": digest}
        for name in ("accounts.dat", "servers.dat"):
            src = seed / "config" / name
            copy_verified([src], runtime / "config" / name, sha(src))
        cutoff = args.cutoff.strftime("%Y.%m.%d 00:00:00")
        if values['InpEntryCutoff'] != historical['entry_cutoff'] or values['InpRunTag'] != old['tag']:
            raise ValueError("Reference preset identity mismatch")
        values.update(InpRunTag=tag, InpEntryCutoff=cutoff)
        profile = runtime / "MQL5/Profiles/Tester" / (tag + ".set")
        profile.parent.mkdir(parents=True)
        profile.write_text("".join(f"{k}={v}\n" for k,v in values.items()), encoding="ascii")
        shutil.copyfile(profile, folder / "inputs.set")
        port = 43800
        start, end = (x.strftime("%Y.%m.%d") for x in (args.start, args.end))
        edits = {f"FromDate={old['start']}": f"FromDate={start}", f"ToDate={old['end']}": f"ToDate={end}",
                 f"Port={old['port']}": f"Port={port}", f"Report={old['tag']}.xml": f"Report={tag}.xml",
                 f"ExpertParameters={old['tag']}.set": f"ExpertParameters={tag}.set"}
        lines = public.splitlines()
        if not all(lines.count(k) == 1 for k in edits):
            raise ValueError("Unexpected reference tester settings")
        public = "".join(edits.get(line, line) + "\n" for line in lines)
        ini = runtime / (tag + ".ini")
        ini.write_text(private + public, encoding="ascii")
        (runtime / "config/common.ini").write_text(private + public.split("[Tester]")[0], encoding="ascii")
        (folder / "tester_public.ini").write_text(public, encoding="ascii")
        for f in (ini, profile):
            hashes[f.relative_to(runtime).as_posix()] = sha(f)
        job = dict(id="year2026h1", status="PREPARED", arms=[0,1], expected_passes=2, start=start, end=end,
                   entry_cutoff=cutoff, runtime=str(runtime), output=plain(folder), ini=str(ini), tag=tag, port=port,
                   hashes=hashes, reference_preset_sha256=old["hashes"][profile_key])
        frozen = {}
        for name in ("holdout.py", "batch.py", "retry.py"):
            src = ROOT / "tools/wave33_structure_entry" / name
            frozen[name] = sha(src)
            copy_verified([src], folder.parent / "frozen" / name, frozen[name])
        save(folder / "market_manifest.json", data)
        record(dict(batch=batch, status="PREPARED", output=plain(folder.parent), reference=plain(REFERENCE),
                    jobs=[job], expected_passes=2, prepared_at=now(), frozen_tools_sha256=frozen))
        print(plain(folder.parent))


def observed_start(job):
    journal = journal_proof(job)
    if journal:
        return {"tester_journal": journal}
    # Tester and agent journals may buffer until shutdown. These files only exist after EA OnInit.
    found = {}
    for cfg in COMMON.glob(job["tag"] + "_*_config.csv"):
        try:
            with cfg.open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream, delimiter=";")
                values = {r[0]: r[1] for r in rows if len(r) >= 2}
            arm = int(values.get("research_arm", "-1"))
            if (arm in job["arms"] and cfg.name == values.get("resolved_run_tag", "") + "_config.csv" and
                [values.get(k) for k in ("entry_cutoff", "upper_tf", "lower_tf", "tester_orders")] ==
                [job["entry_cutoff"], "PERIOD_M5", "PERIOD_M1", "true"]):
                found[str(arm)] = str(cfg)
        except (OSError, ValueError):
            continue
    if sorted(found) == ["0", "1"]:
        return {"native_arm_config": found}
    return None


def launch(state, job):
    runtime = Path(job["runtime"])
    if state["status"] == "PREPARED":
        for rel, digest in job["hashes"].items():
            if sha(runtime / rel) != digest:
                raise ValueError(f"Prepared input changed: {rel}")
        for port in range(job['port'], job['port'] + min(128, os.cpu_count() or 8)):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", port))
        if (runtime / "Tester/cache").exists() or list(COMMON.glob(job['tag'] + "_*_config.csv")):
            raise RuntimeError("Fresh run identity already has native output")
        proc = hidden([str(runtime / "terminal64.exe"), "/portable", "/config:" + job["ini"]], runtime)
        job.update(process_id=proc.pid, status="STARTING", started_at=now())
        state["status"] = "STARTING"
        record(state)
    if state["status"] == "STARTING":
        until = time.monotonic() + 45
        while time.monotonic() < until:
            proof = observed_start(job)
            if proof:
                job.update(status="OPTIMIZATION_STARTED", proof=proof, confirmed_at=now())
                state["status"] = "LAUNCHED_AWAIT_USER_RESUME"
                record(state)
                return
            time.sleep(0.5)
        raise RuntimeError("Process started; native proof is not yet available. Re-run launch to recheck the same PID.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "launch", "collect", "status"))
    for name, value in zip(("start", "cutoff", "end"), DATES):
        parser.add_argument("--" + name, type=date.fromisoformat, default=value)
    parser.add_argument("--market-source", type=Path, default=MARKET)
    parser.add_argument("--history-cache", type=Path, help="Same-broker history cache for locked HCC files")
    parser.add_argument("--batch")
    args = parser.parse_args()
    if args.action == "prepare":
        return prepare(args)
    folder = OUTPUT / (args.batch or load(OUTPUT / "latest.json")["batch"])
    handle = take_lock(folder)
    if handle is None:
        raise RuntimeError("Another launch or collection is already active")
    with handle:
        state = load(folder / "status.json")
        job, = state["jobs"]
        if args.action == "launch":
            launch(state, job)
        elif args.action == "collect" and state["status"] not in ("XML_COLLECTED", "ANALYSIS_COMPLETE"):
            finalize(job, job)
            state["status"] = "XML_COLLECTED"
            record(state)
        print(json.dumps(dict(batch=state["batch"], status=state["status"], tag=job["tag"],
                              process_id=job.get("process_id"), proof=job.get("proof"))))


if __name__ == "__main__":
    main()
