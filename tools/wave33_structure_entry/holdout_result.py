"""Account a collected old-W1 A/B on one frozen window. Never starts a terminal."""
import argparse
import json
from pathlib import Path

import pandas as pd

from analyze import FILES, NAMES, arm, compare, digest, path, position_metrics, read_config, require, xml_rows


def select_run(batch, reference_window):
    state = json.loads((batch / "status.json").read_text(encoding="utf-8-sig"))
    jobs = state["jobs"]
    if reference_window:
        job, = [job for job in jobs if job["id"] == reference_window]
        shard, = [s for s in job["shards"] if s["arms"] == [0, 1]]
    else:
        job, = jobs
        shard = job
    require(shard["arms"] == [0, 1] and shard.get("status") == "COMPLETED",
            "Collect the completed native two-pass run before accounting.")
    return job, shard


def msc(date):
    return pd.Timestamp(date.replace(".", "-")).value // 1_000_000


def process(job, shard):
    folder = path(job["output"])
    tag = shard["tag"]
    manifest = shard["hashes_output"]
    report = path(shard["output"]) / (tag + ".xml")
    require(digest(report) == manifest[report.name], "Collected XML changed")
    native = xml_rows(report)
    require(set(native) == {0, 1}, "Expected exactly the two native arms 0 and 1")
    metrics, positions, configs, rates = {}, {}, {}, {}
    bar_hashes = {}
    for i in (0, 1):
        source = folder / f"arm{i}/source"
        config_file, = source.glob(tag + "_*_config.csv")
        prefix = config_file.name.removesuffix("_config.csv")
        cfg = configs[i] = read_config(config_file)
        require(arm(cfg["research_arm"]) == i and cfg["research_arm_name"] == NAMES[i]
                and cfg["structural_wave1"].lower() in {"0", "false"}
                and cfg["lower_recognition_mode"] == ("W33_NORMALIZED_OR_SIMPLE", "W33_NORMALIZED_COUNTERTREND")[i],
                f"Unexpected effective rules in arm {i}")
        require(cfg["resolved_run_tag"] == prefix and cfg["symbol"] == "XAUUSD+"
                and (cfg["upper_tf"], cfg["lower_tf"]) == ("PERIOD_M5", "PERIOD_M1")
                and cfg["entry_cutoff"] == job["entry_cutoff"] and int(cfg["entry_cutoff_msc"]) == msc(job["entry_cutoff"]),
                f"Wrong chart, run tag or entry cutoff in arm {i}")
        for suffix in FILES:
            p = source / f"{prefix}_{suffix}.csv"
            h = manifest[p.relative_to(folder).as_posix()]
            require(digest(p) == h, f"Collected CSV changed: {p.name}")
            if suffix in ("upper_bars", "lower_bars"):
                require(bar_hashes.setdefault(suffix, h) == h, f"Different {suffix} across arms")
        pos, summary = position_metrics(source, prefix, native[i], cfg)
        require(pos.entry_msc.ge(msc(job["start"])).all() and pos.exit_msc.lt(msc(job["end"])).all(),
                f"Unexpected position outside tester period in arm {i}")
        cost = pd.read_csv(source / f"{prefix}_cost_contract.csv", sep=";")
        end_msc = msc(cost.observed_at.iloc[-1])
        require(msc(job["entry_cutoff"]) <= end_msc <= msc(job["end"]), f"Missing exit tail in arm {i}")

        deals = pd.read_csv(source / f"{prefix}_raw_deals.csv", sep=";")
        cash_columns = ["profit", "commission", "swap", "fee"]
        require(deals[cash_columns].notna().all().all() and deals.volume.gt(0).all(), f"Incomplete deal economics in arm {i}")
        cash = deals[cash_columns].sum()
        require(abs(cash.sum() - summary["net_cash"]) < 0.011, f"Deal totals disagree in arm {i}")
        # Compare execution-side unit charges. The total commission depends on filled volume.
        rates[i] = {}
        for side, group in deals.groupby("entry"):
            rates[i][side] = {col: sorted((group[col] / group.volume).round(6).unique().tolist())
                              for col in ("commission", "fee")}
        summary.update(arm=i, arm_name=NAMES[i], **{f"deal_{c}": float(cash[c]) for c in cash_columns},
                       pf_cash_native=float(native[i]["Profit Factor"]),
                       post_cutoff_exits=int(pos.exit_msc.ge(msc(job["entry_cutoff"])).sum()),
                       end_of_test_deals=int(deals.comment.str.contains("end of test", case=False, na=False).sum())
                       if len(deals) else 0)
        metrics[i], positions[i] = summary, pos

    allowed = {"research_arm", "research_arm_name", "lower_recognition_mode", "resolved_run_tag", "input_hash"}
    different = {k for k in configs[0].keys() | configs[1].keys() if configs[0].get(k) != configs[1].get(k)}
    require(not different - allowed, f"Confounded effective settings or cost contract: {sorted(different - allowed)}")
    matches = pd.DataFrame(compare(positions, 0, 1))
    categories = []
    if not matches.empty:
        for category, group in matches.groupby("category", sort=True):
            categories.append(dict(category=category, rows=len(group), delta_cash=float(group.delta_cash.sum()),
                                   delta_r=float(group.delta_r.sum())))
    result = dict(period=job["id"], entry_start=job["start"], entry_cutoff=job["entry_cutoff"], native_end=job["end"],
                  native_arms=[0, 1], bar_sha256=bar_hashes, unit_execution_charges=rates,
                  matched_unit_charges=bool(rates[0]) and rates[0] == rates[1],
                  cost_contract_stable=all(m["observed_cost_stable"] for m in metrics.values()),
                  end_of_test_deals=sum(m["end_of_test_deals"] for m in metrics.values()),
                  delta_cash=metrics[1]["net_cash"] - metrics[0]["net_cash"],
                  delta_r=metrics[1]["net_r"] - metrics[0]["net_r"], attribution=categories)
    return pd.DataFrame(metrics.values()), pd.concat([p.assign(arm=i) for i, p in positions.items()]), matches, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=path, help="Batch directory containing status.json")
    parser.add_argument("--reference-window", help="Read-only regression check on a prior four-arm split batch")
    args = parser.parse_args()
    job, shard = select_run(args.run, args.reference_window)
    metrics, positions, matches, result = process(job, shard)
    if not args.reference_window:
        out = args.run / "analysis"
        out.mkdir(exist_ok=True)
        metrics.to_csv(out / "metrics.csv", index=False)
        positions.to_csv(out / "positions.csv", index=False)
        matches.to_csv(out / "matched_positions.csv", index=False)
        (out / "comparison.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(metrics[["arm", "n", "wins", "losses", "net_cash", "net_r", "equity_dd_pct"]].to_string(index=False))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
