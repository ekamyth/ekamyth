"""r2 NO-FALSE-GREEN (2026-11-22), behaviour through the top-level command: a gate that reports GREEN must have
performed its check. Each test fails on the r1 head (the base) and passes on r2."""
import json

import pytest

import main
import selftest

import kitfix as K


@pytest.fixture(autouse=True)
def _cred_name(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "names-only-dummy")


def _go(tmp_path, capsys, *extra, pack=None):
    pack = pack or K.fixture_pack(tmp_path, [("T-a", {})])[0]
    res = tmp_path / "res"
    code = main.main(["--box-test", "--pack", str(pack), "--results", str(res), "--packpy", str(K.pack_python()),
                      "--verifier-timeout", "120", "--aa-spacing-min", "0", *extra])
    out = capsys.readouterr().out
    (d,) = list(res.iterdir())
    return code, out, d


def test_forged_selftest_report_is_not_trusted_pass(tmp_path, capsys, monkeypatch):
    """r1 recorded G-TRUSTED-PASS green with a literal; a self-test that says ok with no forger rows (not a pass) must be RED."""
    monkeypatch.setattr(selftest, "run", lambda *a, **k: (True, {"rows": {"HONEST": {"reward": 1}}, "fails": []}))
    code, out, d = _go(tmp_path, capsys, "--mock")
    txt = (d / "ML-PM-REFUSAL.txt").read_text()
    assert code == 2 and "G-TRUSTED-PASS" in txt and "is RED" in txt
    gates = K.read(d / "plan.json")["gates"]
    assert gates["G-TRUSTED-PASS"]["green"] is False


def test_supplied_pack_that_fails_its_own_manifest_is_red(tmp_path, capsys):
    """r1 ignored verify_pack's mismatch list: a pack with one edited file went on to phase 5."""
    pack, _ = K.fixture_pack(tmp_path, [("T-a", {})])
    f = next(p for p in sorted((pack / "tasks").rglob("instruction.md")))
    f.write_text(f.read_text() + "edited after the pack sha was recorded\n")
    code, out, d = _go(tmp_path, capsys, "--mock", pack=pack)
    txt = (d / "ML-PM-REFUSAL.txt").read_text()
    assert code == 2 and "G-PACK" in txt and "instruction.md" in txt
    assert [p["phase"] for p in K.read(d / "plan.json")["phases"]] == [1, 2]


def test_no_gate_is_partial_or_green_without_status(tmp_path, capsys):
    """r1 wrote `green: "partial"` for G-SPEND-AOS. Every gate is True, False, and a not-green one says why."""
    code, out, d = _go(tmp_path, capsys)                    # no --mock: refuses at phase 5, after phase 1
    gates = K.read(d / "plan.json")["gates"]
    assert gates
    for name, g in gates.items():
        assert g["green"] in (True, False), (name, g["green"])
        if g["green"] is False:
            assert g.get("status") in ("RED", "NOT IMPLEMENTED"), (name, g)
    assert "G-SPEND-AOS" in gates and gates["G-SPEND-AOS"]["status"] == "NOT IMPLEMENTED"


def test_paid_door_refuses_naming_every_not_implemented_gate(tmp_path, capsys):
    code, out, d = _go(tmp_path, capsys)                    # the paid path (no --mock)
    txt = (d / "ML-PM-REFUSAL.txt").read_text()
    assert code == 2 and K.read(d / "budget.json")["paid_invocations"] == 0 and not (d / "runs").exists()
    for g in ("G-SPEND-AOS", "G-ON-REAL-WHEEL", "G-SEC04-M6"):
        assert g in txt and "NOT IMPLEMENTED" in txt, g
    code = main.main(["--full", "--aa-spacing-min", "66"])
    out = capsys.readouterr().out
    assert code == 2 and "G-SPEND-AOS NOT IMPLEMENTED" in out and "0 paid calls" in out
