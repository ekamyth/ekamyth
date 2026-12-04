"""Both arms start on claude-fable-5-2. Since §1j Fable is --starting-model’s default: the pre-flight refuses an argv that
does not start on the setting; ALLOWED, DEAREST and the metered smoke's reserves are pinned at the kit's own card row;
analyze.py reads the recorded start (AMENDMENT 5) and withholds the claim only for a run.json that records none.
$0: no sudo, no network, no model."""
import importlib.machinery
import importlib.util
import json
from decimal import Decimal as D
from pathlib import Path

import kitfix  # noqa: F401  (puts kit/ and spend/ on sys.path)
import budget
import gate as G

KIT = Path(__file__).resolve().parent.parent
FABLE, SONNET = "claude-fable-5-2", "claude-sonnet-5"


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RP = _load("run_pair", KIT / "mac_smoke" / "run_pair.py")
AN = _load("analyze", KIT / "repro" / "analyze.py")


def test_both_arms_start_on_fable():
    argv = RP.SG.frozen_argv("<instruction.md>", RP.MAX_TURNS)
    assert argv[argv.index("--model") + 1] == FABLE
    assert RP.STARTING_MODEL == budget.PIN == G.PIN == FABLE
    assert RP.start_model_problems() == [] == RP.start_model_problems(FABLE)


def test_start_check_refuses_an_argv_off_the_setting(monkeypatch):
    monkeypatch.setattr(RP, "run_argv", lambda instr, model: RP.SG.frozen_argv(instr, RP.MAX_TURNS, SONNET))
    assert RP.start_model_problems(FABLE) == [
        f"arm {arm}: the frozen argv starts on --model '{SONNET}', not the run's --starting-model {FABLE}"
        for arm in ("A", "B")]


def test_allowed_and_dearest():
    assert RP.ALLOWED["A"] == {FABLE, "claude-haiku-4-5"}
    assert FABLE in RP.ALLOWED["B"]
    assert RP.DEAREST == {"A": FABLE, "B": "claude-fable-5"}
    rates = RP.load_card(RP.RATES)
    for arm in ("A", "B"):                               # DEAREST is the dearest request bound the arm's set admits
        bounds = [RP.per_request(rates, m)[0] for m in RP.ALLOWED[arm] if RP.row(rates, m)]
        assert RP.per_request(rates, RP.DEAREST[arm])[0] == max(bounds)


def test_card_row_is_the_kits_own():
    rates = RP.load_card(RP.RATES)
    assert RP.row(rates, FABLE) == (D("16.0"), D("40.0"))                 # the sha-pinned card (FABLE is not in DOCS)
    assert RP.QUOTES[FABLE] == ("8", "10", "16", "0.20", "40")
    assert json.loads((KIT / "repro" / "rates.json").read_text())["rows"][FABLE] == list(RP.QUOTES[FABLE])


def test_reserves_at_the_fable_start():
    rates = RP.load_card(RP.RATES)
    assert RP.per_request(rates, "claude-fable-5-2") == (D("3.52768"), D("12.80000"))
    assert RP.per_request(rates, "claude-fable-5") == (D("4.40960"), D("16.00000"))
    got = {n: (RP.reserve(rates, "A", n), RP.reserve(rates, "B", n)) for n in (1, 2)}
    assert got == {1: (D("16.32768"), D("20.40960")), 2: (D("19.85536"), D("24.81920"))}
    assert sum(got[1]) == D("36.73728") > RP.BUDGET and sum(got[2]) == D("44.67456")   # no N_RUN_PUB fits $30


def test_box_bounds_at_the_fable_pin():
    assert (budget.C_PIN, budget.C, budget.X_BREACH) == (D("3.52768"), D("3.52768"), D("12.80000"))
    assert (budget.W_RUN, budget.W_PAIR) == (D("52.9152"), D("105.8304"))


def test_analyze_reads_the_recorded_start_and_withholds_only_an_unrecorded_one(tmp_path):
    order = [f"t{i}" for i in range(3)]
    want = sorted(order)
    AN.random.Random(AN.SEED).shuffle(want)
    for start, gap in ((FABLE, False), (SONNET, False), (None, True), ("", True)):
        run = {"seed": AN.SEED, "order": want}
        run.update({} if start is None else {"starting_model": start})
        (tmp_path / "run.json").write_text(json.dumps(run))
        got = AN.order_record(tmp_path / "results.jsonl")
        assert any("starting_model" in g for g in got[2]) is gap
        assert got[3] == (start or None)
