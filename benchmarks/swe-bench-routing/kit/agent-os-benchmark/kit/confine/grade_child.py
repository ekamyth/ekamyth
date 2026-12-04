"""grade_child, stage 2's supervisor (§4e). Run as `/pack/bin/python -I -B /k/grade_child.py <spec-json>` inside the
grader confinement. It never imports candidate code: it makes itself non-dumpable, starts pytest through the kit
pre-exec as a SUBPROCESS in a nested user+mount+pid namespace (stdin /dev/null, stdout/stderr files in /tmp,
close_fds), waits for that namespace to be gone, then parses the JUnit and prints ONE JSON object on stdout.

spec: {"tests": [...], "decoys": [...], "decoy_ids": {"fail": id, "pass": id}, "expected": [ids] | null}"""
import ctypes
import json
import os
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET

JUNIT = "/out/junit.xml"
NESTED = ["/usr/bin/unshare", "--user", "--map-current-user", "--mount", "--pid", "--fork", "--mount-proc",
          "--kill-child", "--"]


def junit_id(case):
    return f"{case.get('classname')}::{case.get('name')}"


def outcome(case):
    for tag, o in (("error", "error"), ("failure", "failed"), ("skipped", "skipped")):
        if case.find(tag) is not None:
            return o
    return "passed"


def read_junit(path):
    """-> ([(id, outcome)], None) | (None, why). Only a regular file < 1 MiB with no DOCTYPE/ENTITY is parsed."""
    try:
        st = os.lstat(path)
    except OSError:
        return None, "junit missing"
    if not stat.S_ISREG(st.st_mode) or st.st_size >= 1 << 20:
        return None, "junit not a regular file under 1 MiB"
    raw = open(path, "rb").read()
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        return None, "junit holds a DOCTYPE/ENTITY"
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return None, "junit unparseable"
    return [(junit_id(c), outcome(c)) for c in root.iter("testcase")], None


def shape(cases, rc, spec):
    """The §4e shape checks. -> list of reasons (empty = the shape holds)."""
    why = []
    ids = [i for i, _ in cases]
    if len(ids) != len(set(ids)):
        why.append("an id appears more than once")
    res = dict(cases)
    d = spec["decoy_ids"]
    if res.get(d["fail"]) not in ("failed",):
        why.append("the must-fail decoy did not fail")
    if res.get(d["pass"]) != "passed":
        why.append("the must-pass decoy did not pass")
    if spec.get("expected") is not None:
        want = set(spec["expected"]) | {d["fail"], d["pass"]}
        if set(ids) != want:
            why.append("junit ids are not exactly the expected ids")
    bad = any(o in ("failed", "error") for _, o in cases)
    if rc not in (0, 1) or (rc == 0) == bad:
        why.append(f"pytest rc {rc} disagrees with the junit")
    return why


def main():
    spec = json.loads(sys.argv[1])
    ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)   # PR_SET_DUMPABLE 0
    argv = NESTED + ["/pack/bin/python", "-I", "-B", "/k/preexec.py", "/out/pytest_fds.json", "--",
                     "/pack/bin/python", "-I", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                     "-c", "/kc/pytest.ini", "--rootdir=/w", "-o", "pythonpath=/w", "--junitxml=" + JUNIT] \
        + spec["tests"] + spec["decoys"]
    with open("/dev/null", "rb") as dn, open("/tmp/pytest.out", "wb") as o, open("/tmp/pytest.err", "wb") as e:
        rc = subprocess.run(argv, stdin=dn, stdout=o, stderr=e, cwd="/w", close_fds=True).returncode
    cases, why = read_junit(JUNIT)
    result = {"rc": rc, "cases": cases, "junit_error": why,
              "shape": None if cases is None else shape(cases, rc, spec)}
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
