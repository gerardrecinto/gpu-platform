# gpu-platform

**Live site: [https://gerardrecinto.github.io/gpu-platform/](https://gerardrecinto.github.io/gpu-platform/)**

Keep GPU workloads on Kubernetes correct and cheap. `gpuctl` lints manifests for the mistakes that waste GPUs or fail scheduling, finds idle GPU spend from utilisation data, and checks the Prometheus alert rules that watch GPUs through the DCGM exporter. Python 3, needs PyYAML.

```
pip install pyyaml
python3 -m gpuctl lint examples/manifests        # exits 1 on errors
python3 -m gpuctl cost examples/utilization.csv --target 0.7
python3 -m gpuctl alerts alerts/gpu.rules.yml
```

```
error N002 examples/manifests/bad.yaml Deployment/trainer:train: nvidia.com/gpu request 2 differs from limit 1
total spend 52272, idle 20838 (40%), saving at 70% utilisation 8280
```

## Lint rules

| Rule | Severity | What it catches |
|---|---|---|
| N001 | error | GPU count that is not a whole number |
| N002 | error | GPU set under `requests` only, or request different from limit. GPUs are extended resources: set under `limits`, never overcommitted |
| N003 | warn | Image untagged or `:latest` |
| N004 | warn | No memory limit |
| N005 | warn | GPU pod with no `nodeSelector` or `nodeAffinity` |
| N006 | warn | Tolerates the GPU taint but requests no GPU: a CPU job stranding GPU capacity |
| N007 | warn | `runAsNonRoot` not set |

It reads Pod, Deployment, StatefulSet, DaemonSet, Job and CronJob, from files or directories.

## Cost

Input is one row per node: `node,gpus,hours,util_avg,price_per_gpu_hour`. The report gives spend, the share spent on idle time, and the saving if the same work ran at the target utilisation on fewer GPUs. The example data and prices are invented.

## Alerts

`alerts/gpu.rules.yml` has temperature, XID error, allocated-but-idle and memory-nearly-full alerts on DCGM exporter metrics. `gpuctl alerts` checks every rule has a `for` duration, a severity from page, ticket or info, a summary and a runbook link, known DCGM metric names, and balanced brackets.

## Decisions

- **Errors for what Kubernetes rejects or silently mis-schedules, warnings for the rest.** A request that differs from its limit fails admission. A missing `nodeSelector` only risks the wrong hardware. `--strict` makes warnings fail too.
- **Idle cost is utilisation-weighted spend, saving is consolidation at a target.** Idle is a fact from the data. Saving depends on whether the work can pack onto fewer GPUs, so it is an estimate. A 70% target leaves room for bursts and costs some headroom.
- **Every alert needs a `for` and a runbook.** A single DCGM sample can spike. An alert nobody knows how to act on trains people to ignore it.
- **Static checks only.** Linting cannot see node taints or live utilisation. Pair it with the cost report and alerts.

## Verified

`python3 -m pytest tests` (20 tests): each lint rule with passing and failing cases, image forms, every workload kind, exit codes, cost math, bad input, and the alert checker on good and bad files. CI runs them.

Not verified: `promtool` was not available, so the PromQL is checked for structure and metric names, not parsed. Nothing has run on a real GPU cluster.

Contributing: see [CONTRIBUTING.md](CONTRIBUTING.md). Good first issues are labelled.

MIT licensed.
