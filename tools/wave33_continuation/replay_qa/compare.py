"""Independent projections of the stored ledger. No data from here goes into Lane."""
from collections import defaultdict
from controls import evidence, epoch, check

KINDS = set("""WAVE1_EXTENSION_STARTED WAVE1_EXTENSION_TRACKING WAVE1_PROVISIONAL
WAVE1_PEAK_CONFIRMED WAVE1_EXTENDED_CONFIRMED WAVE1_EXTENSION_LOCKED WAVE2_EXTREME
FIB_TOUCH FIB_TOO_DEEP FIB_CLOSE_TOO_DEEP LOWER_STRUCTURE_CONFIRMED LOWER_STRUCTURE_LOST
LOWER_STRUCTURE_REJECTED INITIAL_MOVE_PROGRESS PIVOT_TRIGGER SIGNAL INVALIDATE""".split())


def unpack(r):
    k=r["event_type"]
    def t(field):
        return epoch(r[field])
    def p(field):
        return float(r[field])
    def pair(stem):
        return t(stem+"_time"),p(stem+"_price")
    if k in ("WAVE1_EXTENSION_STARTED","WAVE1_PROVISIONAL","WAVE1_EXTENSION_TRACKING"):
        return pair("wave1_provisional")
    if k in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED"):
        return *pair("wave1_peak"),t("wave1_peak_known_at")
    if k=="WAVE1_EXTENSION_LOCKED":
        return t("wave1_extension_lock_bar_time"),r["wave1_extension_lock_reason"]
    if k=="WAVE2_EXTREME":
        return *pair("wave2_extreme"),t("wave2_extreme_known_at")
    if k=="FIB_TOUCH":
        return t("fib_touch_at"),t("fib_touch_known_at")
    if k=="FIB_TOO_DEEP":
        return pair("wave2_extreme")
    if k=="FIB_CLOSE_TOO_DEEP":
        return t("fib_close_bar_time"),t("fib_close_at"),p("fib_close_price")
    if k=="LOWER_STRUCTURE_CONFIRMED":
        return (r["lower_recognition"],t("lower_structure_known_at"),p("trigger_line_price"),
                *map(int,r["lower_pivot_times"].split("|")),*map(float,r["lower_pivot_prices"].split("|")))
    if k=="LOWER_STRUCTURE_REJECTED":
        return tuple(map(int,r["lower_pivot_times"].split("|")))
    if k in ("LOWER_STRUCTURE_LOST","INVALIDATE"):
        return (r["reason"],)
    if k=="INITIAL_MOVE_PROGRESS":
        return t("first_progress_bar_time"),t("first_progress_close_at"),t("first_progress_known_at"),p("first_progress_price")
    if k=="PIVOT_TRIGGER":
        return t("pivot_trigger_at"),t("pivot_trigger_known_at"),p("pivot_trigger_price")
    if k=="SIGNAL":
        return (t("trigger_bar_time"),t("signal_at"),t("signal_known_at"),r["lower_recognition"],
                p("trigger_line_price"),t("trigger_known_at"),*pair("wave1_peak"),*pair("wave2_extreme"))
    raise ValueError(k)


def reference(selected):
    ids={r["sid"]:r["key"] for r in selected}
    logs=defaultdict(list)
    for n,r in evidence(ids,KINDS):
        key=ids[r["setup_id"]]
        if logs[key] and logs[key][-1][1][1] in ("SIGNAL","INVALIDATE"):
            continue
        try:
            value=(epoch(r["event_at"]),r["event_type"],int(r["wave1_revision"]),unpack(r))
        except (KeyError,ValueError) as error:
            raise ValueError((key,n,r["event_type"],str(error))) from error
        logs[key].append((n,value))
    check(set(logs)==set(ids.values()),"missing references")
    return logs


def canon(event):
    if not event:
        return ""
    return "|".join(f"{x:.10f}" if isinstance(x,float) else str(x)
                    for x in (*event[:3],*event[3]))
