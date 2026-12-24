"""Cross-check completed original 2025 passes against the fixed retry's bars and contract."""
import csv
import hashlib
import json
import os
from pathlib import Path
from xml.etree import ElementTree

here = Path(__file__).resolve().parent
if os.name == "nt":
    here = Path("\\\\?\\" + str(here))
retry = here.parent
original = retry.parent / json.loads((retry / "status.json").read_text())["retry_of"]
job = next(j for j in json.loads((original / "status.json").read_text())["jobs"] if j["id"] == "year2025")
common = Path(os.environ["APPDATA"]) / "MetaQuotes/Terminal/Common/Files"
reference = retry / "year2025/arm2/source"


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def config(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return {k: v for k, v, *_ in csv.reader(stream, delimiter=";")}


def rows(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


xml = Path(job["runtime"]) / (job["tag"] + ".xml")
ns = "{urn:schemas-microsoft-com:office:spreadsheet}"
sheet = [[v.text for v in row.findall(ns + "Cell/" + ns + "Data")] for row in ElementTree.parse(xml).findall(".//" + ns + "Row")]
native = {int(row["InpResearchArm"]): row for row in [dict(zip(sheet[0], cells)) for cells in sheet[1:]]}
ref_cfg = config(next(reference.glob("*_config.csv")))
hashes = {name: sha(next(reference.glob("*_" + name + ".csv"))) for name in ("upper_bars", "lower_bars")}
out = {"window": "year2025", "xml_sha256": sha(xml), "retry_reference_arm": 2, "complete": [], "incomplete": []}
for src in sorted(common.glob(job["tag"] + "_*_config.csv")):
    cfg = config(src)
    prefix = src.name.removesuffix("config.csv")
    costs = rows(common / (prefix + "cost_contract.csv"))
    if costs[-1]["phase"] != "END":
        out["incomplete"].append(src.name)
        continue
    arm = int(cfg["research_arm"])
    deals = rows(common / (prefix + "raw_deals.csv"))
    net = sum(sum(float(d[k]) for k in ("profit", "commission", "swap", "fee")) for d in deals)
    n = int(native[arm]["Trades"])
    assert len(deals) == 2 * n and abs(net - float(native[arm]["Profit"])) < 0.011
    out["complete"].append(dict(arm=arm, tag=cfg["resolved_run_tag"], trades=n, net_usd=round(net, 2),
        cost_stable=all(row["status"] == "MATCH" for row in costs),
        same_cost_payload=cfg["cost_contract_initial_payload"] == ref_cfg["cost_contract_initial_payload"],
        same_bars={name: sha(common / (prefix + name + ".csv")) == value for name, value in hashes.items()}))
assert sorted(r["arm"] for r in out["complete"]) == list(range(4))
(here / "parallel_2025_check.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
for r in out["complete"]:
    print(r["arm"], r["net_usd"], r["cost_stable"], r["same_cost_payload"], r["same_bars"])
