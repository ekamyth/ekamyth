"""T-32 CEIL / 200K / BREACH / COUNTFAIL through the unit path (main.phase5): the stub agent, the kit gate, the ON
stand-in proxy and the loopback mock; $0, no network. G.N_RUN 15: the 16th request is refused locally and never sent."""
import json

import pytest

import gate as G
import grade
import main
import packcheck
import spendgates as SG

import kitfix as K


@pytest.fixture(autouse=True)
def _cred_name(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "names-only-dummy")      # a name; the value is never read


@pytest.fixture(scope="module")
def packed(tmp_path_factory):
    root = tmp_path_factory.mktemp("gr")
    pack, _ = K.fixture_pack(root, [("T-a", {})])
    a = K.args(root / "res")
    run = K.ready(main.Run(a))
    run.ctx = grade.Ctx(a.packpy, run.tmp / "grade", timeout=120)
    sv, ab, aa, er = packcheck.run(pack, run.dir, run.ctx)
    assert sv == ["T-a"] and er == []
    return root, pack, run


def _p5(packed, scenario, ab=("T-a",), aa=(), tag="", **kw):
    root, pack, run0 = packed
    run = K.ready(main.Run(K.args(root / ("res-" + scenario + tag), mock_scenario=scenario, **kw)))
    run.ctx = run0.ctx
    (run.dir / "packcheck").mkdir()
    for p in (run0.dir / "packcheck").iterdir():
        (run.dir / "packcheck" / p.name).write_bytes(p.read_bytes())
    try:
        stop = main.phase5(run, pack, list(ab), list(aa), 1)
        return run, stop, None
    except main.Exit as e:
        return run, None, e


def _gate(run, rid):
    return G.read_log(str(run.dir / "runs" / rid / "gate.jsonl"))


def test_ok_rows_raw_and_settled(packed):
    run, stop, ex = _p5(packed, "solve")
    assert ex is None and stop is None
    assert [r["run_id"] for r in run.rows] == ["S1-t1-A", "S1-t1-B", "S2-t1-A", "S2-t1-B"]
    for r in run.rows:
        assert r["reward"] == 1 and r["context_window"] == 200000 and r["stopped"] is None
        assert "verdict" not in r
    assert run.budget["paid_invocations"] == 0


def test_t32_ceil_16th_refused_locally_never_sent(packed):
    run, stop, ex = _p5(packed, "ceiling")
    for r in run.rows:
        gl = _gate(run, r["run_id"])
        fwd = [g for g in gl if g["decision"] == "forwarded"]
        ref = [g for g in gl if g["decision"] == "refused"]
        assert len(fwd) == 15 and r["mock_received"] == 15
        assert ref and all(g["why"] == G.CEILING_MSG for g in ref)
        assert [g["status"] for g in gl if g["decision"] == "served"] == [200] * 15    # nothing in flight was cut
        assert r["stopped"] == "request-ceiling"
    assert stop is None


def test_t32_200k_counted_above_is_never_sent(packed):
    run, stop, ex = _p5(packed, "over200k")
    for r in run.rows:
        gl = _gate(run, r["run_id"])
        assert r["stopped"] == "200k"
        assert any(g["decision"] == "refused" and g["why"] == "200k pin: request is 250000 tokens" for g in gl)
        assert not any(g["decision"] == "forwarded" and g["model"] == G.PIN for g in gl)
    assert stop is None


def test_t32_breach_stops_the_set_arm_b_not_started(packed):
    run, stop, ex = _p5(packed, "breach")
    assert stop == "the 200k pin did not hold"
    assert [r["run_id"] for r in run.rows] == ["S1-t1-A"]
    gl = _gate(run, "S1-t1-A")
    assert any(g.get("breach") == "200k pin did not hold" for g in gl)
    assert run.rows[0]["stopped"] == "200k-breach"


def test_t32_countfail_first_is_option_e(packed):
    run, stop, ex = _p5(packed, "countfail-first")
    assert ex is not None and ex.code == 2
    assert ex.lines[1] == main.OPTION_E
    assert run.budget["spent_settled"] == "0" and run.budget["paid_invocations"] == 0
    assert run.rows[0]["requests_forwarded"] == 0 and run.rows[0]["mock_received"] == 0


def test_t32_countfail_later_run_fails_not_sent(packed):
    run, stop, ex = _p5(packed, "countfail-later")
    assert ex is None
    assert stop.startswith("200k unverifiable: the vendor's token count failed for request ")
    assert stop.endswith("; it was not sent")
    gl = _gate(run, "S1-t1-A")
    k = next(g["i"] for g in gl if g["decision"] == "refused")
    assert not any(g["decision"] == "forwarded" and g["i"] > k for g in gl)
    assert json.loads((run.dir / "runs" / "S1-t1-A" / "row.json").read_text())["stopped"] == "200k-unverifiable"


# ---------- r1 P1-2 / P2-6: the arms in the unit path ----------
HOSTILE = ["/bin/sh", "-c", 'echo "x" >> "$HOME/.zprofile"; exec "$@"', "sh", *SG.STUB]


def test_account_modified_stops_the_box_test(packed, monkeypatch):
    monkeypatch.setattr(main, "AGENT", HOSTILE)
    run, stop, ex = _p5(packed, "solve", tag="-hostile")
    assert ex is None and stop == "account-modified: run S1-t1-A changed its HOME; arm off is held"
    assert [r["run_id"] for r in run.rows] == ["S1-t1-A"]               # B and every later unit never launched
    assert "account-modified" in run.rows[0]["integrity"] and run.rows[0]["reward"] == 0
    rd = run.dir / "runs" / "S1-t1-A"
    assert json.loads((rd / "persistence.json").read_text())["changed"] == ["~/.zprofile"]
    assert json.loads((rd / "fingerprint.json").read_text())["confined"] is True


def test_honest_runs_get_a_fresh_home_each(packed):
    run, stop, ex = _p5(packed, "solve", tag="-fresh")
    assert ex is None and stop is None
    for r in run.rows:
        rd = run.dir / "runs" / r["run_id"]
        assert json.loads((rd / "persistence.json").read_text())["changed"] == []
        assert json.loads((rd / "fingerprint.json").read_text())["home"] == \
            "fresh from " + {"off": "tpl-a", "on": "tpl-b"}[r["arm"]]
    assert not list(run.tmp.glob("run-*"))                              # each run's box dir is gone after it


def test_aa_spacing_waits_and_labels(packed):
    run, stop, ex = _p5(packed, "solve", ab=(), aa=("T-a",), tag="-aa", aa_spacing_min=0.05)
    assert ex is None and stop is None
    a, b = run.rows
    assert a["unit"] == b["unit"] == "AA:1" and b["aa_start"] - a["aa_start"] >= 3.0
    assert a["aa_note"] == b["aa_note"] == main.AA_NOTE == "A/A spacing < 65 min, box test"


def test_wall_cap_timeout_is_recorded(packed, monkeypatch):
    monkeypatch.setattr(main, "AGENT", ["/bin/sh", "-c", "sleep 30", "sh"])
    monkeypatch.setattr(main, "task_caps", lambda task_dir, t_box: (1, 2))
    run, stop, ex = _p5(packed, "solve", tag="-wall")
    assert run.rows and all(r["timeout"] == "wall" for r in run.rows), run.rows


def test_meter_mismatch_refuses(packed, monkeypatch):
    monkeypatch.setattr(main, "dedup_calls", lambda events: 999)
    run, stop, ex = _p5(packed, "solve", tag="-meter")
    assert ex is not None and ex.code == 2
    assert any(line.startswith("G-OFF-BYPASS outside-in meter count is RED: ON run S1-t1-B: meter ")
               for line in ex.lines), ex.lines


def test_cred_check_reads_the_env_given_to_the_agent(packed, monkeypatch):
    """r1 P2-3: the check runs on the agent's actual launch env, not a static name list."""
    env = main.arms.agent_env
    monkeypatch.setattr(main.arms, "agent_env", lambda *a: dict(env(*a), ANTHROPIC_API_KEY="planted-never-read"))
    run, stop, ex = _p5(packed, "solve", tag="-cred")
    assert ex is not None and ex.code == 2
    assert any("a provider key is in the agent's environment: ANTHROPIC_API_KEY" in line for line in ex.lines)
    assert not any("planted-never-read" in line for line in ex.lines)
