#!/usr/bin/env python3
"""Run 4 paired task readout. Offline, saved metadata only; see RUN4-READOUT.md."""
import argparse
import copy
import hashlib
import json
import math
import random
from decimal import Decimal
from pathlib import Path

import proof_replay

B = 10_000
SEED = 20261128
SMOKE_SHA = "c1ef2b547fae1f8a16c218a7413b30f21d9e229e52842d3badfc2ef6bfb662a7"
# (2) 2026-11-28: the smoke is also refused by its id SET (any byte form of the file), and a run of fewer
# ids than RUN1 (20) is never a Run 4 read-out.
SMOKE_IDS = frozenset({"django__django-11292", "sympy__sympy-19783", "django__django-12308"})
RUN1_N = 20
LINES = ("pass", "$/task", "cache $", "turns", "wall", "prompt tokens per call")


class Incomplete(ValueError):
    pass


def number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def percentile(ordered, p):
    """Linear interpolation at (B - 1) * p (2.5th and 97.5th percentiles)."""
    pos = (len(ordered) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def paired_line(pairs, line, *, b=B):
    """Pairs contain A/B task metrics. Ratio of task means; pass is B minus A.

    Resample task indices jointly, never calls or arms independently. A fresh RNG
    per line/split makes results independent of reporting order. b is test-only.
    """
    if not isinstance(b, int) or isinstance(b, bool) or b < 1:
        raise ValueError("b must be a positive integer")
    n = len(pairs)
    result = {"n": n}
    if not n:
        return dict(result, verdict=f"INCOMPLETE {line}: no paired tasks")
    values = []
    for pair in pairs:
        a, z = pair["A"].get(line), pair["B"].get(line)
        if not number(a) or not number(z) or (line == "pass" and (a not in (0, 1) or z not in (0, 1))):
            return dict(result, verdict=f"INCOMPLETE {line}: missing/invalid task measurement")
        values.append((a, z))
    rng = random.Random(SEED)
    draws = []
    for _ in range(b):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        a, z = sum(x[0] for x in sample), sum(x[1] for x in sample)
        if line != "pass" and a == 0:
            return dict(result, verdict=f"INCOMPLETE {line}: zero plain bootstrap denominator")
        draws.append((z - a) / n if line == "pass" else z / a)
    draws.sort()
    low, high = percentile(draws, .025), percentile(draws, .975)
    if line == "pass":
        verdict = "WORSE" if high < -.05 else "BETTER" if low > .05 else "AT PAR"
    else:
        verdict = "WORSE" if low > 1.05 else "BETTER" if high < .95 else "AT PAR"
    a, z = sum(x[0] for x in values) / n, sum(x[1] for x in values) / n
    return dict(result, plain=a, agent_os=z, estimate=z-a if line == "pass" else z/a,
                ci=[low, high], verdict=verdict)


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        raise Incomplete(f"{path.name}: missing or invalid JSON") from None


def read_rows(path):
    try:
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    except (OSError, ValueError):
        raise Incomplete(f"{path.name}: missing or invalid JSONL") from None
    if not all(isinstance(row, dict) for row in rows):
        raise Incomplete(f"{path.name}: expected object rows")
    return rows


def run_tasks(out):
    rec = read_json(out / "run.json")
    if not isinstance(rec, dict):
        raise Incomplete("run.json: expected object")
    digests = [rec.get(k) for k in ("ids_file_sha256", "tasks_file_sha256") if rec.get(k)]
    # SWE runs on the base head record ids_file, but no ids_file_sha256.
    # Read only that explicitly recorded ids file; never discover live home data.
    ids = None
    source = rec.get("ids_file") or rec.get("tasks_file")
    if isinstance(source, str) and source:
        path = Path(source)
        path = path if path.is_absolute() else out / path
        if path.is_file():
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if digests and any(d != digest for d in digests):
                raise Incomplete("run.json ids file sha256 mismatch")
            digests.append(digest)
            try:
                ids = [s.strip() for s in raw.decode().splitlines() if s.strip()]
            except UnicodeError:
                raise Incomplete("run.json ids file is not UTF-8") from None
    if SMOKE_SHA in digests:
        raise Incomplete("SMOKE ids: the 3-task SMOKE must never be pooled")
    if not digests or any(not isinstance(d, str) or len(d) != 64
                          or any(c not in "0123456789abcdef" for c in d) for d in digests):
        raise Incomplete("run.json ids file sha256 (or readable recorded ids file)")
    if len(set(digests)) != 1:
        raise Incomplete("run.json conflicting ids file sha256")
    order = rec.get("order")
    if (not isinstance(order, list) or not order
            or any(not isinstance(t, str) or not t or t in (".", "..")
                   or "/" in t or "\\" in t for t in order) or len(set(order)) != len(order)):
        raise Incomplete("run.json order: missing, duplicate or invalid task ids")
    if "n" in rec and (type(rec["n"]) is not int or rec["n"] != len(order)):
        raise Incomplete("run.json n differs from the run's ids")
    if ids is not None:
        excluded = rec.get("pre_run_excluded") or {}
        if not isinstance(excluded, dict) or len(set(ids)) != len(ids):
            raise Incomplete("run.json ids/exclusions malformed")
        if set(order) != set(ids) - set(excluded):
            raise Incomplete("run.json order differs from the run's ids")
        if not set(excluded) <= set(ids):          # read P1: an exclusion must be one of the run's own ids
            raise Incomplete("run.json pre_run_excluded names an id outside the run's ids file")
    # The run's id set: the ids FILE when it is readable (exclusions are a subset of it), else only the ids that ran.
    # Exclusions never add ids (read P1), and a 20-id run is never refused for what its exclusions left (read P2).
    run_ids = set(ids) if ids is not None else set(order)
    if run_ids <= SMOKE_IDS:
        raise Incomplete("SMOKE ids (by id set): the 3-task SMOKE must never be pooled")
    if len(run_ids) < RUN1_N:
        raise Incomplete(f"run has {len(run_ids)} ids, fewer than RUN1's {RUN1_N}: not a Run 4 read-out")
    if rec.get("invalid"):
        raise Incomplete("run.json marks this run INVALID")
    for task in order:
        for user in ("noaos", "yesaos"):
            if not (out / task / f"stream-{user}.jsonl").is_file():
                raise Incomplete(f"run ids: missing {task}/stream-{user}.jsonl")
    # Reject contamination instead of silently pooling extra task streams.
    extra = {p.parent.name for p in out.glob("*/stream-*.jsonl")} - set(order)
    if extra:
        raise Incomplete("stream task ids outside run.json order")
    return rec, order


def stream_metrics(rp, cfg, path):
    """Reuse proof_replay's parser, Watch dedupe and whole-bill pricing unchanged.

    Cache dollars use the SAME accounting with input/output prices zeroed. Token
    counts remain intact, preserving prompt thresholds, TTL, geo and residuals.
    """
    metrics = {line: None for line in LINES[1:] if line != "wall"}
    issues = []
    events = read_rows(path)
    watch = rp.Watch(None, cfg["quotes"])
    for event in events:
        if event.get("type") == "assistant":
            msg = event.get("message")
            usage = msg.get("usage") if isinstance(msg, dict) else None
            if not isinstance(msg, dict) or not isinstance(msg.get("id"), str) or not msg["id"]:
                issues.append("assistant message id missing")
            if not isinstance(usage, dict) or any(k not in usage for k in rp.CLASSES):
                issues.append("assistant usage fields missing")
        why = watch(json.dumps(event))
        if why:
            issues.append("invalid assistant usage/window")
    results, _ = rp.parse_stream(path.read_bytes())
    usage = results[0].get("modelUsage") if len(results) == 1 else None
    if (not isinstance(usage, dict) or not usage
            or any(not isinstance(u, dict) or any(k not in u for k in rp.USAGE_KEYS)
                   for u in usage.values())):
        issues.append("result modelUsage fields missing")
    if issues:
        return metrics, None, sorted(set(issues))
    _, cost, _ = watch.account(results, cfg["model"])
    if cost is None:
        issues.append("unpriced usage")
    metrics["$/task"] = float(cost) if cost is not None else None
    cache = copy.deepcopy(watch)
    cache.quotes = {m: (Decimal(0), q[1], q[2], q[3], Decimal(0)) for m, q in cfg["quotes"].items()}
    _, cache_cost, _ = cache.account(results, cfg["model"])
    metrics["cache $"] = float(cache_cost) if cache_cost is not None else None
    # how much main-turn output the stream never showed (now a "main" aggregate record, no longer "background")
    metrics["unstreamed main-turn output"] = sum(r["tokens"]["output"] for r in watch.records
                                                 if r["aggregate"] and r["call_kind"] == "main")
    calls = [r for r in watch.records if not r["aggregate"]]
    if calls:
        metrics["prompt tokens per call"] = sum(r["tokens"]["input"] for r in calls) / len(calls)
        if all(r["call_kind"] != "unknown" for r in calls):
            metrics["turns"] = proof_replay.summarise(watch.records)["main_calls"]
        else:
            issues.append("call kind missing")
    else:
        issues.append("no observed calls")
    return metrics, cost, issues


def shapes(path, tasks):
    """Content-free, task-linked arm-B meter projection; never infer from model ids."""
    if not path.is_file():
        return {}, "not measured (meter shape_moved absent)"
    rows = read_rows(path)
    by = {t: [] for t in tasks}
    for row in rows:
        if row.get("arm") == "A":
            continue
        if row.get("arm") != "B" or row.get("task_id") not in by:
            raise Incomplete("meter task_id/arm cannot be paired to this run")
        by[row["task_id"]].append(row.get("shape_moved"))
    result = {}
    for task, flags in by.items():
        if flags and all(f in ("y", "n") for f in flags):
            result[task] = "MOVED" if "y" in flags else "KEPT"
    missing = len(tasks) - len(result)
    note = f"not measured (meter shape_moved absent/invalid for {missing} task(s))" if missing else "measured"
    return result, note


def readout(out, *, meter=None, starting_model=None, console_a=None, console_b=None, b=B):
    out = Path(out)
    rec, tasks = run_tasks(out)
    rp = proof_replay.load_rp()
    model = starting_model or rec.get("starting_model") or rec.get("model")
    if not isinstance(model, str) or not model:
        raise Incomplete("run.json starting_model")
    try:
        cfg = rp.run_setting(model, rp.load_card(rp.RATES))
    except rp.Refused:
        raise Incomplete("starting_model has no supported pricing setting") from None
    rows = {}
    for row in read_rows(out / "results.jsonl"):
        key = (row.get("task_id"), row.get("arm"))
        if key in rows or key[0] not in tasks or key[1] not in ("A", "B"):
            raise Incomplete("results.jsonl duplicate/unexpected task-arm row")
        rows[key] = row
    if len(rows) != 2 * len(tasks):
        raise Incomplete("results.jsonl: fewer task-arm rows than the run's ids")
    pairs, issues = [], []
    bills = {arm: [Decimal(0), 0] for arm, _ in rp.ARMS}
    for task in tasks:
        pair = {"task_id": task}
        for arm, user in rp.ARMS:
            row = rows[task, arm]
            metrics, cost, errors = stream_metrics(rp, cfg, out / task / f"stream-{user}.jsonl")
            bills[arm][0] += cost if cost is not None else 0
            bills[arm][1] += cost is None
            passed = row.get("pass")
            graded = (type(passed) is bool and row.get("outcome") == ("PASS" if passed else "FAIL")
                      and not row.get("reason") and not row.get("timeout") and not row.get("turn_capped"))
            # (1) 2026-11-28, the prereg's rule "a timeout is a FAIL" (repro/analyze.py:28): a FAIL row
            # killed by the task timeout or the turn cap scores pass = 0. INVALID, not-run and ungraded stay INCOMPLETE.
            killed = (passed is False and row.get("outcome") == "FAIL"
                      and (row.get("timeout") is True or row.get("turn_capped") is True))
            metrics["pass"] = int(passed) if graded else (0 if killed else None)
            metrics["wall"] = row.get("wall_s") if number(row.get("wall_s")) else None
            for line, value in metrics.items():
                if value is None:
                    errors.append(f"{line} missing/invalid")
            issues += [f"INCOMPLETE {task} arm {arm}: {error}" for error in errors]
            pair[arm] = metrics
        pairs.append(pair)
    labels, note = shapes(Path(meter) if meter else out / "meter.jsonl", tasks)
    groups = {"ALL": pairs}
    # Do not present a selectively observed subset as the full KEPT/MOVED split.
    if note == "measured":
        groups.update({label: [p for p in pairs if labels[p["task_id"]] == label] for label in ("KEPT", "MOVED")})
    return {"b": b, "seed": SEED, "split": note, "issues": issues,
            "groups": {group: {line: paired_line(ps, line, b=b) for line in LINES} for group, ps in groups.items()},
            "console": {arm: proof_replay.console_check(*bills[arm], console)
                        for arm, console in (("A", console_a), ("B", console_b))}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--meter", type=Path, help="content-free task-linked meter JSONL (default: OUT/meter.jsonl)")
    ap.add_argument("--starting-model", help="override run.json's starting model, as in proof_replay")
    ap.add_argument("--console-usd-a", type=proof_replay.usd)
    ap.add_argument("--console-usd-b", type=proof_replay.usd)
    args = ap.parse_args(argv)
    try:
        report = readout(args.out, meter=args.meter, starting_model=args.starting_model,
                         console_a=args.console_usd_a, console_b=args.console_usd_b)
    except (Incomplete, OSError, ValueError) as exc:
        print(f"INCOMPLETE {exc}")
        return 2
    print(f"Run 4: paired task bootstrap B={B}, fresh random.Random({SEED}) per line/split; "
          "95% CI = 2.5th/97.5th percentiles, linear at (B-1)*p.")
    print("Agent OS / plain ratio of task means; pass = Agent OS minus plain. "
          "Prompt = each task's uncached input / observed deduped calls (all call kinds).")
    print("PRICING: proof_replay Watch sum; streamed usage at served rates, residual at modelUsage rates "
          "(requested model for folded usage), residual cache writes at 1h. Console is the bill.")
    incomplete = False
    for group, lines in report["groups"].items():
        for line, cell in lines.items():
            detail = (f"; plain={cell['plain']:.8g}; Agent OS={cell['agent_os']:.8g}; "
                      f"estimate={cell['estimate']:.8g}; CI=[{cell['ci'][0]:.8g}, {cell['ci'][1]:.8g}]"
                      if "ci" in cell else "")
            print(f"{group} n={cell['n']} | {line}: {cell['verdict']}{detail}")
            incomplete |= cell["verdict"].startswith("INCOMPLETE")
    if report["split"] != "measured":
        # (4) 2026-11-28: no shape_moved export yet, so the KEPT/MOVED splits are NOT MEASURED, stated, and
        # do not fail the read-out. The Sonnet move itself is the smoke's SONNET-MOVE cell, measured from the served
        # model on each main-turn call in the streams, never from the meter.
        for group in ("KEPT", "MOVED"):
            for line in LINES:
                print(f"{group} n=not measured | {line}: NOT MEASURED shape_moved; {report['split']}")
    for issue in report["issues"]:
        print(issue)
    try:                          # Run 4 addendum 2: the run's stated limits, printed, never folded into a verdict
        rec = json.loads((args.out / "run.json").read_text())
    except (OSError, ValueError):
        rec = {}
    rec = rec if isinstance(rec, dict) else {}
    served = rec.get("served_cred_labels") if isinstance(rec.get("served_cred_labels"), dict) else {}
    tier = rec.get("plan_tier") if isinstance(rec.get("plan_tier"), dict) else {}
    print("RUN LIMITS (stated, not measured):")
    if served.get("bound") == "one":
        print("  " + str(served.get("note")))
    if tier:
        print(f"  plan tier: {tier.get('declared')} (declared by the operator, verified: {tier.get('verified')})")
    print("  the arm's own forwarded login is not proven unchanged within the run (Run 4 addendum 2)")
    for arm, result in report["console"].items():
        print(f"Console arm {arm}: {result}")
    return 2 if incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
