"""Idle GPU spend from utilisation data: columns node,gpus,hours,util_avg,price_per_gpu_hour (util 0 to 1)."""
import csv
import math


def load(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = []
        for r in csv.DictReader(f):
            rows.append({"node": r["node"], "gpus": int(r["gpus"]), "hours": float(r["hours"]),
                         "util": float(r["util_avg"]), "price": float(r["price_per_gpu_hour"])})
    return rows


def report(rows, target_util=0.7):
    """Per node: spend, spend that bought idle time, and what the same work costs at target utilisation."""
    out = []
    for r in rows:
        if not 0 <= r["util"] <= 1:
            raise ValueError(f"{r['node']}: util_avg must be between 0 and 1")
        gpu_hours = r["gpus"] * r["hours"]
        spend = gpu_hours * r["price"]
        busy = gpu_hours * r["util"]
        needed_gpus = math.ceil(busy / (r["hours"] * target_util)) if busy else 0
        at_target = needed_gpus * r["hours"] * r["price"]
        out.append({"node": r["node"], "spend": spend, "idle": spend * (1 - r["util"]), "util": r["util"],
                    "gpus": r["gpus"], "needed_gpus": needed_gpus, "saving": max(0.0, spend - at_target)})
    total = {k: sum(o[k] for o in out) for k in ("spend", "idle", "saving")}
    return out, total
