"""Fixed synthetic packets. The scope placeholder is always BLOCKED."""
from copy import deepcopy
from scope18 import (CASE, BOX, MATERIAL, WINDOW, HERE, digest, file_hash, document,
                     manifest, load, require, PERIOD, WHEN as AS_OF)

WINDOW_START, WINDOW_END = PERIOD


def example():
    return [dict(slot=k, status="BLOCKED" if k=="scope_ref" else "REVIEWED",
                 basis="ref-"+k, experiment=CASE, environment=BOX, window=list(WINDOW),
                 data=deepcopy(v), sha=digest(v)) for k,v in MATERIAL.items()]


def cases():
    yield "consistent", example(), "MANUAL_ONLY", []
    for name,slot,action,value,outcome,reasons in (
        ("absent","network_denied","drop",None,"UNKNOWN","missing"),
        ("unknown","isolated_machine","status","UNKNOWN","UNKNOWN","unknown"),
        ("duplicate","input_identity","double",None,"CONFLICT","duplicate"),
        ("blank","no_secrets","basis","  ","UNKNOWN","blank"),
        ("unsupported","no_secrets","basis","ref-unbound","CONFLICT","reference"),
        ("bad_hash","network_denied","sha","0"*64,"CONFLICT","hash"),
        ("earlier","history_closed","data.period",["2000-12-31T23:59:59Z",WINDOW_END],"CONFLICT","content period"),
        ("later","history_closed","data.period",[WINDOW_START,"2001-01-03T00:00:01Z"],"CONFLICT","content period"),
        ("bars_as_ticks","input_identity","data.source","toy-generated-bars","CONFLICT","content provenance"),
        ("cost","symbol_costs","data.fee_units",8,"CONFLICT","content costs"),
        ("build","build_verified","data.agent","toy-b2","CONFLICT","build content"),
        ("expired","exclusive_agent","window",[WINDOW[0],AS_OF],"CONFLICT","expired"),
        ("future","exclusive_agent","window",["2001-01-08T12:00:01Z",WINDOW[1]],"CONFLICT","future"),
        ("other_case","history_closed","experiment","fiction-19","CONFLICT","experiment"),
        ("other_box","network_denied","environment","fiction-box-Y","CONFLICT","environment"),
        ("foreign_scope_ref","scope_ref","data.binding","fiction-19","CONFLICT","content scope"),
        ("missing_material","exclusive_agent","remove_data",None,"UNKNOWN","no_material"),
        ("rehashed_input","input_identity","data.sample",[1,3,3],"CONFLICT","content"),
    ):
        packet=example()
        item=next(row for row in packet if row["slot"]==slot)
        if action=="drop":
            packet.remove(item)
        elif action=="double":
            packet.append(deepcopy(item))
        elif action=="remove_data":
            del item["data"]
        elif action.startswith("data."):
            item["data"][action[5:]]=value
            item["sha"]=digest(item["data"])
        else:
            item[action]=value
        yield name,packet,outcome,reasons.split()
    mixed=example()
    index={r["slot"]:r for r in mixed}
    index["symbol_costs"]["data"]["swap_units"]=0
    index["input_identity"]["data"]["source"]="toy-generated-bars"
    index["input_identity"]["sha"]=digest(index["input_identity"]["data"])
    index["exclusive_agent"]["window"][1]=AS_OF
    index["network_denied"]["environment"]="fiction-box-Z"
    index["no_secrets"]["status"]="UNKNOWN"
    yield "compound",mixed,"CONFLICT","content costs environment expired hash provenance unknown".split()


def seal():
    require(load("manifest.json")==manifest(),"pre-registration drift")
    values=[dict(name=n,sha=digest(packet),expected=expected,reasons=sorted(why))
            for n,packet,expected,why in cases()]
    require(len(values)==len({x["name"] for x in values})==len({x["sha"] for x in values}),"repeated case")
    return dict(source=file_hash(HERE/"fixtures.py"),baseline=digest(manifest()),cases=values)


if __name__=="__main__":
    locked=seal()
    document("cases.json",locked)
    print("Frozen packets",len(locked["cases"]))
