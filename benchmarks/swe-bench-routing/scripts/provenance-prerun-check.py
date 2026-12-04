#!/usr/bin/env python3
"""1c plan: pre-run test-provenance check, $0, content-free. 2026-12-01.
usage: python3 -I provenance-prerun-check.py <kit dir (agent-os-benchmark)> <verified.jsonl> <ids file>
Per task:
  workspace clean = the agent's workspace, built by the kit's OWN code (kit/swebench.py workspace(): tracked files of
    /testbed at base_commit, from the local image, network never), does NOT contain the benchmark's test_patch: the
    test_patch applies cleanly to it (`git apply --check`) and does not apply in reverse (`git apply --reverse --check`).
    Anything that cannot be proven (no image, apply refused either way) is NO.
  prompt clean = the prompt (the problem statement alone: the 1c script passes no --test-runner-envs) contains none of
    the task's FAIL_TO_PASS or PASS_TO_PASS test ids (exact substring).
Prints YES/NO per check per task and the totals. rc 0 only if every check on every task is YES; 1 otherwise (refuse --go).
The kit's test_patch_files_dropped count is a POST-run field (what the runner strips from each diff); the post-run audit
reports it."""
import json, os, subprocess, sys, tarfile, tempfile, io
from pathlib import Path

kit, dataset, idsf = sys.argv[1:4]
sys.path[:0] = [str(Path(kit) / "kit"), str(Path(kit) / "kit" / "confine")]
import swebench as SW  # noqa: E402

GIT = ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]
ENV = dict({k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **SW.GIT_ENV)


def names(v):
    v = json.loads(v) if isinstance(v, str) else v
    return [str(x) for x in (v or [])]


def apply_ok(ws, patch, *extra):
    p = subprocess.run([*GIT, "-C", ws, "apply", "--check", *extra, "-"], input=patch.encode("utf-8", "surrogateescape"),
                       capture_output=True, env=ENV, timeout=300)
    return p.returncode == 0


def workspace_clean(inst):
    with tempfile.TemporaryDirectory(prefix="prov-") as tmp:
        try:
            data, _ = SW.workspace(inst, tmp)
        except Exception as e:
            return False, f"no workspace ({type(e).__name__})"
        ws = Path(tmp) / "ws"
        ws.mkdir()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
            tf.extractall(ws, filter="data")
        subprocess.run([*GIT, "-C", str(ws), "init", "-q"], env=ENV, check=True, timeout=120)
        tp = inst["test_patch"]
        if not apply_ok(str(ws), tp):
            return False, "test_patch does not apply cleanly (present or unprovable)"
        if apply_ok(str(ws), tp, "--reverse"):
            return False, "test_patch already applied"
        return True, ""


rows = {json.loads(l)["instance_id"]: json.loads(l) for l in open(dataset)}
ids = [l.strip() for l in open(idsf) if l.strip()]
bad = 0
for iid in ids:
    inst = rows[iid]
    ws_ok, why = workspace_clean(inst)
    hits = [n for n in names(inst["FAIL_TO_PASS"]) + names(inst["PASS_TO_PASS"]) if n and n in inst["problem_statement"]]
    pr_ok = not hits
    bad += (not ws_ok) + (not pr_ok)
    print(f"{iid}\tworkspace clean: {'YES' if ws_ok else 'NO (' + why + ')'}\tprompt clean: "
          f"{'YES' if pr_ok else f'NO ({len(hits)} test ids in the prompt)'}")
print(f"PROVENANCE PRE-RUN: {len(ids)} tasks, {bad} NO" + ("" if bad else " -> YES"))
sys.exit(1 if bad else 0)
