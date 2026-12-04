"""r2 NO-FALSE-GREEN meta-test (2026-11-22): no gate's pass path is reachable without its check running.
Static (AST over kit/main.py): the only writer of a gate record is `Run._record`, reached only from `check` (green after
`fn` returned an empty list), `refuse` (red) and `not_implemented`; every gate name used is in the registry with the
right status; every implemented lifecycle gate is wired through `check`; every implemented gate has its red test.
Dynamic: `check` runs the check first, refuses a non-list verdict, refuses on any red, and cannot pass a NOT IMPLEMENTED
gate. The paid door refuses while any gate is NOT IMPLEMENTED, and the header lists them all."""
import ast
import re
from pathlib import Path

import pytest

import gates
import main

import kitfix as K
import test_gates_red

SRC = Path(main.__file__).read_text()
TREE = ast.parse(SRC)


def _calls(attr, on_run=False):
    return [n for n in ast.walk(TREE) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == attr and (not on_run or (isinstance(n.func.value, ast.Name) and n.func.value.id == "run"))]


def _lit(call):
    a = call.args[0] if call.args else None
    return a.value if isinstance(a, ast.Constant) else None


def _run(tmp_path):
    return main.Run(K.args(tmp_path / "res"))


def test_only_run_writes_gate_records():
    run_cls = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == "Run")
    inside = {id(n) for n in ast.walk(run_cls)}
    assert not _calls("gate"), "the old `run.gate(name, True)` path is gone"
    for n in ast.walk(TREE):
        if id(n) in inside:
            continue
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value == "gates":
            pytest.fail(f"a gate record is touched outside Run at line {n.lineno}")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_record":
            pytest.fail(f"_record called outside Run at line {n.lineno}")
    rec = [n for n in _calls("_record") if id(n) in inside]
    green = [n for n in rec if any(isinstance(a, ast.Constant) and a.value is True for a in n.args[1:2])]
    assert len(green) == 1, "exactly one green write, in Run.check"


def test_every_gate_name_used_is_registered():
    reg = gates.REGISTRY
    for call in _calls("check", True):
        assert _lit(call) in reg and reg[_lit(call)]["status"] == gates.IMPLEMENTED, call.lineno
    for call in _calls("refuse", True):
        if _lit(call) is not None:
            assert _lit(call) in reg and reg[_lit(call)]["status"] == gates.IMPLEMENTED, call.lineno
    for call in _calls("not_implemented", True):
        assert _lit(call) is None or reg[_lit(call)]["status"] == gates.NOT_IMPLEMENTED


def test_every_implemented_lifecycle_gate_is_wired_through_check():
    wired = {_lit(c) for c in _calls("check", True)}
    want = {n for n, g in gates.REGISTRY.items() if g["status"] == gates.IMPLEMENTED and g["where"] == "lifecycle"}
    assert want <= wired, sorted(want - wired)
    assert "gates.not_implemented()" in SRC          # the lifecycle records every NOT IMPLEMENTED gate


def test_every_implemented_gate_has_a_red_test_and_every_ni_gate_a_reason():
    for n, g in gates.REGISTRY.items():
        if g["status"] == gates.IMPLEMENTED:
            assert callable(getattr(test_gates_red, g["red_test"], None)), (n, g["red_test"])
        else:
            assert g["reason"].strip(), n
    assert gates.not_implemented() == sorted(gates.not_implemented()) and gates.not_implemented()


def test_check_runs_the_check_before_recording_green(tmp_path):
    run, seen = _run(tmp_path), []

    def fn():
        seen.append("ran")
        assert "G-NOT-ROOT" not in run.plan["gates"]       # nothing recorded before the check ran
        return []
    run.check("G-NOT-ROOT", "x", fn)
    assert seen == ["ran"] and run.plan["gates"]["G-NOT-ROOT"]["green"] is True
    assert run.plan["gates"]["G-NOT-ROOT"]["status"] == "GREEN"


@pytest.mark.parametrize("verdict", [True, None, "ok", 0, ((), None)])
def test_check_refuses_a_verdict_that_is_not_a_list_of_reds(tmp_path, verdict):
    run = _run(tmp_path)
    with pytest.raises(main.GateError):
        run.check("G-NOT-ROOT", "x", lambda: verdict)
    assert "G-NOT-ROOT" not in run.plan["gates"]


def test_check_that_raises_records_nothing(tmp_path):
    run = _run(tmp_path)

    def boom():
        raise RuntimeError("check crashed")
    with pytest.raises(RuntimeError):
        run.check("G-NOT-ROOT", "x", boom)
    assert "G-NOT-ROOT" not in run.plan["gates"]


def test_any_red_refuses_and_is_recorded_red(tmp_path):
    run = _run(tmp_path)
    with pytest.raises(main.Exit) as e:
        run.check("G-NOT-ROOT", "x", lambda: ["bad"])
    assert e.value.code == 2 and run.plan["gates"]["G-NOT-ROOT"] == dict(
        run.plan["gates"]["G-NOT-ROOT"], green=False, status="RED")


def test_a_not_implemented_or_unregistered_gate_cannot_be_passed(tmp_path):
    run = _run(tmp_path)
    for name in (*gates.not_implemented(), "G-NO-SUCH-GATE", "G-SPEND-REQ"):
        with pytest.raises(main.GateError):
            run.check(name, "x", lambda: [])
    for n in gates.not_implemented():
        run.not_implemented(n)
        assert run.plan["gates"][n]["green"] is False and run.plan["gates"][n]["status"] == "NOT IMPLEMENTED"
    with pytest.raises(main.GateError):
        run.not_implemented("G-NOT-ROOT")


def test_header_lists_every_not_implemented_gate():
    head = main.__doc__
    for n in gates.not_implemented():
        assert re.search(rf"\b{re.escape(n)}\b", head), n
    assert "NOT IMPLEMENTED" in head


def test_paid_door_refuses_on_the_registry_and_only_the_registry(monkeypatch):
    assert gates.paid_door_reds() and all("NOT IMPLEMENTED" in r for r in gates.paid_door_reds())
    sites = [n for n in ast.walk(TREE) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "paid_door_reds"]
    fns = {f.name for f in ast.walk(TREE) if isinstance(f, ast.FunctionDef)
           for s in sites if any(c is s for c in ast.walk(f))}
    assert {"phase5", "paid_mode"} <= fns
    kept = {n: g for n, g in gates.REGISTRY.items() if g["status"] == gates.IMPLEMENTED}
    monkeypatch.setattr(gates, "REGISTRY", kept)
    assert gates.paid_door_reds() == []


def test_paid_mode_refuses_naming_every_gate_with_zero_paid_calls():
    code, lines = main.paid_mode(K.args("r", full=True, aa_spacing_min=70))
    txt = "\n".join(lines)
    assert code == 2 and "0 paid calls" in txt
    assert all(n in txt for n in gates.not_implemented())
