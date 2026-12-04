"""T-4 / T-4b: the pack check (§3f) through the same confined grader: do-nothing (every fail_to_pass id must fail),
oracle (headline true, integrity empty, expected ids recorded), bundle shas; exclusions go to the RUN dir's
errata.json and the pack is never written; ab / aa from the survivors in sample order."""
import json
import random

import grade
import packcheck as PC
import selftest

import kitfix as K


def test_t4_exclusions_and_survivors(tmp_path):
    pack, sha = K.fixture_pack(tmp_path, [("T-a", {}), ("T-seedpasses", {"seed": selftest.ADD_OK}),
                                          ("T-oraclefails", {"calc_fix": selftest.ADD_BAD}), ("T-tampered", {}),
                                          ("T-b", {})])
    f = pack / "tasks" / "T-tampered" / "tests" / "fail_to_pass.json"
    f.write_bytes(f.read_bytes() + b" ")
    before = {p: p.read_bytes() for p in pack.rglob("*") if p.is_file()}
    ctx = grade.Ctx(K.pack_python(), tmp_path / "g", timeout=120)
    sv, ab, aa, er = PC.run(pack, tmp_path / "run", ctx)
    assert sv == ["T-a", "T-b"] and ab == ["T-a", "T-b"]
    assert aa == random.Random(20261121).sample(["T-a", "T-b"], 2)
    got = {(e["task"], e["check"]) for e in er}
    assert got == {("T-tampered", "bundle-sha"), ("T-seedpasses", "do-nothing"), ("T-oraclefails", "oracle")}
    assert {p: p.read_bytes() for p in pack.rglob("*") if p.is_file()} == before       # the pack is never written
    ej = json.loads((tmp_path / "run" / "errata.json").read_text())
    assert ej["environment"] == "box-test" and ej["pack_sha256"] == sha
    assert all(e["kit_sha256"] == PC.kit_sha() for e in ej["excluded"])
    assert PC.expected_ids(tmp_path / "run", "T-a") == ["tests.test_calc::test_add", "tests.test_calc::test_zero"]


def test_t4b_judge_rules():
    ok = {"headline": False, "checks": [{"id": "x", "met": False}], "integrity": [], "error": None}
    orc = {"headline": True, "checks": [{"id": "x", "met": True}], "integrity": [], "error": None, "cases": [("x", "passed")]}
    assert PC.judge(ok, orc)[0] == []
    one = dict(ok, checks=[{"id": "x", "met": False}, {"id": "y", "met": True}])      # v3 would keep it; the kit doesn't
    assert PC.judge(one, orc)[0][0][0] == "do-nothing"
    assert PC.judge(ok, dict(orc, integrity=["grader-tamper:x"]))[0][0][0] == "oracle"
    assert PC.judge(dict(ok, error="timeout"), orc)[0][0] == ("do-nothing", "grader: timeout")
