#!/usr/bin/env python3
"""Part B Sonnet re-check read-out (runs 1 and 2), written BEFORE any data (2026-12-01).
Frozen method: the pre-registered Part B Sonnet re-check method (run 1, 2026-11-30; run 2, 2026-12-01), as described below.
Usage: python3 -I partB-recheck-readout.py <run dir> [<router-rows.tsv>]
- E2: k / N, k = completed-pair Agent OS sessions whose EVERY main reply is claude-sonnet-5-5 (holdout counted apart
  when a router row in the task window carries holdout_control); N = completed pairs - INVALID - holdout. Bar 92%.
- E2-floor: Agent OS main replies on claude-fable-5-2 (want 0); each classed REPLAY (a router row in the task window
  has a fail-open reason) or MISS.
- E2 / E2-floor split by phase; the phase of a reply = the request's last message, from the stream (as turn_of):
  user event with no tool_result -> new-question; any tool_result is_error -> error-recovery; tool_results without
  error -> routine-resume; else unknown.
- E3: prompt-side tokens in modelUsage beyond the streamed sum, per task-arm (want 0).
- Also: plain arm served mix, tools offered per session (init event), list $ per arm, median wall.
Content-free: model names, token counts, flags; no prompt, code or tool output text is printed."""
import collections, csv, json, os, statistics, sys

SONNET, FABLE = "claude-sonnet-5-5", "claude-fable-5-2"
FAILOPEN = ("pristine_baseline_failopen", "local_down_fallback", "route_failopen")
U = {"A": "noaos", "B": "yesaos"}


def phase_of(ev):
    if not ev:
        return "new-question"      # the session's first request: `claude -p` does not echo its prompt as a user event

    blocks = (ev.get("message") or {}).get("content")
    res = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(blocks, list) else []
    if not res:
        return "new-question" if isinstance(blocks, (list, str)) else "unknown"
    return "error-recovery" if any(b.get("is_error") is True for b in res) else "routine-resume"


def read_stream(path):
    """-> main replies [(model, phase)], sub-agent count by model, tools offered, E3 excess or None."""
    seen, mains, subs, tools, last_user = set(), [], collections.Counter(), None, None
    s_in = s_cr = s_cw = 0
    mu = None
    for line in open(path):
        try:
            x = json.loads(line)
        except ValueError:
            continue
        t = x.get("type")
        if t == "system" and x.get("subtype") == "init":
            tl = x.get("tools")
            tools = sorted(map(str, tl)) if isinstance(tl, list) else None
        elif t == "user" and not x.get("parent_tool_use_id"):
            last_user = x
        elif t == "assistant":
            m = x.get("message") or {}
            if m.get("id") in seen:
                continue
            seen.add(m.get("id"))
            u = m.get("usage") or {}
            s_in += u.get("input_tokens", 0) or 0
            s_cr += u.get("cache_read_input_tokens", 0) or 0
            s_cw += u.get("cache_creation_input_tokens", 0) or 0
            if x.get("parent_tool_use_id"):
                subs[m.get("model")] += 1
            else:
                mains.append((m.get("model"), phase_of(last_user)))
        elif t == "result":
            mu = x.get("modelUsage")
    ex = None
    if isinstance(mu, dict):
        ex = (sum(v.get("inputTokens", 0) for v in mu.values()) - s_in,
              sum(v.get("cacheReadInputTokens", 0) for v in mu.values()) - s_cr,
              sum(v.get("cacheCreationInputTokens", 0) for v in mu.values()) - s_cw)
    return mains, subs, tools, ex


def router(path):
    by = collections.defaultdict(list)
    if path and os.path.exists(path):
        for r in csv.DictReader(open(path), delimiter="\t"):
            by[r.get("task_window")].append(r)
    return by


def main(d, rr=None):
    rj = json.load(open(os.path.join(d, "run.json")))
    rows = [json.loads(l) for l in open(os.path.join(d, "results.jsonl"))]
    by = collections.defaultdict(dict)
    for r in rows:
        by[r["task_id"]][r["arm"]] = r
    order = rj["order"]
    done = [t for t in order if set(by.get(t, {})) == {"A", "B"}]
    invalid = [t for t in done if "INVALID" in (by[t]["A"]["outcome"], by[t]["B"]["outcome"])]
    rt = router(rr)
    print(f"run {rj['run_id']} | window {rj.get('window_utc_start')} -> {rj.get('window_utc_end')} | Claude Code "
          f"{rj.get('claude_code')} | tool_set {rj.get('tool_set', 'restricted-6 (field absent)')}")
    k, holdout, floor, mix_a, e3_bad = 0, [], [], collections.Counter(), []
    ph = collections.defaultdict(lambda: [0, 0])          # phase -> [replies, fable replies]
    ph_sessions = collections.defaultdict(lambda: [0, 0])  # phase -> [sessions with that phase, all-Sonnet in it]
    cost, walls, toolsn, subs_all = collections.defaultdict(float), collections.defaultdict(list), [], collections.Counter()
    print("task | A/B outcome | B main replies (model:phase counts) | tools offered B | E3 A;B | fable B (replay/miss)")
    for t in done:
        st = {a: read_stream(os.path.join(d, t, f"stream-{U[a]}.jsonl")) for a in "AB"}
        for a in "AB":
            cost[a] += by[t][a].get("list_rate_cost_usd") or 0.0
            walls[a].append(by[t][a].get("wall_s") or 0)
            if st[a][3] is None or any(v != 0 for v in st[a][3]):
                e3_bad.append((t, a, st[a][3]))
        mix_a.update(m for m, _ in st["A"][0])
        mains, subs, tools, _ = st["B"]
        subs_all.update(subs)
        toolsn.append(len(tools) if tools is not None else None)
        reasons = [r.get("reason", "") for r in rt.get(t, [])]
        if any("holdout_control" in x or "holdout keeps" in x for x in reasons):
            holdout.append(t)
            continue
        if t in invalid:
            continue
        if mains and all(m == SONNET for m, _ in mains):
            k += 1
        per = collections.defaultdict(list)
        for m, p in mains:
            ph[p][0] += 1
            ph[p][1] += m == FABLE
            per[p].append(m)
        for p, ms in per.items():
            ph_sessions[p][0] += 1
            ph_sessions[p][1] += all(m == SONNET for m in ms)
        nf = sum(m == FABLE for m, _ in mains)
        kind = ("REPLAY" if any(any(f in x for f in FAILOPEN) for x in reasons) else "MISS") if nf else ""
        if nf:
            floor.append((t, nf, kind))
        c = collections.Counter(f"{m}:{p}" for m, p in mains)
        print(f"{t} | {by[t]['A']['outcome']}/{by[t]['B']['outcome']} | {dict(c)} | {toolsn[-1]} | "
              f"{st['A'][3]};{st['B'][3]} | {nf} {kind}")
    n = len(done) - len(invalid) - len(holdout)
    incomplete = [t for t in order if t in by and t not in done]
    notrun = [t for t in order if t not in by]
    print(f"\npairs completed {len(done)} | INVALID {len(invalid)} {invalid} | holdout {len(holdout)} {holdout} | "
          f"incomplete {incomplete} | not run {len(notrun)}")
    pct = (100 * k / n) if n else float("nan")
    print(f"E2 (every main reply on {SONNET}): k={k} / N={n} = {pct:.1f}% -> {'MET' if n and k / n >= 0.92 else 'NOT MET'} (bar 92%)")
    nfable = sum(x[1] for x in floor)
    print(f"E2-floor (Agent OS main replies on {FABLE}): {nfable} -> {'MET' if nfable == 0 else 'NOT MET'}; "
          f"REPLAY {sum(x[1] for x in floor if x[2] == 'REPLAY')}, MISS {sum(x[1] for x in floor if x[2] == 'MISS')} {floor}")
    print("by phase (replies, Fable replies | sessions with the phase, all-Sonnet in it):")
    for p in ("new-question", "routine-resume", "error-recovery", "unknown"):
        print(f"  {p}: {ph[p][0]} replies, {ph[p][1]} Fable | {ph_sessions[p][0]} sessions, {ph_sessions[p][1]} all-Sonnet")
    print(f"E3: {'MET (0 excess everywhere)' if not e3_bad else 'NOT MET ' + str(e3_bad)}")
    print(f"plain arm served mix: {dict(mix_a)} | Agent OS sub-agent replies by model: {dict(subs_all)}")
    print(f"tools offered (Agent OS sessions): {sorted(collections.Counter(toolsn).items(), key=str)}")
    print(f"list $ (kit, NOT reconciled), completed pairs: plain {cost['A']:.4f}, Agent OS {cost['B']:.4f}"
          + (f", ratio {cost['B'] / cost['A']:.3f}" if cost['A'] else ""))
    if walls["A"]:
        print(f"median wall: plain {statistics.median(walls['A']):.1f} s, Agent OS {statistics.median(walls['B']):.1f} s")
    print("quality step-up: not exercisable at this build (record_outcome has no caller; FREEZE)")
    if not rr:
        print("router rows: NOT GIVEN -> holdout and REPLAY/MISS cannot be classed (all Fable counted MISS)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
