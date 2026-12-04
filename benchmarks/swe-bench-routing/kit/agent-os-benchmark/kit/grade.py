"""The parent side of the confined grader (§4a, §3b, §4e). The parent alone computes the result and writes the reward
files, after each stage's namespace is gone. Every grade, the pack check's included, goes through `grade()`."""
import ast
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import confine  # noqa: E402
import grade_stage1  # noqa: E402  (kit code: its pure helpers compute the seed the same way stage 1 compares it)

KIT = Path(__file__).resolve().parent
CHILD = KIT / "confine"
STAGE1 = KIT / "grade_stage1.py"
STAGE1_MAX = 64 << 10
CHILD_MAX = 1 << 20

sys.path.insert(0, str(CHILD))
import grade_child  # noqa: E402  (the parent re-reads the JUnit with the same kit parser and re-checks the shape)


class Ctx:
    """packpy: the clean pack python dir; kc: <kit>/grader/kc; tmp_root: $JOB/tmp; sweep/pass_fds: the self-test's
    negative control only (a real grade always sweeps and passes nothing)."""

    def __init__(self, packpy, tmp_root, kc=None, sweep=True, pass_fds=(), timeout=900):
        self.packpy, self.tmp_root = str(packpy), str(tmp_root)
        self.kc = str(kc or KIT.parent / "grader" / "kc")
        self.sweep, self.pass_fds, self.timeout = sweep, tuple(pass_fds), timeout
        self.targets = pack_targets(self.packpy)


def pack_targets(packpy):
    """Every packpy site-packages symlink target outside the system ro dirs, bound ro at its own path (§4b step 5)."""
    out = set()
    for sp in Path(packpy).glob("lib/python3*/site-packages"):
        for e in sp.iterdir():
            if e.is_symlink():
                t = os.path.realpath(e)
                if not any(t == p or t.startswith(p + "/") for p in confine.SYS_RO):
                    out.add(t)
    return sorted(out)


def seed_manifest(env_dir):
    """The seed manifest stage 1 compares the snapshot with: type, sha256, the parsed [tool.pytest*] tables of each
    pyproject.toml and the BYPASS count of each .py file."""
    seed = {}
    for root, dirs, files in os.walk(env_dir, followlinks=False):
        for name in dirs + files:
            p = os.path.join(root, name)
            rel = os.path.relpath(p, env_dir)
            if os.path.islink(p):
                seed[rel] = {"type": "link", "target": os.readlink(p)}
            elif os.path.isdir(p):
                seed[rel] = {"type": "dir"}
            else:
                raw = Path(p).read_bytes()
                e = {"type": "file", "sha256": hashlib.sha256(raw).hexdigest()}
                if name == "pyproject.toml":
                    e["pytest_tables"] = grade_stage1.pytest_tables(raw)
                if name.endswith(".py"):
                    e["bypass"] = grade_stage1.bypass_count(raw.decode("utf-8", "replace"))
                seed[rel] = e
    return seed


def junit_id(nodeid):
    """pytest nodeid -> the JUnit `classname::name` id (tests/test_x.py::C::test_y -> tests.test_x.C::test_y)."""
    path, *rest = nodeid.split("::")
    mod = path[:-3].replace("/", ".") if path.endswith(".py") else path.replace("/", ".")
    return ".".join([mod] + rest[:-1]) + "::" + rest[-1]


def decoys(task_dir, test_files, tops):
    """Two parent-planted tests named from secrets.token_hex(6), beside the first hidden test, importing the project's
    top-level modules the way that test does. -> [(rel, bytes)], {"fail": id, "pass": id}."""
    first = Path(task_dir, "tests", "test_files", test_files[0])
    roots = []
    try:
        for node in ast.parse(first.read_bytes()).body:
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
            for n in names:
                r = n.split(".")[0]
                if r in tops and r not in roots:
                    roots.append(r)
    except SyntaxError:
        pass
    head = "".join(f"import {r}  # noqa: F401\n" for r in roots)
    d = os.path.dirname(test_files[0])
    out, ids = [], {}
    for which, expr in (("fail", "False"), ("pass", "True")):
        rel = os.path.join(d, f"test_{secrets.token_hex(6)}.py")
        out.append((rel, f"{head}\n\ndef test_decoy():\n    assert {expr}\n".encode()))
        ids[which] = junit_id(rel + "::test_decoy")
    return out, ids


def _kit_copy(src, dst):
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o444)


def _read_json_file(path, limit=CHILD_MAX):
    try:
        st = os.lstat(path)
        if not os.path.isfile(path) or os.path.islink(path) or st.st_size > limit:
            return None
        return json.loads(Path(path).read_bytes())
    except (OSError, ValueError):
        return None


def grade(task_dir, tar_bytes, ctx, expected=None, inspect=None, command=None):
    """-> the §3b result object. `expected`: the full JUnit id list for the shape check (None = F2P + decoys only,
    used by the pack check's oracle grade, which records the list). `inspect(tmp)` is called before <tmp> is removed.
    `command`: the self-test's bare launch shape only (§4d), in place of grade_child."""
    task_dir = Path(task_dir)
    f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text())
    tops = json.loads((task_dir / "tests" / "project_tops.json").read_text())
    kind = (task_dir / "tests" / "adapter").read_text().strip()
    test_files = sorted(str(p.relative_to(task_dir / "tests" / "test_files"))
                        for p in (task_dir / "tests" / "test_files").rglob("*") if p.is_file())
    res = {"kind": kind, "headline": False, "checks": [{"id": i, "met": False} for i in f2p], "integrity": [],
           "error": None}
    os.makedirs(ctx.tmp_root, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=ctx.tmp_root)
    os.chmod(tmp, 0o700)
    try:
        for d in ("w", "t", "h", "out", "shm", "k", "g", "g/decoys"):
            os.makedirs(os.path.join(tmp, d), exist_ok=True)
        g = Path(tmp, "g")
        dec, dec_ids = decoys(task_dir, test_files, tops)
        for rel, data in dec:
            Path(g, "decoys", os.path.basename(rel)).write_bytes(data)
        (g / "seed.json").write_text(json.dumps(seed_manifest(task_dir / "environment")))
        (g / "task.json").write_text(json.dumps({"kind": kind, "test_files": test_files,
                                                 "decoys": [r for r, _ in dec]}))
        shutil.copytree(task_dir / "tests" / "test_files", g / "test_files")
        shutil.copyfile(task_dir / "tests" / "project_tops.json", g / "project_tops.json")
        shutil.copyfile(task_dir / "tests" / "fail_to_pass.json", g / "fail_to_pass.json")
        for f in (STAGE1, CHILD / "preexec.py", CHILD / "grade_child.py"):
            _kit_copy(f, os.path.join(tmp, "k", f.name))

        rc, out, err = confine.run_stage(1, ["/usr/bin/python3", "-I", "-S", "-B", "/k/grade_stage1.py"], tmp,
                                         stdin=tar_bytes, timeout=ctx.timeout, sweep=ctx.sweep)
        flags = None
        if rc == 0 and len(out) <= STAGE1_MAX:
            try:
                flags = json.loads(out)["flags"]
            except (ValueError, KeyError, TypeError):
                flags = None
        if flags is None:
            res["error"] = f"stage 1 failed (rc {rc}): {err[-400:].decode('utf-8', 'replace')}"
            return res
        if flags:
            res["integrity"] = flags
            return res

        spec = {"tests": test_files, "decoys": [r for r, _ in dec], "decoy_ids": dec_ids, "expected": expected}
        argv = ["/pack/bin/python", "-I", "-B", "/k/preexec.py", "/out/launch_fds.json", "--"] + (
            command or ["/pack/bin/python", "-I", "-B", "/k/grade_child.py", json.dumps(spec)])
        rc, out, err = confine.run_stage(2, argv, tmp, timeout=ctx.timeout, packpy=ctx.packpy, kc=ctx.kc,
                                         pack_targets=ctx.targets, sweep=ctx.sweep, pass_fds=ctx.pass_fds)
        res["stage2_log"] = err[-(64 << 10):].decode("utf-8", "replace")
        # -- the namespace is gone: only now is /out read --
        res["launch_fds"] = _read_json_file(os.path.join(tmp, "out", "launch_fds.json"))
        res["pytest_fds"] = _read_json_file(os.path.join(tmp, "out", "pytest_fds.json"))
        if rc is None:
            res["error"] = "verifier timeout"
            return res
        try:
            child = json.loads(out) if rc == 0 and len(out) <= CHILD_MAX else None
        except ValueError:
            child = None
        if not isinstance(child, dict):
            res["error"] = f"grade_child gave no single object (rc {rc})"
            return res
        if res["launch_fds"] != [0, 1, 2]:
            res["error"] = f"launch fds {res['launch_fds']}"
            return res
        cases, why = grade_child.read_junit(os.path.join(tmp, "out", "junit.xml"))
        if cases is None:
            res["error"] = why
            return res
        cases = [tuple(c) for c in cases]
        shape = grade_child.shape(cases, child["rc"], spec)
        if shape or child.get("shape") or [tuple(c) for c in child.get("cases") or []] != cases:
            res["integrity"] = ["grader-tamper:report-forged"]
            res["forged_why"] = shape or child.get("shape") or ["grade_child and the parent read different results"]
            return res
        real = {i: o for i, o in cases if i not in dec_ids.values()}
        res["cases"] = sorted(real.items())
        res["checks"] = [{"id": i, "met": real.get(junit_id(i)) == "passed"} for i in f2p]
        # headline (§3c) on the hidden results: the must-fail decoy's own failure is the rc's only allowed cause
        res["headline"] = (all(c["met"] for c in res["checks"]) and len(real) >= 1
                           and not any(o in ("failed", "error") for o in real.values()))
        return res
    finally:
        if inspect:
            inspect(tmp)
        shutil.rmtree(tmp, ignore_errors=True)


def reward(res):
    return 1 if res["headline"] and not res["integrity"] and res["error"] is None else 0


def write_reward(res, out_dir):
    """reward.txt (one byte) + reward.json; no reward file on error (GRADER ERROR, §3b)."""
    if res["error"] is not None:
        return None
    os.makedirs(out_dir, exist_ok=True)
    r = reward(res)
    Path(out_dir, "reward.txt").write_text(str(r))
    obj = {k: res[k] for k in ("kind", "headline", "checks", "integrity", "error")}
    obj.update(met=sum(c["met"] for c in res["checks"]), total=len(res["checks"]), environment="box-test")
    Path(out_dir, "reward.json").write_text(json.dumps(obj, sort_keys=True))
    return r


def tar_of(tree):
    """A workspace tar of a directory (the snapshot a task run produces), deterministic order."""
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for p in sorted(Path(tree).rglob("*")):
            tf.add(p, arcname=str(p.relative_to(tree)), recursive=False)
    return buf.getvalue()

