"""Static checks for GPU workloads. Kubernetes treats nvidia.com/gpu as an extended resource: it must be
a whole number, it is set under limits, and a request, if present, must equal the limit."""
import re

import yaml

GPU = "nvidia.com/gpu"
POD_PATHS = {
    "Pod": ("spec",),
    "Deployment": ("spec", "template", "spec"),
    "StatefulSet": ("spec", "template", "spec"),
    "DaemonSet": ("spec", "template", "spec"),
    "Job": ("spec", "template", "spec"),
    "CronJob": ("spec", "jobTemplate", "spec", "template", "spec"),
}
ERROR, WARN = "error", "warn"


def _dig(obj, path):
    for p in path:
        obj = (obj or {}).get(p)
    return obj or {}


def _quantity(v):
    return str(v) if v is not None else None


def lint_doc(doc, source="manifest"):
    """Return findings for one Kubernetes object: (rule, severity, where, message, fix)."""
    kind = doc.get("kind")
    if kind not in POD_PATHS:
        return []
    name = (doc.get("metadata") or {}).get("name", "?")
    where = f"{kind}/{name}"
    pod = _dig(doc, POD_PATHS[kind])
    out = []
    gpu_any = False
    for c in pod.get("containers", []) + pod.get("initContainers", []):
        cname = f"{where}:{c.get('name', '?')}"
        res = c.get("resources") or {}
        lim, req = res.get("limits") or {}, res.get("requests") or {}
        gl, gr = _quantity(lim.get(GPU)), _quantity(req.get(GPU))
        if gl or gr:
            gpu_any = True
            for q in (gl, gr):
                if q is not None and not re.fullmatch(r"[0-9]+", q):
                    out.append(("N001", ERROR, cname, f"{GPU} is {q}: GPUs are whole numbers", "Use an integer, or a sharing mechanism such as MIG or time-slicing."))
            if gl is None:
                out.append(("N002", ERROR, cname, f"{GPU} is requested but not set under limits", f"Set limits.{GPU}. Extended resources are scheduled from limits."))
            elif gr is not None and gr != gl:
                out.append(("N002", ERROR, cname, f"{GPU} request {gr} differs from limit {gl}", "Extended resources cannot be overcommitted: make them equal or drop the request."))
        image = str(c.get("image", ""))
        tag = image.rsplit("/", 1)[-1]
        if "@sha256:" not in image and (":" not in tag or tag.endswith(":latest")):
            out.append(("N003", WARN, cname, f"image {image} is untagged or :latest", "Pin a version tag or a digest so a rollout means the same bits everywhere."))
        if "memory" not in lim:
            out.append(("N004", WARN, cname, "no memory limit", "Set limits.memory so one process cannot take the node."))
        sc = {**(pod.get("securityContext") or {}), **(c.get("securityContext") or {})}
        if not sc.get("runAsNonRoot"):
            out.append(("N007", WARN, cname, "runAsNonRoot is not set", "securityContext: runAsNonRoot: true unless the image needs root."))
    tolerates = any(t.get("key") == GPU for t in pod.get("tolerations") or [])
    if gpu_any and not (pod.get("nodeSelector") or _dig(pod, ("affinity", "nodeAffinity"))):
        out.append(("N005", WARN, where, "GPU pod has no nodeSelector or nodeAffinity", "Target the GPU pool (and a GPU product label if you mix models) so it cannot land on the wrong hardware."))
    if tolerates and not gpu_any:
        out.append(("N006", WARN, where, "tolerates the GPU taint but requests no GPU", "A CPU workload on GPU nodes strands expensive capacity. Drop the toleration."))
    return out


def lint_text(text, source="manifest"):
    out = []
    for doc in yaml.safe_load_all(text):
        if isinstance(doc, dict):
            out.extend((source,) + f for f in lint_doc(doc, source))
    return out
