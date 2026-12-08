import argparse
import glob
import os
import sys

from . import alerts, cost, lint


def cmd_lint(args):
    paths = []
    for p in args.paths:
        paths += sorted(glob.glob(os.path.join(p, "**", "*.y*ml"), recursive=True)) if os.path.isdir(p) else [p]
    findings = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            findings += lint.lint_text(f.read(), p)
    for src, rule, sev, where, msg, fix in findings:
        print(f"{sev:<5} {rule} {src} {where}: {msg}\n      fix: {fix}")
    print(f"{len(findings)} findings in {len(paths)} files")
    bad = {lint.ERROR} if not args.strict else {lint.ERROR, lint.WARN}
    return 1 if any(f[2] in bad for f in findings) else 0


def cmd_cost(args):
    try:
        rows, total = cost.report(cost.load(args.csv), args.target)
    except (ValueError, KeyError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"{'node':<14}{'gpus':>5}{'util':>6}{'spend':>10}{'idle':>10}{'saving':>10}")
    for r in rows:
        print(f"{r['node']:<14}{r['gpus']:>5}{r['util']:>6.0%}{r['spend']:>10.0f}{r['idle']:>10.0f}{r['saving']:>10.0f}")
    print(f"total spend {total['spend']:.0f}, idle {total['idle']:.0f} ({total['idle']/total['spend']:.0%}), "
          f"saving at {args.target:.0%} utilisation {total['saving']:.0f}")
    return 0


def cmd_alerts(args):
    with open(args.rules, encoding="utf-8") as f:
        problems = alerts.check(f.read())
    for p in problems:
        print("problem:", p)
    print("ok" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="gpuctl", description="GPU workloads on Kubernetes: lint, cost, alerts")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("lint")
    s.add_argument("paths", nargs="+")
    s.add_argument("--strict", action="store_true", help="warnings fail too")
    s.set_defaults(fn=cmd_lint)
    s = sub.add_parser("cost")
    s.add_argument("csv")
    s.add_argument("--target", type=float, default=0.7, help="target utilisation, 0 to 1")
    s.set_defaults(fn=cmd_cost)
    s = sub.add_parser("alerts")
    s.add_argument("rules")
    s.set_defaults(fn=cmd_alerts)
    args = p.parse_args(argv)
    return args.fn(args)
