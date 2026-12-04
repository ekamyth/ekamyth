"""Test fixtures: a tiny Harbor-layout pack written by the kit's own pack writer (no repo, no network)."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "kit"), str(ROOT / "spend")]
import arms  # noqa: E402
import convert  # noqa: E402
import packpy  # noqa: E402
import selftest  # noqa: E402

# The clean pack python, built on first use by the tests that need it.
PACKPY = Path(os.environ.get("KIT_PACKPY") or Path(tempfile.gettempdir()) / "kit-packpy")
PACK_INTERPRETER = "/usr/bin/python3.12"


def pack_python():
    if not (PACKPY / "bin" / "python").exists():
        try:
            packpy.build(PACKPY, "/usr/lib/python3/dist-packages", python=PACK_INTERPRETER)
        except FileNotFoundError as exc:
            if exc.filename != PACK_INTERPRETER:
                raise
            pytest.skip("pack python unavailable on this host (needs /usr/bin/python3.12 or KIT_PACKPY)")
    return PACKPY


def task_files(name, root, calc_fix=selftest.ADD_OK, seed=selftest.ADD_BAD, test=selftest.TEST, f2p=selftest.F2P):
    t, _ = selftest.make_task(root, name, test=test, f2p=f2p)
    (t / "environment" / "calc.py").write_text(seed)
    files = {}
    for p in sorted(t.rglob("*")):
        if p.is_file():
            files[str(p.relative_to(t))] = (p.read_bytes(), 0o644)
    files["tests/project_tops.json"] = (b'["calc.py", "pyproject.toml", "tests"]', 0o644)
    files["environment/pyproject.toml"] = (b"[project]\nname = \"calc\"\n", 0o644)
    files["instruction.md"] = (b"Fix calc.add so the tests pass. When done, reply DONE.\n", 0o644)
    files["solution/overlay/calc.py"] = (calc_fix.encode(), 0o644)
    files["solution/deleted.txt"] = (b"", 0o644)
    files["task.toml"] = (b'version = "1"\n', 0o644)
    return files


def fixture_pack(root, specs):
    """specs: [(task_id, kwargs for task_files)] in sample order -> (pack dir, sha)."""
    root = Path(root)
    tasks = {tid: task_files(tid, root / "src", **kw) for tid, kw in specs}
    pack = root / "pack"
    return pack, convert.write_pack(pack, "kit-fixture", "0.0.1", "reval-v3", tasks, {}, "fixture-canary")


def args(results, **kw):
    # $120: the Fable pin's rates are 4x claude-sonnet-5's, so it walks the units $30 walked at the retired pin.
    a = dict(box_test=True, budget="120", repo=str(ROOT), pack=None, results=str(results), packpy=str(PACKPY),
             agent_binary=None, site_source=None, verifier_timeout=120, mock=True, mock_scenario="ok",
             hooks_mutation=None, wheel_sha=None, release_manifest_sha=None, full=False, quick=False, verify=None,
             aa_spacing_min=0, cleanup=None)
    a.update(kw)
    return argparse.Namespace(**a)


def ready(run):
    """What lifecycle phase 1 gives a unit-path test: $JOB with its marker, the templates, the shims, the salt."""
    import secrets
    import time
    import spendgates as SG
    run.tmp = run.dir / "tmp"
    run.tmp.mkdir()
    (run.tmp / ".aob-job").write_text(run.id + "\n")
    run.salt, run.hero_home, run.t0 = secrets.token_bytes(16), None, time.monotonic()
    run.tpl = arms.build_templates(run.tmp, SG._plant())
    run.packpy, run.shim = pack_python(), arms.write_shims(run.tmp / "shim")
    return run


def read(p):
    return json.loads(Path(p).read_text())
