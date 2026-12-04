"""T-6 / T-6b / T-6c: `convert` (§3c), on synthetic data: the pack writer is deterministic and re-verifiable, one
changed or extra byte fails re-verification, the v3 prompt is byte-equal to a golden fixture (the v3 harness's own
prompt for that row), and the refusals. No git history and no network are needed."""
import hashlib
import json

import pytest

import convert as C

ROW = {"kind": "agentic-main", "fail_to_pass": ["tests/test_a.py::test_one", "tests/test_b.py::test_two"],
       "failure_output": "E   AssertionError: 1 != 2\nFAILED tests/test_a.py::test_one"}
# The v3 harness's prompt for ROW, recorded once from its own prompt_for function.
GOLDEN = ("The current directory is a copy of a Python project (no version history). These tests fail:\n"
          "  tests/test_a.py::test_one\n  tests/test_b.py::test_two\n\nFailure output (tail):\n"
          "E   AssertionError: 1 != 2\nFAILED tests/test_a.py::test_one\n\nFix the project's source code so these tests "
          "pass without breaking the other tests in the same files. Do not modify, skip or delete any test, and do not "
          "change test configuration. Work only inside the current directory. When done, reply DONE.")
TASKS = {"A-0001": {"environment/pkg/mod.py": (b"x = 1\n", 0o644), "instruction.md": (b"fix it\n", 0o644),
                    "tests/fail_to_pass.json": (b'["t"]\n', 0o644), "task.toml": (b'version = "1"\n', 0o644)},
         "A-0002": {"environment/pkg/mod.py": (b"y = 2\n", 0o644), "environment/run.sh": (b"#!/bin/sh\n", 0o755),
                    "tests/fail_to_pass.json": (b'["u"]\n', 0o644)}}


def _write(out):
    return C.write_pack(out, "synthetic", "0.0.1", "reval-v3", TASKS, {"ids": "0" * 64}, "canary-0")


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    d = tmp_path_factory.mktemp("cv")
    return d, _write(d / "p1"), _write(d / "p2")


def test_t6_deterministic_and_reverifies(packs):
    d, s1, s2 = packs
    assert s1 == s2
    assert C.verify_pack(d / "p1") == (s1, [])
    pj = json.loads((d / "p1" / "PACK.json").read_bytes())
    assert pj["tasks"] == list(TASKS)                                            # sample order
    assert hashlib.sha256((d / "p1" / "PACK.json").read_bytes()).hexdigest() == s1


def test_t6b_tamper_one_byte_fails_reverify(packs, tmp_path):
    import shutil
    d = packs[0]
    q = tmp_path / "copy"
    shutil.copytree(d / "p1", q, symlinks=True)
    f = q / "tasks" / "A-0002" / "tests" / "fail_to_pass.json"
    f.write_bytes(f.read_bytes() + b" ")
    (q / "tasks" / "A-0002" / "extra.txt").write_text("x")
    assert C.verify_pack(q)[1] == ["tasks/A-0002/extra.txt", "tasks/A-0002/tests/fail_to_pass.json"]


def test_t6c_prompt_is_the_golden_fixture():
    assert C.prompt_for(ROW) == GOLDEN


def test_t6_refusals(tmp_path):
    with pytest.raises(C.Refuse, match="kind ab-v4 is not in this slice"):
        C.convert("ab-v4", tmp_path, "s", "0", "q", "0", tmp_path / "ids", "0", tmp_path / "o", "0")
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x")
    with pytest.raises(C.Refuse, match="is not empty"):
        C.write_pack(tmp_path / "full", "n", "v", "reval-v3", {}, {}, "c")
