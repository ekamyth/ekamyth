#!/usr/bin/env python3
"""PROOF KIT §1l.7 SMOKE: the gate before any paid Run 4 (2026-11-27; the cache cells). Reads a finished 3-task
--api-key run's saved streams (<out>/<task>/stream-<user>.jsonl) through the kit's own Watch accounting (proof_replay's,
unchanged) and prints one status per cell for arm B (Agent OS), plus report lines for both arms. $0: reads files only.
It reads MECHANICS only; it is never a cost or pass claim.

Usage: smoke_check.py <out_dir> --fix-task <task id> [--starting-model M]

Cells (PASS / FAIL; KNOWN and NOT MEASURED never fail and never pass, they are printed as such):
  TASKS       exactly 3 tasks with BOTH arms' streams.
  SONNET-MOVE the fix-scoped task (--fix-task): every main call served by claude-sonnet-5-5 (and at least one).
  (a) BREAKS  0 mid-task breaks. For consecutive main calls N-1, N on the SAME served model:
              cache_read(N) >= cache_read(N-1) + cache_creation(N-1); any shortfall is a break (task, call index).
  (d) SONNET  the same rule on claude-sonnet-5-5-served pairs, REPORTED APART from (a): never counted in (a).
  (e) WARM    call 1 of each task after the arm's first (run order: run.json `order`, else sorted names) has
              cache_read > 0. A miss is KNOWN ("first-turn race"), not a regression, until the warm-pick lands.
  (b) NO-BETA NOT MEASURED: the outbound role:system index is not in the saved streams, and the kit reads the
              meter only through a reviewed arm-helper verb (served_creds), which does not return it.
  (c) HOIST   NOT MEASURED: no hoist-retry reason is exposed to the kit (same reason).
Report only: served model by call kind; model switches between consecutive main calls; cache writes split 5m / 1h
(TTL), or "ambiguous" when a write carried no split. Exit 0 iff TASKS, RUN4-CHECKS, SONNET-MOVE and (a) PASS."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import proof_replay  # noqa: E402  (the kit's loader for run_pair; its accounting is reused, never copied)

FIX_MODEL = "claude-sonnet-5-5"
N_TASKS = 3


def task_rows(RP, cfg, stream):
    """-> (calls, ttl, cost) for one stream: Watch.records minus aggregates (stream order); ttl {"5m", "1h", "by_model_1h"}
    or None (a write carried no split); cost {"raw": list-rate $ or None, "ttl_delta": $ the 1h writes cost above the 5m
    row}, from the kit's own card (CARD_KEYS: [1] = 5m write, [2] = 1h write, per MTok)."""
    w = RP.Watch(None, cfg["quotes"])
    for line in stream.read_text().splitlines():
        w(line)
    raw = w.account(RP.parse_stream(stream.read_bytes())[0], cfg["model"])[1]
    calls = [r for r in w.records if not r["aggregate"]]
    split = w.split()
    total = sum(r["tokens"]["cache_write"] for r in calls)
    ttl, delta = None, None
    if "cache_write_5m" in split:
        by = {}
        for m in w.msgs.values():
            h = m["cache_creation_input_tokens"] - m["cache_5m"]
            if h:
                by[m["model"]] = by.get(m["model"], 0) + h
        ttl = {"5m": split["cache_write_5m"], "1h": total - split["cache_write_5m"], "by_model_1h": by}
        try:                    # read P2: the SAME pricing path as raw (tiers, geo), only the writes moved to 5m
            five = 0.0
            for m in w.msgs.values():
                c, _ = RP.list_rate(m["model"], dict(m, cache_5m=m["cache_creation_input_tokens"]), m.get("geo"),
                                    m.get("speed"), quotes=cfg["quotes"])
                if c is None:
                    raise ValueError("unpriced")
                five += float(c)
            whole = 0.0
            for m in w.msgs.values():
                c, _ = RP.list_rate(m["model"], m, m.get("geo"), m.get("speed"), quotes=cfg["quotes"])
                if c is None:
                    raise ValueError("unpriced")
                whole += float(c)
            delta = whole - five
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            delta = None
    return calls, ttl, {"raw": None if raw is None else float(raw), "ttl_delta": delta}


def order_of(out, tasks):
    """Run order from run.json's `order` when it lists these tasks, else sorted names (stated)."""
    try:
        doc = json.loads((out / "run.json").read_text())
        order = doc.get("order") if isinstance(doc, dict) else None
    except (OSError, ValueError):
        order = None
    if isinstance(order, list) and all(isinstance(t, str) for t in order):
        seen = [t for t in order if t in tasks]
        if set(seen) == set(tasks):
            return seen, "run.json order"
    return sorted(tasks), "sorted task names (run.json has no usable order)"


def breaks(main):
    """-> (breaks, sonnet_breaks, switches): consecutive main-call pairs on the same served model whose cache read
    falls short of the previous call's read + write; Sonnet-served pairs apart; model switches counted."""
    out, sonnet, switches = [], [], 0
    for k in range(1, len(main)):
        prev, cur = main[k - 1], main[k]
        if prev["served_model"] != cur["served_model"]:
            switches += 1
            continue
        need = prev["tokens"]["cache_read"] + prev["tokens"]["cache_write"]
        if cur["tokens"]["cache_read"] < need:
            (sonnet if cur["served_model"] == FIX_MODEL else out).append(
                (k + 1, cur["tokens"]["cache_read"], need))
    return out, sonnet, switches


def check(out, fix_task, starting_model):
    RP = proof_replay.load_rp()
    cfg = RP.run_setting(starting_model, RP.load_card(RP.RATES))
    users = dict(RP.ARMS)
    tasks = [p.name for p in sorted(out.iterdir()) if p.is_dir()
             and all((p / f"stream-{u}.jsonl").exists() for u in users.values())]
    data = {arm: {t: task_rows(RP, cfg, out / t / f"stream-{u}.jsonl") for t in tasks} for arm, u in RP.ARMS}
    order, how = order_of(out, tasks)
    b = {t: [r for r in data["B"][t][0] if r["call_kind"] == "main"] for t in tasks}
    cells = {}
    cells["TASKS"] = ("PASS" if len(tasks) == N_TASKS else "FAIL", f"{len(tasks)} complete task(s) (want {N_TASKS})")
    if fix_task not in b:
        cells["SONNET-MOVE"] = ("FAIL", f"fix task {fix_task!r} has no complete pair in {out}")
    else:
        served = [r["served_model"] for r in b[fix_task]]
        ok = bool(served) and all(m == FIX_MODEL for m in served)
        cells["SONNET-MOVE"] = ("PASS" if ok else "FAIL",
                                f"arm B {fix_task}: {len(served)} main call(s) served {dict(Counter(served))}")
    brk, son, sw = [], [], 0
    for t in order:
        x, y, s = breaks(b[t])
        brk += [(t,) + e for e in x]
        son += [(t,) + e for e in y]
        sw += s
    fmt = lambda es: ", ".join(f"{t} call #{k} read {r} < {n}" for t, k, r, n in es)
    no_main = [t for t in order if not b[t]]
    cells["(a) BREAKS"] = ("PASS" if not brk and not no_main else "FAIL",
                           f"{len(brk)} break(s) on same-model main-call pairs" + (": " + fmt(brk) if brk else "")
                           + (f"; no main call in {no_main}" if no_main else ""))
    cells["(d) SONNET"] = ("REPORT", f"{len(son)} shortfall(s) on claude-sonnet-5-5 pairs, not counted in (a)"
                           + (": " + fmt(son) if son else ""))
    warm = []
    for i, t in enumerate(order[1:], 2):
        v = b[t][0]["tokens"]["cache_read"] if b[t] else None
        warm.append((t, v))
    misses = [t for t, v in warm if not v]
    cells["(e) WARM"] = ("PASS" if warm and not misses else ("KNOWN" if warm else "NOT MEASURED"),
                         "call 1 cache_read per task after the first (" + how + f"; {order[0] if order else '-'} is "
                         "cold by construction): " + ", ".join(f"{t} {v}" for t, v in warm)
                         + (f"; miss in {misses} = known: first-turn race (not a regression)" if misses else ""))
    try:                        # §1m: the smoke only counts if the run carried the Run 4 checks (either auth)
        rec = json.loads((out / "run.json").read_text())
    except (OSError, ValueError):
        rec = None
    if not isinstance(rec, dict):
        cells["RUN4-CHECKS"] = ("FAIL", "run.json is missing or unreadable")
    else:
        miss = [k for k in ("arm_b_proxy_env", "arm_b_upstream_creds", "mcp_parity", "served_cred_labels")
                if not isinstance(rec.get(k), dict)]                       # read P1-2: a record, not just a key
        mcp = rec.get("mcp_parity") if isinstance(rec.get("mcp_parity"), dict) else {}
        ups = rec.get("arm_b_upstream_creds") if isinstance(rec.get("arm_b_upstream_creds"), dict) else {}
        miss += [] if mcp.get("ok") is True else ["mcp_parity not ok"]
        miss += [] if rec.get("auth") == "api-key" or ups.get("mode") == "subscription" else [
            "arm_b_upstream_creds not checked in subscription mode"]
        served = rec.get("served_cred_labels") if isinstance(rec.get("served_cred_labels"), dict) else {}
        probs = ([] if rec.get("run4_asserts") is True or rec.get("auth") == "api-key" else ["run4_asserts not on"]) \
            + ([f"missing {', '.join(miss)}"] if miss else []) \
            + ([f"run INVALID: {rec['invalid']}"] if rec.get("invalid") else []) \
            + ([] if (served.get("measured") is True and served.get("distinct") == 1) or (
                   rec.get("auth") != "api-key" and served.get("bound") == "one"
                   and served.get("account") == "not identified (forwarded login)")
               else [f"served credentials not proven one ({served.get('note') or served.get('distinct')})"])
        cells["RUN4-CHECKS"] = ("FAIL" if probs else "PASS",
                                "; ".join(probs) if probs else "proxy env, one upstream credential, MCP parity and one "
                                "served credential all recorded; run not INVALID")
    cells["(b) NO-BETA"] =("NOT MEASURED", "the outbound role:system index is not visible to the kit "
                            "(not in the saved streams; the reviewed arm-helper meter verb does not return it)")
    cells["(c) HOIST"] = ("NOT MEASURED", "no hoist-retry reason is visible to the kit (same reason)")
    lines = [f"{st} {name}: {why}" for name, (st, why) in cells.items()]
    lines.append(f"REPORT model switches between consecutive arm-B main calls: {sw}")
    lines.append("REPORT served model by call kind (calls), per arm:")
    for arm in sorted(data):
        tot = Counter((r["call_kind"], r["served_model"]) for t in tasks for r in data[arm][t][0])
        for k in sorted({k for k, _ in tot}):
            lines.append(f"  ARM {arm} {k}: " + ", ".join(f"{m} {n}" for (kk, m), n in sorted(tot.items()) if kk == k))
    lines.append("REPORT cache writes by TTL (tokens), per arm:")
    mix = {}
    for arm in sorted(data):
        ttls = [data[arm][t][1] for t in tasks]
        if any(x is None for x in ttls):
            lines.append(f"  ARM {arm}: ambiguous (a cache write carried no 5m/1h split)")
            mix[arm] = None
        else:
            f5, h1 = sum(x["5m"] for x in ttls), sum(x["1h"] for x in ttls)
            mix[arm] = h1 / (f5 + h1) if f5 + h1 else 0.0
            lines.append(f"  ARM {arm}: 5m {f5}  1h {h1}  (1h share {100 * mix[arm]:.1f}%)")
    # (f) TTL MIX (2026-11-28): a mix that differs across arms is KNOWN, and arm B's cost is shown TWICE,
    # raw and TTL-adjusted (its 1h writes priced at the 5m row), never merged. "Differs" = the 1h shares are more than
    # 5 points apart, or one arm writes 1h and the other writes none.
    if None in mix.values() or len(mix) < 2:
        cells["(f) TTL"] = ("NOT MEASURED", "a cache write carried no 5m/1h split, so the mix is unknown")
    else:
        a_, b_ = mix.get("A", 0.0), mix.get("B", 0.0)
        differs = abs(a_ - b_) > 0.05 or ((a_ == 0) != (b_ == 0))
        costs = [data["B"][t][2] for t in tasks]
        raw = None if any(c["raw"] is None for c in costs) else sum(c["raw"] for c in costs)
        dl = None if any(c["ttl_delta"] is None for c in costs) else sum(c["ttl_delta"] for c in costs)
        money = (f"arm B list-rate cost raw ${raw:.4f}; TTL-adjusted (1h writes at the 5m row) ${raw - dl:.4f}"
                 if raw is not None and dl is not None else "arm B cost: UNKNOWN (an unpriced model or row)")
        cells["(f) TTL"] = ("KNOWN" if differs else "PASS",
                            f"1h share A {100 * a_:.1f}% vs B {100 * b_:.1f}%" + ("; the mix DIFFERS: " if differs
                            else "; same mix: ") + money + " (two numbers, never merged; an estimate at public list rates)")
    cells["(g) OVERAGE"] = ("NOT MEASURED", "arm B's upstream overage-status header is in the proxy's log, not in the "
                            "saved streams; reading it needs a new arm-helper verb, which needs its own review first")
    for name in ("(f) TTL", "(g) OVERAGE"):
        st, why = cells[name]
        lines.append(f"{st} {name}: {why}")
    passed = all(cells[c][0] == "PASS" for c in ("TASKS", "RUN4-CHECKS", "SONNET-MOVE", "(a) BREAKS"))
    lines.append(f"SMOKE {'PASS' if passed else 'FAIL'}: " + ("Run 4 may start (KNOWN / NOT MEASURED cells above are "
                 "stated, not passed)" if passed else "NO Run 4 until TASKS, RUN4-CHECKS, SONNET-MOVE and (a) pass"))
    return passed, lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--fix-task", required=True, help="the task id that must be labelled fix-scoped (SONNET-MOVE)")
    ap.add_argument("--starting-model", default="claude-fable-5-2")
    a = ap.parse_args(argv)
    passed, lines = check(Path(a.out), a.fix_task, a.starting_model)
    print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
