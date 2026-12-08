"""Check a Prometheus rules file that watches GPUs through the DCGM exporter."""
import re

import yaml

DCGM = {
    "DCGM_FI_DEV_GPU_UTIL", "DCGM_FI_DEV_FB_USED", "DCGM_FI_DEV_FB_FREE", "DCGM_FI_DEV_GPU_TEMP",
    "DCGM_FI_DEV_POWER_USAGE", "DCGM_FI_DEV_XID_ERRORS", "DCGM_FI_DEV_MEM_COPY_UTIL",
}
SEVERITIES = {"page", "ticket", "info"}


def check(text):
    """Return a list of problems. Empty means the file is well formed for this fleet's conventions."""
    problems = []
    doc = yaml.safe_load(text) or {}
    groups = doc.get("groups")
    if not groups:
        return ["no groups"]
    for g in groups:
        for r in g.get("rules", []):
            name = r.get("alert") or r.get("record") or "?"
            expr = str(r.get("expr", ""))
            if expr.count("(") != expr.count(")") or expr.count("[") != expr.count("]"):
                problems.append(f"{name}: unbalanced brackets in expr")
            used = set(re.findall(r"DCGM_[A-Z_]+", expr))
            if not used:
                problems.append(f"{name}: expr uses no DCGM metric")
            for m in sorted(used - DCGM):
                problems.append(f"{name}: unknown DCGM metric {m}")
            if "alert" in r:
                if "for" not in r:
                    problems.append(f"{name}: no 'for' duration, a single sample would fire it")
                if (r.get("labels") or {}).get("severity") not in SEVERITIES:
                    problems.append(f"{name}: labels.severity must be one of {sorted(SEVERITIES)}")
                a = r.get("annotations") or {}
                if not a.get("summary") or not a.get("runbook"):
                    problems.append(f"{name}: annotations need summary and runbook")
    return problems
