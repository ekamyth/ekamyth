"""PROOF KIT: proof_replay's POINT estimate (residual priced at the served model's rate) beside the upper bound.
Three cases through proof_replay.main on synthetic saved streams. $0, no network."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
FABLE, OPUS, HAIKU = "claude-fable-5-2", "claude-opus-5-5", "claude-haiku-5-5"


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PR = _load("proof_replay_t", KIT / "mac_smoke" / "proof_replay.py")


def asst(model, mid, inp=1000, out=50, cr=20000, cw=3000):
    u = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw,
         "inference_geo": "global", "speed": "standard"}
    return json.dumps({"type": "assistant", "parent_tool_use_id": None, "message": {"id": mid, "model": model, "usage": u}})


def mu(inp, out, cr, cw):
    return {"inputTokens": inp, "outputTokens": out, "cacheReadInputTokens": cr, "cacheCreationInputTokens": cw}


def stream(model, req, extra_usage=None):
    lines = [asst(model, "m1"), asst(model, "m2")]
    usage = {req: mu(2000, 100 + 400, 40000, 6000)}  # 400 output tokens beyond the streamed 100
    usage.update(extra_usage or {})
    lines.append(json.dumps({"type": "result", "modelUsage": usage, "subtype": "success", "is_error": False}))
    return "\n".join(lines) + "\n"


def run(tmp_path, capsys, start, a_model, b_model, b_extra=None):
    t = tmp_path / "task-1"
    t.mkdir()
    (t / "stream-noaos.jsonl").write_text(stream(a_model, start))
    (t / "stream-yesaos.jsonl").write_text(stream(b_model, start, b_extra))
    PR.main([str(tmp_path), "--starting-model", start])
    return capsys.readouterr().out


def arm_line(out, arm):
    return next(line for line in out.splitlines() if line.startswith(f"ARM {arm}:"))


def test_cheaper_served_model_gives_point_below_upper_bound(tmp_path, capsys):
    out = run(tmp_path, capsys, FABLE, FABLE, OPUS)
    b = arm_line(out, "B")
    up, pt = [float(x) for x in (b.split("(upper bound) $")[1].split()[0], b.split("point estimate $")[1].split()[0])]
    assert pt < up and "WARNING" not in out


def test_third_model_in_modelusage_makes_point_undefined(tmp_path, capsys):
    out = run(tmp_path, capsys, FABLE, FABLE, OPUS, b_extra={HAIKU: mu(10, 5, 0, 0)})
    assert "point estimate n/a" in arm_line(out, "B")


def test_dearer_served_model_warns_that_upper_bound_label_fails(tmp_path, capsys):
    out = run(tmp_path, capsys, OPUS, OPUS, FABLE)
    assert "WARNING ARM B" in out and "EXCEEDS" in out


def test_served_model_by_call_kind_table_shows_each_arms_served_share(tmp_path, capsys):
    out = run(tmp_path, capsys, FABLE, FABLE, OPUS)
    assert "SERVED MODEL BY CALL KIND" in out
    assert f"ARM A main: 2 calls: {FABLE} 2 (100%)" in out
    assert f"ARM B main: 2 calls: {OPUS} 2 (100%)" in out
