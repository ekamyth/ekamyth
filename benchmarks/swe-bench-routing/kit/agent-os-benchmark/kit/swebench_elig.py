"""SWE-bench Verified Run 1 eligibility (PREREGISTRATION), stdlib + kit/swebench.py only. Over the rule's order
(swebench.order, seed 20261123), each instance is ELIGIBLE only if (1) its official image is present, (2) the official
harness RESOLVES its gold patch, and (3) with the test_patch applied and no fix (a no-op prediction that adds one
unrelated file; the harness skips an empty one), every FAIL_TO_PASS test FAILS. Anything else is ineligible with its
reason, a harness error included (decided once, never retried: the order decides, not a re-roll).

    python3 kit/swebench_elig.py --dataset verified.jsonl --out eligibility.json [--n 20] [--prefix K] --go

eligibility.json = {dataset_sha256, seed, order_sha256, ids: {id: "eligible" | reason}}, rewritten after EVERY
decision, so a stopped check resumes where it stopped (bound to the same dataset and order). It stops at the first
--n eligible, or after the first --prefix ids of the order. Without --go: the plan and every command, nothing run."""
import argparse
import json
import os
import shlex
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swebench as SW  # noqa: E402

ELIGIBLE = "eligible"


def read(path, dataset_sha, order_sha):
    """-> {id: "eligible" | reason} from an eligibility record bound to this dataset and order; {} if it is absent.
    ValueError if it is bound to another dataset, seed or order, or is not such a record."""
    p = Path(path)
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    if not isinstance(d, dict) or not isinstance(d.get("ids"), dict) or \
            any(not isinstance(v, str) for v in d["ids"].values()):
        raise ValueError(f"{path}: not an eligibility record")
    got = (d.get("dataset_sha256"), d.get("seed"), d.get("order_sha256"))
    if got != (dataset_sha, SW.SEED, order_sha):
        raise ValueError(f"{path} is bound to another dataset, seed or order: {got}")
    return d["ids"]


def write(path, dataset_sha, order_sha, ids):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps({"dataset_sha256": dataset_sha, "seed": SW.SEED, "order_sha256": order_sha,
                               "ids": ids}, indent=1) + "\n")
    os.replace(tmp, path)


def sample(order, decided, n=SW.N_RUN1):
    """-> (the first n eligible ids of the order, {id: reason} for every ineligible id before the n-th). ValueError if
    an id before the n-th eligible is undecided (no gaps) or fewer than n are eligible."""
    picked, excluded = [], {}
    for iid in order:
        if len(picked) == n:
            break
        v = decided.get(iid)
        if v is None:
            raise ValueError(f"{iid} (position {order.index(iid) + 1} of the order) is not decided yet: run "
                             f"swebench_elig.py to the first {n} eligible")
        if v == ELIGIBLE:
            picked.append(iid)
        else:
            excluded[iid] = v
    if len(picked) < n:
        raise ValueError(f"only {len(picked)} of the order's ids are eligible; the run needs {n}")
    return picked, excluded


def run_ids(iid):
    return f"aob-elig-gold-{iid}", f"aob-elig-nofix-{iid}"


def check(dataset, inst, work, timeout=SW.HARNESS_TIMEOUT_S):
    """-> "eligible" or the reason it is not."""
    iid = inst["instance_id"]
    rc, _, e = SW.sh(SW.inspect_argv(iid), 120)
    if rc != 0:
        return f"no usable image: {SW.image(iid)} ({SW.tail(e)})"
    gold, nofix = run_ids(iid)
    d = Path(tempfile.mkdtemp(prefix=iid + "-", dir=work))
    try:
        ok, _ = SW.evaluate(dataset, iid, "aob-gold", inst["patch"], gold, d / "gold", timeout)
    except SW.EnvError as e:
        return f"gold: harness error: {e}"
    if not ok:
        return "gold patch not resolved by the official harness"
    try:
        _, rep = SW.evaluate(dataset, iid, "aob-nofix", SW.NOOP, nofix, d / "nofix", timeout)
    except SW.EnvError as e:
        return f"no-fix: harness error: {e}"
    passed, total = SW.f2p(rep)
    if not total:
        return "no-fix: the report lists no FAIL_TO_PASS tests"
    if passed:
        return f"no-fix: {passed} of {total} FAIL_TO_PASS tests pass with the test_patch and no fix"
    return ELIGIBLE


def commands(dataset, iid, work="<work>"):
    gold, nofix = run_ids(iid)
    return [SW.inspect_argv(iid),
            SW.harness_argv(dataset, f"{work}/{iid}-<tmp>/gold/predictions.jsonl", iid, gold),
            SW.harness_argv(dataset, f"{work}/{iid}-<tmp>/nofix/predictions.jsonl", iid, nofix)]


def main(argv=None, say=print):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dataset", required=True, help="the SWE-bench Verified dataset JSONL")
    ap.add_argument("--out", required=True, help="eligibility.json (resumed if it exists)")
    ap.add_argument("--n", type=int, default=SW.N_RUN1, help="stop at the first N eligible (Run 1: 20)")
    ap.add_argument("--prefix", type=int, help="or stop after the first K ids of the order")
    ap.add_argument("--work", help="the harness dirs (default: <out>.work)")
    ap.add_argument("--timeout", type=int, default=SW.HARNESS_TIMEOUT_S, help="the harness's --timeout (s)")
    ap.add_argument("--go", action="store_true", help="run the checks (default: print the plan, run nothing)")
    a = ap.parse_args(argv)
    try:
        data = SW.load(a.dataset)
        ds_sha = SW.sha256(a.dataset)
        order, order_sha = SW.order(data)
        ids = read(a.out, ds_sha, order_sha)
    except (OSError, ValueError) as e:
        say(f"REFUSED: {e}")
        return 2
    scope = order[:a.prefix] if a.prefix is not None else order
    have = sum(1 for i in scope if ids.get(i) == ELIGIBLE)
    todo = [i for i in scope if i not in ids]
    work = Path(a.work or str(a.out) + ".work")
    say(f"SWE-bench Run 1 eligibility: {len(order)} ids, seed {SW.SEED}, order sha256 {order_sha}\n"
        f"dataset sha256 {ds_sha}; {len(ids)} decided ({have} eligible); stop at {a.n} eligible"
        + (f" or after the first {a.prefix} ids" if a.prefix is not None else "") + f"; record {a.out}")
    if not a.go:
        for iid in todo[:max(a.n - have, 0)] if a.prefix is None else todo:
            say(f"{iid}:\n" + "\n".join("  " + shlex.join(map(str, c)) for c in commands(a.dataset, iid, work)))
        say("DRY RUN: nothing was run. Add --go to run the checks (Docker + the official harness; no model call).")
        return 0
    work.mkdir(parents=True, exist_ok=True)
    have = 0
    for iid in scope:
        if have >= a.n:
            break
        if iid not in ids:
            ids[iid] = check(a.dataset, data[iid], work, a.timeout)
            write(a.out, ds_sha, order_sha, ids)
            say(f"{iid}: {ids[iid]}")
        have += ids[iid] == ELIGIBLE
    say(f"{have} eligible of {sum(1 for i in scope if i in ids)} decided; record {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
