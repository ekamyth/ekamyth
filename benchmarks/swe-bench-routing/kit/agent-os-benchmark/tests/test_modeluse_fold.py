"""PROOF KIT fix: modelUsage is keyed by the REQUESTED model and includes calls the proxy served with another model.
Watch.account(results, requested) must subtract the streamed tokens of served models modelUsage does not list from the
requested model's entry, so they never return as a second, Fable-priced "background" aggregate record. $0, no network.
KIT_RUN_PAIR=<path> loads another run_pair.py (the NEGATIVE CONTROL: the unpatched 19dbbb84 copy must FAIL this)."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
FABLE, OPUS = "claude-fable-5-2", "claude-opus-5-5"


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RP = _load("run_pair_fold", os.environ.get("KIT_RUN_PAIR") or KIT / "mac_smoke" / "run_pair.py")


def asst(model, mid, inp, out, cr, cw):
    u = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw,
         "inference_geo": "global", "speed": "standard"}
    return json.dumps({"type": "assistant", "parent_tool_use_id": None, "message": {"id": mid, "model": model, "usage": u}})


def mu(inp, out, cr, cw):
    return {"inputTokens": inp, "outputTokens": out, "cacheReadInputTokens": cr, "cacheCreationInputTokens": cw}


def watch():
    cfg = RP.run_setting(FABLE, RP.load_card(RP.RATES))
    w = RP.Watch(None, cfg["quotes"])
    # one Fable-served and one Opus-served request, as on the swe-run1c arm B rows
    assert w(asst(FABLE, "m1", 1000, 50, 20000, 3000)) is None
    assert w(asst(OPUS, "m2", 400, 30, 15000, 2000)) is None
    return w


def account(w, res):
    try:
        return w.account(res, FABLE)
    except TypeError:  # the unpatched 19dbbb84 signature (the negative control)
        return w.account(res)


def result(output_extra=0):
    # Claude Code reports BOTH requests under the requested model; output has a streamed under-count (output_extra)
    return [{"type": "result", "modelUsage": {FABLE: mu(1400, 80 + output_extra, 35000, 5000)}}]


def test_opus_served_tokens_are_not_double_counted():
    w = watch()
    tok, cost, why = account(w, result())
    assert why is None and cost is not None
    aggs = [r for r in w.records if r["aggregate"]]
    # only the output under-count may remain; input, cache read and cache write are fully accounted for by the stream
    assert not any(v for r in aggs for n, v in r["tokens"].items() if n != RP.REQ_TOKENS[1]), aggs
    assert tok["input_tokens"] == 1400 and tok["cache_read_input_tokens"] == 35000
    assert tok["cache_creation_input_tokens"] == 5000


def test_residual_across_two_served_models_is_unknown_never_a_bound():
    # the stream shows TWO served models (Fable m1, Opus m2), so the unstreamed output remainder cannot be
    # attributed to either: the task's cost is UNKNOWN (never priced at a bound), and the remainder's record says why.
    w = watch()
    _, cost, why = account(w, result(output_extra=100))
    assert cost is None and "not attributable" in (why or "")
    agg = [r for r in w.records if r["aggregate"]]
    assert len(agg) == 1 and agg[0]["call_kind"] == "unknown" and agg[0]["cost_usd"] is None


# the unstreamed output remainder is MAIN-turn output and takes the ONE streamed served model's row.
def _one_model_watch(model):
    cfg = RP.run_setting(FABLE, RP.load_card(RP.RATES))
    w = RP.Watch(None, cfg["quotes"])
    assert w(asst(model, "m1", 1000, 16, 20000, 3000)) is None
    assert w(asst(model, "m2", 400, 8, 15000, 2000)) is None
    return w


def _rate(w, model, out):
    return RP.list_rate(model, {"input_tokens": 0, "output_tokens": out, "cache_read_input_tokens": 0,
                                "cache_creation_input_tokens": 0}, "global", "standard", quotes=w.quotes)[0]


def test_agent_os_shape_remainder_is_main_at_the_served_opus_row():
    # arm B in Run 4a': modelUsage keyed Fable (requested), every streamed reply Opus; 6,340 output never streamed
    w = _one_model_watch(OPUS)
    _, cost, why = account(w, [{"type": "result", "modelUsage": {FABLE: mu(1400, 24 + 6340, 35000, 5000)}}])
    agg = [r for r in w.records if r["aggregate"]]
    assert why is None and len(agg) == 1
    assert agg[0]["call_kind"] == "main" and RP.canonical(agg[0]["served_model"]) == OPUS
    assert abs(agg[0]["cost_usd"] - float(_rate(w, OPUS, 6340))) < 1e-6
    assert _rate(w, OPUS, 6340) < _rate(w, FABLE, 6340)               # the old (requested-row) price was higher


def test_plain_shape_remainder_is_main_and_priced_as_before():
    # arm A: requested == served == Fable: the same dollars as before the unstreamed-output fix, now labelled main, not background
    w = _one_model_watch(FABLE)
    _, cost, why = account(w, [{"type": "result", "modelUsage": {FABLE: mu(1400, 24 + 5230, 35000, 5000)}}])
    agg = [r for r in w.records if r["aggregate"]]
    assert why is None and len(agg) == 1 and agg[0]["call_kind"] == "main"
    assert abs(agg[0]["cost_usd"] - float(_rate(w, FABLE, 5230))) < 1e-6


def test_no_stream_keeps_the_key_row_and_background_label():
    cfg = RP.run_setting(FABLE, RP.load_card(RP.RATES))
    w = RP.Watch(None, cfg["quotes"])
    _, cost, why = account(w, [{"type": "result", "modelUsage": {FABLE: mu(0, 100, 0, 0)}}])
    agg = [r for r in w.records if r["aggregate"]]
    assert len(agg) == 1 and agg[0]["call_kind"] == "background" and agg[0]["served_model"] == FABLE


def test_residual_with_prompt_tokens_is_not_relabelled_main():
    # r5 (review P1): leftover INPUT/cache tokens mean a request the stream never showed: keep its key's row and
    # never call it main, even with one streamed served model.
    w = _one_model_watch(OPUS)
    _, cost, why = account(w, [{"type": "result", "modelUsage": {FABLE: mu(1400 + 900, 24 + 50, 35000, 5000)}}])
    agg = [r for r in w.records if r["aggregate"]]
    assert len(agg) == 1 and agg[0]["call_kind"] != "main" and agg[0]["served_model"] == FABLE


def test_no_stream_remainder_keeps_the_key_row_price():
    cfg = RP.run_setting(FABLE, RP.load_card(RP.RATES))
    w = RP.Watch(None, cfg["quotes"])
    _, cost, why = account(w, [{"type": "result", "modelUsage": {FABLE: mu(0, 100, 0, 0)}}])
    agg = [r for r in w.records if r["aggregate"]]
    assert abs(agg[0]["cost_usd"] - float(_rate(w, FABLE, 100))) < 1e-6
