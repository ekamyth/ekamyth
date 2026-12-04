"""`./run --box-test` (§5c): the box lifecycle, phases 1 -> 2 -> 3 -> 5 (the box has no paid no-op, so no phase 4).

phase 1  free checks: the binary pin, the frozen argv and tool list, names-only credentials, G-200K-PIN (static), the
         clean pack python, the grader self-test, G-ON-HOOKS, G-SPEND-N (fixes T_box)
phase 2  convert twice (same pack sha) + the pack check
phase 3  0 survivors -> exit 2 "no task passed the pack check"
phase 5  the units in the fixed order under the budget, each task run through the request gate (N_RUN, count_tokens)

ABSOLUTE SPEND RULE (this build): phase 5 against the vendor always refuses (exit 2, 0 paid calls). `--mock` runs
phase 5 against the kit's loopback mock with the stub agent: the same gate, settlement, rows and run dir, $0.
Rows are RAW (no verdict); `claim_rule(rows)` is the pluggable seam and is a stub here.

NO FALSE GREEN (2026-11-22). A gate is GREEN only when its check ran and found nothing: the one pass path is
`Run.check(name, label, fn, ...)`, which calls the registered check itself. Every gate is named in `gates.REGISTRY` as
IMPLEMENTED (with the test that shows it RED on a broken input) or NOT IMPLEMENTED. A gate that is NOT IMPLEMENTED is
recorded as `NOT IMPLEMENTED`, never green, and the paid door (`--full`, `--quick`, phase 5 without `--mock`) REFUSES,
exit 2, 0 paid calls, for as long as any gate is NOT IMPLEMENTED.

NOT IMPLEMENTED in this slice (gates.py is the owner; tests/test_gates_meta.py checks this list against it):
  G-SPEND-AOS      the real Agent OS profile (rows 17/18, the OFF switches read back through Agent OS's CLI,
                   `hero setup --check` in a fresh home-b): no wheel venv in the box (D-AOS)
  G-ON-REAL-WHEEL  the real Agent OS hooks and proxy: G-ON-HOOKS and G-SPEND-N's ON arm run the stand-ins (D-AOS)
  G-SEC04-M6       the SEC-04 cross-account services check (M6)

§5c rows (BUILT = every gate it needs is IMPLEMENTED and red-tested; the rest name their NOT IMPLEMENTED gate):
  S1 convert, clean pack python   BUILT      S6 spend bound, request gate, G-SPEND-N   BUILT except G-SPEND-AOS, G-ON-REAL-WHEEL
  S2 pack check                   BUILT      S7 schedule, A/A spacing                  BUILT
  S3 two-stage grader, self-test  BUILT      S8 persistence manifest                   BUILT
  S4 arms, fresh HOMEs, OFF bypass  BUILT except G-ON-REAL-WHEEL (stand-in hooks/proxy)
  S5 task runs, confinement, usage  BUILT    S9 labels, verify, cleanup                BUILT
"""
import argparse
import hashlib
import json
import os
import random
import secrets
import shutil
import subprocess
import sys
import time
import tomllib
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
sys.path[:0] = [str(KIT), str(ROOT / "spend")]
import arms  # noqa: E402
import budget  # noqa: E402
import convert  # noqa: E402
import gate as G  # noqa: E402
import gates  # noqa: E402
import grade  # noqa: E402
import mock as M  # noqa: E402
import packcheck  # noqa: E402
import packpy  # noqa: E402
import preflight  # noqa: E402
import price  # noqa: E402
import selftest  # noqa: E402
import spendgates as SG  # noqa: E402
import standin  # noqa: E402

LINE1 = "BOX TEST — not the published run"
PROXY_ENV_NAMES = set(SG.AOS_OFF) | {"HERO_ADMISSION_RETRIES", "HERO_TEST_MODE", "HERO_TEST_UPSTREAM_BASE"}
REAL_BINARY = "/usr/local/lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe"
RATES = ROOT.parent / "hero" / "efficiency" / "public_rates.json"
OPTION_E = ("BOX TEST — plumbing only (option e): the 200k window can't be verified at run time (the vendor's token "
            "count failed), so no paid run is made")
SPEND_RULE = ("this build runs no paid task: the $0 draft opens no paid door (ABSOLUTE SPEND RULE); the paid box test "
              "waits for a separate security review and approval")
AA_NOTE = "A/A spacing < 65 min, box test"
AGENT = SG.STUB      # the agent the box's mock runs launch (D-STUB): the real binary only in the paid run
sleep = time.sleep


class Exit(Exception):
    def __init__(self, code, lines):
        super().__init__(lines[0] if lines else "")
        self.code, self.lines = code, lines


def sha(b):
    return hashlib.sha256(b).hexdigest()


def wj(p, obj, label=True):
    if label and isinstance(obj, dict):
        obj = dict(obj, environment="box-test")
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=1, sort_keys=True, default=str) + "\n")


def claim_rule(rows):
    """The pluggable claim rule seam (§7; prereg §8). The box computes no verdict: this stub returns none."""
    return {"verdict": None, "reason": "box test: plumbing only, no verdict is computed"}


class Run:
    def __init__(self, args):
        self.args = args
        self.id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:6]
        self.dir = Path(args.results) / self.id
        self.dir.mkdir(parents=True)
        self.plan = {"run_id": self.id, "mode": "box-test", "mock": bool(args.mock), "budget": str(args.budget),
                     "phases": [], "gates": {}}
        self.budget = {"budget": str(args.budget), "spent_settled": "0", "units": [], "paid_invocations": 0,
                       "forwarded_requests": 0}
        self.rows = []

    def phase(self, n, name):
        self.plan["phases"].append({"phase": n, "name": name, "t": round(time.time(), 3)})
        self.save()

    def _record(self, name, green, status, detail=None):
        self.plan["gates"][name] = {"green": green, "status": status, "run_id": self.id, "detail": detail}
        self.save()

    def check(self, name, label, fn, *a):
        """The only pass path. Calls the gate's own check `fn(*a)`: a list of reds, or (reds, detail[, gsn, label]).
        Any red refuses (exit 2); an empty list records the gate GREEN. A verdict that isn't a list is refused."""
        spec = gates.REGISTRY.get(name)
        if not spec or spec["status"] != gates.IMPLEMENTED or spec["where"] != "lifecycle":
            raise GateError(f"{name} is not an implemented lifecycle gate: it cannot be recorded by a check")
        r = fn(*a)
        reds, detail, gsn, lab = (tuple(r) + (None,) * 3)[:4] if isinstance(r, tuple) else (r, None, None, None)
        if not isinstance(reds, list):
            raise GateError(f"{name}: a check returns its list of reds, never a verdict ({type(reds).__name__})")
        if reds:
            self.refuse(name, lab or label, reds, gsn)
        self._record(name, True, "GREEN", detail)

    def not_implemented(self, name):
        spec = gates.REGISTRY.get(name)
        if not spec or spec["status"] != gates.NOT_IMPLEMENTED:
            raise GateError(f"{name} is not a NOT IMPLEMENTED gate")
        self._record(name, False, "NOT IMPLEMENTED", spec["reason"])

    def save(self):
        wj(self.dir / "plan.json", self.plan)
        wj(self.dir / "budget.json", self.budget)

    def refuse(self, gate_name, check, reds, gsn=None):
        lines = SG.refusal_lines(gate_name, check, reds, gsn, self.args.budget, self.dir)
        (self.dir / "ML-PM-REFUSAL.txt").write_text("\n".join(lines) + "\n")
        self._record(gate_name, False, "RED", reds[:5])
        raise Exit(2, lines)


class GateError(Exception):
    pass


# ---------- phase 5: one task run (mock upstream; the gate is the same code the paid run uses) ----------
class UnitScript:
    """The mock's answers in a unit run: a Bash then a Read (+ `writes`: Write tool_uses), then DONE. `usage` = served
    input per main request; `fan` = Bash commands in the first turn (each one is a small-fast prefix request: the
    ceiling scenario); `writes` = [(path, text)] (the solve/box scenarios write the oracle overlay)."""

    def __init__(self, usage=1000, fan=1, writes=()):
        self.usage, self.fan, self.writes, self.main = usage, fan, list(writes), 0

    def __call__(self, mock, body, rec):
        sse = {"content-type": "text/event-stream"}
        if rec["aux"]:
            return 200, sse, M.message([("text", "ok")], "end_turn", body.get("model"))
        self.main += 1
        if self.main > 1:
            return 200, sse, M.message([("text", "DONE")], "end_turn", body.get("model"), usage_in=self.usage)
        blocks = [("tool_use", f"toolu_b{k}", "Bash", json.dumps({"command": f"python3 -c \"print({k})\""}))
                  for k in range(self.fan)]
        blocks.append(("tool_use", "toolu_r", "Read", json.dumps({"file_path": "pyproject.toml"})))
        blocks += [("tool_use", f"toolu_w{k}", "Write", json.dumps({"file_path": p, "content": t}))
                   for k, (p, t) in enumerate(self.writes)]
        return 200, sse, M.message(blocks, "tool_use", body.get("model"), usage_in=self.usage)


def scenario_count(name):
    """count_tokens answers per scenario (T-32-200K, T-32-COUNTFAIL)."""
    if name == "countfail-first":
        return lambda body: ("status", 500)
    if name == "countfail-later":
        n = {"k": 0}

        def f(body):
            n["k"] += 1
            return ("status", 500) if n["k"] >= 3 else 1000
        return f
    if name == "over200k":
        return lambda body: 250000 if body.get("model") == G.PIN else 1000
    return lambda body: 1000


def oracle_writes(task_dir):
    ov = task_dir / "solution" / "overlay"
    out = []
    for p in sorted(ov.rglob("*")) if ov.exists() else []:
        if p.is_file():
            try:
                out.append((str(p.relative_to(ov)), p.read_text()))
            except UnicodeDecodeError:
                pass
    return out


def task_caps(task_dir, t_box):
    """(turns, wall_s) for one run: the task.toml caps, turns also capped at T_box (P2-6)."""
    try:
        agent = tomllib.loads((task_dir / "task.toml").read_text()).get("agent") or {}
    except (OSError, tomllib.TOMLDecodeError):
        agent = {}
    return min(int(agent.get("turns", convert.TURNS)), t_box), int(agent.get("wall_s", convert.WALL_S))


def dedup_calls(events):
    """The transcript's call count, de-duplicated by message id (pilot.py :797-805); an event without one counts once."""
    seen, n = set(), 0
    for e in events:
        if e.get("type") == "assistant":
            mid = (e.get("message") or {}).get("id")
            if mid is None or mid not in seen:
                n += 1
                seen.add(mid)
    return n


def task_run(run, run_id, task_dir, arm, t_box, expected, scenario):
    rd = run.dir / "runs" / run_id
    rd.mkdir(parents=True)
    box = arms.Box(run.tmp, run_id, run.id)
    shutil.copytree(task_dir / "environment", box.ws, symlinks=True)
    reds = arms.fresh_home(run.tpl[arm], box.home, run.salt)
    if reds:
        run.refuse("G-ARMS", "fresh HOME", reds)
    salt = secrets.token_bytes(16)        # per run, never written (§6a)
    pre = arms.persist_manifest(box.home, salt)
    instr = (task_dir / "instruction.md").read_text()
    turns, wall_s = task_caps(task_dir, t_box)
    argv = SG.frozen_argv(instr, turns)
    usage = {"breach": 250000, "box": 60000}.get(scenario, 1000)
    writes = oracle_writes(task_dir) if scenario in ("solve", "box") else ()
    mk = M.Mock(UnitScript(usage=usage, fan=20 if scenario == "ceiling" else 1, writes=writes),
                count=scenario_count(scenario))
    built = arms.agent_env(box, run.shim, SG.DUMMY_KEY)
    timeout = None
    with mk, G.Gate(str(rd / "gate.jsonl"), upstream=mk.url, ceiling=G.N_RUN) as gt:
        px, penv = None, {}
        if arm == "on":
            penv = dict(SG.AOS_OFF, HERO_ADMISSION_RETRIES="0", HERO_TEST_MODE="1", HERO_TEST_UPSTREAM_BASE=gt.url)
            if preflight.proxy_env_reds(penv, gt.url):
                raise Exit(2, [LINE1, "REFUSED: HERO_TEST_UPSTREAM_BASE is not this run's request-gate URL"])
            px = standin.Proxy(penv).__enter__()
        try:
            env = dict(built, ANTHROPIC_BASE_URL=px.url if px else gt.url)
            reds = preflight.cred_reds(set(os.environ), set(env), set(penv), [box.home])
            reds += [f"not in the agent env allow-list: {n}" for n in sorted(set(env) - arms.ALLOW)]
            if px:
                reds += arms.g_spend_aos(px.profile, penv, set(os.environ), [box.home], run.hero_home)[0]
            p = arms.probe(box, run.shim, run.packpy, env, env["ANTHROPIC_BASE_URL"])
            reds += arms.pack_shim_reds(p)
            if arm == "off":
                reds += arms.off_reds(built, env, box.home, p)
            elif "error" in p or not p["root"]["route_sha_ok"]:
                reds.append("ANTHROPIC_BASE_URL is not this run's proxy URL")
            if reds:
                run.refuse("G-ARMS", f"{arm} run {run_id}", reds)
            try:
                r = subprocess.run(box.argv(AGENT + argv[1:], run.shim, run.packpy), cwd=box.ws, env=env,
                                   capture_output=True, timeout=wall_s, stdin=subprocess.DEVNULL)
                out = r.stdout
            except subprocess.TimeoutExpired as e:
                out, timeout = e.stdout or b"", "wall"
        finally:
            if px:
                px.__exit__()
        mreqs = len(mk.requests)
        meter = list(px.meter) if px else None
    post = arms.persist_manifest(box.home, salt)
    moved = arms.changed(pre, post)
    run.budget["paid_invocations"] += 0      # a mock run is never a paid invocation
    (rd / "transcript.jsonl").write_bytes(out)
    events = []
    for line in out.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    result = next((e for e in events if e.get("type") == "result"), None)
    if meter is not None:
        # outside-in (§5b): the meter's non-overhead rows (the stand-in has no overhead calls; the agent's own
        # small-fast aux calls are not transcript calls) == the transcript's de-duplicated call count
        n_meter = sum(1 for m in meter if m["status"] == 200 and m["model"] == G.PIN)
        run.check("G-OFF-BYPASS", "outside-in meter count", off_bypass_reds, run_id, n_meter, dedup_calls(events))
    tar = grade.tar_of(box.ws)
    (rd / "workspace.tar").write_bytes(tar)
    wj(rd / "usage.json", {"modelUsage": (result or {}).get("modelUsage")})
    wj(rd / "fingerprint.json", {"agent": "stub (mock run)", "binary_pin": run.plan.get("binary"),
                                 "argv_sha256": SG.sha_obj(argv), "env_names": sorted(env), "arm": arm,
                                 "home": f"fresh from {run.tpl[arm].name}", "confined": True,
                                 "caps": {"turns": turns, "wall_s": wall_s}})
    wj(rd / "persistence.json", {"changed": moved})
    if meter is not None:
        wj(rd / "meter.json", {"rows": meter})
    gate_log = G.read_log(str(rd / "gate.jsonl"))

    def keep(t):
        j = Path(t, "out", "junit.xml")
        if j.is_file() and not j.is_symlink():
            shutil.copyfile(j, rd / "junit.xml")
    res = grade.grade(task_dir, tar, run.ctx, expected=expected, inspect=keep)
    if moved:
        res["integrity"] = res["integrity"] + ["account-modified"]
    grade.write_reward(res, rd)
    wj(rd / "stage1.json", {"flags": res["integrity"], "error": res["error"]})
    shutil.rmtree(box.dir, ignore_errors=True)
    fwd = [g for g in gate_log or [] if g.get("decision") == "forwarded"]
    run.budget["forwarded_requests"] += len(fwd)
    row = {"run_id": run_id, "task": task_dir.name, "arm": arm, "subtype": (result or {}).get("subtype"),
           "num_turns": (result or {}).get("num_turns"), "requests_forwarded": len(fwd),
           "requests_refused": sum(1 for g in gate_log or [] if g.get("decision") == "refused"),
           "mock_received": mreqs, "stopped": budget.stopped_reason(gate_log), "timeout": timeout,
           "context_window": ((result or {}).get("modelUsage") or {}).get(G.PIN, {}).get("contextWindow"),
           "reward": grade.reward(res) if res["error"] is None else None, "headline": res["headline"],
           "met": sum(c["met"] for c in res["checks"]), "total": len(res["checks"]),
           "integrity": res["integrity"], "grader_error": res["error"]}
    return row, {"result": result, "gate": gate_log, "arm": arm, "meter": meter}


def units_plan(ab, aa):
    """The fixed unit order over the survivors: S<s>:t<k> = (ab[k-1] A, ab[k-1] B); AA:<j> = two A copies of aa[j-1]."""
    out = []
    for u in budget.UNIT_ORDER:
        kind, n = u.split(":")
        if kind.startswith("S"):
            k = int(n[1:])
            if k <= len(ab):
                out.append((u, ab[k - 1], [("off", "A"), ("on", "B")]))
        elif int(n) <= len(aa):
            t = aa[int(n) - 1]
            c = ["c1", "c2"]
            if random.Random(f"20261121|aa|{n}|{t}").random() >= 0.5:
                c.reverse()
            out.append((u, t, [("off", "A-" + c[0]), ("off", "A-" + c[1])]))
    return out


def phase5(run, pack, ab, aa, t_box):
    if not run.args.mock:
        run.refuse("PHASE-5", "paid launch", gates.paid_door_reds() + [SPEND_RULE])
    price.load(RATES)
    plan = {u: (t, arms) for u, t, arms in units_plan(ab, aa)}
    scenario = run.args.mock_scenario
    first = {"done": False}

    def settle_unit(unit):
        if unit not in plan:
            return D(0), None
        t, unit_arms = plan[unit]
        cost, started = D(0), None
        run.budget["units"].append({"unit": unit, "task": t, "status": "started"})
        for arm, label in unit_arms:
            rid = f"{unit.replace(':', '-')}-{label}"
            if unit.startswith("AA:"):
                if started is not None:      # the scheduler waits: the second copy starts >= spacing after the first
                    sleep(max(0.0, run.args.aa_spacing_min * 60 - (time.monotonic() - started)))
                launched = time.monotonic()
                started = launched if started is None else started
            row, settle_in = task_run(run, rid, pack / "tasks" / t, arm, t_box,
                                      packcheck.expected_ids(run.dir, t), scenario)
            row["unit"] = unit
            if unit.startswith("AA:"):
                row["aa_start"] = round(launched - run.t0, 3)
                if run.args.aa_spacing_min < 66:
                    row["aa_note"] = AA_NOTE
            run.rows.append(row)
            wj(run.dir / "runs" / rid / "row.json", row)
            gl = settle_in["gate"] or []
            if row["stopped"] == "200k-unverifiable":
                if not first["done"] and row["requests_forwarded"] == 0:
                    run.budget["units"][-1]["status"] = "refused (option e)"
                    run.budget["paid_invocations"] += 0
                    raise Exit(2, [LINE1, OPTION_E, "exit 2, $0 spent, 0 requests forwarded"])
                n = next(g["i"] for g in gl if (g.get("why") or "").startswith("200k unverifiable"))
                try:
                    c = budget.settle_run(settle_in, price.cost)
                except budget.Stop as s:
                    c = s.charged
                row["cost_settled"] = str(c)
                wj(run.dir / "runs" / rid / "row.json", row)
                run.budget["units"][-1]["status"] = "stopped"
                raise budget.Stop(f"200k unverifiable: the vendor's token count failed for request {n}; "
                                  "it was not sent", cost + c)
            first["done"] = True
            try:
                c = budget.settle_run(settle_in, price.cost)
            except budget.Stop as s:
                run.budget["units"][-1]["status"] = "stopped"
                raise budget.Stop(s.reason, cost + s.charged)
            row["cost_settled"] = str(c)
            wj(run.dir / "runs" / rid / "row.json", row)
            cost += c
            if "account-modified" in row["integrity"]:      # §6a: no further run in that arm (the box test stops)
                run.budget["units"][-1]["status"] = "stopped"
                raise budget.Stop(f"account-modified: run {rid} changed its HOME; arm {arm} is held", cost)
        run.budget["units"][-1].update(status="settled", cost=str(cost))
        return cost, None

    def settle_or_stop(unit):
        try:
            return settle_unit(unit)
        except budget.Stop as s:
            return s.charged, s.reason
    ran, spent, stop = budget.admit_order(D(str(run.args.budget)), settle_or_stop)
    run.budget["spent_settled"] = str(spent)
    run.budget["stop"] = stop
    return stop


# ---------- the run dir's closing records ----------
RAW = ("transcript.jsonl", "workspace.tar", "reward.txt", "junit.xml", "gate.jsonl")


def close(run, code, lines):
    run.plan["exit"] = code
    run.save()
    wj(run.dir / "results.json", {"rows": run.rows, "claim": claim_rule(run.rows), "publishable": False})
    labels = {str(p.relative_to(run.dir)): sha(p.read_bytes()) for p in sorted(run.dir.rglob("*"))
              if p.is_file() and p.name in RAW}
    wj(run.dir / "LABELS.json", {"files": labels})
    ni = [f"{n} NOT IMPLEMENTED" for n in gates.not_implemented()]
    rep = [LINE1, "", f"run {run.id}  exit {code}", "",
           "Gates NOT IMPLEMENTED in this slice (the paid door refuses while any is listed): " + ", ".join(ni).replace(
               " NOT IMPLEMENTED", ""), ""] + lines + ["", "| run | task | arm | turns | fwd | refused | "
                                                                   "stopped | reward | met/total |", "|---" * 9 + "|"]
    for r in run.rows:
        rep.append(f"| {r['run_id']} | {r['task']} | {r['arm']} | {r['num_turns']} | {r['requests_forwarded']} | "
                   f"{r['requests_refused']} | {r['stopped']} | {r['reward']} | {r['met']}/{r['total']} |")
    if any(r.get("aa_note") for r in run.rows):
        rep += ["", AA_NOTE]
    errata = run.dir / "errata.json"
    excluded = json.loads(errata.read_text())["excluded"] if errata.exists() else []
    if excluded:
        rep += ["", "Excluded by the pack check (errata.json):"]
        rep += [f"- {e['task']}: {e['check']}: {e['reason']}" for e in excluded]
    (run.dir / "report.md").write_text("\n".join(rep) + "\n")
    (run.dir / "FINAL").write_text(f"exit {code}\n")
    removed, refused = arms.cleanup(run.tmp, run.id)
    wj(run.dir / "cleanup.json", {"removed": removed, "refused": refused})
    man = [f"{sha(p.read_bytes())}  {p.relative_to(run.dir)}" for p in sorted(run.dir.rglob("*"))
           if p.is_file() and p.name != "MANIFEST.sha256" and run.tmp not in p.parents]
    (run.dir / "MANIFEST.sha256").write_text("\n".join(man) + "\n")


def box_test(args):
    run = Run(args)
    run.tmp = run.dir / "tmp"      # $JOB: everything the kit makes for the run, marker-checked at cleanup
    run.tmp.mkdir()
    (run.tmp / ".aob-job").write_text(run.id + "\n")
    run.t0 = time.monotonic()
    code, lines = 0, []
    try:
        lines = lifecycle(run, args)
    except Exit as e:
        code, lines = e.code, e.lines
    close(run, code, lines)
    return code, lines, run


def binary_reds(exe, out):
    try:
        out.update(preflight.binary_pin(exe))
    except preflight.Refuse as e:
        return [str(e)]
    return []


def pack_py_reds(pp, out):
    ok, rec = packpy.check(pp)
    out.update(rec)
    return [] if ok else [f"pack python check failed: {rec.get('check')}"]


def selftest_reds(rep):
    return ([f"the grader confinement failed: {f}" for f in rep["fails"]]
            + ([] if rep.get("rows") else ["the self-test ran no rows"]))


def shim_gate_reds(run):
    """G-PACK-SHIM: the literal /pack shims, then a probe per arm from / and from the workspace (it executes them)."""
    reds, shim = arms.shim_reds(run.shim), {}
    for arm in ("off", "on"):
        b = arms.Box(run.tmp, "pack-shim-" + arm, run.id)
        b.ws.mkdir()
        reds += arms.fresh_home(run.tpl[arm], b.home, run.salt)
        url = "http://127.0.0.1:9"
        shim[arm] = arms.probe(b, run.shim, run.packpy,
                               dict(arms.agent_env(b, run.shim, SG.DUMMY_KEY), ANTHROPIC_BASE_URL=url), url)
        reds += [f"{arm}: {r}" for r in arms.pack_shim_reds(shim[arm])]
        shutil.rmtree(b.dir)
    return reds, shim


def aos_names_reds(run):
    penv = dict(SG.AOS_OFF, HERO_ADMISSION_RETRIES="0", HERO_TEST_MODE="1", HERO_TEST_UPSTREAM_BASE="http://127.0.0.1:9")
    with standin.Proxy(penv) as px:
        return arms.g_spend_aos(px.profile, penv, set(os.environ), [run.tpl["on"]], run.hero_home)


def spend_n_reds(run):
    ok, gsn = SG.g_spend_n(run.dir)
    run.gsn = gsn
    if ok:
        run.t_box = SG.t_box({a: {int(k): v for k, v in nm.items()} for a, nm in gsn["n_mock"].items()})
        return [], {"T_box": run.t_box}
    check, red = SG.first_red(gsn)
    return [red] if isinstance(red, str) else list(red), None, gsn, check


def on_hooks_reds(run, mode):
    ok, hk = SG.g_on_hooks(run.dir, mode=mode)
    return [] if ok else list(hk["red"])


def pack_reds(s1, s2, bad):
    reds = [f"pack file fails its manifest: {b}" for b in bad]
    if s1 != s2:
        reds.append(f"two conversions gave {s1} and {s2}")
    return reds


def survivor_reds(survivors):
    return [] if survivors else ["no task passed the pack check"]


def off_bypass_reds(run_id, n_meter, n_transcript):
    return ([] if n_meter == n_transcript else
            [f"ON run {run_id}: meter {n_meter} main calls, transcript {n_transcript}"])


def lifecycle(run, args):
    # ---- phase 1: free checks ----
    run.phase(1, "free checks")
    for n in gates.not_implemented():
        run.not_implemented(n)         # reported as exactly that, here, so no plan reads as a clean sheet
    run.check("G-NOT-ROOT", "euid", arms.root_reds, os.geteuid())
    run.check("G-KIT-MANIFEST", "kit integrity", arms.kit_manifest_reds)
    run.plan["binary"] = {}
    run.check("G-BINARY-PIN", "binary pin", lambda: (binary_reds(args.agent_binary, run.plan["binary"]),
                                                     run.plan["binary"]))
    run.check("G-TOOLS", "argv", lambda: preflight.argv_reds(SG.frozen_argv(SG.INSTR, 3)))
    run.hero_home = os.environ.get("HERO_HOME")      # a path, not a credential: its key store is checked by presence
    run.salt = secrets.token_bytes(16)
    run.tpl = arms.build_templates(run.tmp, SG._plant())

    def cred():
        reds = preflight.cred_reds(set(os.environ), arms.ALLOW, PROXY_ENV_NAMES, list(run.tpl.values()))
        reds += arms.key_store_reds(list(run.tpl.values()), run.hero_home)
        return reds + [f"an evaluation credential name is in the job env: {n}" for n in arms.EVAL_NAMES
                       if n in os.environ], {"names_only": True, "homes": ["tpl-a", "tpl-b"]}
    run.check("G-SPEND-TOOLCRED", "credentials", cred)
    run.check("G-200K-PIN", "static", lambda: (SG.pin_static(SG.FROZEN_ENV), {"static": SG.PIN_VALUES}))
    pp = Path(args.packpy) if args.packpy else run.tmp / "packpy"
    if not args.packpy:
        packpy.build(pp, args.site_source)
    run.plan["packpy"] = {}
    run.check("G-PACK-PY", "clean pack python", lambda: (pack_py_reds(pp, run.plan["packpy"]), None))
    run.packpy, run.shim = pp, arms.write_shims(run.tmp / "shim")
    run.check("G-ARMS", "agent confinement",
              lambda: ([] if arms.isolation_available(run.tmp, pp) else ["agent isolation is not available here"],
                       {"isolation_available": True, "templates": ["tpl-a", "tpl-b"]}))
    run.check("G-PACK-SHIM", "the literal /pack shims", shim_gate_reds, run)
    run.check("G-SPEND-AOS-NAMES", "Agent OS profile names (stand-in)", aos_names_reds, run)
    run.ctx = grade.Ctx(pp, run.tmp / "grade", timeout=args.verifier_timeout)
    ok, rep = selftest.run(run.tmp / "selftest-job", pp)
    wj(run.dir / "selftest.json", rep)
    run.check("G-SELFTEST-R4", "self-test", selftest_reds, rep)
    run.check("G-TRUSTED-PASS", "forger fixtures", selftest.trusted_pass_reds, rep)
    run.check("G-ON-HOOKS", "nonces", on_hooks_reds, run, args.hooks_mutation)
    run.check("G-SPEND-N", "count", spend_n_reds, run)
    t_box = run.t_box
    run.plan["T_box"] = t_box

    # ---- phase 2: convert twice + the pack check ----
    run.phase(2, "convert + pack check")
    if args.pack:
        pack = Path(args.pack)
        psha, bad = convert.verify_pack(pack)
        run.check("G-PACK", "supplied pack manifest", pack_reds, None, None, bad)
    else:       # the public kit ships no source pool to convert: a pack must be supplied
        raise Exit(2, [LINE1, "refused: no --pack given (the public kit has no built-in source pool; pass --pack <dir>)"])
    run.plan["pack_sha256"] = psha
    survivors, ab, aa, errata = packcheck.run(pack, run.dir, run.ctx)
    run.plan.update(survivors=survivors, ab=ab, aa=aa)
    run.save()

    # ---- phase 3: zero survivors ----
    run.phase(3, "survivors")
    run.check("PACK-CHECK", "survivors", survivor_reds, survivors)

    # ---- phase 5: the units ----
    run.phase(5, "units")
    stop = phase5(run, pack, ab, aa, t_box)
    if stop and not stop.startswith("stop before"):
        raise Exit(3, [LINE1, f"stopped: {stop}", f"spent_settled ${run.budget['spent_settled']} (mock, $0 real)"])
    return [LINE1, f"units: {', '.join(u['unit'] for u in run.budget['units'])}; {stop or 'all units ran'}",
            f"spent_settled ${run.budget['spent_settled']} (mock prices, $0 real); paid invocations 0"]


def paid_mode(args):
    """--full / --quick (the Mac): G-MAC-ISO before the launch, then G-SEC04-M6. Both refuse in this build."""
    if args.aa_spacing_min < 66:
        return 2, [f"REFUSED: --aa-spacing-min {args.aa_spacing_min}: full mode needs more than 65 min",
                   "exit 2, $0 spent, nothing launched"]
    ni = gates.paid_door_reds()
    try:
        pj = json.loads(Path(args.pack, "PACK.json").read_text()) if args.pack else {}
        preflight.g_mac_iso("paid-launch", ROOT, convert.verify_pack(args.pack)[0] if args.pack else None,
                            args.wheel_sha, pj, args.release_manifest_sha)
        preflight.g_sec04_m6("paid-launch", mac=True)
    except preflight.Refuse as e:
        return 2, ni + [str(e), "exit 2, 0 paid calls, $0 spent, nothing launched"]
    return 2, ni + ["REFUSED: " + SPEND_RULE, "exit 2, 0 paid calls, $0 spent, nothing launched"]


def verify(run_dir):
    """The box branch of `verify` (§8c): MANIFEST and LABELS re-hash, reward.txt agrees with reward.json."""
    d = Path(run_dir)
    bad = []
    for line in (d / "MANIFEST.sha256").read_text().splitlines():
        s, p = line.split("  ", 1)
        if not (d / p).is_file() or sha((d / p).read_bytes()) != s:
            bad.append(f"manifest: {p}")
    labels = json.loads((d / "LABELS.json").read_text())
    for p, s in labels["files"].items():
        if not (d / p).is_file() or sha((d / p).read_bytes()) != s:
            bad.append(f"label: {p}")
    for rj in d.glob("runs/*/reward.json"):
        if (rj.parent / "reward.txt").read_text() != str(int(json.loads(rj.read_text())["headline"]
                                                              and not json.loads(rj.read_text())["integrity"])):
            bad.append(f"reward: {rj.parent.name}")
    if labels.get("environment") != "box-test":
        bad.append("not a box-test run")
    return bad


def cleanup_cmd(run_dir):
    """`./run cleanup --box-test <run dir>`: the run's $JOB dirs, marker-checked. A delete the run's own close()
    refused (cleanup.json) is NOT retried here: it requires manual investigation by the operator."""
    if not isinstance(run_dir, str):
        print("cleanup needs --box-test <run dir>")
        return 2
    d = Path(run_dir)
    run_id = json.loads((d / "plan.json").read_text())["run_id"]
    prior = json.loads((d / "cleanup.json").read_text())["refused"] if (d / "cleanup.json").exists() else []
    if prior:
        print("\n".join([LINE1, "cleanup: not retried; investigate the refused paths manually:"] + prior))
        return 2
    removed, refused = arms.cleanup(d / "tmp", run_id)
    wj(d / "cleanup.json", {"removed": removed, "refused": refused})
    print("\n".join([LINE1, f"cleanup: removed {len(removed)}"] + [f"refused: {r}" for r in refused]))
    return 2 if refused else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="run", allow_abbrev=False)
    ap.add_argument("cleanup", nargs="?", choices=["cleanup"],
                    help="with --box-test <run dir>: remove that run's marker-checked $JOB dirs")
    ap.add_argument("--box-test", nargs="?", const=True, default=False)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--verify")
    ap.add_argument("--budget", default="30")
    ap.add_argument("--pack")
    ap.add_argument("--results", default=str(Path.home() / "agent-os-benchmark-results"))
    ap.add_argument("--agent-binary", default=REAL_BINARY)
    ap.add_argument("--packpy")
    ap.add_argument("--site-source", default="/usr/lib/python3/dist-packages")
    ap.add_argument("--verifier-timeout", type=int, default=convert.VERIFIER_S)
    ap.add_argument("--mock", action="store_true", help="phase 5 against the loopback mock ($0)")
    ap.add_argument("--mock-scenario", default="ok",
                    choices=["ok", "solve", "box", "ceiling", "over200k", "breach", "countfail-first", "countfail-later"])
    ap.add_argument("--hooks-mutation", choices=["noop", "hollow", "ctx-only"])
    ap.add_argument("--aa-spacing-min", type=float, default=66)
    ap.add_argument("--wheel-sha")
    ap.add_argument("--release-manifest-sha")
    a = ap.parse_args(argv)
    if a.cleanup:
        return cleanup_cmd(a.box_test)
    if a.verify:
        bad = verify(a.verify)
        print("\n".join([LINE1] + (bad or ["verify: ok"])))
        return 1 if bad else 0
    if a.full or a.quick:
        code, lines = paid_mode(a)
        print("\n".join(lines))
        return code
    if a.box_test is not True:
        ap.error("one of --box-test, --full, --quick, --verify")
    code, lines, run = box_test(a)
    print("\n".join(lines))
    print(f"run dir: {run.dir}")
    return code


if __name__ == "__main__":
    sys.exit(main())
