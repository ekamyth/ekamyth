"""Run 4: synthetic metadata only. No prompts, command texts, live homes or calls."""
import hashlib
import importlib.util
import json
import random
import socket
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT / "mac_smoke"))
import run4_readout as R


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("readout attempted network or subprocess execution")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)


def pairs(line, a, b):
    return [{"A": {line: x}, "B": {line: y}} for x, y in zip(a, b)]


@pytest.mark.parametrize("line", R.LINES)
@pytest.mark.parametrize("verdict", ["AT PAR", "BETTER", "WORSE"])
def test_every_line_every_verdict_hand_computed_ci(line, verdict):
    # Identical task pairs: every possible bootstrap sample has this exact value.
    if line == "pass":
        a, b = {"AT PAR": (1, 1), "BETTER": (0, 1), "WORSE": (1, 0)}[verdict]
        expected = b - a
    else:
        a, b = 10, {"AT PAR": 10, "BETTER": 8, "WORSE": 12}[verdict]
        expected = b / a
    cell = R.paired_line(pairs(line, [a, a], [b, b]), line, b=8)
    assert cell["verdict"] == verdict
    assert cell["ci"] == [expected, expected]
    assert cell["estimate"] == expected and cell["n"] == 2


def test_nonconstant_paired_ratio_and_linear_percentiles_by_hand():
    # Seed's 8 draws of 2 indices: 10, 00, 11, 10, 01, 01, 01, 11.
    # Sorted ratios: 1, 2.5, 2.5, 2.5, 2.5, 2.5, 3, 3.
    # Quantile positions .175 and 6.825 -> 1.2625 and 3.
    cell = R.paired_line(pairs("wall", [1, 3], [1, 9]), "wall", b=8)
    assert cell["ci"] == pytest.approx([1.2625, 3])
    assert cell["estimate"] == 2.5  # ratio of task means, not mean of task ratios (2)
    assert cell["verdict"] == "WORSE"


def test_nonconstant_paired_pass_difference_ci_by_hand():
    # Same draws; differences sorted: -1, -1, 0, 0, 0, 0, 0, 1.
    cell = R.paired_line(pairs("pass", [0, 1], [1, 0]), "pass", b=8)
    assert cell["ci"] == pytest.approx([-1, .825])
    assert cell["estimate"] == 0 and cell["verdict"] == "AT PAR"


@pytest.mark.parametrize("ratio", [.95, 1.05])
def test_exact_five_percent_ratio_boundary_is_at_par(ratio):
    assert R.paired_line(pairs("wall", [1], [ratio]), "wall", b=2)["verdict"] == "AT PAR"


@pytest.mark.parametrize("delta", [-.05, .05])
def test_exact_five_point_pass_boundary_is_at_par(delta):
    # Twenty tasks, one paired pass difference; force each draw to use all 20.
    class Balanced:
        def __init__(self, seed):
            self.i = -1
        def randrange(self, n):
            self.i += 1
            return self.i % n
    from unittest.mock import patch
    a, b = ([0] * 20, [1] + [0] * 19) if delta > 0 else ([1] + [0] * 19, [0] * 20)
    with patch.object(R.random, "Random", Balanced):
        cell = R.paired_line(pairs("pass", a, b), "pass", b=2)
    assert cell["ci"] == [delta, delta] and cell["verdict"] == "AT PAR"


def test_fresh_rng_per_line_default_10000_and_fixed_seed():
    assert R.B == 10000 and R.SEED == 20261128
    ps = [{"A": {line: (int(x == 1) if line == "pass" else x) for line in R.LINES},
           "B": {line: (int(y == 1) if line == "pass" else y) for line in R.LINES}}
          for x, y in [(1, 1), (3, 9), (2, 5)]]
    first = {line: R.paired_line(ps, line) for line in R.LINES}
    random.seed(42)  # global random state cannot affect the result
    second = {line: R.paired_line(ps, line) for line in reversed(R.LINES)}
    assert first == second
    assert first["wall"]["ci"] == first["cache $"]["ci"]
    assert R.paired_line.__kwdefaults__["b"] == 10000


@pytest.mark.parametrize("line", R.LINES)
@pytest.mark.parametrize("value", [None, -1, float("nan"), float("inf"), "1"])
def test_missing_or_invalid_metric_never_becomes_a_verdict(line, value):
    cell = R.paired_line(pairs(line, [1, 1], [1, value]), line, b=8)
    assert cell["verdict"].startswith(f"INCOMPLETE {line}") and "ci" not in cell


def test_zero_denominator_is_incomplete_no_discarding_draws():
    cell = R.paired_line(pairs("cache $", [0, 1], [0, 1]), "cache $", b=8)
    assert cell["verdict"].startswith("INCOMPLETE") and "zero plain" in cell["verdict"]
    assert R.paired_line([], "pass")["verdict"].startswith("INCOMPLETE")


MODEL = "synthetic-model"
QUOTES = {MODEL: tuple(map(D, ("2", "3", "4", ".5", "6")))}


def assistant(mid="made-up-message", parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"id": mid, "model": MODEL, "usage": {
                "input_tokens": 1000, "output_tokens": 100, "cache_read_input_tokens": 2000,
                "cache_creation_input_tokens": 3000, "inference_geo": "global", "speed": "standard",
                "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 2000}}}}


def stream(*, repeat=1, residual=False):
    mu = {"inputTokens": 1000, "outputTokens": 150 if residual else 100,
          "cacheReadInputTokens": 2000, "cacheCreationInputTokens": 3100 if residual else 3000}
    return [assistant()] * repeat + [{"type": "result", "modelUsage": {MODEL: mu}}]


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


@pytest.fixture
def engine(monkeypatch):
    rp = R.proof_replay.load_rp()
    cfg = {"model": MODEL, "quotes": QUOTES}
    monkeypatch.setattr(R.proof_replay, "load_rp", lambda: rp)
    monkeypatch.setattr(rp, "load_card", lambda path: {})
    monkeypatch.setattr(rp, "run_setting", lambda model, rates: cfg)
    monkeypatch.setattr(R, "RUN1_N", 2)     # the fixtures are 2-task runs; the real 20-id floor is tested below
    return rp, cfg


@pytest.fixture
def run_dir(tmp_path, engine):
    ids = ["made-up-task-1", "made-up-task-2"]
    (tmp_path / "ids.txt").write_text("\n".join(ids) + "\n")
    sha = hashlib.sha256((tmp_path / "ids.txt").read_bytes()).hexdigest()
    (tmp_path / "run.json").write_text(json.dumps({"order": ids, "n": 2, "ids_file": "ids.txt",
                                                  "ids_file_sha256": sha, "starting_model": MODEL}))
    rows = []
    for task in ids:
        (tmp_path / task).mkdir()
        for arm, user in (("A", "noaos"), ("B", "yesaos")):
            write_rows(tmp_path / task / f"stream-{user}.jsonl", stream(repeat=3))
            rows.append({"task_id": task, "arm": arm, "pass": True, "outcome": "PASS", "wall_s": 10})
    write_rows(tmp_path / "results.jsonl", rows)
    write_rows(tmp_path / "meter.jsonl", [{"task_id": task, "arm": "B", "shape_moved": flag}
                                         for task, flag in zip(ids, ("n", "y"))])
    return tmp_path


def assert_deduped(rp, cfg, path):
    metrics, cost, issues = R.stream_metrics(rp, cfg, path)
    assert not issues
    # $0.002 input + .0006 output + .001 read + .003 5m + .008 1h.
    assert cost == D(".0146")
    assert metrics["cache $"] == .012 and metrics["turns"] == 1
    assert metrics["prompt tokens per call"] == 1000


def test_triplicate_message_counted_once(engine, tmp_path):
    path = tmp_path / "stream.jsonl"
    write_rows(path, stream(repeat=3))
    assert_deduped(*engine, path)


def test_dedupe_mutation_is_red(engine, tmp_path):
    rp, cfg = engine
    path = tmp_path / "stream.jsonl"
    write_rows(path, stream(repeat=3))
    source = Path(rp.__file__).read_text()
    old = "self.msgs[i] = rec"
    assert source.count(old) == 1
    # Remove dedupe by storing every event under a distinct key. Same oracle must fail.
    source = source.replace(old, "self.msgs[str(len(self.msgs))] = rec")
    spec = importlib.util.spec_from_loader("run_pair_no_dedupe", loader=None)
    mutant = importlib.util.module_from_spec(spec)
    mutant.__file__ = rp.__file__
    exec(compile(source, rp.__file__, "exec"), mutant.__dict__)
    with pytest.raises(AssertionError):
        assert_deduped(mutant, cfg, path)


def test_cache_cost_includes_residual_write_at_one_hour(engine, tmp_path):
    path = tmp_path / "stream.jsonl"
    write_rows(path, stream(residual=True))
    metrics, cost, issues = R.stream_metrics(*engine, path)
    assert not issues and cost == D(".0153")
    assert metrics["cache $"] == .0124


def test_cache_pricing_preserves_prompt_threshold_and_geo(engine, tmp_path, monkeypatch):
    rp, cfg = engine
    monkeypatch.setattr(rp, "HAIKU55", MODEL)
    cfg = {**cfg, "quotes": {**QUOTES, MODEL + " >100k": tuple(q * 10 for q in QUOTES[MODEL])}}
    path = tmp_path / "stream.jsonl"
    rows = stream()
    rows[0]["message"]["usage"].update(input_tokens=99000, inference_geo="us")
    rows[-1]["modelUsage"][MODEL]["inputTokens"] = 99000
    write_rows(path, rows)
    metrics, _, issues = R.stream_metrics(rp, cfg, path)
    # 104k prompt takes the expensive row, even for the cache-only price pass.
    assert not issues and metrics["cache $"] == .132  # .012 * 10 * 1.1


def test_residual_with_prompt_tokens_keeps_the_requested_row(engine, tmp_path):
    rp, cfg = engine
    served = "synthetic-cheaper-model"
    cfg = {**cfg, "quotes": {**QUOTES, served: tuple(q / 2 for q in QUOTES[MODEL])}}
    path = tmp_path / "stream.jsonl"
    rows = stream(residual=True)
    rows[0]["message"]["model"] = served
    write_rows(path, rows)
    metrics, cost, issues = R.stream_metrics(rp, cfg, path)
    # r5: this residual carries PROMPT-side tokens (a request the stream never showed), so it is NOT relabelled
    # as main-turn output: it keeps the requested model's row, exactly as before the unstreamed-output fix (.0146/2 + .0003 + .0004).
    assert not issues and cost == D(".008")
    assert metrics["cache $"] == .0064


def test_prompt_mean_uses_all_observed_calls_turns_main_only(engine, tmp_path):
    path = tmp_path / "stream.jsonl"
    rows = stream()
    sub = assistant("made-up-sub", parent="made-up-parent")
    sub["message"]["usage"]["input_tokens"] = 500
    rows.insert(1, sub)
    mu = rows[-1]["modelUsage"][MODEL]
    mu.update(inputTokens=1500, outputTokens=200, cacheReadInputTokens=4000, cacheCreationInputTokens=6000)
    write_rows(path, rows)
    metrics, _, _ = R.stream_metrics(*engine, path)
    assert metrics["prompt tokens per call"] == 750 and metrics["turns"] == 1


def test_kept_moved_each_reports_all_six_lines_and_n(run_dir):
    report = R.readout(run_dir, b=8)
    assert report["split"] == "measured" and not report["issues"]
    assert set(report["groups"]) == {"ALL", "KEPT", "MOVED"}
    for group, lines in report["groups"].items():
        assert tuple(lines) == R.LINES
        assert all(c["n"] == (2 if group == "ALL" else 1) and c["verdict"] == "AT PAR" for c in lines.values())


def test_any_meter_move_marks_session_moved_and_duplicate_flags_do_not_add_tasks(run_dir):
    rows = R.read_rows(run_dir / "meter.jsonl")
    rows += [dict(rows[0], shape_moved="y")] * 3
    write_rows(run_dir / "meter.jsonl", rows)
    report = R.readout(run_dir, b=8)
    assert report["groups"]["MOVED"]["wall"]["n"] == 2
    assert report["groups"]["KEPT"]["wall"]["verdict"].startswith("INCOMPLETE")


@pytest.mark.parametrize("missing", ["file", "field", "task"])
def test_missing_meter_is_not_measured_never_assumed_kept(run_dir, missing):
    path = run_dir / "meter.jsonl"
    if missing == "file":
        path.unlink()
    else:
        rows = R.read_rows(path)
        if missing == "field":
            rows[0].pop("shape_moved")
        else:
            rows.pop()
        write_rows(path, rows)
    report = R.readout(run_dir, b=8)
    assert report["split"].startswith("not measured") and set(report["groups"]) == {"ALL"}


@pytest.mark.parametrize("a,b,want_a,want_b", [(None, None, "not measured", "not measured"),
                                              (".0292", ".0292", "PASS", "PASS"),
                                              (".0292", ".04", "PASS", "FAIL")])
def test_console_crosscheck_per_arm(run_dir, a, b, want_a, want_b):
    report = R.readout(run_dir, console_a=D(a) if a else None, console_b=D(b) if b else None, b=8)
    assert report["console"]["A"].startswith(want_a)
    assert report["console"]["B"].startswith(want_b)


@pytest.mark.parametrize("kit,want", [("10.3", "PASS"), ("9.7", "PASS"), ("10.30001", "FAIL"), ("9.69999", "FAIL")])
def test_console_exact_three_percent_boundary(kit, want):
    assert R.proof_replay.console_check(D(kit), 0, D(10)).startswith(want)


@pytest.mark.parametrize("field,line", [("wall_s", "wall"), ("pass", "pass")])
def test_missing_harness_field_is_incomplete(run_dir, field, line):
    rows = R.read_rows(run_dir / "results.jsonl")
    rows[0].pop(field)
    write_rows(run_dir / "results.jsonl", rows)
    cell = R.readout(run_dir, b=8)["groups"]["ALL"][line]
    assert cell["verdict"].startswith(f"INCOMPLETE {line}")


@pytest.mark.parametrize("where", ["assistant", "result"])
def test_missing_token_field_is_not_zero_or_favorable(run_dir, where):
    path = run_dir / "made-up-task-1" / "stream-noaos.jsonl"
    rows = stream()
    if where == "assistant":
        rows[0]["message"]["usage"].pop("input_tokens")
    else:
        rows[-1]["modelUsage"][MODEL].pop("inputTokens")
    write_rows(path, rows)
    report = R.readout(run_dir, console_a=D(".0292"), b=8)
    for line in ("$/task", "cache $", "turns", "prompt tokens per call"):
        assert report["groups"]["ALL"][line]["verdict"].startswith("INCOMPLETE")
    assert report["console"]["A"].startswith("not measured")


def edit_run(run_dir, **kw):
    path = run_dir / "run.json"
    rec = json.loads(path.read_text())
    rec.update(kw)
    path.write_text(json.dumps(rec))


@pytest.mark.parametrize("key", ["ids_file_sha256", "tasks_file_sha256"])
def test_smoke_ids_sha_is_never_pooled(run_dir, key):
    (run_dir / "ids.txt").unlink()
    edit_run(run_dir, **{"ids_file_sha256": None, key: R.SMOKE_SHA})
    with pytest.raises(R.Incomplete, match="SMOKE"):
        R.readout(run_dir, b=8)


@pytest.mark.parametrize("missing", ["directory", "arm", "result_row"])
def test_fewer_than_runs_ids_refuses_instead_of_complete_case_pooling(run_dir, missing):
    task = run_dir / "made-up-task-2"
    if missing == "directory":
        for p in task.iterdir():
            p.unlink()
        task.rmdir()
    elif missing == "arm":
        (task / "stream-yesaos.jsonl").unlink()
    else:
        write_rows(run_dir / "results.jsonl", R.read_rows(run_dir / "results.jsonl")[:-1])
    with pytest.raises(R.Incomplete, match="run.*ids|fewer task-arm"):
        R.readout(run_dir, b=8)


def test_recorded_ids_file_hash_fallback_matches_base_swe_schema(run_dir):
    edit_run(run_dir, ids_file_sha256=None)
    assert R.readout(run_dir, b=8)["groups"]["ALL"]["pass"]["n"] == 2


def test_unavailable_ids_and_no_digest_refuses(run_dir):
    edit_run(run_dir, ids_file_sha256=None)
    (run_dir / "ids.txt").unlink()
    with pytest.raises(R.Incomplete, match="ids file sha256"):
        R.readout(run_dir, b=8)


def test_missing_order_member_cannot_shrink_run(run_dir):
    edit_run(run_dir, order=["made-up-task-1"], n=1)
    with pytest.raises(R.Incomplete, match="order differs"):
        R.readout(run_dir, b=8)


def test_duplicate_result_row_refuses(run_dir):
    rows = R.read_rows(run_dir / "results.jsonl")
    write_rows(run_dir / "results.jsonl", rows + rows[:1])
    with pytest.raises(R.Incomplete, match="duplicate"):
        R.readout(run_dir, b=8)


@pytest.mark.parametrize("field,value", [("reason", "harness unavailable"), ("pass", None)])
def test_ungraded_run_is_not_harness_failure_measurement(run_dir, field, value):
    # INVALID / ungraded rows stay INCOMPLETE (2026-11-28)
    rows = R.read_rows(run_dir / "results.jsonl")
    rows[0].update({"pass": False, "outcome": "FAIL", field: value})
    write_rows(run_dir / "results.jsonl", rows)
    assert R.readout(run_dir, b=8)["groups"]["ALL"]["pass"]["verdict"].startswith("INCOMPLETE")


@pytest.mark.parametrize("field", ["timeout", "turn_capped"])
def test_a_timeout_or_turn_cap_fail_scores_pass_zero(run_dir, field):
    # (1) 2026-11-28, the prereg's "a timeout is a FAIL" (repro/analyze.py:28): pass = 0, not INCOMPLETE
    rows = R.read_rows(run_dir / "results.jsonl")
    rows[0].update({"pass": False, "outcome": "FAIL", "reason": "task-timeout: 1800 s", field: True})
    write_rows(run_dir / "results.jsonl", rows)
    report = R.readout(run_dir, b=8)
    assert not report["groups"]["ALL"]["pass"]["verdict"].startswith("INCOMPLETE")
    assert not any("pass missing" in i for i in report["issues"])


def test_mutation_a_killed_fail_back_to_incomplete_goes_red(run_dir, monkeypatch):
    src = open(R.__file__).read()
    old = "metrics[\"pass\"] = int(passed) if graded else (0 if killed else None)"
    assert src.count(old) == 1
    rows = R.read_rows(run_dir / "results.jsonl")
    rows[0].update({"pass": False, "outcome": "FAIL", "reason": "task-timeout: 1800 s", "timeout": True})
    write_rows(run_dir / "results.jsonl", rows)
    mut = _load_mut(src.replace(old, "metrics[\"pass\"] = int(passed) if graded else None"), monkeypatch)
    assert mut.readout(run_dir, b=8)["groups"]["ALL"]["pass"]["verdict"].startswith("INCOMPLETE")


def _load_mut(src, monkeypatch):
    import types
    mod = types.ModuleType("run4_readout_mut")
    mod.__file__ = R.__file__
    exec(compile(src, R.__file__, "exec"), mod.__dict__)
    monkeypatch.setattr(mod.proof_replay, "load_rp", R.proof_replay.load_rp)
    mod.RUN1_N = 2
    return mod


def test_unpriced_model_never_passes_console_or_cost_line(run_dir):
    path = run_dir / "made-up-task-1" / "stream-yesaos.jsonl"
    rows = stream()
    rows[0]["message"]["model"] = "synthetic-unquoted-model"
    write_rows(path, rows)
    report = R.readout(run_dir, console_b=D(".0292"), b=8)
    assert report["console"]["B"].startswith("not measured")
    assert report["groups"]["ALL"]["$/task"]["verdict"].startswith("INCOMPLETE")


def test_unknown_call_kind_cannot_mean_zero_turns(run_dir):
    path = run_dir / "made-up-task-1" / "stream-noaos.jsonl"
    rows = stream()
    rows[0].pop("parent_tool_use_id")
    write_rows(path, rows)
    assert R.readout(run_dir, b=8)["groups"]["ALL"]["turns"]["verdict"].startswith("INCOMPLETE")


def test_missing_message_id_is_incomplete(run_dir):
    path = run_dir / "made-up-task-1" / "stream-noaos.jsonl"
    rows = stream()
    rows[0]["message"]["id"] = ""
    write_rows(path, rows)
    assert R.readout(run_dir, b=8)["groups"]["ALL"]["turns"]["verdict"].startswith("INCOMPLETE")


def test_invalid_run_refuses_all_verdicts(run_dir):
    edit_run(run_dir, invalid="synthetic invalid marker")
    with pytest.raises(R.Incomplete, match="INVALID"):
        R.readout(run_dir, b=8)


def test_extra_task_stream_refuses_contamination(run_dir):
    task = run_dir / "made-up-extra-task"
    task.mkdir()
    write_rows(task / "stream-yesaos.jsonl", stream())
    with pytest.raises(R.Incomplete, match="outside run.json"):
        R.readout(run_dir, b=8)


def test_ids_file_digest_mismatch_refuses(run_dir):
    (run_dir / "ids.txt").write_text("made-up-other-task\n")
    with pytest.raises(R.Incomplete, match="sha256 mismatch"):
        R.readout(run_dir, b=8)


def test_malformed_stream_refuses_instead_of_skipping_missing_data(run_dir):
    (run_dir / "made-up-task-1" / "stream-noaos.jsonl").write_text("{\n")
    with pytest.raises(R.Incomplete, match="invalid JSONL"):
        R.readout(run_dir, b=8)


def test_cli_six_lines_splits_percentiles_and_console(run_dir, capsys):
    assert R.main([str(run_dir), "--console-usd-a", ".0292", "--console-usd-b", ".04"]) == 0
    text = capsys.readouterr().out
    assert text.count("ALL n=2") == 6 and text.count("KEPT n=1") == 6 and text.count("MOVED n=1") == 6
    assert "B=10000" in text and "20261128" in text and "2.5th/97.5th" in text and "linear" in text
    assert "Console arm A: PASS" in text and "Console arm B: FAIL" in text


def test_cli_missing_field_never_prints_at_par_for_that_line(run_dir, capsys):
    rows = R.read_rows(run_dir / "results.jsonl")
    rows[0].pop("wall_s")
    write_rows(run_dir / "results.jsonl", rows)
    assert R.main([str(run_dir)]) == 2
    text = capsys.readouterr().out
    assert "ALL n=2 | wall: INCOMPLETE" in text


def test_cli_missing_run_is_explicit_incomplete(tmp_path, capsys):
    assert R.main([str(tmp_path)]) == 2
    assert capsys.readouterr().out.startswith("INCOMPLETE run.json")


def test_cli_missing_split_reports_all_unmeasured_lines(run_dir, capsys):
    # (4) 2026-11-28: no shape_moved export = the KEPT/MOVED splits are NOT MEASURED and the read-out exits 0
    (run_dir / "meter.jsonl").unlink()
    assert R.main([str(run_dir)]) == 0
    text = capsys.readouterr().out
    assert text.count("NOT MEASURED shape_moved") == 12 and "INCOMPLETE shape_moved" not in text
    assert "KEPT n=not measured" in text and "MOVED n=not measured" in text


# (2) 2026-11-28: the smoke is refused by its id SET too, and fewer ids than RUN1 is never a Run 4 read-out
def test_smoke_ids_refused_by_set_through_the_file_hash_branch(run_dir):
    ids = sorted(R.SMOKE_IDS)
    for t in list(run_dir.iterdir()):
        if t.is_dir():
            for f in t.iterdir():
                f.unlink()
            t.rmdir()
    (run_dir / "ids.txt").write_text("\r\n".join(ids) + "\r\n")      # a byte-different copy of the smoke ids
    (run_dir / "run.json").write_text(json.dumps({"order": ids, "n": 3, "ids_file": "ids.txt", "starting_model": MODEL}))
    with pytest.raises(R.Incomplete, match="SMOKE ids"):
        R.readout(run_dir, b=8)


def test_fewer_ids_than_run1_refuses(run_dir, monkeypatch):
    monkeypatch.setattr(R, "RUN1_N", 20)
    with pytest.raises(R.Incomplete, match="fewer than RUN1"):
        R.readout(run_dir, b=8)


# review 2026-11-28: exclusions never add ids (P1) and never make a full run look like the smoke (P2)
def test_a_foreign_exclusion_cannot_fill_the_20_id_floor(run_dir, monkeypatch):
    monkeypatch.setattr(R, "RUN1_N", 3)
    rec = json.loads((run_dir / "run.json").read_text())
    rec["pre_run_excluded"] = {"not-in-the-ids-file": "x"}
    (run_dir / "run.json").write_text(json.dumps(rec))
    with pytest.raises(R.Incomplete, match="outside the run.s ids file"):
        R.readout(run_dir, b=8)


def test_exclusions_leaving_the_smoke_three_are_not_refused_as_smoke(run_dir, monkeypatch):
    monkeypatch.setattr(R, "RUN1_N", 3)
    smoke = sorted(R.SMOKE_IDS)
    ids = ["made-up-task-1", "made-up-task-2"] + smoke
    (run_dir / "ids.txt").write_text("\n".join(ids) + "\n")
    rec = {"order": smoke, "n": 3, "ids_file": "ids.txt", "starting_model": MODEL,
           "pre_run_excluded": {"made-up-task-1": "x", "made-up-task-2": "x"}}
    (run_dir / "run.json").write_text(json.dumps(rec))
    with pytest.raises(R.Incomplete) as e:
        R.readout(run_dir, b=8)
    assert "SMOKE" not in str(e.value)         # refused later (its streams are absent), never as the smoke


def test_readout_prints_the_run_limits(run_dir, capsys):
    rec = json.loads((run_dir / "run.json").read_text())
    rec["served_cred_labels"] = {"bound": "one", "note": "account: not identified (forwarded login), bound: one"}
    rec["plan_tier"] = {"declared": "max-20x", "verified": False}
    (run_dir / "run.json").write_text(json.dumps(rec))
    R.main([str(run_dir)])
    text = capsys.readouterr().out
    assert "RUN LIMITS (stated, not measured):" in text
    assert "account: not identified (forwarded login), bound: one" in text
    assert "plan tier: max-20x (declared by the operator, verified: False)" in text
