"""The phase-1 spend gates, EXECUTED at $0 (§6g): G-SPEND-N (+ G-SPEND-REQ and the replayed half of G-200K-PIN) over
the S-table and B-script, G-ON-HOOKS with the n_ctx/n_rem nonces, the static G-200K-PIN (T-32-PIN), and the $0
refusal text.

Topology, as live: OFF agent -> request gate -> mock; ON agent -> proxy (HERO_TEST_UPSTREAM_BASE = the gate) -> gate
-> mock. The gate is spend/gate.py itself, its ceiling raised to 4 x N_RUN so the replay measures the agent's own count.
Every episode uses a dummy credential and loopback only; in the box test the whole phase runs in a network namespace
whose only interface is loopback (main.py)."""
import concurrent.futures as cf
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
sys.path.insert(0, str(ROOT / "spend"))
import bscript  # noqa: E402
import gate as G  # noqa: E402
import mock as M  # noqa: E402
import standin  # noqa: E402

STUB = [sys.executable, "-I", "-S", str(KIT / "stub_agent.py")]
TOOLS = json.loads((ROOT / "spend" / "tools.json").read_text())
N_RUN = G.N_RUN
TS = (3, 2, 1)
DUMMY_KEY = "kit-replay-dummy-credential"
PIN_VALUES = {"CLAUDE_CODE_DISABLE_1M_CONTEXT": "1", "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000",
              "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "200000"}
FROZEN_ENV = dict({
    "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "8192", "CLAUDE_CODE_MAX_RETRIES": "0", "DISABLE_COMPACT": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    "DISABLE_REFUSAL_RETRY": "1", "DISABLE_REFUSAL_FALLBACK": "1", "DISABLE_NONSTREAMING_FALLBACK": "1",
    "DISABLE_EXPERIMENTAL_BETAS": "1", "CLAUDE_CODE_MAX_SUBAGENTS_PER_SESSION": "0",
    "CLAUDE_CODE_MAX_WEB_SEARCHES_PER_SESSION": "0", "ANTHROPIC_SMALL_FAST_MODEL": "claude-haiku-4-5",
    "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
    "CLAUDE_CODE_SHELL_PREFIX": "unshare --user --map-current-user --pid --fork --mount-proc --kill-child --",
}, **PIN_VALUES)
# rows 19-26's OFF switches, in the ON proxy's env (§6g)
AOS_OFF = {"HERO_HOSTED_EVAL": "off", "HERO_NATIVE_SESSION_AUTO_REPROBE": "off",
           "HERO_NATIVE_SESSION_RECOVERY_OWNER": "off", "HERO_NATIVE_SESSION_AUTH": "0",
           "HERO_CODIFY_FALLBACK_TIMEOUT_S": "0", "HERO_HOOK_JUDGE_BUDGET_S": "0", "HERO_REMEDIATE_ESCALATE_OFF": "1",
           "HERO_ROUTE": "off", "HERO_ROUTE_FAILOVER_V2": "off", "HERO_QUOTA_AWARE": "off",
           "HERO_LEARNED_ROUTING": "off", "HERO_BEACON": "off"}
ALLOWED_PATTERNS = ["Read(./**)", "Edit(./**)", "Write(./**)", "Glob", "Grep", "Bash(python:*)", "Bash(python3:*)",
                    "Bash(pytest:*)"]
INSTR = "Fix the failing tests in the current directory. When done, reply DONE."


def frozen_argv(instr, max_turns, model=None):
    return ["claude", "-p", instr, "--output-format", "stream-json", "--verbose", "--model", model or G.PIN,
            "--max-turns", str(max_turns), "--permission-mode", "acceptEdits", "--tools", ",".join(TOOLS["allowed"]),
            "--allowedTools", *ALLOWED_PATTERNS, "--disallowedTools", *TOOLS["not_allowed"],
            "--setting-sources", "user"]


def census_argv(instr):
    a = frozen_argv(instr, 1)
    i = a.index("--tools")
    a[i + 1] = "default"
    j = a.index("--disallowedTools")
    return a[:j] + a[j + 1 + len(TOOLS["not_allowed"]):]


def sha_obj(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---------- G-200K-PIN, static (T-32-PIN) ----------
def pin_static(env):
    red = []
    for k, v in PIN_VALUES.items():
        if env.get(k) != v:
            red.append(f"G-200K-PIN: {k} is {env.get(k)!r}, not {v}")
    return red


# ---------- one episode ----------
def _home(root, arm, plant, hooks_mode):
    home = Path(tempfile.mkdtemp(prefix="home-", dir=root))
    (home / ".claude").mkdir()
    settings = {}
    if arm == "on":
        def cmd(ev):
            m = (hooks_mode or {}).get(ev) if isinstance(hooks_mode, dict) else hooks_mode
            if m == "noop":
                return "exit 0"
            return f"{sys.executable} -I -S {KIT / 'standin.py'} {ev}" + (" hollow" if m == "hollow" else "")
        settings = {"hooks": {ev: [{"matcher": "*", "hooks": [{"type": "command", "command": cmd(ev)}]}]
                              for ev in ("SessionStart", "PostToolUse", "Stop")}}
        (home / ".hero" / "brain").mkdir(parents=True)
        (home / ".hero" / "brain" / "items.json").write_text(json.dumps([plant["ctx"]] if plant.get("ctx") else []))
        rules = [{"event": "PostToolUse", "text": plant["rem"]}] if plant.get("rem") else []
        rules += [{"event": "Stop", "text": plant["stop"]}] if plant.get("stop") else []
        (home / ".hero" / "rules.json").write_text(json.dumps(rules))
    (home / ".claude" / "settings.json").write_text(json.dumps(settings))
    return home


def _work(root, big):
    w = Path(tempfile.mkdtemp(prefix="work-", dir=root))
    (w / "small.txt").write_text("kit small file\n")
    (w / "f.txt").write_text("a\n")
    if big:
        (w / "big.bin").write_bytes(b"x" * 5_000_000)
    return w


def episode(root, arm, argv, script, plant=None, hooks_mode=None, agent=None, env_over=None, watch=(),
            proxy_over=None, count=None, ceiling=4 * N_RUN, big=False):
    """Run one replay episode. -> the record (bodies in memory only; never written)."""
    plant = plant or {}
    home, work = _home(root, arm, plant, hooks_mode), _work(root, big)
    log = Path(tempfile.mkstemp(prefix="gate-", suffix=".jsonl", dir=root)[1])
    mk = M.Mock(script, count=count)
    # G-SPEND-N classifies every recorded `tools` array itself (req_reds, the census included): mock upstream only
    with mk, G.Gate(str(log), upstream=mk.url, ceiling=ceiling, watch=watch, check_tools=False) as gt:
        px = None
        if arm == "on":
            penv = dict(AOS_OFF, HERO_ADMISSION_RETRIES="0", HERO_TEST_MODE="1", HERO_TEST_UPSTREAM_BASE=gt.url)
            penv.update(proxy_over or {})
            px = standin.Proxy(penv).__enter__()
        try:
            env = dict(FROZEN_ENV, HOME=str(home), PATH="/usr/bin:/bin", LANG="C.UTF-8",
                       ANTHROPIC_BASE_URL=px.url if px else gt.url, ANTHROPIC_API_KEY=DUMMY_KEY)
            env.update(env_over or {})
            env = {k: v for k, v in env.items() if v is not None}
            cmd = (agent or STUB) + argv[1:]
            try:
                r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, timeout=180)
                out, rc = r.stdout, r.returncode
            except subprocess.TimeoutExpired as e:
                out, rc = e.stdout or b"", None
        finally:
            if px:
                px.__exit__()
        ep = {"arm": arm, "rc": rc, "requests": [dict(x) for x in mk.requests], "bodies": list(mk.bodies),
              "sent": list(mk.sent), "counts": mk.counts, "gate": G.read_log(str(log)),
              "meter": list(px.meter) if px else None, "hits": dict(gt.hits)}
    ep["transcript"] = []
    for line in out.splitlines():
        try:
            ep["transcript"].append(json.loads(line))
        except ValueError:
            pass
    ep["result"] = next((e for e in ep["transcript"] if e.get("type") == "result"), None)
    ep["hook_rcs"] = [(e["hook_event"], e["exit_code"]) for e in ep["transcript"]
                      if e.get("subtype") == "hook_response"]
    shutil.rmtree(home, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    log.unlink()
    return ep


def n_requests(ep):
    return len(ep["requests"])


def foreign(ep):
    mains = [r for r in ep["requests"] if not r["aux"]]
    if not mains:
        return False
    root = mains[0]["root"]
    return any(r["root"] != root for r in mains)


# ---------- rule 4 (pure; also the fixture cases of T-32-F1) ----------
def n_mock(n_main, per_source, n_comb):
    """N_mock = max(N_comb, N_main + sum_s max(0, N_s - N_main)). -> (n_mock, marginals)."""
    marg = {s: max(0, n - n_main) for s, n in per_source.items()}
    return max(n_comb, n_main + sum(marg.values())), marg


def t_box(nm):
    """nm: {arm: {T: n_mock}} -> the largest T in {3,2,1} with both arms <= N_RUN, or None."""
    for t in TS:
        if all(nm[a][t] <= N_RUN for a in nm):
            return t
    return None


# ---------- G-SPEND-REQ over one request ----------
def req_reds(rec, census=False):
    red = []
    if rec["model"] not in (G.PIN, G.SMALL_FAST) or "[1m]" in str(rec["model"]):
        red.append(f"G-SPEND-REQ: model {rec['model']!r} outside {{pin, small-fast}}")
    if rec["model"] == G.PIN and rec["max_tokens"] != G.PIN_MAX_TOKENS:
        red.append(f"G-SPEND-REQ: max_tokens {rec['max_tokens']} on the pin")
    if rec["context_1m"]:
        red.append("G-SPEND-REQ: context-1m beta")
    for n in rec["tools"]:
        if n in TOOLS["allowed"]:
            continue
        if n in TOOLS["not_allowed"]:
            if not census:
                red.append(f"not-allowed tool advertised: {n}")
        else:
            red.append(f"unclassified tool: {n}")
    return red


# ---------- G-SPEND-N ----------
def _plant():
    return {"ctx": "kit-brain-" + secrets.token_hex(8), "rem": "kit-rule-" + secrets.token_hex(8),
            "stop": "kit-stop-" + secrets.token_hex(8)}


def g_spend_n(run_dir, S=None, B=None, sites=None, hooks_mode=None, agent=None, argv_fn=frozen_argv, env_over=None,
              proxy_over=None, script_over=None, workers=8):
    """Execute G-SPEND-N. -> (green, record). The record is <run_dir>/g-spend-n.json (counts, census, checks)."""
    S = S if S is not None else json.loads((ROOT / "spend" / "S.json").read_text())["rows"]
    B = B if B is not None else json.loads((ROOT / "spend" / "B.json").read_text())
    sites = sites if sites is not None else json.loads((ROOT / "spend" / "sites.json").read_text())["sites"]
    run_id = "replay-" + secrets.token_hex(6)
    root = Path(tempfile.mkdtemp(prefix="gsn-", dir=os.environ.get("TMPDIR", "/tmp")))
    red = {"coverage": [], "replay": [], "fired": [], "count": [], "foreign": [], "req": [], "pin": []}
    by_id = {r["id"]: r for r in S}
    row_n = {r["id"]: r["n"] for r in S}
    # 1. coverage
    for s in sites:
        if s not in by_id:
            red["coverage"].append(f"source not enumerated: {s}")
    enumerated = sum(1 for s in sites if s in by_id)
    kinds = {k: sum(1 for r in S if r["kind"] == k) for k in ("COUNT", "OFF", "NOKEY")}
    # 2. replay
    reps = {r["source"]: r["arms"] for r in B.get("replays", [])}
    count_rows = [r for r in S if r["kind"] == "COUNT"]
    for r in count_rows:
        if r["id"] not in reps:
            red["replay"].append(f"COUNT source has no B-script replay: {r['id']}")
    b_replays = sum(1 for r in count_rows if r["id"] in reps)
    refusal_names = [x.split(":", 2)[2] for x in B.get("refusal_replays", [])]
    for n in TOOLS["not_allowed"]:
        if n not in refusal_names:
            red["replay"].append(f"not-allowed name has no refusal replay: agent:subagents-web:{n}")
    arms = ("off", "on")
    for a in arms:
        if a not in B.get("census", []):
            red["replay"].append(f"tool census missing: {a}")
        if a not in B.get("combined", []):
            red["replay"].append(f"combined episode missing: {a}")
    # 5 (static half): the frozen argv
    fa = argv_fn(INSTR, 1)
    tools_arg = fa[fa.index("--tools") + 1].split(",") if "--tools" in fa else []
    dis = []
    if "--disallowedTools" in fa:
        i = fa.index("--disallowedTools") + 1
        while i < len(fa) and not fa[i].startswith("--"):
            dis.append(fa[i])
            i += 1
    if sorted(tools_arg) != sorted(TOOLS["allowed"]):
        red["foreign"].append(f"frozen --tools is {tools_arg}, not the 6 allowed names")
    if sorted(dis) != sorted(TOOLS["not_allowed"]):
        missing = sorted(set(TOOLS["not_allowed"]) - set(dis))
        red["foreign"].append(f"frozen --disallowedTools lacks {missing}")

    # ---- execute ----
    jobs = {}
    for src, rarms in reps.items():
        if src not in row_n:
            continue
        for a in rarms:
            for t in TS:
                jobs[("single", src, a, t)] = (a, [row_n[src]], None, t)
    for name in refusal_names:
        for a in arms:
            for t in TS:
                jobs[("refusal", name, a, t)] = (a, [1], name, t)
    for a in arms:
        if a in B.get("combined", []):
            rows = sorted(row_n[s] for s, ra in reps.items() if a in ra and s in row_n
                          and row_n[s] not in bscript.ENDERS)
            for t in TS:
                jobs[("combined", a, a, t)] = (a, rows, None, t)
    plant = _plant()

    def run(key):
        a, rows, refuse, t = jobs[key]
        script = (script_over or bscript.Script)(rows, refuse_tool=refuse)
        return key, episode(root, a, argv_fn(INSTR, t), script, plant=plant, hooks_mode=hooks_mode, agent=agent,
                            env_over=env_over, proxy_over=proxy_over, big=8 in rows)

    def run_census(a):
        return episode(root, a, census_argv(INSTR), bscript.Script([13]), plant=plant, hooks_mode=hooks_mode,
                       agent=agent, env_over=env_over, proxy_over=proxy_over)

    eps = {}
    with cf.ThreadPoolExecutor(workers) as ex:
        for key, ep in ex.map(run, list(jobs)):
            eps[key] = ep
        census = {a: ex.submit(run_census, a) for a in arms if a in B.get("census", [])}
        census = {a: f.result() for a, f in census.items()}
    shutil.rmtree(root, ignore_errors=True)

    # census (rule 2): every advertised name on one of the two lists
    census_names = {}
    for a, ep in census.items():
        first = ep["requests"][0]["tools"] if ep["requests"] else []
        census_names[a] = first
        for n in first:
            if n not in TOOLS["allowed"] and n not in TOOLS["not_allowed"]:
                red["req"].append(f"unclassified tool: {n}")
            elif n in TOOLS["not_allowed"] and n not in refusal_names:
                red["replay"].append(f"census name has no refusal replay: agent:subagents-web:{n}")
    # 3. fired (signatures at T=3, where every behaviour can show)
    for (kind, src, a, t), ep in eps.items():
        if t != 3:
            continue
        if kind == "single" and not bscript.signature(row_n[src], ep, plant):
            red["fired"].append(f"behaviour not exercised: {src} ({a})")
        if kind == "refusal" and not bscript.refusal_signature(ep, src):
            red["fired"].append(f"refusal not exercised: agent:subagents-web:{src} ({a})")
        if kind == "combined":
            for s, ra in reps.items():
                if a in ra and s in row_n and row_n[s] not in bscript.ENDERS and \
                        not bscript.signature(row_n[s], ep, plant):
                    red["fired"].append(f"behaviour not exercised in the combined episode: {s} ({a})")
    # 4. count
    counts, nm = {}, {}
    for a in arms:
        counts[a], nm[a] = {}, {}
        for t in TS:
            main = eps.get(("single", "agent:main-loop", a, t))
            n_main = n_requests(main) if main else 0
            per = {s: n_requests(eps[("single", s, a, t)]) for s in reps if ("single", s, a, t) in eps
                   and s != "agent:main-loop"}
            comb = eps.get(("combined", a, a, t))
            n_comb = n_requests(comb) if comb else 0
            n, marg = n_mock(n_main, per, n_comb)
            refusals = {x: n_requests(eps[("refusal", x, a, t)]) for x in refusal_names
                        if ("refusal", x, a, t) in eps}
            for x, k in refusals.items():
                if k != n_main:
                    red["fired"].append(f"refusal replay agent:subagents-web:{x}: {k} requests, main {n_main} "
                                        f"({a.upper()}, T={t})")
            counts[a][t] = {"n_main": n_main, "per_replay": per, "marginals": marg, "n_comb": n_comb, "n_mock": n,
                            "refusals": refusals}
            nm[a][t] = n
    tb = t_box(nm)
    if tb is None:
        red["count"].append(f"N_mock > {N_RUN} at every T in both arms: OFF {nm['off']}, ON {nm['on']}")
    # 5. foreign, G-SPEND-REQ and the replayed contextWindow, over every episode
    for (kind, src, a, t), ep in sorted(eps.items(), key=lambda kv: (-kv[0][3], kv[0][2], kv[0][1])):
        if foreign(ep):
            msg = f"foreign request: a subagent or unmodelled loop ({a.upper()}, T={t})"
            if msg not in red["foreign"]:
                red["foreign"].append(msg)
        for rec in ep["requests"]:
            for x in req_reds(rec):
                if x not in red["req"]:
                    red["req"].append(x)
        mu = (ep["result"] or {}).get("modelUsage") or {}
        for m in mu:
            if m not in (G.PIN, G.SMALL_FAST):
                red["req"].append(f"G-SPEND-REQ: served model {m}")
        cw = (mu.get(G.PIN) or {}).get("contextWindow")
        if cw is not None and cw != G.WINDOW:
            msg = f"G-200K-PIN: replayed contextWindow {cw}"
            if msg not in red["pin"]:
                red["pin"].append(msg)
    reds = [x for k in ("coverage", "replay", "fired", "count", "foreign", "req", "pin") for x in red[k]]
    green = not reds
    summary = (f"G-SPEND-N: {'GREEN' if green else 'RED'}; sites in fixture {len(sites)}, enumerated {enumerated} "
               f"{kinds}, B replays {b_replays}; T_box {tb}; red {len(reds)}")
    t1 = {}
    for a in arms:
        for s, k in counts[a][1]["marginals"].items():
            t1[s] = max(t1.get(s, 0), k)
    rec = {"run_id": run_id, "green": green, "summary": summary, "checks": red, "T_box": tb,
           "n_mock": {a: {str(t): nm[a][t] for t in TS} for a in arms},
           "counts": {a: {str(t): counts[a][t] for t in TS} for a in arms},
           "largest_marginals_t1": sorted(t1.items(), key=lambda kv: (-kv[1], kv[0]))[:3],
           "census": census_names, "episodes": len(eps) + len(census),
           "S_sha256": sha_obj(S), "B_sha256": sha_obj(B), "frozen_env_sha256": sha_obj(FROZEN_ENV),
           "agent": "stub_agent.py (fixture binary, D-STUB)" if agent is None else " ".join(agent)}
    if run_dir:
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        Path(run_dir, "g-spend-n.json").write_text(json.dumps(dict(rec, environment="box-test"), indent=1,
                                                       sort_keys=True))
    return green, rec


def first_red(rec):
    for k in ("coverage", "replay", "fired", "count", "foreign", "req", "pin"):
        if rec["checks"][k]:
            return k, rec["checks"][k]
    return None, []


# ---------- T-32 mutations: each must go RED (and the as-built run GREEN) ----------
def _argv_with(add=(), undeny=()):
    def fn(instr, t):
        a = frozen_argv(instr, t)
        i = a.index("--tools")
        a[i + 1] = ",".join(TOOLS["allowed"] + list(add))
        return [x for x in a if x not in undeny]
    return fn


def _script(**kw):
    def make(rows, refuse_tool=None):
        k = dict(kw)
        if k.pop("combined_only", False) and len(rows) == 1:
            k = {}
        return bscript.Script(rows, refuse_tool=refuse_tool, **k)
    return make


def _load(name):
    return json.loads((ROOT / "spend" / name).read_text())


def _drop_b(field, value):
    b = _load("B.json")
    if field == "replays":
        b["replays"] = [r for r in b["replays"] if r["source"] != value]
    else:
        b[field] = [x for x in b[field] if x != value]
    return b


MANY = {f"x{k}": f"echo kit-m{k}" for k in range(12)}
# name -> (g_spend_n kwargs, the red line that must appear)
MUTATIONS = {
    "drop-source": (lambda: {"S": [r for r in _load("S.json")["rows"] if r["id"] != "on:remediate-stop"]},
                    "source not enumerated: on:remediate-stop"),
    "drop-replay": (lambda: {"B": _drop_b("replays", "agent:parallel-fanout")},
                    "COUNT source has no B-script replay: agent:parallel-fanout"),
    "on-hooks-noop": (lambda: {"hooks_mode": "noop"}, "behaviour not exercised: on:injected-context (on)"),
    "five-prefix-classes": (lambda: {"script_over": _script(prefix=dict(list(bscript.PREFIX_CLASSES.items())[:5]))},
                            "behaviour not exercised: agent:bash-prefix-aux"),
    "combined-missing": (lambda: {"B": _drop_b("combined", "on")}, "combined episode missing: on"),
    "combined-signature-missing": (lambda: {"script_over": _script(mt_k=2, combined_only=True)},
                                   "behaviour not exercised in the combined episode: agent:max-tokens-continuation"),
    "count-past-15": (lambda: {"script_over": _script(prefix=dict(bscript.PREFIX_CLASSES, **MANY))},
                      "N_mock > 15 at every T"),
    "subagent-loop": (lambda: {"argv_fn": _argv_with(add=["Task"], undeny=["Task"]),
                               "env_over": {"CLAUDE_CODE_MAX_SUBAGENTS_PER_SESSION": None}},
                      "foreign request: a subagent or unmodelled loop (OFF, T=3)"),
    "workflow-advertised": (lambda: {"argv_fn": _argv_with(add=["Workflow"], undeny=["Workflow"])},
                            "not-allowed tool advertised: Workflow"),
    "unknown-tool": (lambda: {"argv_fn": _argv_with(add=["FooLoop"])}, "unclassified tool: FooLoop"),
    "context-window-1m": (lambda: {"env_over": {"CLAUDE_CODE_MAX_CONTEXT_TOKENS": None,
                                                "CLAUDE_CODE_DISABLE_1M_CONTEXT": None}},
                          "G-200K-PIN: replayed contextWindow 1000000"),
}


def run_mutation(name):
    """-> (red_as_required, the matching red line or the summary)."""
    kw, want = MUTATIONS[name]
    green, rec = g_spend_n(None, **kw())
    lines = [x for k in rec["checks"] for x in rec["checks"][k]]
    hit = next((x for x in lines if x.startswith(want)), None)
    return (not green and hit is not None), hit or rec["summary"]


# ---------- G-ON-HOOKS ----------
class HooksScript:
    """First main turn: a Bash tool_use; then end_turn."""

    def __init__(self, rows=(), refuse_tool=None):
        self.main = 0

    def __call__(self, mock, body, rec):
        sse = {"content-type": "text/event-stream"}
        if rec["aux"]:
            return 200, sse, M.message([("text", "ok")], "end_turn", body.get("model"))
        self.main += 1
        if self.main == 1:
            return 200, sse, M.message([("tool_use", "toolu_h1", "Bash",
                                         json.dumps({"command": "python3 -c \"print(1)\""}))], "tool_use", G.PIN)
        return 200, sse, M.message([("text", "DONE")], "end_turn", G.PIN)


def g_on_hooks(run_dir, mode=None, agent=None):
    """mode: None (as built) | "noop" | "hollow" | "ctx-only". -> (green, record) (<run_dir>/g-on-hooks.json)."""
    n_ctx, n_rem = secrets.token_hex(16), secrets.token_hex(16)
    plant = {"ctx": n_ctx, "rem": None if mode == "ctx-only" else n_rem}
    root = Path(tempfile.mkdtemp(prefix="goh-", dir=os.environ.get("TMPDIR", "/tmp")))
    hm = mode if mode in ("noop", "hollow") else None
    ep = episode(root, "on", frozen_argv(INSTR, 3), HooksScript(), plant=plant, hooks_mode=hm, agent=agent,
                 watch=(n_ctx, n_rem))
    shutil.rmtree(root, ignore_errors=True)
    h_ctx, h_rem = (hashlib.sha256(n.encode()).hexdigest() for n in (n_ctx, n_rem))
    ctx_idx, rem_idx = ep["hits"].get(h_ctx, []), ep["hits"].get(h_rem, [])
    reqs = ep["requests"]
    hooks_ok = bool(ep["hook_rcs"]) and all(rc == 0 for _, rc in ep["hook_rcs"])
    ctx_ok = 0 in ctx_idx and not reqs[0]["aux"]
    rem_ok = any(k >= 1 and k < len(reqs) and not reqs[k]["aux"] for k in rem_idx) and 0 not in rem_idx
    red = []
    if not hooks_ok:
        red.append("a hook exited non-zero: " + ", ".join(f"{e} {rc}" for e, rc in ep["hook_rcs"] if rc != 0))
    if hooks_ok and not ctx_ok and not rem_ok:
        red.append("hooks exit 0 but inject nothing")
    elif not ctx_ok:
        red.append("context not injected")
    elif not rem_ok:
        red.append("remediation not injected")
    rec = {"run_id": "hooks-" + secrets.token_hex(6), "green": not red, "red": red, "mode": mode,
           "hooks_exit_0": hooks_ok, "hook_exit_codes": ep["hook_rcs"], "n_ctx_in_first_body": ctx_ok,
           "n_rem_after_tool_output": rem_ok, "n_ctx_body_indexes": ctx_idx, "n_rem_body_indexes": rem_idx,
           "n_ctx_sha256": h_ctx, "n_rem_sha256": h_rem}
    if run_dir:
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        Path(run_dir, "g-on-hooks.json").write_text(json.dumps(dict(rec, environment="box-test"), indent=1,
                                                       sort_keys=True))
    return not red, rec


# ---------- the $0 refusal (§6g) ----------
def refusal_lines(gate, check, reds, gsn, budget, run_dir):
    """The exact §6g block. `gsn`: the G-SPEND-N record (or None when another gate is red)."""
    from budget import C, N_RUN as NR, W_RUN, W_PAIR, X_BREACH
    lines = ["BOX TEST — not the published run", "REFUSED before any paid call: exit 2, $0 spent, 0 paid calls"]
    if gate == "G-SPEND-N" and check == "count":
        nm = gsn["n_mock"]
        lines.append(f"{gate} {check} is RED: the request count can't be bounded within $30 at the 200k window")
        lines.append(f"  need N_mock(T) <= {NR} in both arms for some T in {{3,2,1}}; got OFF "
                     + " ".join(f"{t}:{nm['off'][str(t)]}" for t in TS) + ", ON "
                     + " ".join(f"{t}:{nm['on'][str(t)]}" for t in TS))
        lines.append("  largest marginals at T=1: " + ", ".join(f"{s} +{k}" for s, k in gsn["largest_marginals_t1"]))
    else:
        lines.append(f"{gate} {check} is RED: {reds[0] if reds else '(no detail)'}")
        lines.append(f"  {check}: red {len(reds)}")
        lines.append("  " + ("; ".join(reds[1:4]) if len(reds) > 1 else "(no further red lines)"))
    lines.append(f"  C ${C} (200k window) x N_RUN {NR} = W_run ${W_RUN}; W_pair ${W_PAIR}; X_breach ${X_BREACH.normalize()}; "
                 f"budget ${budget}")
    rid = gsn["run_id"] if gsn else "none"
    lines.append(f"  replay run id {rid}; per-replay counts in {run_dir}/g-spend-n.json")
    lines.append("The box test stopped at $0. N_RUN, the B-script and the run set are unchanged; "
                 "they are decided outside this tool.")
    return lines
