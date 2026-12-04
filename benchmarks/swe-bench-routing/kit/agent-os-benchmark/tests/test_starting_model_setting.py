"""run_pair.py §1j: the STARTING model is a run setting, `--starting-model`
(default claude-fable-5-2), not a code constant. It is both arms' `--model`, recorded in run.json and every row; a
start with no price, or outside arm B's set, refuses at $0 before task 1; a start the card has no row for is priced at
the public list rate (`price_source: public-page`). An out-of-set served model STOPS the run (P1-2); analyze.py reads
the recorded start (P1-1, AMENDMENT 5); aob-arm's probe reads its whole output, bounded (P2). $0: the real main(),
arm_task(), Watch and aob-arm probe, with a fake pack, a fake arm stream and a fake `claude`; no sudo, no network, no
model."""
import importlib.machinery
import importlib.util
import json
from decimal import Decimal as D
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parent.parent
FABLE, OPUS, SONNET, HAIKU = "claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5", "claude-haiku-4-5"


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RP = _load("run_pair", KIT / "mac_smoke" / "run_pair.py")
AN = _load("analyze", KIT / "repro" / "analyze.py")
ARM = _load("aob_arm", KIT / "mac_smoke" / "cmd" / "aob-arm")


def stream(model, mid="m1"):
    """One arm's stream-json: one main-turn response served by `model`, a trailing line, and the result."""
    usage = {"input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
             "inference_geo": "global", "speed": "standard"}
    return [json.dumps({"type": "assistant", "parent_tool_use_id": None,
                        "message": {"id": mid, "model": model, "usage": usage}}) + "\n",
            json.dumps({"type": "user", "after": mid}) + "\n",
            json.dumps({"type": "result", "subtype": "success", "num_turns": 1, "modelUsage": {model: {
                "inputTokens": 100, "outputTokens": 10, "cacheReadInputTokens": 0,
                "cacheCreationInputTokens": 0}}}) + "\n"]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """-> go(served, *flags): run_pair.main(--go) over a fake 2-task pack, every arm step answered here. served:
    {user: the model its stream names}. -> (rc, said, run.json, rows, the arm runs: [(user, argv, lines fed)])."""
    pack = tmp_path / "pack"
    (pack / "tasks").mkdir(parents=True)
    (pack / "PACK.json").write_text(json.dumps({"tasks": ["t1", "t2"], "sources": {}}))
    ids = tmp_path / "ids.txt"
    ids.write_text("t1\nt2\n")
    task = {"dir": tmp_path, "id": "t", "instr": "Fix it.", "test_files": ["test_x.py"], "f2p": [], "tops": []}
    monkeypatch.setattr(RP, "load_task", lambda d, p=None: dict(task, id=Path(d).name))
    monkeypatch.setattr(RP, "env_files", lambda t: {})
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)
    monkeypatch.setattr(RP, "auth_preflight", lambda runner, say: [])
    monkeypatch.setattr(RP, "preflight", lambda runner, user, subscription=False: ([], {}, None))
    monkeypatch.setattr(RP, "snap_changes", lambda runner, start: [])
    monkeypatch.setattr(RP, "grade_arm", lambda *a, **k: ("PASS", "1/1 fail-to-pass met"))

    def go(served, *flags):
        runs = []

        def agent(spawn, runner, user, payload, clock, gate=None, wall_s=None, watch=None):
            fed, cap = [], None
            for line in stream(served[user]):
                fed.append(line)
                cap = watch(line)
                if cap:
                    break
            runs.append((user, payload["argv"], len(fed)))
            return "".join(fed).encode(), cap, 1
        monkeypatch.setattr(RP, "agent", agent)
        said, out = [], tmp_path / f"out{len(list(tmp_path.glob('out*')))}"
        rc = RP.main(["--tasks", str(ids), "--pack", str(pack), "--launcher", "ssh", "--go", "--out", str(out),
                      *flags], runner=lambda argv, stdin=b"", timeout=None: (0, b"", b""), say=said.append,
                     spawn=None)
        rj = json.loads((out / "run.json").read_text()) if (out / "run.json").exists() else None
        res = out / "results.jsonl"
        rows = [json.loads(x) for x in res.read_text().splitlines()] if res.exists() else []
        return rc, "\n".join(said), rj, rows, runs
    return go


def model_of(argv):
    return argv[argv.index("--model") + 1]


# ---- step 1/6: the setting, its default, and another value with no code change ------------------------------------

def test_the_default_is_fable_5_2(run):
    rc, said, rj, rows, runs = run({"noaos": FABLE, "yesaos": FABLE})
    assert rc == 0 and RP.STARTING_MODEL == FABLE
    assert (rj["starting_model"], rj["model"], model_of(rj["argv"]), rj["price_source"]) == (FABLE, FABLE, FABLE, "card")
    assert rj["allowed_a"] == sorted({FABLE, HAIKU}) and rj["arm_b_pin"] is None
    assert [(u, model_of(a)) for u, a, _ in runs] == [("noaos", FABLE), ("yesaos", FABLE)] * 2
    assert [r["starting_model"] for r in rows] == [FABLE] * 4
    assert "starting model claude-fable-5-2 in both arms" in said


def test_opus_5_5_changes_both_arms_argv_and_run_json_with_no_code_edit(run):
    rc, said, rj, rows, runs = run({"noaos": OPUS, "yesaos": OPUS}, "--starting-model", OPUS)
    assert rc == 0, said
    assert (rj["starting_model"], rj["model"], model_of(rj["argv"]), rj["price_source"]) == (OPUS, OPUS, OPUS, "card")
    assert rj["starting_model_row"] == ["4.0", "5.0", "8.0", "0.2", "20.0"]
    assert rj["allowed_a"] == sorted({OPUS, HAIKU})
    assert [(u, model_of(a)) for u, a, _ in runs] == [("noaos", OPUS), ("yesaos", OPUS)] * 2
    assert [(r["arm"], r["outcome"], r["starting_model"]) for r in rows] == [("A", "PASS", OPUS), ("B", "PASS", OPUS)] * 2
    assert RP.start_model_problems(OPUS) == []
    # arm A's set follows the setting: a Fable response in an Opus-started arm A is outside it
    assert RP.outside({FABLE}, "A", RP.run_setting(OPUS, RP.load_card(RP.RATES))["allowed"]) == [FABLE]


# ---- step 2/3/6: validation and pricing, at $0 before task 1 ------------------------------------------------------

@pytest.mark.parametrize("model,why", [("claude-fable-9", "has no price"),
                                       ("claude-opus-4-1", "is not a model of arm B's set")])
def test_an_unpriceable_or_off_set_start_refuses_at_0(run, model, why):
    rc, said, rj, rows, runs = run({"noaos": model, "yesaos": model}, "--starting-model", model)
    assert rc == 2 and "REFUSED ($0, before task 1)" in said and why in said
    assert (rj, rows, runs) == (None, [], [])


def test_the_public_page_fallback_is_recorded(run, monkeypatch):
    card = RP.load_card(RP.RATES)
    monkeypatch.setattr(RP, "load_card", lambda path: {m: r for m, r in card.items() if m != FABLE})
    rc, said, rj, rows, runs = run({"noaos": FABLE, "yesaos": FABLE})
    assert rc == 0 and rj["price_source"] == "public-page" and "list rates from the public-page" in said
    # in 8 / out 40 (the public page); cache at the card's Fable rows' dearest ratio to input: 5m 1.25x, 1h 2x,
    # hit 0.1x (claude-fable-5's 1/10)
    assert [D(x) for x in rj["starting_model_row"]] == [D(8), D(10), D(16), D("0.8"), D(40)]
    a = rows[0]["requests"][0]
    assert a["cost_usd"] == pytest.approx((100 * 8 + 10 * 40) / 1e6)       # priced at that row
    assert RP.start_row(card, FABLE) == ((D("8.0"), D("10.0"), D("16.0"), D("0.2"), D("40.0")), "card")


def test_the_setting_is_the_ab_runs_only(run):
    with pytest.raises(SystemExit):
        RP.main(["--no-subscription", "--task", "x", "--starting-model", OPUS], say=lambda t: None)


# ---- P1-2: an out-of-set served model stops the run ----------------------------------------------------------------

@pytest.mark.parametrize("served,invalid,ran", [
    ({"noaos": SONNET, "yesaos": FABLE}, ("A", SONNET), ["noaos"]),
    ({"noaos": FABLE, "yesaos": "claude-opus-4-1"}, ("B", "claude-opus-4-1"), ["noaos", "yesaos"])])
def test_an_out_of_set_served_model_stops_the_run(run, served, invalid, ran):
    rc, said, rj, rows, runs = run(served)
    arm, model = invalid
    assert rc == 3 and [u for u, _, _ in runs] == ran                 # B does not start; t2 does not run
    assert [n for _, _, n in runs][-1] == 1                           # Watch stopped it at that first response
    first, then = rj["order"]                                         # the seeded order
    bad = [r for r in rows if r["outcome"] == "INVALID"]
    assert len(bad) == 1 and (bad[0]["task_id"], bad[0]["arm"]) == (first, arm) and model in bad[0]["reason"]
    assert bad[0]["reason"].startswith(f"served model outside arm {arm}'s set: ")
    rest = [(r["task_id"], r["arm"], r["outcome"]) for r in rows if r["outcome"].startswith("not-run")]
    assert rest == ([(first, "B", "not-run: served-outside")] if arm == "A" else []) + [
        (then, "A", "not-run: served-outside"), (then, "B", "not-run: served-outside")]
    assert rj["stopped"].startswith("served-outside") and model in rj["stopped"]


# ---- P1-1: analyze reads the recorded start (AMENDMENT 5) ----------------------------------------------------------

def test_analyze_takes_the_recorded_start_and_flags_a_row_that_differs(tmp_path):
    want = sorted(f"t{i}" for i in range(3))
    AN.random.Random(AN.SEED).shuffle(want)
    (tmp_path / "run.json").write_text(json.dumps({"seed": AN.SEED, "starting_model": OPUS, "order": want}))
    order, sha, gaps, start = AN.order_record(tmp_path / "results.jsonl")
    assert start == OPUS and not any("starting_model" in g for g in gaps)
    paired = [("t0", {"requests": [{"call_kind": "main", "served_model": OPUS, "cost_usd": 1.0}]},
               {"requests": [{"call_kind": "main", "served_model": OPUS, "cost_usd": 1.0},
                             {"call_kind": "sub-agent", "served_model": FABLE, "cost_usd": 1.0}]})]
    st = AN.served_table(paired, start)
    assert (st["starting_model"], st["b_other_model_requests"], st["b_requests"]) == (OPUS, 1, 2)


# ---- P2: the probe validates its WHOLE output, bounded -------------------------------------------------------------

LOUD = r'''#!/usr/bin/python3
import sys
a = sys.argv[1:]
if a == ["--version"]:
    print("2.1.330 (Claude Code)")
elif a == ["--help"]:
    print("Usage: claude [options]\nOptions:")
    for fl in %r:
        print("  %%s <x>  something" %% fl)
elif a[:1] == ["-p"]:
    head = "error: option '%%s <>' argument missing\n" %% a[1]
    msg = "error: option '%%s <%%s>' argument missing\n" %% (a[1], "x" * (%d - len(head)))
    sys.stderr.write(msg + %r)
    sys.exit(1)
'''


@pytest.mark.parametrize("tail,passes", [("", True), ("and then it ran a model call anyway\n", False)])
def test_the_probe_reads_the_whole_output_and_overflow_fails(tmp_path, monkeypatch, tail, passes):
    home = tmp_path / "noaos"
    b = home / ".local" / "bin"
    b.mkdir(parents=True)
    (home / "aob-pytest" / f"pytest-{RP.PYTEST_VERSION}.dist-info").mkdir(parents=True)
    (b / "claude").write_text(LOUD % ([f for f in RP.FLAGS if f != "--max-turns"], ARM.PROBE_OUT, tail))
    (b / "claude").chmod(0o755)

    def runner(argv, stdin=b"", timeout=None):
        if argv[:1] == [RP.SUDO] and argv[1:] in (["-v"], ["-n", "-v"]):
            return 0, b"", b""
        req = json.loads(stdin)
        return 0, json.dumps(ARM.VERBS[req["verb"]]("noaos", str(home), "/bin/zsh", req)).encode() + b"\n", b""
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)
    bad = [x for x in RP.preflight(runner, "noaos", subscription=True)[0] if "--help" in x]
    got = ARM.probe("noaos", str(home), "/bin/zsh", {"verb": "probe", "flags": ["--max-turns"]})["probe"]["--max-turns"]
    if passes:                                         # exactly PROBE_OUT bytes of the parse error: read whole, passes
        assert bad == [] and got["rc"] == 1 and len(got["out"]) == ARM.PROBE_OUT
    else:                                              # its first PROBE_OUT bytes are that error; the rest is not
        assert got == {"rc": None, "out": f"output over {ARM.PROBE_OUT} bytes"}
        assert len(bad) == 1 and "parse probe `claude -p --max-turns`" in bad[0] and "output over 4096 bytes" in bad[0]
    assert RP.CMD_SHA256 == __import__("hashlib").sha256((KIT / "mac_smoke" / "cmd" / "aob-arm").read_bytes()).hexdigest()
