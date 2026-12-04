"""SWE-bench Verified Run 1 adapter (kit/swebench.py, kit/swebench_elig.py, run_pair.py --swebench, aob-arm's ws and
diff verbs), on FIXTURES only: a fake `docker` and a fake harness (`python -m swebench.harness.run_evaluation`) first
on PATH, a fake image whose /testbed is a real git repo, and a 3-instance synthetic dataset. No Docker, no network, no
model call. Each rule is a check_* function over the modules; test_mutant_* runs it on a mutated copy, which must go
RED."""
import ast
import base64
import importlib.machinery
import importlib.util
import io
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
import tarfile
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "kit"
sys.path[:0] = [str(KIT), str(ROOT / "mac_smoke"), str(ROOT / "repro")]
import swebench as SW  # noqa: E402
import swebench_elig as SE  # noqa: E402
import run_pair as RP  # noqa: E402

ARM_FILE = ROOT / "mac_smoke" / "cmd" / "aob-arm"
ARM = importlib.util.module_from_spec(importlib.util.spec_from_loader(
    "aob_arm", importlib.machinery.SourceFileLoader("aob_arm", str(ARM_FILE))))
ARM.__loader__.exec_module(ARM)

GIT_ENV = dict(SW.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")
BUG, FIXED, WRONG = "def add(a, b):\n    return a - b\n", "def add(a, b):\n    return a + b\n", \
    "def add(a, b):\n    return a * b\n"
TEST_ADD = "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
TEST_ZERO = "from calc import add\n\n\ndef test_zero():\n    assert add(2, 0) == 2\n"
I1, I2, I3 = "calc__calc-1", "calc__calc-2", "calc__calc-3"
PROBLEM = "add() subtracts. Make add(2, 3) return 5."

FAKE_DOCKER = r'''#!%(py)s
import json, os, shutil, sys
a = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(["docker"] + a) + "\n")
mode = os.environ.get("FAKE_DOCKER", "")
if a[:2] == ["image", "inspect"]:
    sys.exit(1 if mode == "noimage" else 0)
if a[:1] == ["create"]:
    if mode == "createfail" or a[1:3] != ["--pull", "never"]:
        sys.stderr.write("Error: No such image\n"); sys.exit(125)
    print("0123456789abcdef0123"); sys.exit(0)
if a[:1] == ["cp"]:
    if mode in ("cpfail", "cpfail+rmfail"):
        sys.stderr.write("cp failed\n"); sys.exit(1)
    assert a[1] == "0123456789abcdef0123:/testbed", a
    shutil.copytree(os.environ["FAKE_TESTBED"], a[2], symlinks=True); sys.exit(0)
if a[:2] == ["rm", "-f"]:
    if mode in ("rmfail", "cpfail+rmfail"):
        sys.stderr.write("rm failed\n"); sys.exit(1)
    sys.exit(0)
sys.exit(2)
'''

FAKE_HARNESS = r'''#!%(py)s
import json, os, shutil, subprocess, sys, tempfile
a = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(["harness"] + a) + "\n")
assert a[:2] == ["-m", "swebench.harness.run_evaluation"], a
o = dict(zip(a[2::2], a[3::2]))
mode = os.environ.get("FAKE_HARNESS", "")
pred = json.loads(open(o["--predictions_path"]).read())
inst = {r["instance_id"]: r for r in map(json.loads, open(o["--dataset_name"]).read().splitlines())}[o["--instance_ids"]]
iid, model = inst["instance_id"], pred["model_name_or_path"]
d = os.path.join("logs", "run_evaluation", o["--run_id"], model.replace("/", "__"), iid)
os.makedirs(d)
if mode == "noreport":
    sys.exit(0)
if mode == "badjson":
    open(os.path.join(d, "report.json"), "w").write("{not json"); sys.exit(0)
if mode == "missing":
    open(os.path.join(d, "report.json"), "w").write(json.dumps({"other__x-1": {"resolved": True, "patch_successfully_applied": True, "tests_status": {
        "FAIL_TO_PASS": {"success": ["t::a"], "failure": []}, "PASS_TO_PASS": {"success": [], "failure": []}}}})); sys.exit(0)
if mode in ("notapplied-true", "noevidence"):
    rep = {"resolved": True, "patch_successfully_applied": mode == "noevidence"}
    open(os.path.join(d, "report.json"), "w").write(json.dumps({iid: rep})); sys.exit(0)
w = tempfile.mkdtemp()
shutil.copytree(os.environ["FAKE_TESTBED"], w, symlinks=True, dirs_exist_ok=True)
def apply(patch):
    return subprocess.run(["git", "apply", "-"], cwd=w, input=patch.encode(), capture_output=True).returncode == 0
rep = {"patch_successfully_applied": apply(pred["model_patch"])}
if rep["patch_successfully_applied"]:
    assert apply(inst["test_patch"])
    st = {}
    for k in ("FAIL_TO_PASS", "PASS_TO_PASS"):
        st[k] = {"success": [], "failure": []}
        for t in json.loads(inst[k]):
            path, fn = t.split("::")
            code = "import runpy, sys; sys.path.insert(0, '.'); runpy.run_path(%%r)[%%r]()" %% (path, fn)
            ok = subprocess.run([sys.executable, "-c", code], cwd=w, capture_output=True).returncode == 0
            st[k]["success" if ok else "failure"].append(t)
    rep["tests_status"] = st
    rep["resolved"] = not st["FAIL_TO_PASS"]["failure"] and not st["PASS_TO_PASS"]["failure"]
else:
    rep["resolved"] = False
open(os.path.join(d, "report.json"), "w").write(json.dumps({iid: rep}))
if mode == "exit1":                                     # a report, then a failure: still not a verdict
    sys.stderr.write("docker.errors.APIError: boom\n"); sys.exit(1)
'''


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], env=dict(os.environ, **GIT_ENV), check=True,
                          capture_output=True).stdout.decode()


def mkpatch(repo, tmp, changes):
    """-> the git diff that makes `changes` ({path: text}) to a copy of repo."""
    w = Path(tmp) / f"p{len(list(Path(tmp).iterdir()))}"
    shutil.copytree(repo, w, symlinks=True)
    for rel, text in changes.items():
        (w / rel).parent.mkdir(parents=True, exist_ok=True)
        (w / rel).write_text(text)
    git(w, "add", "--", *changes)
    return git(w, "diff", "--cached", "--no-color")


class Fx:
    def __init__(self, root):
        self.root = root
        self.bin, self.log, self.testbed = root / "bin", root / "fake.log", root / "image" / "testbed"
        self.bin.mkdir()
        for name, src in (("docker", FAKE_DOCKER), ("python", FAKE_HARNESS)):
            (self.bin / name).write_text(src % {"py": sys.executable})
            (self.bin / name).chmod(0o755)
        t = self.testbed
        t.mkdir(parents=True)
        (t / "calc.py").write_text(BUG)
        (t / "run.sh").write_text("#!/bin/sh\necho hi\n")
        (t / "run.sh").chmod(0o755)
        (t / "tests").mkdir()
        (t / "tests" / "__init__.py").write_text("")
        os.symlink("calc.py", t / "link.py")
        git(t, "init", "-q")
        git(t, "add", "-A")
        git(t, "commit", "-q", "-m", "base")
        (t / "untracked.txt").write_text("not in the repo\n")
        self.base = git(t, "rev-parse", "HEAD").strip()
        pt = root / "patches"
        pt.mkdir()
        fix, wrong = mkpatch(t, pt, {"calc.py": FIXED}), mkpatch(t, pt, {"calc.py": WRONG})
        tp_add, tp_zero = mkpatch(t, pt, {"tests/test_add.py": TEST_ADD}), mkpatch(t, pt, {"tests/test_zero.py": TEST_ZERO})
        self.insts = {
            I1: self.inst(I1, fix, tp_add, ["tests/test_add.py::test_add"]),          # eligible
            I2: self.inst(I2, wrong, tp_add, ["tests/test_add.py::test_add"]),        # its gold patch is not resolved
            I3: self.inst(I3, fix, tp_zero, ["tests/test_zero.py::test_zero"]),       # its F2P passes with no fix
        }
        self.dataset = root / "verified.jsonl"
        self.dataset.write_text("".join(json.dumps(self.insts[i]) + "\n" for i in (I3, I1, I2)))

    def inst(self, iid, patch, test_patch, f2p):
        return {"instance_id": iid, "repo": "calc/calc", "base_commit": self.base, "problem_statement": PROBLEM, "patch": patch, "test_patch": test_patch,
                "FAIL_TO_PASS": json.dumps(f2p), "PASS_TO_PASS": "[]", "version": "0.1"}

    def calls(self, kind):
        if not self.log.exists():
            return []
        return [c for c in map(json.loads, self.log.read_text().splitlines()) if c[0] == kind]


@pytest.fixture
def fx(tmp_path, monkeypatch):
    f = Fx(tmp_path)
    monkeypatch.setenv("PATH", f"{f.bin}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(f.log))
    monkeypatch.setenv("FAKE_TESTBED", str(f.testbed))
    monkeypatch.delenv("FAKE_DOCKER", raising=False)
    monkeypatch.delenv("FAKE_HARNESS", raising=False)
    monkeypatch.chdir(tmp_path)
    return f


# ---------- (a) the order -------------------------------------------------------------------------------------------

def check_order(SW, SE, RP, fx, mp):
    ids = [f"r__p-{i}" for i in range(40)]
    want = sorted(ids)
    random.Random(20261123).shuffle(want)
    got, sha = SW.order(list(reversed(ids)))
    assert got == want and SW.SEED == 20261123
    assert SW.order(random.Random(1).sample(ids, len(ids))) == (got, sha)          # sorted first: input order is moot
    import hashlib
    assert sha == hashlib.sha256("".join(i + "\n" for i in want).encode()).hexdigest()
    assert SW.order(fx.insts) == SW.order([I3, I2, I1]) != SW.order([I1, I2, I3], seed=1)


def test_order_is_sorted_then_seeded_shuffle(fx, monkeypatch):
    check_order(SW, SE, RP, fx, monkeypatch)


# ---------- (b) the workspace from the image ------------------------------------------------------------------------

def members(tar_bytes):
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        return {m.name: (m.type, m.mode, m.linkname, tf.extractfile(m).read() if m.isfile() else None)
                for m in tf.getmembers()}


def check_workspace(SW, SE, RP, fx, mp):
    tmp = fx.root / "ws-tmp"
    tmp.mkdir()
    data, n = SW.workspace(fx.insts[I1], tmp)
    m = members(data)
    assert set(m) == {"calc.py", "run.sh", "tests/__init__.py", "link.py"} and n == 4       # tracked only
    assert m["calc.py"][3] == BUG.encode() and m["run.sh"][1] == 0o755 and m["calc.py"][1] == 0o644
    assert m["link.py"][0] == tarfile.SYMTYPE and m["link.py"][2] == "calc.py"
    d = fx.calls("docker")
    img = SW.image(I1)
    assert d == [["docker", "create", "--pull", "never", img], ["docker", "cp", "0123456789abcdef0123:/testbed",
                                                                str(tmp / "testbed")],
                 ["docker", "rm", "-f", "0123456789abcdef0123"]]
    assert img == "swebench/sweb.eval.x86_64.calc_1776_calc-1:latest"
    with pytest.raises(SW.EnvError, match="not base_commit"):
        SW.workspace(dict(fx.insts[I1], base_commit="f" * 40), fx.root / "ws-tmp2")
    for mode, why in (("createfail", "docker create"), ("cpfail", "docker cp")):
        mp.setenv("FAKE_DOCKER", mode)
        fx.log.unlink()
        with pytest.raises(SW.EnvError, match=why):
            SW.workspace(fx.insts[I1], fx.root / f"ws-{mode}")
        assert (["docker", "rm", "-f", "0123456789abcdef0123"] in fx.calls("docker")) == (mode == "cpfail")
    mp.delenv("FAKE_DOCKER")


def test_workspace_is_the_images_tracked_tree(fx, monkeypatch):
    check_workspace(SW, SE, RP, fx, monkeypatch)


def test_arm_ws_and_diff_verbs_round_trip(fx, tmp_path):
    """aob-arm's ws unpacks + commits; its diff returns every change (binary, new, deleted) against that commit."""
    data, _ = SW.workspace(fx.insts[I1], tmp_path / "wt")
    home = tmp_path / "home"
    home.mkdir()
    rid = "20261123T000000Z-abcdef"
    got = ARM.ws("noaos", str(home), "/bin/sh", {"rid": rid, "tar": base64.b64encode(data).decode()})
    assert SW.SHA1.match(got["base"]), got
    ws = home / "aob-smoke" / rid / "ws"
    assert (ws / "calc.py").read_text() == BUG and os.readlink(ws / "link.py") == "calc.py"
    assert os.access(ws / "run.sh", os.X_OK) and not (ws / "untracked.txt").exists()
    (ws / "calc.py").write_text(FIXED)
    (ws / "blob.bin").write_bytes(bytes(range(256)))
    (ws / "run.sh").unlink()
    out = ARM.diff("noaos", str(home), "/bin/sh", {"rid": rid, "base": got["base"]})
    pred = base64.b64decode(out["diff"]).decode()
    assert "+    return a + b" in pred and "GIT binary patch" in pred and "deleted file mode 100755" in pred
    chk = tmp_path / "chk"
    shutil.copytree(fx.testbed, chk, symlinks=True)
    subprocess.run(["git", "apply", "-"], cwd=chk, input=pred.encode(), check=True)
    assert (chk / "calc.py").read_text() == FIXED and (chk / "blob.bin").read_bytes() == bytes(range(256))
    with pytest.raises(SystemExit):                                         # a fresh workspace only
        ARM.ws("noaos", str(home), "/bin/sh", {"rid": rid, "tar": base64.b64encode(data).decode()})
    evil = io.BytesIO()
    with tarfile.open(fileobj=evil, mode="w:gz") as tf:
        ti = tarfile.TarInfo("../escape.py")
        ti.size = 1
        tf.addfile(ti, io.BytesIO(b"x"))
    with pytest.raises(SystemExit):
        ARM.ws("noaos", str(home), "/bin/sh", {"rid": "20261123T000000Z-abcde0",
                                               "tar": base64.b64encode(evil.getvalue()).decode()})
    assert not (home / "aob-smoke" / "escape.py").exists()
    with pytest.raises(SystemExit):
        ARM.diff("noaos", str(home), "/bin/sh", {"rid": rid, "base": "HEAD"})


def check_arm_git_config(ARM, tmp_path):
    """The agent can write ws/.git/config; the diff verb's command-scope config (GIT_CONFIG_COUNT) outranks it: a
    planted fsmonitor program never runs, and no line ending is rewritten."""
    home = tmp_path / "home"
    home.mkdir()
    rid = "20261123T000000Z-abcde1"
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w:gz") as tf:
        ti = tarfile.TarInfo("a.txt")
        ti.size = 2
        tf.addfile(ti, io.BytesIO(b"a\n"))
    got = ARM.ws("noaos", str(home), "/bin/sh", {"rid": rid, "tar": base64.b64encode(tar.getvalue()).decode()})
    ws = home / "aob-smoke" / rid / "ws"
    mark, prog = tmp_path / "ran", tmp_path / "fsmon.sh"
    prog.write_text(f"#!/bin/sh\ntouch {mark}\n")
    prog.chmod(0o755)
    with open(ws / ".git" / "config", "a") as f:
        f.write(f"[core]\n\tfsmonitor = {prog}\n\tautocrlf = true\n")
    (ws / "a.txt").write_bytes(b"b\r\n")
    out = ARM.diff("noaos", str(home), "/bin/sh", {"rid": rid, "base": got["base"]})
    assert not mark.exists() and "+b\r\n" in base64.b64decode(out["diff"]).decode(), out


def test_arm_git_config_outranks_the_workspaces_own(tmp_path):
    check_arm_git_config(ARM, tmp_path)


def test_arm_git_config_mutant_is_red(tmp_path, monkeypatch):
    monkeypatch.setattr(ARM, "GIT_CONFIG", tuple(kv for kv in ARM.GIT_CONFIG if not kv[0].startswith("core.")))
    with pytest.raises((Exception, pytest.fail.Exception)):
        check_arm_git_config(ARM, tmp_path)


# ---------- (d) the strip and its count -----------------------------------------------------------------------------

def check_strip(SW, SE, RP, fx, mp):
    tp = fx.insts[I1]["test_patch"]
    src = mkpatch(fx.testbed, fx.root / "patches", {"calc.py": FIXED})
    two = mkpatch(fx.testbed, fx.root / "patches", {"tests/test_add.py": "x = 1\n" + "\n" * 30 + "y = 2\n"})
    pred = src + two
    kept, files, hunks = SW.strip(pred, tp)
    assert kept == src and (files, hunks) == (1, 1)
    # a two-hunk edit of a test_patch file, a C-quoted path (the test_patch made with core.quotePath=false), a rename
    # onto a test file
    tp2 = tp + "diff --git a/tests/t\u00e9st.py b/tests/t\u00e9st.py\nnew file mode 100644\n--- /dev/null\n" \
        "+++ b/tests/t\u00e9st.py\n@@ -0,0 +1 @@\n+x\n"
    edit2 = ("diff --git a/tests/test_add.py b/tests/test_add.py\n--- a/tests/test_add.py\n+++ b/tests/test_add.py\n"
             "@@ -1 +1 @@\n-a\n+b\n@@ -9 +9 @@\n-c\n+d\n")
    quoted = ('diff --git "a/tests/t\\303\\251st.py" "b/tests/t\\303\\251st.py"\n--- "a/tests/t\\303\\251st.py"\n'
              '+++ "b/tests/t\\303\\251st.py"\n@@ -1 +1 @@\n-x\n+y\n')
    ren = "diff --git a/old.py b/tests/test_add.py\nsimilarity index 100%\nrename from old.py\nrename to tests/test_add.py\n"
    kept, files, hunks = SW.strip(src + edit2 + quoted + ren, tp2)
    assert kept == src and (files, hunks) == (3, 4)
    assert SW.strip(src, tp) == (src, 0, 0)


def test_strip_drops_and_counts_test_patch_sections(fx, monkeypatch):
    check_strip(SW, SE, RP, fx, monkeypatch)


# ---------- (e)/(f) the predictions file, the harness, INVALID on every failure --------------------------------------

def check_resolved(SW, SE, RP, fx, mp):
    ok, rep = SW.evaluate(fx.dataset, I1, "aob-A", fx.insts[I1]["patch"], "r1", fx.root / "h-gold")
    assert ok is True and SW.f2p(rep) == (1, 1)
    ok, rep = SW.evaluate(fx.dataset, I1, "aob-A", SW.NOOP, "r2", fx.root / "h-noop")
    assert ok is False and SW.f2p(rep) == (0, 1)
    p = json.loads((fx.root / "h-gold" / "predictions.jsonl").read_text())
    assert p == {"instance_id": I1, "model_name_or_path": "aob-A", "model_patch": fx.insts[I1]["patch"]}
    h = fx.calls("harness")[0]
    assert h[1:] == ["-m", "swebench.harness.run_evaluation", "--dataset_name", str(fx.dataset.resolve()),
                     "--predictions_path", str(fx.root / "h-gold" / "predictions.jsonl"), "--instance_ids", I1,
                     "--run_id", "r1", "--max_workers", "1", "--timeout", "1800"]


def test_resolved_and_unresolved_are_parsed(fx, monkeypatch):
    check_resolved(SW, SE, RP, fx, monkeypatch)


def check_invalid(mode, SW, SE, RP, fx, mp):
    mp.setenv("FAKE_HARNESS", mode)
    try:
        with pytest.raises(SW.EnvError):
            SW.evaluate(fx.dataset, I1, "aob-A", fx.insts[I1]["patch"], "r1", fx.root / f"h-{mode}")
    finally:
        mp.delenv("FAKE_HARNESS")


HARNESS_FAILS = ("exit1", "noreport", "badjson", "missing")


@pytest.mark.parametrize("mode", HARNESS_FAILS)
def test_every_harness_failure_is_an_env_error(fx, monkeypatch, mode):
    check_invalid(mode, SW, SE, RP, fx, monkeypatch)


def test_a_stale_report_is_never_read(fx):
    SW.evaluate(fx.dataset, I1, "aob-A", fx.insts[I1]["patch"], "r1", fx.root / "h")
    with pytest.raises(SW.EnvError, match="harness dir"):
        SW.evaluate(fx.dataset, I1, "aob-A", fx.insts[I1]["patch"], "r1", fx.root / "h")


def write_report(cwd, rep, iid=I1):
    d = Path(cwd) / "logs" / "run_evaluation" / "r1" / "aob-A" / iid
    d.mkdir(parents=True)
    (d / "report.json").write_text(json.dumps({iid: rep}))


GOOD_ST = {"FAIL_TO_PASS": {"success": ["t::a"], "failure": []}, "PASS_TO_PASS": {"success": [], "failure": []}}
BAD_REPORTS = {
    "not-applied-false": {"resolved": False, "patch_successfully_applied": False},       # the reviewer's input
    "not-applied-true": {"resolved": True, "patch_successfully_applied": False},         # the reviewer's variant
    "no-applied-field": {"resolved": True, "tests_status": GOOD_ST},
    "no-tests-status": {"resolved": True, "patch_successfully_applied": True},
    "no-f2p": {"resolved": True, "patch_successfully_applied": True,
               "tests_status": {"PASS_TO_PASS": GOOD_ST["PASS_TO_PASS"]}},
    "empty-f2p": {"resolved": True, "patch_successfully_applied": True, "tests_status": {
        "FAIL_TO_PASS": {"success": [], "failure": []}, "PASS_TO_PASS": {"success": [], "failure": []}}},
    "resolved-contradicts-tests": {"resolved": True, "patch_successfully_applied": True, "tests_status": {
        "FAIL_TO_PASS": {"success": [], "failure": ["t::a"]}, "PASS_TO_PASS": {"success": [], "failure": []}}},
}


def check_report_evidence(SW, SE, RP, fx, mp):
    for name, rep in BAD_REPORTS.items():
        write_report(fx.root / name, rep)
        with pytest.raises(SW.EnvError):
            SW.report(fx.root / name, "r1", "aob-A", I1)
    write_report(fx.root / "good", {"resolved": True, "patch_successfully_applied": True, "tests_status": GOOD_ST})
    assert SW.report(fx.root / "good", "r1", "aob-A", I1)[0] is True
    write_report(fx.root / "fail", {"resolved": False, "patch_successfully_applied": True, "tests_status": dict(
        GOOD_ST, FAIL_TO_PASS={"success": [], "failure": ["t::a"]})})
    assert SW.report(fx.root / "fail", "r1", "aob-A", I1)[0] is False             # a genuine FAIL is still a FAIL


def test_a_verdict_needs_the_patch_applied_and_the_tests_evidence(fx, monkeypatch):
    check_report_evidence(SW, SE, RP, fx, monkeypatch)


@pytest.mark.parametrize("mode", ("notapplied-true", "noevidence"))
def test_the_harness_with_no_evidence_is_an_env_error(fx, monkeypatch, mode):
    check_invalid(mode, SW, SE, RP, fx, monkeypatch)


def check_workspace_steps(SW, SE, RP, fx, mp):
    for mode, why in (("rmfail", "docker rm"), ("cpfail+rmfail", "docker cp")):
        mp.setenv("FAKE_DOCKER", mode)
        try:
            with pytest.raises(SW.EnvError, match=why):
                SW.workspace(fx.insts[I1], fx.root)
        finally:
            mp.delenv("FAKE_DOCKER")


def test_a_failed_docker_rm_is_an_env_error(fx, monkeypatch):
    check_workspace_steps(SW, SE, RP, fx, monkeypatch)


# ---------- analyze.py: FLAGGED (PREREGISTRATION: > 10% INVALID of the tasks started in either arm) -----------------

def flag_rows(path, n=20, invalid=(3, 3), not_run=0):
    """n tasks; per arm the first invalid[i] rows are INVALID, then not_run rows not-run, the rest INCOMPLETE."""
    rows = []
    for k in range(n):
        for i, arm in enumerate("AB"):
            out = ("INVALID" if k < invalid[i] else "not-run: wall-cap" if k < invalid[i] + not_run else "INCOMPLETE")
            rows.append({"run_id": "r", "task_id": f"calc__calc-{k}", "pack_sha": "p", "arm": arm,
                         "user": "noaos" if arm == "A" else "yesaos", "pass": None, "outcome": out, "reason": "x"})
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def check_flagged(AN, fx):
    sha = AN.CLAIM_RULE_SHA
    res = AN.analyze(flag_rows(fx.root / "f1.jsonl"), sha)                        # the reviewer's input: 3 of 20, both arms
    assert res["verdict"] == "FLAGGED" and res["claims"] == [] and res["flagged"] == {"A": [3, 20], "B": [3, 20]}, res
    assert "FLAGGED" in AN.report(res).splitlines()[-1] and "no claim" in AN.report(res).splitlines()[-1]
    assert AN.analyze(flag_rows(fx.root / "f2.jsonl", invalid=(0, 3)), sha)["verdict"] == "FLAGGED"     # EITHER arm
    assert AN.analyze(flag_rows(fx.root / "f3.jsonl", invalid=(2, 2)), sha)["verdict"] == "PILOT"       # 10% exactly: no
    assert AN.analyze(flag_rows(fx.root / "f4.jsonl", invalid=(1, 1), not_run=8), sha)["verdict"] == "PILOT"
    res = AN.analyze(flag_rows(fx.root / "f5.jsonl", invalid=(2, 2), not_run=10), sha)                 # 2 of 10 started
    assert res["verdict"] == "FLAGGED" and res["flagged"] == {"A": [2, 10], "B": [2, 10]}, res


def test_analyzer_flags_more_than_ten_percent_invalid(fx):
    import analyze
    check_flagged(analyze, fx)
    r = subprocess.run([sys.executable, str(ROOT / "repro" / "analyze.py"), str(fx.root / "f1.jsonl"),
                        "--claim-rule-sha", analyze.CLAIM_RULE_SHA], capture_output=True, text=True)
    assert r.returncode == 0 and "FLAGGED" in r.stdout and "CLAIM:" not in r.stdout, r.stdout + r.stderr


# ---------- eligibility ---------------------------------------------------------------------------------------------

def check_elig(SW, SE, RP, fx, mp):
    work = fx.root / "work"
    work.mkdir(exist_ok=True)
    assert SE.check(fx.dataset, fx.insts[I1], work) == "eligible"
    assert SE.check(fx.dataset, fx.insts[I2], work) == "gold patch not resolved by the official harness"
    assert SE.check(fx.dataset, fx.insts[I3], work) == \
        "no-fix: 1 of 1 FAIL_TO_PASS tests pass with the test_patch and no fix"
    nofix = [h for h in fx.calls("harness") if "aob-elig-nofix-" + I1 in h]
    pred = json.loads(Path(nofix[0][nofix[0].index("--predictions_path") + 1]).read_text())
    assert pred["model_patch"] == SW.NOOP                           # the test_patch only: no fix
    mp.setenv("FAKE_DOCKER", "noimage")
    assert SE.check(fx.dataset, fx.insts[I1], work).startswith("no usable image: ")
    mp.delenv("FAKE_DOCKER")
    mp.setenv("FAKE_HARNESS", "badjson")
    assert SE.check(fx.dataset, fx.insts[I1], work).startswith("gold: harness error: ")
    mp.delenv("FAKE_HARNESS")


def test_eligibility_both_conditions(fx, monkeypatch):
    check_elig(SW, SE, RP, fx, monkeypatch)


def test_eligibility_record_resumes_and_stops_at_n(fx):
    out, said = fx.root / "elig.json", []
    order = SW.order(fx.insts)[0]
    assert SE.main(["--dataset", str(fx.dataset), "--out", str(out)], said.append) == 0      # dry run
    assert "DRY RUN" in said[-1] and not fx.calls("harness") and not fx.calls("docker") and not out.exists()
    assert SE.main(["--dataset", str(fx.dataset), "--out", str(out), "--prefix", "1", "--go"], said.append) == 0
    rec = json.loads(out.read_text())
    assert list(rec["ids"]) == order[:1] and rec["seed"] == SW.SEED
    assert rec["dataset_sha256"] == SW.sha256(fx.dataset) and rec["order_sha256"] == SW.order(fx.insts)[1]
    for _ in range(2):                                                       # resumed, then nothing left to do
        assert SE.main(["--dataset", str(fx.dataset), "--out", str(out), "--n", "1", "--go"], said.append) == 0
    rec = json.loads(out.read_text())["ids"]
    assert sum(v == "eligible" for v in rec.values()) == 1
    assert list(rec) == order[:order.index(I1) + 1]                          # stopped at the first eligible
    runs = [h[h.index("--run_id") + 1] for h in fx.calls("harness")]
    looks = [c[-1] for c in fx.calls("docker") if c[1:3] == ["image", "inspect"]]
    assert len(runs) == len(set(runs)) and sorted(looks) == sorted(SW.image(i) for i in rec)   # each id decided once
    assert SE.sample(order, rec, 1) == ([I1], {i: rec[i] for i in order[:order.index(I1)]})
    with pytest.raises(ValueError, match="not decided"):
        SE.sample(order, {}, 1)
    with pytest.raises(ValueError, match="only 1"):
        SE.sample(order, dict(rec, **{i: "x" for i in order if i not in rec}), 2)
    other = fx.root / "other.jsonl"
    other.write_text(fx.dataset.read_text().replace("Make add", "Please make add"))
    assert SE.main(["--dataset", str(other), "--out", str(out)], said.append) == 2 and "bound to another" in said[-1]


# ---------- run_pair --swebench: the per-arm flow -------------------------------------------------------------------

class Proc:
    def __init__(self, head, data, clock, silent):
        self.lines = [head] + data.splitlines(keepends=True)
        self.clock, self.silent, self.err, self.signals = clock, silent, b"", []

    def readline(self, timeout):
        if self.silent and len(self.lines) <= 1:
            if self.lines:
                return self.lines.pop(0)
            self.clock.t += timeout or 1
            return None
        return self.lines.pop(0) if self.lines else b""

    def signal(self, sig):
        self.signals.append(sig)

    def wait(self, timeout):
        return 0


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        self.t += 1.0
        return self.t


def stream(model=RP.STARTING_MODEL):
    ev = [{"type": "system", "subtype": "init"},
          {"type": "assistant", "message": {"id": "msg_1", "model": model, "content": [], "usage": {
              "input_tokens": 100, "output_tokens": 50, "cache_read_input_tokens": 0,
              "cache_creation_input_tokens": 0}}},
          {"type": "result", "subtype": "success", "num_turns": 1, "total_cost_usd": 0.5, "modelUsage": {
              model: {"inputTokens": 100, "outputTokens": 50, "cacheReadInputTokens": 0,
                                  "cacheCreationInputTokens": 0, "contextWindow": 200000}}}]
    return "".join(json.dumps(e) + "\n" for e in ev).encode()


class Arms:
    """The runner AND the spawn of run_pair under --launcher ssh: snap answers a fixed snapshot; ws and diff run
    aob-arm's own verbs in-process against a tmp home per arm; run applies the arm's scripted edit to its ws."""

    def __init__(self, rp, root, clock, act):
        self.rp, self.clock, self.act, self.verbs, self.fail = rp, clock, act, [], {}
        self.served, self.argvs = {}, []           # served: the model per arm user (default the run's default start)
        self.homes = {u: root / "homes" / u for _, u in RP.ARMS}
        for h in self.homes.values():
            h.mkdir(parents=True, exist_ok=True)

    def user(self, argv):
        u = argv[5].split("@")[0]
        assert argv == self.rp.arm_argv(u), argv
        return u

    def __call__(self, argv, stdin=b"", timeout=None):
        if argv[0] != self.rp.SSH:
            return 0, b"", b""
        u, req = self.user(argv), json.loads(stdin)
        self.verbs.append((u, req["verb"]))
        if (u, req["verb"]) in self.fail:
            return 1, b"", self.fail[(u, req["verb"])]
        if req["verb"] == "snap":
            return 0, json.dumps({"user": u, "snap": {}}).encode() + b"\n", b""
        out = getattr(ARM, req["verb"])(u, str(self.homes[u]), "/bin/sh", req)
        return 0, json.dumps(out).encode() + b"\n", b""

    def spawn(self, argv, stdin):
        u, req = self.user(argv), json.loads(stdin)
        self.verbs.append((u, "run"))
        self.argvs.append((u, req["argv"]))
        assert req["prepared"] is True and req["files"] == {}
        assert req["argv"][:3] == ["claude", "-p", PROBLEM]                # the problem statement only, verbatim
        ws = self.homes[u] / "aob-smoke" / req["rid"] / "ws"
        assert (ws / ".git").is_dir()
        act = self.act.get(u, "fix")
        if "fix" in act:
            (ws / "calc.py").write_text(FIXED)
        if "tests" in act:
            (ws / "tests" / "test_add.py").write_text("def test_add():\n    pass\n")
        return Proc((self.rp.START % req["rid"]).encode(), b"" if act == "silent" else
                    stream(self.served.get(u, RP.STARTING_MODEL)), self.clock,
                    act == "silent")



def swe_run(RP, fx, mp, act, extra=(), n=1, elig=None, fail=None, served=None):
    mp.setattr(RP, "ensure_cmd", lambda: None)
    mp.setattr(RP, "auth_preflight", lambda r, s: [])
    mp.setattr(RP, "preflight", lambda r, u, subscription=False: ([], {}, None))
    mp.setattr(RP.SW, "N_RUN1", n)
    e = fx.root / "elig.json"
    order, osha = RP.SW.order(fx.insts)
    RP.SE.write(e, RP.SW.sha256(fx.dataset), osha, elig or {I3: "no-fix: x", I1: "eligible", I2: "gold: y"})
    clock, said = Clock(), []
    arms = Arms(RP, fx.root, clock, act)
    arms.fail.update(fail or {})
    arms.served.update(served or {})
    rc = RP.main(["--swebench", str(fx.dataset), "--elig", str(e), "--launcher", "ssh", "--out", "out", *extra],
                 runner=arms, say=said.append, spawn=arms.spawn, clock=clock)
    rows = [json.loads(x) for x in Path("out/results.jsonl").read_text().splitlines()] \
        if Path("out/results.jsonl").exists() else []
    return rc, rows, "\n".join(said), arms


def by_arm(rows):
    return {r["arm"]: r for r in rows}


def check_pass_and_strip(RP, fx, mp):
    rc, rows, out, arms = swe_run(RP, fx, mp, {"noaos": "fix", "yesaos": "fix+tests"}, ["--go"])
    a, b = by_arm(rows)["A"], by_arm(rows)["B"]
    assert rc == 0 and (a["outcome"], b["outcome"]) == ("PASS", "PASS"), out
    assert a["pass"] is True and (a["met"], a["total"]) == (1, 1)
    assert (a["test_patch_files_dropped"], b["test_patch_files_dropped"], b["test_patch_hunks_dropped"]) == (0, 1, 1)
    assert "tests/test_add.py" in Path(f"out/{I1}/prediction-yesaos.diff").read_text()
    preds = json.loads(Path(f"out/{I1}/harness-yesaos/predictions.jsonl").read_text())
    assert "tests/test_add.py" not in preds["model_patch"] and "+    return a + b" in preds["model_patch"]
    rec = json.loads(Path("out/run.json").read_text())
    assert rec["mode"] == "swebench" and rec["order"] == [I1] and rec["seed"] == 20261123
    assert rec["pre_run_excluded"] == {i: v for i, v in {I3: "no-fix: x", I2: "gold: y"}.items()
                                       if RP.SW.order(fx.insts)[0].index(i) < RP.SW.order(fx.insts)[0].index(I1)}
    assert a["pack_sha"] == rec["dataset_sha256"] == RP.SW.sha256(fx.dataset)
    steps = [(i, x) for i, x in enumerate(arms.verbs) if x[1] != "snap"]
    assert [x for _, x in steps] == [(u, v) for u in ("noaos", "yesaos") for v in ("ws", "run", "diff")]
    assert all(arms.verbs[i - 2:i] == [("noaos", "snap"), ("yesaos", "snap")] for i, _ in steps)   # both snapped
    assert all(h[h.index("--max_workers") + 1] == "1" for h in fx.calls("harness"))
    return rows


def test_swebench_run_pass_rows_strip_and_record(fx, monkeypatch):
    rows = check_pass_and_strip(RP, fx, monkeypatch)
    import analyze
    p = Path("out/results.jsonl")
    assert [r["task_id"] for r in analyze.load(p)] == [r["task_id"] for r in rows]   # the rows analyze.py reads
    r = subprocess.run([sys.executable, str(ROOT / "repro" / "analyze.py"), str(p), "--claim-rule-sha",
                        RP.CLAIM_RULE_SHA], capture_output=True, text=True)
    assert r.returncode == 0 and "PILOT" in r.stdout and "CLAIM:" not in r.stdout, r.stdout + r.stderr


def check_timeout_fail(RP, fx, mp):
    rc, rows, out, _ = swe_run(RP, fx, mp, {"noaos": "silent"}, ["--go", "--task-timeout-min", "1"])
    a, b = by_arm(rows)["A"], by_arm(rows)["B"]
    assert a["outcome"] == "FAIL" and a["pass"] is False and a["timeout"] is True and not a.get("wall_capped"), a
    assert a["reason"] == "task-timeout: 60 s" and not Path(f"out/{I1}/prediction-noaos.diff").exists()
    assert b["outcome"] == "PASS"
    assert len(fx.calls("harness")) == 1                                    # the timed-out arm is never graded


def test_task_timeout_is_a_fail(fx, monkeypatch):
    check_timeout_fail(RP, fx, monkeypatch)


def check_wall_incomplete(RP, fx, mp):
    rc, rows, out, _ = swe_run(RP, fx, mp, {"noaos": "silent"}, ["--go", "--wall-cap-h", "0.02"])
    a, b = by_arm(rows)["A"], by_arm(rows)["B"]
    assert a["outcome"] == "INCOMPLETE" and a["pass"] is None and a["wall_capped"] is True, a
    assert b["outcome"] == "not-run: wall-cap" and b["pass"] is None
    assert "WALL CAP" in out and not fx.calls("harness")


def test_wall_cap_is_incomplete(fx, monkeypatch):
    check_wall_incomplete(RP, fx, monkeypatch)


def check_row_invalid(mode, RP, fx, mp):
    mp.setenv("FAKE_HARNESS", mode)
    try:
        rc, rows, out, _ = swe_run(RP, fx, mp, {}, ["--go"])
    finally:
        mp.delenv("FAKE_HARNESS")
    for r in rows:
        assert r["outcome"] == "INVALID" and r["pass"] is None and r["reason"].startswith("harness: "), r


@pytest.mark.parametrize("mode", HARNESS_FAILS)
def test_a_harness_failure_makes_the_row_invalid(fx, monkeypatch, mode):
    check_row_invalid(mode, RP, fx, monkeypatch)


def test_a_workspace_failure_is_invalid_for_both_arms_and_runs_no_agent(fx, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER", "cpfail")
    rc, rows, out, arms = swe_run(RP, fx, monkeypatch, {}, ["--go"])
    assert [r["outcome"] for r in rows] == ["INVALID", "INVALID"] and all("docker cp" in r["reason"] for r in rows), [r["reason"] for r in rows]
    assert not [v for _, v in arms.verbs if v == "run"] and len(fx.calls("docker")) == 3        # tried once


def check_ws_failures(RP, fx, mp):
    mp.setenv("FAKE_DOCKER", "rmfail")
    rc, rows, out, arms = swe_run(RP, fx, mp, {}, ["--go"])
    assert [r["outcome"] for r in rows] == ["INVALID", "INVALID"] and all("docker rm" in r["reason"] for r in rows), \
        [r["reason"] for r in rows]
    assert not [v for _, v in arms.verbs if v in ("ws", "run")]                     # nothing on a half-made workspace
    mp.delenv("FAKE_DOCKER")
    full = b"tar: ./x: Cannot write: No space left on device\n"
    for verb in ("ws", "diff"):
        shutil.rmtree("out")
        rc, rows, out, arms = swe_run(RP, fx, mp, {"noaos": "fix", "yesaos": "fix"}, ["--go"],
                                      fail={("noaos", verb): full})
        a, b = by_arm(rows)["A"], by_arm(rows)["B"]
        assert rc == 0 and (a["outcome"], a["pass"], b["outcome"]) == ("INVALID", None, "PASS"), (rc, rows, out)
        assert f"{verb} step" in a["reason"] and "No space left on device" in a["reason"], a["reason"]
        assert ("noaos", "run") not in arms.verbs or verb == "diff"
    shutil.rmtree("out")
    import errno
    real_mkdtemp = RP.tempfile.mkdtemp
    mp.setattr(RP.tempfile, "mkdtemp", lambda **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    rc, rows, out, arms = swe_run(RP, fx, mp, {}, ["--go"])
    assert [r["outcome"] for r in rows] == ["INVALID", "INVALID"] and "No space left" in rows[0]["reason"], rows
    mp.setattr(RP.tempfile, "mkdtemp", real_mkdtemp)
    shutil.rmtree("out")
    mp.setattr(RP.SW, "pack_tree", lambda *a: (_ for _ in ()).throw(PermissionError(13, "Permission denied")))
    rc, rows, out, arms = swe_run(RP, fx, mp, {}, ["--go"])
    assert [r["outcome"] for r in rows] == ["INVALID", "INVALID"] and "Permission denied" in rows[0]["reason"], rows


def test_every_workspace_step_failure_is_invalid_for_that_arm(fx, monkeypatch):
    check_ws_failures(RP, fx, monkeypatch)


def test_an_empty_prediction_is_a_fail_without_the_harness(fx, monkeypatch):
    rc, rows, out, _ = swe_run(RP, fx, monkeypatch, {"noaos": "none", "yesaos": "tests"}, ["--go"])
    a, b = by_arm(rows)["A"], by_arm(rows)["B"]
    assert (a["outcome"], a["reason"]) == ("FAIL", "empty prediction")
    assert (b["outcome"], b["reason"], b["test_patch_files_dropped"]) == \
        ("FAIL", "empty prediction after the test_patch strip", 1)
    assert not fx.calls("harness")


def test_dry_run_prints_every_command_and_runs_nothing(fx, monkeypatch):
    rc, rows, out, arms = swe_run(RP, fx, monkeypatch, {})
    assert rc == 0 and "DRY RUN" in out and not rows and not arms.verbs and not Path("out").exists()
    assert not fx.calls("docker") and not fx.calls("harness")
    for c in SW.docker_argvs(I1, dst="<tmp>/testbed"):
        assert shlex.join(c) in out
    for arm in ("A", "B"):
        assert f"--run_id 2" in out and f"-{arm} --max_workers 1 --timeout 1800" in out
    assert "python -m swebench.harness.run_evaluation --dataset_name " + str(fx.dataset.resolve()) in out
    assert "{verb: ws, rid, tar}" in out and "{verb: diff, rid, base}" in out and "pre-flight" in out


def test_the_run_refuses_an_undecided_gap_or_another_seed(fx, monkeypatch):
    order = SW.order(fx.insts)[0]
    rc, _, out, _ = swe_run(RP, fx, monkeypatch, {}, elig={i: "eligible" for i in order[1:]})
    assert rc == 2 and "not decided" in out
    rc, _, out, _ = swe_run(RP, fx, monkeypatch, {}, ["--seed", "20261122"])
    assert rc == 2 and "20261123" in out


# ---------- --starting-model in SWE-bench mode (§1j/§1k) -----

def model_of(argv):
    return argv[argv.index("--model") + 1]


def check_swe_start(RP, fx, mp, start, extra=()):
    rc, rows, out, arms = swe_run(RP, fx, mp, {}, ["--go", *extra], served={"noaos": start, "yesaos": start})
    rec = json.loads(Path("out/run.json").read_text())
    assert rc == 0 and [r["outcome"] for r in rows] == ["PASS", "PASS"], out
    assert rec["starting_model"] == rec["model"] == model_of(rec["argv"]) == start
    assert rec["allowed_a"] == sorted({start, RP.budget.SMALL_FAST}) and rec["price_source"] in ("card", "public-page")
    assert len(rec["starting_model_row"]) == 5
    assert [u for u, _ in arms.argvs] == ["noaos", "yesaos"] and {model_of(a) for _, a in arms.argvs} == {start}
    assert all(r["starting_model"] == start for r in rows)
    assert f"starting model {start} in both arms" in out
    return rec


def test_swebench_starts_both_arms_on_the_default_fable_5_2(fx, monkeypatch):
    assert RP.STARTING_MODEL == "claude-fable-5-2"
    check_swe_start(RP, fx, monkeypatch, "claude-fable-5-2")


def test_swebench_takes_another_start_as_a_flag(fx, monkeypatch):
    check_swe_start(RP, fx, monkeypatch, "claude-opus-5-5", ["--starting-model", "claude-opus-5-5"])


@pytest.mark.parametrize("model,why", [("claude-nope-9", "has no price"), ("claude-opus-4-1", "not a model of arm B")])
def test_swebench_refuses_an_unpriceable_or_off_set_start_at_0(fx, monkeypatch, model, why):
    rc, rows, out, arms = swe_run(RP, fx, monkeypatch, {}, ["--go", "--starting-model", model])
    assert rc == 2 and "REFUSED ($0, before task 1)" in out and why in out, out
    assert not rows and not arms.verbs and not Path("out").exists() and not fx.calls("docker")


def test_swebench_stops_the_run_on_an_out_of_set_served_model(fx, monkeypatch):
    elig = {i: "eligible" for i in SW.order(fx.insts)[0]}
    rc, rows, out, arms = swe_run(RP, fx, monkeypatch, {}, ["--go"], n=2, elig=elig,
                                  served={"noaos": "claude-sonnet-5"})   # in B's set, not in A's at the Fable start
    first, then = json.loads(Path("out/run.json").read_text())["order"]
    got = [(r["task_id"], r["arm"], r["outcome"]) for r in rows]
    assert rc == 3 and got == [(first, "A", "INVALID"), (first, "B", "not-run: served-outside"),
                               (then, "A", "not-run: served-outside"), (then, "B", "not-run: served-outside")], got
    assert rows[0]["reason"].startswith(RP.OUT_OF_SET_WHY) and "claude-sonnet-5" in rows[0]["reason"]
    assert json.loads(Path("out/run.json").read_text())["stopped"].startswith("served-outside")
    assert [v for u, v in arms.verbs if v != "snap"] == ["ws", "run"] and not fx.calls("harness")


# ---------- mutants: each rule's check goes RED on a mutated copy -----------------------------------------------------

def mutated(path, name, old, new, **inject):
    src = Path(path).read_text()
    assert src.count(old) == 1, old
    mod = types.ModuleType(name)
    mod.__file__ = str(path)
    mod.__dict__.update(inject)
    exec(compile(src.replace(old, new), str(path), "exec"), mod.__dict__)
    return mod


SWP, SEP, RPP = KIT / "swebench.py", KIT / "swebench_elig.py", ROOT / "mac_smoke" / "run_pair.py"
KIT_MUTANTS = {
    "order-seed": (check_order, SWP, "SEED = 20261123", "SEED = 20261122"),
    "order-unsorted": (check_order, SWP, "out = sorted(ids)", "out = list(ids)"),
    "ws-pulls": (check_workspace, SWP, '[DOCKER, "create", "--pull", "never", image(iid)]',
                 '[DOCKER, "create", image(iid)]'),
    "ws-untracked": (check_workspace, SWP, 'git(src, "ls-files", "-z")', 'git(src, "ls-files", "-z", "-co")'),
    "ws-any-head": (check_workspace, SWP, "    if head != base:\n", "    if False:\n"),
    "strip-keeps": (check_strip, SWP, "if paths & tests:", "if False:"),
    "strip-count": (check_strip, SWP, 'hunks += max(1, sum(1 for line in text.splitlines() if line.startswith("@@ ")))',
                    "hunks += 1"),
    "strip-quoted": (check_strip, SWP, "if not (len(p) >= 2 and p[0] == p[-1] == '\"'):", "if True:"),
    "resolved-always": (check_resolved, SWP, 'return r["resolved"], r', "return True, r"),
    "harness-rc": (lambda *a: check_invalid("exit1", *a), SWP, "if rc != 0:\n        raise EnvError(f\"the harness",
                   "if rc is None:\n        raise EnvError(f\"the harness"),
    "harness-noreport": (lambda *a: check_invalid("noreport", *a), SWP,
                         'except FileNotFoundError:\n        raise EnvError(f"the harness wrote no report for {iid}")',
                         "except FileNotFoundError:\n        return False, {}"),
    "harness-badjson": (lambda *a: check_invalid("badjson", *a), SWP,
                        'except (OSError, ValueError) as e:\n        raise EnvError',
                        'except (OSError, ValueError) as e:\n        return False, {}\n        raise EnvError'),
    "harness-missing": (lambda *a: check_invalid("missing", *a), SWP,
                        "r = d.get(iid) if isinstance(d, dict) else None",
                        "r = next(iter(d.values())) if isinstance(d, dict) else None"),
    "report-applied": (check_report_evidence, SWP, 'if r.get("patch_successfully_applied") is not True:',
                       "if False:"),
    "report-tests-ran": (check_report_evidence, SWP, 'isinstance(t.get("failure"), list)):\n            raise EnvError(f"the '
                         'report has no tests_status', 'isinstance(t.get("failure"), list)) or True:\n            pass\n'
                         '        if 0:\n            raise EnvError(f"the report has no tests_status'),
    "report-f2p-empty": (check_report_evidence, SWP, "if f2p_total == 0:", "if False:"),
    "report-resolved-agrees": (check_report_evidence, SWP, 'if r["resolved"] != (not any(t["failure"] for t in '
                               'sides.values())):', "if False:"),
    "ws-rm-ignored": (check_workspace_steps, SWP, "    if rc != 0:\n        raise EnvError(f\"docker rm -f",
                      "    if False:\n        raise EnvError(f\"docker rm -f"),
    "elig-gold": (check_elig, SEP, "    if not ok:\n", "    if False:\n"),
    "elig-nofix": (check_elig, SEP, "    if passed:\n", "    if False:\n"),
}


@pytest.mark.parametrize("name", sorted(KIT_MUTANTS))
def test_mutant_kit_rule_goes_red(fx, monkeypatch, name):
    check, path, old, new = KIT_MUTANTS[name]
    if path == SWP:
        sw = mutated(SWP, "swebench_mut", old, new)
        se = mutated(SEP, "swebench_elig_mut", "import swebench as SW  # noqa: E402",
                     "SW = SW  # noqa: E402", SW=sw)
    else:
        sw, se = SW, mutated(SEP, "swebench_elig_mut", old, new)
    with pytest.raises((Exception, pytest.fail.Exception)):       # the check (which passes on the real files) fails
        check(sw, se, RP, fx, monkeypatch)


RP_MUTANTS = {
    "timeout-graded": (check_timeout_fail, 'if not finished:\n        return row\n    changed = snap_changes(runner, '
                       'start)\n    if changed:\n        raise Refused("; ".join(changed))\n    got, why = ',
                       'changed = snap_changes(runner, start)\n    if changed:\n        raise Refused("; ".join(changed))'
                       '\n    got, why = '),
    "wall-not-incomplete": (check_wall_incomplete, '    if row.get("wall_capped"):\n        return dict(row, '
                            'outcome="INCOMPLETE"', '    if False:\n        return dict(row, outcome="INCOMPLETE"'),
    "harness-error-graded": (lambda RP, fx, mp: check_row_invalid("exit1", RP, fx, mp),
                             'return dict(row, outcome="INVALID", reason=f"harness: {e}", **{"pass": None})',
                             'return dict(row, outcome="FAIL", reason=f"harness: {e}", **{"pass": False})'),
    "ws-step-stops-run": (check_ws_failures, "    except Refused as e:\n        return None, str(e)",
                          "    except OSError as e:\n        return None, str(e)"),
    "ws-oserror-escapes": (check_ws_failures, "except (SW.EnvError, OSError) as e:\n        return {\"error\"",
                           "except SW.EnvError as e:\n        return {\"error\""),
    "ws-tmpdir-escapes": (check_ws_failures, "    except OSError as e:\n        return {\"error\": f\"workspace: temp dir",
                          "    except KeyError as e:\n        return {\"error\": f\"workspace: temp dir"),
    "strip-not-applied": (check_pass_and_strip, 'SW.evaluate(dataset, inst["instance_id"], f"aob-{arm}", kept,',
                          'SW.evaluate(dataset, inst["instance_id"], f"aob-{arm}", raw.decode(),'),
}


@pytest.mark.parametrize("name", sorted(RP_MUTANTS))
def test_mutant_run_pair_rule_goes_red(fx, monkeypatch, name):
    check, old, new = RP_MUTANTS[name]
    rp = mutated(RPP, "run_pair_mut", old, new)
    with pytest.raises((Exception, pytest.fail.Exception)):
        check(rp, fx, monkeypatch)


ANP = ROOT / "repro" / "analyze.py"
AN_MUTANTS = {
    "flagged-off": ('    if any(bad * 10 > total for bad, total in flagged.values()):',
                    '    if False:'),
    "flagged-one-arm": ('    if any(bad * 10 > total for bad, total in flagged.values()):',
                        '    if flagged["A"][0] * 10 > flagged["A"][1]:'),
    "flagged-at-ten": ('bad * 10 > total for', 'bad * 10 >= total for'),
    "flagged-not-run-counted": ('not str(r.get("outcome") or "").startswith("not-run")]', 'True]'),
}


@pytest.mark.parametrize("name", sorted(AN_MUTANTS))
def test_mutant_analyzer_flagged_goes_red(fx, name):
    old, new = AN_MUTANTS[name]
    an = mutated(ANP, "analyze_mut", old, new)
    with pytest.raises((Exception, pytest.fail.Exception)):
        check_flagged(an, fx)


# ---------- standalone: stdlib or a kit module only -----------------------------------------------------------------

def imports(path):
    out = set()
    for n in ast.walk(ast.parse(Path(path).read_text())):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            assert n.level == 0, f"{path}: a relative import"
            out.add(n.module.split(".")[0])
    return out


def test_the_new_files_import_only_stdlib_and_kit_modules():
    kit = {p.stem for p in KIT.glob("*.py")}
    for f in (SWP, SEP):
        got = imports(f)
        bad = {m for m in got if m not in sys.stdlib_module_names and m not in kit}
        assert not bad, (f, bad)
    assert imports(SWP) <= set(sys.stdlib_module_names) and imports(SEP) - set(sys.stdlib_module_names) == {"swebench"}
    for f in (SWP, SEP):                                       # and they run on their own: no repo on sys.path
        r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(KIT)!r}); "
                            f"before = set(sys.modules); import {f.stem}; ok = set(sys.stdlib_module_names) | set({sorted(kit)!r}); "
                            "print(sorted(m for m in set(sys.modules) - before if m.split('.')[0] not in ok "
                            "and not m.startswith('_')))"], capture_output=True, text=True, cwd="/")
        assert r.returncode == 0 and r.stdout.strip() == "[]", r.stderr


def test_the_pinned_arm_command_is_this_file():
    assert RP.sha256(RP.CMD) == RP.CMD_SHA256
