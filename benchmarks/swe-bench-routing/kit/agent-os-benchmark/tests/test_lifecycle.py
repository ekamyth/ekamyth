"""T-27 / T-30 / the $0 refusal path, through the top-level command (`main.main`, what `./run` execs): the paid launch
refuses (exit 2, 0 paid calls, ML-PM-REFUSAL.txt); 0 survivors -> exit 2 before any run; the box path's labels, raw
rows (no verdict) and `verify` (exit 0; non-zero on one flipped reward or one edited raw byte); a G-ON-HOOKS mutation
refuses. A dummy credential NAME is set (names-only; the value is never read)."""
import json
from pathlib import Path

import pytest

import arms
import main
import selftest

import kitfix as K


@pytest.fixture(autouse=True)
def _cred_name(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "names-only-dummy")


def _run(tmp_path, capsys, specs, *extra):
    pack, _ = K.fixture_pack(tmp_path, specs)
    res = tmp_path / "res"
    code = main.main(["--box-test", "--pack", str(pack), "--results", str(res), "--packpy", str(K.pack_python()),
                      "--verifier-timeout", "120", *extra])
    out = capsys.readouterr().out
    (d,) = list(res.iterdir())
    return code, out, d


def _refusal(d):
    return (d / "ML-PM-REFUSAL.txt").read_text()


def test_paid_launch_refuses_exit_2_zero_paid(tmp_path, capsys):
    code, out, d = _run(tmp_path, capsys, [("T-a", {})])
    assert code == 2
    txt = _refusal(d)
    assert "REFUSED before any paid call: exit 2, $0 spent, 0 paid calls" in txt
    assert main.SPEND_RULE in txt and "G-SPEND-AOS NOT IMPLEMENTED" in txt
    assert txt.splitlines() == out.splitlines()[:-1]                   # the exact printed lines
    assert K.read(d / "budget.json")["paid_invocations"] == 0
    assert not (d / "runs").exists()


def test_t27_zero_survivors_exit_2_before_any_run(tmp_path, capsys):
    code, out, d = _run(tmp_path, capsys, [("T-seed", {"seed": selftest.ADD_OK})], "--mock")
    assert code == 2
    assert "PACK-CHECK survivors is RED: no task passed the pack check" in _refusal(d)
    assert [p["phase"] for p in K.read(d / "plan.json")["phases"]] == [1, 2, 3]
    assert K.read(d / "budget.json")["paid_invocations"] == 0 and not (d / "runs").exists()


def test_g_on_hooks_mutation_refuses(tmp_path, capsys):
    code, out, d = _run(tmp_path, capsys, [("T-a", {})], "--mock", "--hooks-mutation", "noop")
    assert code == 2
    assert "G-ON-HOOKS nonces is RED: hooks exit 0 but inject nothing\n" in _refusal(d)
    assert [p["phase"] for p in K.read(d / "plan.json")["phases"]] == [1]


@pytest.fixture(scope="module")
def box_run(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("CLAUDE_CODE_OAUTH_TOKEN", "names-only-dummy")
    root = tmp_path_factory.mktemp("box")
    pack, _ = K.fixture_pack(root, [("T-a", {})])
    res = root / "res"
    code = main.main(["--box-test", "--mock", "--mock-scenario", "box", "--pack", str(pack), "--results", str(res),
                      "--packpy", str(K.pack_python()), "--verifier-timeout", "120", "--aa-spacing-min", "0"])
    mp.undo()
    (d,) = list(res.iterdir())
    return code, d


def test_t30_labels_rows_and_verify(box_run, tmp_path):
    code, d = box_run
    assert code == 0
    assert (d / "report.md").read_text().splitlines()[0] == main.LINE1
    for p in d.rglob("*.json"):
        obj = json.loads(p.read_text())
        assert isinstance(obj, dict) and obj.get("environment") == "box-test", p.relative_to(d)
    labels = K.read(d / "LABELS.json")["files"]
    raw = sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file() and p.name in main.RAW)
    assert raw and sorted(labels) == raw
    res = K.read(d / "results.json")
    assert res["publishable"] is False and res["claim"]["verdict"] is None
    assert res["rows"] and all("verdict" not in r for r in res["rows"])
    assert K.read(d / "budget.json")["paid_invocations"] == 0
    assert main.verify(d) == []
    gates = K.read(d / "plan.json")["gates"]                       # r1 P1-2: performed, or listed as not run
    assert gates["G-ARMS"]["green"] is True and gates["G-KIT-MANIFEST"]["green"] is True
    assert all(gates["G-PACK-SHIM"]["detail"][a]["pytest"] for a in ("off", "on"))
    for n in ("G-SPEND-AOS", "G-ON-REAL-WHEEL"):
        assert gates[n]["green"] is False and gates[n]["status"] == "NOT IMPLEMENTED"
    assert gates["G-SPEND-AOS-NAMES"]["green"] is True
    assert K.read(d / "cleanup.json")["refused"] == [] and not (d / "tmp").exists()


def _copy(d, tmp_path):
    import shutil
    q = tmp_path / "copy"
    shutil.copytree(d, q)
    return q


def test_t30_verify_flipped_reward(box_run, tmp_path):
    q = _copy(box_run[1], tmp_path)
    rt = next(q.glob("runs/*/reward.txt"))
    rt.write_text("0" if rt.read_text() == "1" else "1")
    assert main.main(["--verify", str(q)]) != 0


def test_t30_verify_edited_raw_byte(box_run, tmp_path):
    q = _copy(box_run[1], tmp_path)
    tr = next(q.glob("runs/*/transcript.jsonl"))
    b = bytearray(tr.read_bytes())
    b[-2] ^= 1
    tr.write_bytes(bytes(b))
    assert main.main(["--verify", str(q)]) != 0
