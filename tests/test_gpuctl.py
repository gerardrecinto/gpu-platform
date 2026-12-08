import json

import pytest

from gpuctl import alerts, cli, cost, lint


def rules(text):
    return {(f[1], f[3].split(":")[0]) for f in lint.lint_text(text)}


def pod(res, extra=""):
    return f"""
apiVersion: v1
kind: Pod
metadata: {{name: p}}
spec:
  {extra}
  containers:
    - name: c
      image: reg/x:1.0
      resources: {res}
"""


def ids(text):
    return {f[1] for f in lint.lint_text(text)}


def test_good_example_is_clean_and_bad_example_is_flagged():
    assert lint.lint_text(open("examples/manifests/good.yaml").read()) == []
    bad = ids(open("examples/manifests/bad.yaml").read())
    assert {"N002", "N003", "N004", "N005", "N006", "N007"} <= bad


def test_fractional_gpu_is_an_error():
    assert "N001" in ids(pod("{limits: {nvidia.com/gpu: '0.5', memory: 1Gi}}"))


def test_gpu_request_without_limit_is_an_error():
    assert "N002" in ids(pod("{requests: {nvidia.com/gpu: 1}}"))


def test_request_must_equal_limit():
    assert "N002" in ids(pod("{requests: {nvidia.com/gpu: 1}, limits: {nvidia.com/gpu: 2, memory: 1Gi}}"))
    assert "N002" not in ids(pod("{requests: {nvidia.com/gpu: 2}, limits: {nvidia.com/gpu: 2, memory: 1Gi}}"))


def test_limit_only_is_valid():
    assert "N002" not in ids(pod("{limits: {nvidia.com/gpu: 1, memory: 1Gi}}"))


@pytest.mark.parametrize("image,flagged", [("reg/x:latest", True), ("reg/x", True), ("reg/x:1.2", False),
                                           ("reg/x@sha256:" + "a" * 64, False), ("localhost:5000/x:1.2", False), ("localhost:5000/x", True)])
def test_image_pinning(image, flagged):
    text = pod("{limits: {memory: 1Gi}}").replace("reg/x:1.0", image)
    assert ("N003" in ids(text)) is flagged


def test_toleration_without_gpu_request_is_flagged_and_with_request_is_not():
    tol = "tolerations: [{key: nvidia.com/gpu, operator: Exists}]"
    assert "N006" in ids(pod("{limits: {memory: 1Gi}}", tol))
    assert "N006" not in ids(pod("{limits: {nvidia.com/gpu: 1, memory: 1Gi}}", tol))


def test_node_selector_or_affinity_silences_placement_warning():
    res = "{limits: {nvidia.com/gpu: 1, memory: 1Gi}}"
    assert "N005" in ids(pod(res))
    assert "N005" not in ids(pod(res, "nodeSelector: {pool: gpu}"))


def test_workload_kinds_are_all_inspected_and_other_kinds_ignored():
    cj = """
apiVersion: batch/v1
kind: CronJob
metadata: {name: nightly}
spec:
  jobTemplate:
    spec:
      template:
        spec:
          containers:
            - name: c
              image: reg/x:1
              resources: {limits: {nvidia.com/gpu: 0.5}}
"""
    assert "N001" in ids(cj)
    assert lint.lint_text("apiVersion: v1\nkind: Service\nmetadata: {name: s}\n") == []


def test_cli_exit_codes(capsys):
    assert cli.main(["lint", "examples/manifests/good.yaml"]) == 0
    assert cli.main(["lint", "examples/manifests"]) == 1
    assert cli.main(["lint", "examples/manifests/good.yaml", "--strict"]) == 0


def test_cost_math_on_example():
    rows, total = cost.report(cost.load("examples/utilization.csv"), 0.7)
    by = {r["node"]: r for r in rows}
    assert by["gpu-train-01"]["saving"] == 0          # already above target
    assert by["gpu-infer-01"]["needed_gpus"] == 2     # 4 GPUs at 31% is 1.24 busy GPUs, 2 at 70%
    assert by["gpu-infer-01"]["saving"] == pytest.approx(2 * 720 * 2.4)
    assert by["gpu-dev-01"]["needed_gpus"] == 1
    assert total["idle"] == pytest.approx(sum(r["idle"] for r in rows))
    assert total["saving"] > 0


def test_cost_rejects_bad_utilisation(tmp_path, capsys):
    p = tmp_path / "u.csv"
    p.write_text("node,gpus,hours,util_avg,price_per_gpu_hour\nn,1,10,82,3\n")
    assert cli.main(["cost", str(p)]) == 2
    assert "between 0 and 1" in capsys.readouterr().err


def test_zero_utilisation_needs_zero_gpus():
    rows, _ = cost.report([{"node": "n", "gpus": 4, "hours": 10, "util": 0.0, "price": 2.0}])
    assert rows[0]["needed_gpus"] == 0 and rows[0]["saving"] == rows[0]["spend"]


def test_shipped_alert_rules_pass():
    assert alerts.check(open("alerts/gpu.rules.yml").read()) == []


def test_alert_checker_catches_each_problem():
    bad = """
groups:
  - name: g
    rules:
      - alert: A
        expr: DCGM_FI_DEV_GPU_TEMP > 85
        labels: {severity: urgent}
      - alert: B
        expr: DCGM_FI_DEV_NOPE > 1
        for: 5m
        labels: {severity: page}
        annotations: {summary: s, runbook: r}
      - alert: C
        expr: up == 0
        for: 5m
        labels: {severity: page}
        annotations: {summary: s, runbook: r}
      - alert: D
        expr: avg_over_time(DCGM_FI_DEV_GPU_UTIL[1h] < 5
        for: 5m
        labels: {severity: page}
        annotations: {summary: s, runbook: r}
"""
    p = " | ".join(alerts.check(bad))
    for needle in ("A: no 'for'", "A: labels.severity", "A: annotations", "B: unknown DCGM metric DCGM_FI_DEV_NOPE", "C: expr uses no DCGM metric", "D: unbalanced"):
        assert needle in p, needle
    assert alerts.check("groups: []") == ["no groups"]
