#!/usr/bin/env python3
"""1c pair driver v5 (plan r5 with the r6 and r7 amendments: N = 100; supersedes run1c-driver-v4.py 5355b14a). Written 2026-12-02.
v5 answers the third independent plan read, approved 2026-12-02: (#5) any arm INVALID after a model call
STOPS even when the pair is also a holdout (checked BEFORE holdout); (disk P1) free disk is checked BEFORE the cached-image shortcut;
(#8) --resume refuses a ledger that already has an END line (every STOP is final; only a crashed or interrupted run resumes). Called by FOUNDER-run1c-*.sh with --go; never run by hand without it.
Runs the 100 primary ids ONE PAIR PER KIT CALL (the same pattern as the smoke loop), in the frozen order, then decides after each
pair, from records only (never from pass/fail):
  (first)       any arm INVALID after at least one model call -> STOP, pair incomplete (r7 L61; before holdout, v5)
  holdout       a route row since the pair's window start carries holdout_control / "holdout keeps"  -> replace, count apart
  setup-invalid no result rows at all, or some arm INVALID with ZERO calls in that arm and NO arm INVALID after calls (r7, decided 2026-12-02: A INVALID/0 calls + B PASS is setup-invalid; the other arm's spend still counts) -> replace (at most 3; a 4th STOPS)
  valid         both arms PASS or FAIL (a crash, timeout or no patch is a FAIL, never an exclusion)
  anything else (any arm INVALID after at least one model call, including the mixed case where the other arm is INVALID with
                zero calls; not-run) STOPS the run with the pair marked incomplete.
Holdouts are not capped (r7): each is counted and listed.
Replacement (r7) = `draw-1c-order-v3.py replace <stratum> <used ids>`, accepted ONLY when it returns a plain id that is in --reserves
(IDS-1c-RESERVES-20, provenance-checked in the operator pass). FALLBACK-M, an id beyond block 12, NEED-ELIGIBILITY or nothing STOPS
with "no replacement in the certified reserves": the run ends INCOMPLETE.
Dispatch cutoff (r5 §8): no new pair starts when elapsed >= window - 20 min, or when either arm's cap minus its estimated spend
(the sum of the kit's per-request estimates) is under $2. The kit's estimate is not the Console bill; the Console limits are the
hard stops. Fewer than N (100) valid pairs = INCOMPLETE (the read-out prints no p-value).
Ledger: tab-separated, appended after every pair; `--resume` continues from it (the window start is kept) ONLY if it has no END line
(v5: a ledger with an END line is final; --resume refuses it). Images: each id's official
image is pulled before its pair if absent and REMOVED (docker rmi) once the pair is graded; free GiB is printed before every pair and the
floor is 65 GiB (review P0-2). A non-zero kit exit with no run directory = the kit REFUSED: the run STOPS for a person, it is never
booked as a setup failure (P1-2). `--resume` re-derives the replacement of any holdout/setup row that has none yet (P2-2). The ledger's note
of a replacement row starts with `replaces <id>`. --elig is the kit's own record (ELIG-KIT-1c-v2.json), pinned by the operator script.
Every STOP (including free disk under 65 GiB) is a ledger line and is followed by the END line (COMPLETE / INCOMPLETE) (r7)."""
import argparse, datetime, glob, json, os, subprocess, sys, time

ap = argparse.ArgumentParser()
for a in ("kit", "ids", "reserves", "draw", "order", "ledger", "verified", "elig", "swevenv"):
    ap.add_argument("--" + a, required=True)
ap.add_argument("--n", type=int, default=100)
ap.add_argument("--cap-a", type=float, default=50.0)
ap.add_argument("--cap-b", type=float, default=25.0)
ap.add_argument("--window-h", type=float, default=12.0)
ap.add_argument("--cutoff-min", type=float, default=20.0)
ap.add_argument("--margin", type=float, default=2.0)
ap.add_argument("--main-turns", default="")           # "sticky" when the operator set it; empty = the product default
ap.add_argument("--resume", action="store_true")
ap.add_argument("--arm-b-build", default="")         # 12-hex build commit arm B runs: checked before AND after every pair, and on resume
ap.add_argument("--arm-b-label", default="")         # the build line written into the ledger at the start (version, commit, mode, wheel sha)
a = ap.parse_args()
for _k in ("kit", "ids", "reserves", "draw", "order", "ledger", "verified", "elig", "swevenv"):
    setattr(a, _k, os.path.abspath(getattr(a, _k)))   # the kit runs with cwd=kit: every path must be absolute

NOW = lambda: datetime.datetime.now(datetime.timezone.utc)
ISO = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
lines = lambda p: [l.strip() for l in open(p) if l.strip()]
strat = {l.split("\t")[1]: l.split("\t")[0] for l in lines(a.order)}
RESERVES = set(lines(a.reserves))


def rowcost(r):
    q = [x.get("cost_usd") for x in (r or {}).get("requests") or [] if x.get("cost_usd") is not None]
    return sum(q) if q else ((r or {}).get("list_rate_cost_usd") or 0.0)


def S(cmd):
    return subprocess.run(["/usr/bin/perl", "-e", "alarm 90; exec @ARGV", "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                           "yesaos@localhost", cmd], capture_output=True, text=True)


def armb_commit():
    """The running arm B proxy's build commit (12 hex), or "" if it does not answer."""
    r = S('curl -s -m 5 "http://127.0.0.1:8084/healthz?verbose=1"')
    try:
        return ((json.loads(r.stdout).get("runtime") or {}).get("source_commit") or "")[:12]
    except ValueError:
        return ""


def rows_of(rundir, task):
    rp = os.path.join(rundir, "results.jsonl")
    out = {}
    if os.path.exists(rp):
        for l in open(rp):
            r = json.loads(l)
            if r.get("task_id") == task:
                out[r["arm"]] = r
    return out


def led(fields):
    with open(a.ledger, "a") as f:
        f.write("\t".join(str(x) for x in fields) + "\n")


def note(msg):
    print(msg, flush=True)
    with open(a.ledger, "a") as f:
        f.write("# " + msg + "\n")


def free_gib():
    return int(subprocess.run("df -g /System/Volumes/Data | tail -1 | awk '{print $4}'", shell=True, capture_output=True, text=True).stdout or 0)


def image(task):
    return f"swebench/sweb.eval.x86_64.{task.replace('__', '_1776_')}:latest"


def rmi(task):
    """the pair is graded inside the kit call: the image is no longer needed (disk; review P0-2)."""
    subprocess.run(["docker", "rmi", image(task)], capture_output=True)


def replacement_for(task, done):
    """-> the replacement id for a holdout / setup-invalid task, or None after a STOP note (r7: only a certified reserve)."""
    used = os.path.join(os.path.dirname(a.ledger), "used-ids.txt")
    open(used, "w").write("\n".join(sorted(done)) + "\n")
    rp = subprocess.run(["python3", "-I", a.draw, "replace", strat.get(task, "M"), used], capture_output=True, text=True)
    out = rp.stdout.strip()
    if rp.returncode != 0 or len(out.split()) != 1 or out not in RESERVES:
        note(f"STOP: no replacement in the certified reserves for {task} [{strat.get(task)}] (draw said: {out or rp.stderr.strip() or 'nothing'})")
        return None
    return out


def pull(task):
    img = image(task)
    free = free_gib()                         # v5: the floor holds for a cached image too (r7 L63)
    if free < 65:
        note(f"STOP: free disk {free} GiB < 65 before pair {task}")
        return None
    if subprocess.run(["docker", "image", "inspect", img], capture_output=True).returncode == 0:
        return True
    for _ in range(2):
        if subprocess.run(["docker", "pull", "-q", "--platform", "linux/amd64", img], capture_output=True).returncode == 0:
            return True
        time.sleep(30)
    return False


def state():
    L = [l.rstrip("\n").split("\t") for l in open(a.ledger) if l.strip() and not l.startswith("#")] if os.path.exists(a.ledger) else []
    start, ended, builds = None, False, []
    if os.path.exists(a.ledger):
        for l in open(a.ledger):
            if l.startswith("# build-commit "):
                builds.append(l.split()[2])
            if l.startswith("# start "):
                start = datetime.datetime.strptime(l.split()[2], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
            if l.startswith("# END"):
                ended = True
    return L, start, ended, builds


L, start, ended, builds = state()
if ended:
    sys.exit(f"refusing: {a.ledger} already has an END line; the run is final (r7: every STOP is final; only a crashed run resumes)")
if L and not a.resume:
    sys.exit(f"refusing: {a.ledger} exists with {len(L)} pairs; use --resume to continue it (or preserve it and select a new run separately)")
if start is None:
    start = NOW()
    note(f"start {ISO(start)}")
    if a.arm_b_label:
        note(f"build {a.arm_b_label}")
    if a.arm_b_build:
        note(f"build-commit {a.arm_b_build}")        # machine-readable: a resume must run this same build
elif a.arm_b_build and (len(set(builds)) != 1 or builds[0] != a.arm_b_build):
    why = (f"this ledger was started on build {builds[0]} and arm B now runs {a.arm_b_build}" if len(set(builds)) == 1 else
           "this ledger has no single build record (it predates the build record, or holds two): start a new run instead")
    note(f"STOP resume refused: {why}; results from two builds are not one run")
    note(f"END: {sum(1 for x in L if x[4] == 'valid')} valid pairs of {a.n}; INCOMPLETE (descriptive only)")
    sys.exit(3)
done_ids = {x[1] for x in L}
valid = sum(1 for x in L if x[4] == "valid")
setup = sum(1 for x in L if x[4] == "setup-invalid")
queue = [i for i in lines(a.ids) if i not in done_ids]
repl_of = {}      # replacement id -> the id it replaces (written into the ledger note as "replaces <id>")
resolved = {x[7].split()[1] for x in L if len(x) > 7 and x[7].startswith("replaces ")}
pend = [x[1] for x in L if x[4] in ("holdout", "setup-invalid") and x[1] not in resolved]
stopped = False
for i, t in enumerate(pend):                 # --resume: a holdout/setup row whose replacement had not run yet keeps it (P2-2)
    rid = replacement_for(t, done_ids | set(repl_of) | set(queue))
    if rid is None:
        stopped = True                        # STOP noted: the loop dispatches nothing and the END line follows
        break
    repl_of[rid] = t
    queue.insert(i, rid)
spend = {"A": 0.0, "B": 0.0}
for x in L:
    for arm, r in rows_of(x[5], x[1]).items():
        spend[arm] += rowcost(r)
seq = len(L)
env = dict(os.environ, PATH=os.path.join(a.swevenv, "bin") + os.pathsep + os.environ["PATH"])
before = set(glob.glob(os.path.join(a.kit, "aob-swebench-*")))
print(f"1c driver: {valid} valid so far, {len(queue)} primary ids queued, window start {ISO(start)}", flush=True)

while valid < a.n:
    el = (NOW() - start).total_seconds()
    if el >= a.window_h * 3600 - a.cutoff_min * 60:
        note(f"STOP dispatch cutoff: elapsed {el/60:.0f} min >= {a.window_h*60 - a.cutoff_min:.0f} min"); break
    if a.cap_a - spend["A"] < a.margin or a.cap_b - spend["B"] < a.margin:
        note(f"STOP spend cutoff: estimated plain ${spend['A']:.2f}/{a.cap_a:.0f}, Agent OS ${spend['B']:.2f}/{a.cap_b:.0f} (margin ${a.margin:.0f})"); break
    if stopped:
        break
    if not queue:
        note("STOP: no id left to dispatch (primary exhausted and no replacement pending)"); break
    if a.arm_b_build:
        now_b = armb_commit()
        if now_b != a.arm_b_build:
            note(f"STOP build changed: arm B ran build {a.arm_b_build} at the start and now runs {now_b or 'no answer'}; results from two builds are not one run"); break
    task = queue.pop(0)
    role = "primary" if task in set(lines(a.ids)) else "replacement"
    nt = (f"replaces {repl_of[task]} " if task in repl_of else "")
    seq += 1
    t0 = ISO(NOW())
    pr = pull(task)
    if pr is None:
        break                                 # free disk under the floor: STOP noted in pull()
    if not pr:
        led([seq, task, strat.get(task, "?"), role, "setup-invalid", "-", t0, nt + "image pull failed twice"]); setup += 1
        done_ids.add(task)
        note(f"{task}: image pull failed twice -> setup-invalid ({setup})")
        status, rundir = "setup-invalid", None
    else:
        idf = os.path.join(os.path.dirname(a.ledger), f"pair-{seq:03d}-{task}.txt")
        open(idf, "w").write(task + "\n")
        cmd = ["python3", "agent-os-benchmark/mac_smoke/run_pair.py", "--swebench", a.verified, "--elig", a.elig, "--launcher", "ssh",
               "--api-key"] + (["--arm-b-main-turns", a.main_turns] if a.main_turns else []) + \
              ["--ids", idf, "--wall-cap-h", "1.5", "--limits-set", "--go"]
        print(f"== pair {seq}: {task} [{strat.get(task)}] window start {t0}; free disk {free_gib()} GiB", flush=True)
        krc = subprocess.run(cmd, cwd=a.kit, env=env).returncode
        rmi(task)
        new = sorted(set(glob.glob(os.path.join(a.kit, "aob-swebench-*"))) - before)
        before |= set(new)
        rundir = new[-1] if new else None
        if krc != 0 and not new:
            note(f"STOP: the kit REFUSED {task} (exit {krc}, no run directory): a script fault, not attrition; a person decides")
            led([seq, task, strat.get(task, "?"), role, "incomplete", "-", t0, nt + f"kit refused rc {krc}"]); break
        rows = rows_of(rundir, task) if rundir else {}
        r = S(f"$HOME/.local/bin/hero route list --all --details --json --since {t0}")
        if r.returncode != 0:
            note(f"STOP: could not read arm B's route rows for {task} (ssh {r.returncode}); holdout cannot be decided")
            led([seq, task, strat.get(task, "?"), role, "incomplete", rundir or "-", t0, nt + "route rows unreadable"]); break
        try:
            data = json.loads(r.stdout)["data"]
        except Exception:
            note(f"STOP: route rows unreadable for {task}"); led([seq, task, strat.get(task, "?"), role, "incomplete", rundir or "-", t0, nt + "route rows unparsed"]); break
        hold = any(("holdout_control" in s or "holdout keeps" in s) for s in
                   (" ".join(str(v) for k, v in x.items() if "reason" in k) for x in data))
        for arm in rows:
            spend[arm] += rowcost(rows[arm])
        oc = {arm: rows[arm].get("outcome") for arm in rows}
        calls = {arm: len(rows[arm].get("requests") or []) for arm in rows}
        postcall = any(oc[x] == "INVALID" and calls[x] > 0 for x in oc)
        if postcall:
            status = "incomplete"                 # r7 L61: any INVALID after a model call STOPS, holdout or not (v5)
        elif hold:
            status = "holdout"
        elif not rows or any(oc[x] == "INVALID" and calls[x] == 0 for x in oc):     # r7 + decided 2026-12-02 (no post-call INVALID here)
            status = "setup-invalid"
        elif set(rows) == {"A", "B"} and all(v in ("PASS", "FAIL") for v in oc.values()):
            status = "valid"
        else:
            status = "incomplete"
        after_b = armb_commit() if a.arm_b_build else None
        if a.arm_b_build and after_b != a.arm_b_build:   # checked again after the pair, before it counts (the final pair too)
            led([seq, task, strat.get(task, "?"), role, "incomplete", rundir or "-", t0, nt + f"build changed during the pair: {a.arm_b_build} -> {after_b or 'no answer'}; A={oc.get('A')} B={oc.get('B')}"])
            note(f"STOP build changed during pair {seq} ({task}): arm B ran build {a.arm_b_build} at the start and now runs {after_b or 'no answer'}; results from two builds are not one run"); break
        led([seq, task, strat.get(task, "?"), role, status, rundir or "-", t0, nt + f"A={oc.get('A')} B={oc.get('B')} calls A={calls.get('A')} B={calls.get('B')}"])
        done_ids.add(task)
        print(f"   -> {status} (A={oc.get('A')}, B={oc.get('B')}); spend est plain ${spend['A']:.2f}, Agent OS ${spend['B']:.2f}", flush=True)
        if status == "setup-invalid":
            setup += 1
        if status == "incomplete":
            note(f"STOP: {task} ended in a state the plan does not classify or with an arm INVALID after a model call ({oc}, calls {calls}); a person decides"); break
    if status == "valid":
        valid += 1
        continue
    if status == "setup-invalid" and setup > 3:
        note("STOP: a 4th setup failure (r5 §4): the run stops and is reported"); break
    if status in ("holdout", "setup-invalid"):
        rid = replacement_for(task, done_ids | set(queue))
        if rid is None:
            break
        repl_of[rid] = task
        queue.insert(0, rid)
        print(f"   replacement for {task}: {rid}", flush=True)

L, _, _, _ = state()
v = sum(1 for x in L if x[4] == "valid")
note(f"END: {v} valid pairs of {a.n}; " + ("COMPLETE" if v >= a.n else "INCOMPLETE (descriptive only)"))
sys.exit(0 if v >= a.n else 3)
