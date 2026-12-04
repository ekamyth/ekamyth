"""SWE-bench Verified, Run 1 of the public Agent OS Benchmark (PREREGISTRATION): the runner-side half of each
(task, arm), stdlib only, importing nothing but kit modules. run_pair.py --swebench and swebench_elig.py call it.

(a) order: the dataset's ids SORTED, then shuffled ONCE with random.Random(20261123).
(b) workspace: the repo at base_commit from the instance's OFFICIAL image, never the network (`docker create --pull
    never`, `docker cp <c>:/testbed`, `docker rm -f`): its TRACKED files (no history), as a tar.gz the arm's own
    command unpacks into a fresh workspace only that arm can read or write.
(c) the prediction is the arm's `git diff` against that base (cmd/aob-arm's diff verb).
(d) strip: every file section of the prediction that touches a test_patch file is DROPPED, and counted.
(e) predictions JSONL in the official format; (f) the official harness, its report parsed for `resolved`. Any Docker,
    workspace or harness failure (a non-zero exit, a timeout, no report, a report that is not JSON or lacks the instance
    or its bool `resolved`, a patch that did not apply, a report without the tests-ran evidence, a failed docker
    create/cp/rm) raises EnvError: the row is INVALID, never a PASS or a FAIL."""
import hashlib
import io
import json
import os
import random
import re
import stat
import subprocess
import tarfile
from pathlib import Path

SEED = 20261123
N_RUN1 = 20
FIELDS = ("instance_id", "repo", "base_commit", "problem_statement", "patch", "test_patch")
IID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SHA1 = re.compile(r"^[0-9a-f]{40}$")
CID = re.compile(r"^[0-9a-f]{12,64}$")
IMAGE = "swebench/sweb.eval.x86_64.{}:latest"   # the harness's own instance image name (namespace swebench)
DOCKER = "docker"
TESTBED = "/testbed"
HARNESS = ("python", "-m", "swebench.harness.run_evaluation")
HARNESS_TIMEOUT_S = 1800                        # the harness's own --timeout (its default)
HARNESS_SLACK_S = 1800                          # on top, for the harness's container setup and teardown
DOCKER_S = 1800
MAX_WS_B64 = 60 << 20                           # aob-arm reads at most 64 MiB of stdin
NOOP = "diff --git a/.aob-noop b/.aob-noop\nnew file mode 100644\n--- /dev/null\n+++ b/.aob-noop\n@@ -0,0 +1 @@\n+noop\n"
GIT = ("git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null")
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_PAGER": "cat", "GIT_TERMINAL_PROMPT": "0"}
ESC = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


class EnvError(Exception):
    """A harness, Docker or workspace failure: INVALID."""


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    """-> {instance_id: instance} from a dataset JSONL, one SWE-bench instance per line. ValueError on a line that is
    not an object with every FIELDS string, a malformed or repeated id, a base_commit that is not a 40-hex sha."""
    rows = {}
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        r = json.loads(line)
        if not isinstance(r, dict) or any(not isinstance(r.get(k), str) for k in FIELDS):
            raise ValueError(f"{path} line {i}: want an object with string {', '.join(FIELDS)}")
        iid = r["instance_id"]
        if not IID.match(iid) or iid in rows or not SHA1.match(r["base_commit"]):
            raise ValueError(f"{path} line {i}: a malformed or repeated instance_id, or a base_commit not 40 hex")
        rows[iid] = r
    if not rows:
        raise ValueError(f"{path}: no instances")
    return rows


def order(ids, seed=SEED):
    """The rule's order: the ids SORTED, then shuffled ONCE with the seed. -> (order, sha256 of each id + newline)."""
    out = sorted(ids)
    random.Random(seed).shuffle(out)
    return out, hashlib.sha256("".join(i + "\n" for i in out).encode()).hexdigest()


def image(iid):
    return IMAGE.format(iid.lower().replace("__", "_1776_"))


def inspect_argv(iid):
    return [DOCKER, "image", "inspect", "--format", "{{.Id}}", image(iid)]


def docker_argvs(iid, cid="<container>", dst="<dir>"):
    """-> the workspace's three docker commands: create (never pulls), copy /testbed out, remove."""
    return [[DOCKER, "create", "--pull", "never", image(iid)], [DOCKER, "cp", f"{cid}:{TESTBED}", str(dst)],
            [DOCKER, "rm", "-f", cid]]


def harness_argv(dataset, preds, iid, run_id, timeout=HARNESS_TIMEOUT_S):
    return [*HARNESS, "--dataset_name", str(dataset), "--predictions_path", str(preds), "--instance_ids", iid,
            "--run_id", run_id, "--max_workers", "1", "--timeout", str(int(timeout))]


def sh(argv, timeout, cwd=None, env=None):
    """-> (rc, stdout, stderr); rc None on a timeout (killed), 127 when the program cannot start."""
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout, cwd=cwd, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as e:
        return None, e.stdout or b"", e.stderr or b""
    except OSError as e:
        return 127, b"", str(e).encode()
    return p.returncode, p.stdout, p.stderr


def tail(b):
    return " ".join(b.decode("utf-8", "replace").split())[-300:] or "no output"


def git(src, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return sh([*GIT, "-C", str(src), *args], 600, env=dict(env, **GIT_ENV))


def workspace(inst, tmp):
    """(b): -> (tar.gz bytes of the TRACKED files of /testbed at base_commit, their count). EnvError on any failure."""
    iid = inst["instance_id"]
    rc, o, e = sh(docker_argvs(iid)[0], 600)
    if rc != 0:
        raise EnvError(f"docker create (rc {rc}): {tail(e)}")
    cid = (o.decode("utf-8", "replace").split() or [""])[-1]
    if not CID.match(cid):
        raise EnvError("docker create printed no container id")
    dst = Path(tmp) / "testbed"
    cp_err = None
    rc, _, e = sh(docker_argvs(iid, cid, dst)[1], DOCKER_S)
    if rc != 0:
        cp_err = EnvError(f"docker cp (rc {rc}): {tail(e)}")
    rc, _, e = sh(docker_argvs(iid, cid)[2], 120)        # a refused removal is not retried: it is left for manual cleanup
    if cp_err:
        raise cp_err
    if rc != 0:
        raise EnvError(f"docker rm -f (rc {rc}): {tail(e)}")
    return pack_tree(dst, inst["base_commit"])


def pack_tree(src, base):
    rc, o, e = git(src, "rev-parse", "--verify", "HEAD^{commit}")
    head = o.decode("utf-8", "replace").strip()
    if rc != 0:
        raise EnvError(f"/testbed HEAD unreadable: {tail(e)}")
    if head != base:
        # The official SWE-bench eval images add exactly ONE setup commit, subject "SWE-bench", on top of
        # base_commit. Accept only that shape: one parent, parent == base_commit, subject exactly "SWE-bench".
        rc, o, e = git(src, "log", "-1", "--format=%P%x00%s", "HEAD")
        parents, _, subject = o.decode("utf-8", "replace").strip().partition("\0")
        if rc != 0 or parents.split() != [base] or subject != "SWE-bench":
            raise EnvError(f"/testbed HEAD is {head}, not base_commit {base} nor its one 'SWE-bench' setup commit")
    rc, o, e = git(src, "ls-files", "-z")
    if rc != 0:
        raise EnvError(f"git ls-files (rc {rc}): {tail(e)}")
    buf, n = io.BytesIO(), 0
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.PAX_FORMAT) as tf:
        for rel in sorted({r for r in o.decode("utf-8", "surrogateescape").split("\0") if r}):
            p = Path(src) / rel
            try:
                s = os.lstat(p)
            except FileNotFoundError:
                continue                                    # tracked but absent from the image's tree: as the harness sees it
            ti = tarfile.TarInfo(rel)
            if stat.S_ISLNK(s.st_mode):
                ti.type, ti.linkname = tarfile.SYMTYPE, os.readlink(p)
                tf.addfile(ti)
            elif stat.S_ISREG(s.st_mode):
                ti.size, ti.mode = s.st_size, 0o755 if s.st_mode & 0o100 else 0o644
                with open(p, "rb") as f:
                    tf.addfile(ti, f)
            else:
                continue                                    # a gitlink (submodule) directory: not a file to edit
            n += 1
    data = buf.getvalue()
    if (len(data) + 2) // 3 * 4 > MAX_WS_B64:
        raise EnvError(f"the workspace is {len(data)} bytes gzipped: over what the arm's command reads")
    return data, n


def unquote(p):
    """git's C-quoted path ("a/x\\ty", octal escapes) -> the path; an unquoted path as it is."""
    if not (len(p) >= 2 and p[0] == p[-1] == '"'):
        return p
    s, b, i = p[1:-1], bytearray(), 0
    while i < len(s):
        if s[i] == "\\" and s[i + 1:i + 2] in ESC:
            b.append(ESC[s[i + 1]])
            i += 2
        elif s[i] == "\\" and re.match(r"[0-7]{3}", s[i + 1:i + 4]):
            b.append(int(s[i + 1:i + 4], 8))
            i += 4
        else:
            b += s[i].encode("utf-8", "surrogateescape")
            i += 1
    return b.decode("utf-8", "surrogateescape")


def side(v):
    v = unquote(v.split("\t", 1)[0])
    return None if v == "/dev/null" else v[2:] if v[:2] in ("a/", "b/") else v


def sections(diff):
    """-> [(text, paths)]: the diff split at each `diff --git` line; paths = every path its header names (the header's
    a/ b/ pair, ---/+++, rename/copy from/to), read only above its first hunk or binary patch."""
    starts = [m.start() for m in re.finditer(r"(?m)^diff --git ", diff)]
    cuts = ([0] if starts[:1] != [0] else []) + starts + [len(diff)]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        text, paths = diff[a:b], set()
        for line in text.splitlines():
            if line.startswith(("@@", "GIT binary patch", "Binary files ")):
                break
            if line.startswith("diff --git "):
                rest = line[len("diff --git "):]
                n = (len(rest) - 1) // 2
                l, r = unquote(rest[:n]), unquote(rest[n + 1:])
                if rest[n:n + 1] == " " and l[:2] == "a/" and r[:2] == "b/" and l[2:] == r[2:]:
                    paths.add(l[2:])
            elif line.startswith(("--- ", "+++ ")):
                paths.add(side(line[4:]))
            else:
                m = re.match(r"^(?:rename|copy) (?:from|to) (.*)$", line)
                if m:
                    paths.add(unquote(m[1]))
        paths.discard(None)
        out.append((text, paths))
    return out


def strip(pred, test_patch):
    """(d): -> (the prediction without any file section touching a test_patch file, files dropped, hunks dropped)."""
    tests = set().union(*(p for _, p in sections(test_patch)))
    kept, files, hunks = [], 0, 0
    for text, paths in sections(pred):
        if paths & tests:
            files += 1
            hunks += max(1, sum(1 for line in text.splitlines() if line.startswith("@@ ")))
        else:
            kept.append(text)
    return "".join(kept), files, hunks


def write_predictions(path, iid, model, patch):
    """(e): the official format, one JSON object per line."""
    try:
        patch.encode("utf-8")
    except UnicodeEncodeError:
        raise EnvError("the prediction is not UTF-8 text (the official predictions file is JSON text)")
    Path(path).write_text(json.dumps({"instance_id": iid, "model_name_or_path": model, "model_patch": patch}) + "\n")


def report(cwd, run_id, model, iid):
    """-> (resolved, the instance's report) from the harness's per-instance report.json. EnvError if absent, not JSON,
    without the instance or its bool `resolved`, with the patch not applied, or without the tests-ran evidence (both
    FAIL_TO_PASS and PASS_TO_PASS success/failure lists, at least one FAIL_TO_PASS test, `resolved` agreeing with them)."""
    p = Path(cwd) / "logs" / "run_evaluation" / run_id / model.replace("/", "__") / iid / "report.json"
    try:
        d = json.loads(p.read_text())
    except FileNotFoundError:
        raise EnvError(f"the harness wrote no report for {iid}")
    except (OSError, ValueError) as e:
        raise EnvError(f"the report is not JSON ({type(e).__name__})")
    r = d.get(iid) if isinstance(d, dict) else None
    if not isinstance(r, dict) or not isinstance(r.get("resolved"), bool):
        raise EnvError(f"the report has no bool `resolved` for {iid}")
    if r.get("patch_successfully_applied") is not True:
        raise EnvError(f"the harness did not apply the patch for {iid} (patch_successfully_applied is not true)")
    sides = {}
    for k in ("FAIL_TO_PASS", "PASS_TO_PASS"):
        ts = r.get("tests_status")
        t = ts.get(k) if isinstance(ts, dict) else None
        if not (isinstance(t, dict) and isinstance(t.get("success"), list) and isinstance(t.get("failure"), list)):
            raise EnvError(f"the report has no tests_status.{k} success/failure lists for {iid}: the tests did not run")
        sides[k] = t
    f2p_total = len(sides["FAIL_TO_PASS"]["success"]) + len(sides["FAIL_TO_PASS"]["failure"])
    if f2p_total == 0:
        raise EnvError(f"the report ran no FAIL_TO_PASS test for {iid}")
    if r["resolved"] != (not any(t["failure"] for t in sides.values())):
        raise EnvError(f"the report's `resolved` contradicts its own tests_status for {iid}")
    return r["resolved"], r


def evaluate(dataset, iid, model, patch, run_id, cwd, timeout=HARNESS_TIMEOUT_S):
    """(f): one prediction through the official harness in a NEW dir cwd (a stale report is never read). -> (resolved,
    the instance's report). EnvError on every failure: the row is INVALID."""
    cwd = Path(cwd).resolve()                     # the harness runs IN cwd: every path it is given is absolute
    try:
        cwd.mkdir(parents=True)
    except OSError as e:
        raise EnvError(f"the harness dir {cwd}: {e.strerror}")
    preds = cwd / "predictions.jsonl"
    write_predictions(preds, iid, model, patch)
    rc, o, e = sh(harness_argv(Path(dataset).resolve(), preds, iid, run_id, timeout), timeout + HARNESS_SLACK_S,
                  cwd=cwd)
    if rc != 0:
        raise EnvError(f"the harness exited {'on its timeout' if rc is None else rc}: {tail(e or o)}")
    return report(cwd, run_id, model, iid)


def f2p(rep):
    """-> (FAIL_TO_PASS tests that passed, FAIL_TO_PASS tests) from a report, or (None, None) if it does not say."""
    ts = rep.get("tests_status")
    t = ts.get("FAIL_TO_PASS") if isinstance(ts, dict) else None
    if not (isinstance(t, dict) and isinstance(t.get("success"), list) and isinstance(t.get("failure"), list)):
        return None, None
    return len(t["success"]), len(t["success"]) + len(t["failure"])
