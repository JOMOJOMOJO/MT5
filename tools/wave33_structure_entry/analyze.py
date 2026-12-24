"""Account two completed four-arm native MT5 runs. This command never starts MT5."""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("wave33_native", ROOT / "tools/wave33_visual/analyze_h1_wait_native.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
NAMES = ("W33_OLD_W1_ALLOW_SIMPLE", "W33_OLD_W1_FOUR_PIVOTS",
         "W33_STRUCTURAL_W1_ALLOW_SIMPLE", "W33_STRUCTURAL_W1_FOUR_PIVOTS")
WINDOWS = {"year2024h2", "year2025"}
CONTRASTS = ((0, 1), (0, 2), (1, 3), (2, 3), (0, 3))
FILES = ("config", "cost_contract", "events", "raw_deals", "h1_breakout_wait", "upper_bars", "lower_bars")
POSITION_COLS = ["setup_id", "direction", "wave1_start_at", "wave1_start_price", "entry_at",
                 "entry_msc", "entry_price", "net_cash", "net_r", "risk_price", "wave1_peak_price",
                 "request_tp", "initial_sl", "exit_msc", "position_id", "risk_money", "hold_hours"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def path(value):
    result = Path(value).resolve()
    return Path("\\\\?\\" + str(result)) if os.name == "nt" and not str(result).startswith("\\\\?\\") else result


def digest(file):
    with file.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def archive(source, target):
    signature = digest(source)
    if source != target and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".copying")
        shutil.copyfile(source, temp)
        require(digest(temp) == signature, f"Input changed during copy: {source}")
        temp.replace(target)
    require(digest(target) == signature, f"Archive differs from source: {source}")
    return signature


def arm(value):
    if value in NAMES:
        return NAMES.index(value)
    result = int(value)
    require(result in range(4), f"Unexpected arm {value}")
    return result


def xml_rows(report):
    ns = {"s": "urn:schemas-microsoft-com:office:spreadsheet"}
    data = [[cell.text or "" for cell in row.findall("s:Cell/s:Data", ns)]
            for row in ET.parse(report).findall(".//s:Table/s:Row", ns)]
    records = [dict(zip(data[0], row, strict=True)) for row in data[1:]]
    native = {arm(row["InpResearchArm"]): row for row in records}
    require(records and len(records) == len(native), f"Empty report or duplicate research arms: {report}")
    return native


def read_config(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        header, *lines = csv.reader(stream, delimiter=";")
    result = {k: ";".join(v) for k, *v in lines}
    require(header == ["parameter", "value"] and len(lines) == len(result), f"Malformed config: {file}")
    return result


def position_metrics(folder, tag, native, cfg):
    reader.source = lambda _arm, suffix: folder / f"{tag}_{suffix}.csv"
    reader.native_html = lambda _arm: {"Total Net Profit:": native["Profit"]}
    contract = pd.read_csv(reader.source(None, "cost_contract"), sep=";")
    require(contract.phase.iloc[0] == "INIT" and contract.phase.iloc[-1] == "END", f"Incomplete run: {tag}")
    require(contract.fingerprint.iloc[0] == cfg["cost_contract_initial_fingerprint"] and
            contract.payload.iloc[0] == cfg["cost_contract_initial_payload"], f"Initial cost record mismatch: {tag}")
    count = int(native["Trades"])
    if count:
        positions, events, _, _, metrics, _, _ = reader.extract(tag)
    else:
        require(pd.read_csv(reader.source(None, "raw_deals"), sep=";").empty, f"Unexpected deals: {tag}")
        events = reader.read_events(tag)
        require(not events.event_type.isin(["FILL", "EXIT"]).any(), f"Unexpected fills: {tag}")
        positions = pd.DataFrame(columns=POSITION_COLS)
        metrics = reader.stats(positions)
    require(len(positions) == count and abs(metrics["net_cash"] - float(native["Profit"])) < 0.011,
            f"Native XML and position accounting disagree: {tag}")
    require(not count or positions.entry_msc.lt(int(cfg["entry_cutoff_msc"])).all(), f"Post-cutoff entry: {tag}")
    positions = positions[POSITION_COLS].copy()
    sign = positions.direction.map({"LONG": 1, "SHORT": -1})
    require(sign.notna().all() and positions.risk_price.gt(0).all(), f"Invalid direction or risk: {tag}")
    positions["apex_room_r"] = sign * (positions.wave1_peak_price - positions.entry_price) / positions.risk_price
    positions["planned_tp_r"] = sign * (positions.request_tp - positions.entry_price) / positions.risk_price
    summary = {k: metrics[k] for k in ("n", "wins", "losses", "flat", "net_cash", "net_r", "mean_r", "win_rate", "max_loss_streak")}
    summary.update(equity_dd_pct=float(native["Equity DD %"]), median_apex_room_r=positions.apex_room_r.median(),
                   median_planned_tp_r=positions.planned_tp_r.median(), censored_setups=int(events.event_type.eq("TEST_END").sum()),
                   cost_initial=contract.fingerprint.iloc[0], observed_cost_stable=bool(contract.status.eq("MATCH").all()))
    return positions, summary


def compare(positions, old, new):
    """Use direction, initial pivot time and price. Repeated keys on both sides are ambiguous."""
    a, b = positions[old], positions[new]
    key = ["direction", "wave1_start_at", "wave1_start_price"]
    groups = [{k: list(g.itertuples()) for k, g in side.groupby(key)} for side in (a, b)]
    rows = []
    def add(k, category, left, right):
        row = dict(zip(key, k))
        row.update(before=old, after=new, category=category)
        for prefix, p in (("old", left), ("new", right)):
            for col in ("setup_id", "entry_at", "entry_price", "net_cash", "net_r", "apex_room_r", "planned_tp_r"):
                row[f"{prefix}_{col}"] = getattr(p, col) if p is not None else None
        row["delta_cash"] = (right.net_cash if right else 0) - (left.net_cash if left else 0)
        row["delta_r"] = (right.net_r if right else 0) - (left.net_r if left else 0)
        row["entry_shift_minutes"] = (right.entry_msc - left.entry_msc) / 60000 if left and right else None
        rows.append(row)
    for k in sorted(groups[0].keys() | groups[1].keys()):
        left, right = (g.get(k, []) for g in groups)
        if len(left) == len(right) == 1:
            x, y = left[0], right[0]
            same = x.entry_msc == y.entry_msc and x.entry_price == y.entry_price
            add(k, "same_fill" if same else "changed_fill", x, y)
        else:
            for x in left:
                add(k, "ambiguous_old" if right else "old_only", x, None)
            for y in right:
                add(k, "ambiguous_new" if left else "new_only", None, y)
    require(abs(sum(r["delta_cash"] for r in rows) - (b.net_cash.sum() - a.net_cash.sum())) < 0.011, "Cash attribution")
    require(abs(sum(r["delta_r"] for r in rows) - (b.net_r.sum() - a.net_r.sum())) < 1e-7, "R attribution")
    return rows


def process(batch, job, common):
    label = job["id"]
    folder = batch / label
    native, manifest = read_native(batch, folder, job)
    tags = job.get("source_tags") or [job["tag"]]
    configs = {}
    for tag in tags:
        for p in folder.glob(f"arm*/source/{tag}_*_config.csv"):
            configs[p.name] = p
        for p in common.glob(tag + "_*_config.csv"):
            configs[p.name] = p
    require(len(configs) == 4, f"{label}: expected 4 distinct config files, got {len(configs)}")
    summaries, positions, fixed_configs = {}, {}, []
    for file in configs.values():
        cfg = read_config(file)
        index = arm(cfg["research_arm"])
        prefix = file.name.removesuffix("_config.csv")
        part = folder / f"arm{index}/source"
        expected_mode = "W33_NORMALIZED_COUNTERTREND" if index % 2 else "W33_NORMALIZED_OR_SIMPLE"
        require(index not in summaries and cfg["research_arm_name"] == NAMES[index] and
                cfg["lower_recognition_mode"] == expected_mode and
                cfg["structural_wave1"].lower() in (("1", "true") if index >= 2 else ("0", "false")),
                f"Unexpected effective policy: {prefix}")
        require(prefix == cfg["resolved_run_tag"] and cfg["symbol"] == "XAUUSD+" and
                cfg["upper_tf"] == "PERIOD_M5" and cfg["lower_tf"] == "PERIOD_M1", f"Unexpected context: {prefix}")
        for suffix in FILES:
            name = f"{prefix}_{suffix}.csv"
            manifest[(part / name).relative_to(folder).as_posix()] = archive(file.parent / name, part / name)
        positions[index], summaries[index] = position_metrics(part, prefix, native[index], cfg)
        fixed_configs.append(cfg)
    invariant_exceptions = {"research_arm", "research_arm_name", "structural_wave1", "upper_wave1_break_rule",
                            "lower_recognition_mode", "resolved_run_tag", "input_hash", "lower_recognition_requested"}
    cost_fields = {"cost_contract_initial_payload", "cost_contract_initial_fingerprint"}
    varying = {key for c in fixed_configs for key in c if key not in cost_fields and
               len({p.get(key) for p in fixed_configs}) > 1}
    require(not varying - invariant_exceptions, f"{label}: additional config differences: {varying - invariant_exceptions}")
    for suffix in ("upper_bars", "lower_bars"):
        hashes = {h for name, h in manifest.items() if name.endswith("_" + suffix + ".csv")}
        require(len(hashes) == 1, f"{label}: different {suffix}")
    pd.concat([p.assign(arm=k) for k, p in positions.items()], ignore_index=True).to_csv(folder / "positions.csv", index=False)
    pairs = []
    for old, new in CONTRASTS:
        a, b = summaries[old], summaries[new]
        comparable = a["observed_cost_stable"] and b["observed_cost_stable"] and a["cost_initial"] == b["cost_initial"]
        for row in compare(positions, old, new):
            row["same_observed_costs"] = comparable
            pairs.append(row)
    pd.DataFrame(pairs).to_csv(folder / "matched_positions.csv", index=False)
    (folder / "source_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return [dict(period=label, arm=k, name=NAMES[k], **s) for k, s in sorted(summaries.items())]


def read_native(batch, folder, job):
    if "xml_parts" in job:
        reports = []
        for i, item in enumerate(job["xml_parts"]):
            raw = Path(item)
            search = [path(raw)] if raw.is_absolute() else [batch / raw, folder / raw]
            found = next((p for p in search if p.is_file()), None)
            target = folder / "native_parts" / f"{i}_{raw.name}"
            source = found if found is not None else target
            reports.append((source, target))
    else:
        target = folder / (job["tag"] + ".xml")
        source = target if target.is_file() else path(job["runtime"]) / target.name
        reports = [(source, target)]
    native, manifest = {}, {}
    for source, target in reports:
        rows = xml_rows(source)
        require(not (native.keys() & rows.keys()), f"{source}: duplicate arm across reports")
        native.update(rows)
        manifest[target.relative_to(folder).as_posix()] = archive(source, target)
    require(set(native) == set(range(4)), f"{folder.name}: expected arms 0..3; found {sorted(native)}")
    return native, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=path)
    parser.add_argument("--common", type=path, default=path(Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"))
    args = parser.parse_args()
    jobs = json.loads((args.run / "status.json").read_text(encoding="utf-8-sig"))["jobs"]
    require(len(jobs) == 2 and {j["id"] for j in jobs} == WINDOWS, "Expected both fixed windows")
    all_metrics = [m for job in jobs for m in process(args.run, job, args.common)]
    summary = pd.DataFrame(all_metrics)
    summary["comparable_costs"] = (summary.observed_cost_stable &
                                   summary.groupby("period").cost_initial.transform("nunique").eq(1))
    out = args.run / "analysis"
    out.mkdir(exist_ok=True)
    summary.to_csv(out / "metrics.csv", index=False)
    print(summary.to_string(index=False))
    print("These windows were previously inspected. Recheck any selected fixed condition on an unused period.")


if __name__ == "__main__":
    main()
