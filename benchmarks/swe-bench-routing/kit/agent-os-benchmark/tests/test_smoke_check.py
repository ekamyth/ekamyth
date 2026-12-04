"""PROOF KIT §1l.7 SMOKE: smoke_check's cells on synthetic saved streams. $0, no network."""
import importlib.machinery
import importlib.util
import json
import pytest
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT / "mac_smoke"))
FABLE, OPUS, SONNET = "claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5"
CW = 3000


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SC = _load("smoke_check_t", KIT / "mac_smoke" / "smoke_check.py")


def asst(model, mid, cr, cw=CW, w5=0, parent=None):
    u = {"input_tokens": 1000, "output_tokens": 50, "cache_read_input_tokens": cr, "cache_creation_input_tokens": cw,
         "inference_geo": "global", "speed": "standard"}
    if w5 is not None:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": cw - w5}
    return json.dumps({"type": "assistant", "parent_tool_use_id": parent, "message": {"id": mid, "model": model, "usage": u}})


def result(n, reads):
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "modelUsage": {FABLE: {
        "inputTokens": 1000 * n, "outputTokens": 50 * n, "cacheReadInputTokens": sum(reads), "cacheCreationInputTokens": CW * n}}})


def stream(calls, sub=None, w5=0):
    """calls: [(model, cache_read)] main calls in order."""
    lines = [asst(m, f"m{i}", cr, w5=w5) for i, (m, cr) in enumerate(calls)]
    reads = [cr for _, cr in calls]
    if sub:
        lines.append(asst(sub, "s1", 0, w5=w5, parent="toolu_1"))
        reads.append(0)
    lines.append(result(len(lines), reads))
    return "\n".join(lines) + "\n"


def warm(model, n=3, start=20000):
    return stream([(model, start + k * CW) for k in range(n)])


RUN4_OK = {"auth": "subscription", "run4_asserts": True, "arm_b_proxy_env": {}, "arm_b_upstream_creds": {"mode": "subscription"},
           "mcp_parity": {"ok": True}, "served_cred_labels": {"measured": True, "distinct": 1}}


def make(tmp_path, b, n=3, order=None, run=None):
    for i in range(n):
        t = tmp_path / f"task-{i + 1}"
        t.mkdir()
        (t / "stream-noaos.jsonl").write_text(warm(FABLE))
        (t / "stream-yesaos.jsonl").write_text(b.get(t.name, warm(OPUS)))
    rec = dict(RUN4_OK if run is None else run)
    if order:
        rec["order"] = order
    (tmp_path / "run.json").write_text(json.dumps(rec))
    return tmp_path


GOOD = {"task-1": stream([(OPUS, 0), (OPUS, 3000), (OPUS, 6000)]), "task-2": warm(SONNET)}


def cells(tmp_path, fix="task-2"):
    passed, lines = SC.check(tmp_path, fix, FABLE)
    return passed, {ln.split(":")[0]: ln for ln in lines}, "\n".join(lines)


def test_all_cells_pass_first_task_cold_not_counted(tmp_path):
    passed, L, text = cells(make(tmp_path, GOOD))
    assert passed, text
    assert "PASS (e) WARM" in L and "cold by construction" in L["PASS (e) WARM"]
    assert "NOT MEASURED (b) NO-BETA" in L and "NOT MEASURED (c) HOIST" in L
    assert "SMOKE PASS" in text


def test_fix_task_not_sonnet_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, {**GOOD, "task-2": warm(OPUS)}))
    assert not passed and "FAIL SONNET-MOVE" in L


def test_fix_task_partly_sonnet_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, {**GOOD, "task-2": stream([(SONNET, 20000), (OPUS, 23000)])}))
    assert not passed and "FAIL SONNET-MOVE" in L


def test_missing_fix_task_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD), fix="task-9")
    assert not passed and "no complete pair" in L["FAIL SONNET-MOVE"]


def test_partial_break_fails_a(tmp_path):
    # read grows, but by less than the previous call's read + write: a PARTIAL break (the partial-break rule), call #3
    passed, L, _ = cells(make(tmp_path, {**GOOD, "task-3": stream([(OPUS, 20000), (OPUS, 23000), (OPUS, 24000)])}))
    assert not passed and "FAIL (a) BREAKS" in L and "task-3 call #3 read 24000 < 26000" in L["FAIL (a) BREAKS"]


def test_full_break_fails_a(tmp_path):
    passed, L, _ = cells(make(tmp_path, {**GOOD, "task-3": stream([(OPUS, 20000), (OPUS, 23000), (OPUS, 0)])}))
    assert not passed and "task-3 call #3 read 0" in L["FAIL (a) BREAKS"]


def test_model_switch_is_not_a_break_but_is_reported(tmp_path):
    passed, L, text = cells(make(tmp_path, {**GOOD, "task-3": stream([(OPUS, 20000), (FABLE, 0), (FABLE, 3000)])}))
    assert passed, text
    assert "REPORT model switches between consecutive arm-B main calls: 1" in text


def test_sonnet_shortfall_reported_apart_not_counted(tmp_path):
    passed, L, text = cells(make(tmp_path, {**GOOD, "task-2": stream([(SONNET, 20000), (SONNET, 20000)])}))
    assert passed, text
    assert "1 shortfall(s) on claude-sonnet-5-5 pairs" in L["REPORT (d) SONNET"]


def test_warm_miss_is_known_not_fail(tmp_path):
    passed, L, text = cells(make(tmp_path, {**GOOD, "task-3": stream([(OPUS, 0), (OPUS, 3000)])}))
    assert passed, text
    assert "KNOWN (e) WARM" in L and "first-turn race" in L["KNOWN (e) WARM"]


def test_run_json_order_decides_the_cold_task(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, order=["task-3", "task-1", "task-2"]))
    assert "KNOWN (e) WARM" in L and "run.json order" in L["KNOWN (e) WARM"] and "task-1 0" in L["KNOWN (e) WARM"]


def test_wrong_task_count_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, n=2))
    assert not passed and "FAIL TASKS" in L


def test_sub_agent_calls_never_enter_a_or_the_sonnet_move(tmp_path):
    passed, L, text = cells(make(tmp_path, {**GOOD, "task-2": stream([(SONNET, 20000), (SONNET, 23000)], sub=OPUS)}))
    assert passed, text
    assert f"ARM B sub-agent: {OPUS} 1" in text


def test_ttl_split_reported_and_ambiguous_when_missing(tmp_path):
    _, _, text = cells(make(tmp_path, GOOD))
    assert "ARM B: 5m 0  1h" in text


def test_ttl_ambiguous(tmp_path):
    nosplit = "\n".join([asst(OPUS, "m0", 20000, w5=None), asst(OPUS, "m1", 23000, w5=None)]) + "\n" + result(2, [20000, 23000]) + "\n"
    _, _, text = cells(make(tmp_path, {**GOOD, "task-3": nosplit}))
    assert "ARM B: ambiguous" in text


def test_main_exit_code(tmp_path, capsys):
    make(tmp_path, GOOD)
    assert SC.main([str(tmp_path), "--fix-task", "task-2"]) == 0
    assert "SMOKE PASS" in capsys.readouterr().out
    make(tmp_path / "bad", {"task-2": warm(OPUS)}) if (tmp_path / "bad").mkdir() is None else None
    assert SC.main([str(tmp_path / "bad"), "--fix-task", "task-2"]) == 1


# (f) TTL mix and (g) overage (2026-11-28)
def test_ttl_same_mix_passes_and_reports_two_costs(tmp_path):
    _, L, text = cells(make(tmp_path, GOOD))          # every stream: all writes 1h (w5=0) on both arms
    assert "PASS (f) TTL" in L and "same mix" in L["PASS (f) TTL"]
    assert "raw $" in L["PASS (f) TTL"] and "TTL-adjusted" in L["PASS (f) TTL"]


def test_ttl_mix_differs_is_known_with_raw_and_adjusted_never_merged(tmp_path):
    b5 = {t: stream([(m, cr) for m, cr in calls], w5=CW) for t, calls in (
        ("task-1", [(OPUS, 0), (OPUS, 3000), (OPUS, 6000)]), ("task-2", [(SONNET, 20000), (SONNET, 23000), (SONNET, 26000)]),
        ("task-3", [(OPUS, 20000), (OPUS, 23000), (OPUS, 26000)]))}       # arm B: all 5m; arm A: all 1h
    passed, L, text = cells(make(tmp_path, b5))
    assert passed, text                               # KNOWN never fails the smoke
    k = L["KNOWN (f) TTL"]
    assert "DIFFERS" in k and "raw $" in k and "TTL-adjusted" in k and "never merged" in k


def test_ttl_unsplit_write_is_not_measured(tmp_path):
    nosplit = "\n".join([asst(OPUS, "m0", 20000, w5=None), asst(OPUS, "m1", 23000, w5=None)]) + "\n" + result(2, [20000, 23000]) + "\n"
    _, L, _ = cells(make(tmp_path, {**GOOD, "task-3": nosplit}))
    assert "NOT MEASURED (f) TTL" in L


def test_ttl_adjusted_cost_is_lower_when_b_writes_1h(tmp_path):
    _, L, _ = cells(make(tmp_path, GOOD))
    import re
    raw, adj = [float(x) for x in re.findall(r"\$([0-9.]+)", L["PASS (f) TTL"])[:2]]
    assert adj < raw                                  # 1h writes priced at the cheaper 5m row


def test_overage_header_is_not_measured_never_pass(tmp_path):
    _, L, _ = cells(make(tmp_path, GOOD))
    assert "NOT MEASURED (g) OVERAGE" in L


# §1m RUN4-CHECKS: the smoke counts only a run that carried the Run 4 checks
def test_run4_checks_missing_record_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run={"auth": "subscription"}))
    assert not passed and "FAIL RUN4-CHECKS" in L and "run4_asserts not on" in L["FAIL RUN4-CHECKS"]


def test_run4_checks_rotated_credential_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, served_cred_labels={"measured": True, "distinct": 2})))
    assert not passed and "served credentials not proven one" in L["FAIL RUN4-CHECKS"]


def test_run4_checks_not_measured_credential_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, served_cred_labels={"measured": False, "note": "no journal"})))
    assert not passed and "FAIL RUN4-CHECKS" in L


def test_run4_checks_invalid_run_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, invalid="mcp-parity")))
    assert not passed and "run INVALID" in L["FAIL RUN4-CHECKS"]


def test_run4_checks_api_key_run_counts_without_the_flag(tmp_path):
    rec = dict(RUN4_OK, auth="api-key")
    rec.pop("run4_asserts")
    passed, L, text = cells(make(tmp_path, GOOD, run=rec))
    assert passed and "PASS RUN4-CHECKS" in L, text


# review 2026-11-28 P1-2: RUN4-CHECKS validates the records, not their presence
@pytest.mark.parametrize("key", ["arm_b_proxy_env", "arm_b_upstream_creds", "mcp_parity", "served_cred_labels"])
def test_run4_checks_null_record_fails(tmp_path, key):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, **{key: None})))
    assert not passed and "FAIL RUN4-CHECKS" in L


def test_run4_checks_mcp_parity_not_ok_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, mcp_parity={"ok": False})))
    assert not passed and "mcp_parity not ok" in L["FAIL RUN4-CHECKS"]


def test_run4_checks_upstream_not_subscription_mode_fails(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, arm_b_upstream_creds={"mode": "api-key"})))
    assert not passed and "not checked in subscription mode" in L["FAIL RUN4-CHECKS"]


def test_run_json_array_fails_instead_of_crashing(tmp_path):
    make(tmp_path, GOOD)
    (tmp_path / "run.json").write_text("[1, 2]")
    passed, L, _ = cells(tmp_path)
    assert not passed and "FAIL RUN4-CHECKS" in L


# Run 4 addendum 2: the smoke accepts the stated bound on subscriptions only
BOUND = {"measured": False, "bound": "one", "account": "not identified (forwarded login)"}


def test_run4_checks_subscription_bound_passes(tmp_path):
    passed, L, text = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, served_cred_labels=BOUND)))
    assert passed and "PASS RUN4-CHECKS" in L, text


def test_run4_checks_bound_is_not_accepted_on_api_keys(tmp_path):
    passed, L, _ = cells(make(tmp_path, GOOD, run=dict(RUN4_OK, auth="api-key", served_cred_labels=BOUND)))
    assert not passed and "served credentials not proven one" in L["FAIL RUN4-CHECKS"]
