#!/usr/bin/env python3
"""1c read-out v5 (plan r5 with the r6 and r7 amendments: N = 100; supersedes run1c-readout-v4.py 02ff5ff0). Written 2026-12-02.
v5 (third independent read #8): a ledger with ANY STOP line gets NO CONFIRMATORY TEST (every STOP is final, r7 L63); it uses scan v5. Written BEFORE any 1c data. Content-free: ids, counts, model names, $.
usage: python3 -I run1c-readout.py <ledger.tsv> [--verified verified.jsonl] [--order ORDER-1c-strata.tsv] [--n 100]
The ledger (written by run1c-driver.py, one line per pair attempt):
  seq  task_id  stratum  role(primary|replacement)  status(valid|holdout|setup-invalid|incomplete)  run_dir  window_start  note
Only status=valid pairs enter the test (r5 §4). Product failures (FAIL, timeout, no patch) are valid pairs scored FAIL.
Prints: pairs and attrition; pass rate per arm; the discordant split and the one confirmatory test (exact two-sided McNemar,
alpha 0.05) ONLY if N (100) valid pairs; B-only fraction with exact Clopper-Pearson 95% CI; difference B-A with Newcombe paired
(method 10) 95% CI; the strata-weighted difference (pool weights E187/M246/H44); cost per task and per SOLVED task per arm
(the sum of the kit's per-request estimates, NOT reconciled with the Console bill); served-model mix per arm; Opus share (B main replies and
by phase); patch similarity (difflib ratio on added+removed lines, whitespace-stripped, per-arm mean/median). A run with fewer
than N (100) valid pairs is INCOMPLETE: descriptive only, no p-value. Also (2026-12-01): repo and difficulty mix of the valid
pairs vs all Verified, and the eligibility filter's excluded/unavailable tasks by repo (counts over the tasks decided so far);
no conclusion is printed.
r7: (N1) a check that the retained valid pair ids are distinct; a duplicate blocks the confirmatory test. (N4) zero discordant
pairs: no CI for the B-only share. (Contamination) the stream scan's own scan() (run1c-stream-scan-v5.py, pinned by the operator
script, imported here like the stream reader) is run on both arms' streams of every valid pair; a pair is FLAGGED when either arm
has NET-fetch, OUT or HID-strong (decided 2026-12-02; HID-weak and NET-pkg are counted, never flagging). The flagged pair ids and the flagged counts per arm are printed, and the primary McNemar / difference is
recomputed WITHOUT the flagged pairs. A claim needs both to agree in direction and in the p <= 0.05 decision (printed as one line)."""
import collections, csv, difflib, importlib.util, json, math, os, statistics, sys
from math import comb

POOL = {"E": 187, "M": 246, "H": 44}
U = {"A": "noaos", "B": "yesaos"}
HERE = os.path.dirname(os.path.abspath(__file__))


def binom_cdf(k, n, p):
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * binom_cdf(min(b, c), n, 0.5))


def cp_ci(k, n, conf=0.95):
    """exact Clopper-Pearson interval for k/n by bisection on the binomial tail."""
    if n == 0:
        return (float("nan"), float("nan"))
    a = (1 - conf) / 2
    def lo():
        if k == 0:
            return 0.0
        l, h = 0.0, 1.0
        for _ in range(80):
            m = (l + h) / 2
            (h, l) = (m, l) if 1 - binom_cdf(k - 1, n, m) >= a else (h, m)
        return (l + h) / 2
    def hi():
        if k == n:
            return 1.0
        l, h = 0.0, 1.0
        for _ in range(80):
            m = (l + h) / 2
            (h, l) = (h, m) if binom_cdf(k, n, m) >= a else (m, l)
        return (l + h) / 2
    return lo(), hi()


def wilson(x, n, z=1.959964):
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def newcombe_paired(a, b, c, d):
    """Newcombe (1998) method 10, paired difference p1-p2, 2x2: a both, b first only, c second only, d neither.
    Here first = arm B, second = arm A. Returns (diff, lo, hi)."""
    n = a + b + c + d
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n)
    l2, u2 = wilson(a + c, n)
    den = (a + b) * (c + d) * (a + c) * (b + d)
    phi = (a * d - b * c) / math.sqrt(den) if den > 0 else 0.0
    D = p1 - p2
    lo = D - math.sqrt(max(0.0, (p1 - l1) ** 2 + (u2 - p2) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2)))
    hi = D + math.sqrt(max(0.0, (u1 - p1) ** 2 + (p2 - l2) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2)))
    return D, lo, hi


def load_stream_reader():
    p = os.path.join(HERE, "partB-recheck-readout.py")
    spec = importlib.util.spec_from_file_location("pbr", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.read_stream


def load_scan():
    p = os.path.join(HERE, "run1c-stream-scan-v5.py")
    spec = importlib.util.spec_from_file_location("scan1c", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.scan


FLAGKINDS = ("NET-fetch", "OUT", "HID-strong")      # r7 + decided 2026-12-02: the kinds that flag a pair for the sensitivity


def flagged_pairs(pairs):
    """-> (flagged pair ids in ledger order, {arm: flagged session count}, {arm: other-kind counts}, sessions with no init event)."""
    scan = load_scan()
    ids, per, other, noinit = [], {"A": 0, "B": 0}, {"A": collections.Counter(), "B": collections.Counter()}, []
    for x, _ in pairs:
        hit = False
        for a in "AB":
            sp = os.path.join(x["dir"], x["task"], f"stream-{U[a]}.jsonl")
            if not os.path.exists(sp):
                continue
            cwd, flags, _bad = scan(sp)
            if cwd is None:
                noinit.append(f"{x['task']}:{a}")
            if any(flags.get(k) for k in FLAGKINDS):
                per[a] += 1; hit = True
            for k in flags:
                if k not in FLAGKINDS:
                    other[a][k] += 1
        if hit:
            ids.append(x["task"])
    return ids, per, other, noinit


def table(pairs):
    t = [0, 0, 0, 0]   # both pass, B-only, A-only, neither
    for _, rows in pairs:
        A, B = bool(rows["A"]["pass"]), bool(rows["B"]["pass"])
        t[0 if (A and B) else 1 if (B and not A) else 2 if (A and not B) else 3] += 1
    return t


def rowcost(r):
    """the session's estimated cost: the sum of its per-request costs (the kit's list_rate_cost_usd is None whenever output
    spans 2 served models, which is every moved Agent OS session). A kit estimate, not the Console bill."""
    q = [x.get("cost_usd") for x in (r or {}).get("requests") or [] if x.get("cost_usd") is not None]
    return sum(q) if q else ((r or {}).get("list_rate_cost_usd") or 0.0)


def mix_tables(pairs, meta, swe):
    """2026-12-01: descriptive only; no conclusion is printed. Repo and difficulty mix of the valid pairs vs the full 500, and
    the eligibility filter's excluded / unavailable tasks by repo over the tasks DECIDED so far."""
    pct = lambda x, n: f"{x} ({100*x/n:.1f}%)" if n else f"{x} (n/a)"
    allr = collections.Counter(m["repo"] for m in meta.values())
    vr = collections.Counter(meta[x["task"]]["repo"] for x, _ in pairs if x["task"] in meta)
    print(f"\nMIX TABLES (descriptive; the 1c valid pairs vs the full {len(meta)} Verified tasks)")
    print(f"repo mix, valid pairs (n={sum(vr.values())}) vs all {len(meta)}:")
    for r in sorted(allr, key=lambda k: -allr[k]):
        print(f"  {r:28s} valid {pct(vr.get(r, 0), sum(vr.values())):14s} all {pct(allr[r], len(meta))}")
    ad = collections.Counter(m["difficulty"] for m in meta.values())
    vd = collections.Counter(meta[x["task"]]["difficulty"] for x, _ in pairs if x["task"] in meta)
    print("difficulty mix (dataset field), valid pairs vs all:")
    for d in sorted(ad, key=lambda k: -ad[k]):
        print(f"  {d:20s} valid {pct(vd.get(d, 0), sum(vd.values())):14s} all {pct(ad[d], len(meta))}")
    # eligibility: the same records the draw tool reads (draw-1c-order-v2.py known())
    lines = lambda p: [l.strip() for l in open(p) if l.strip()] if os.path.exists(p) else []
    # eligibility.json "ids" is id -> "eligible" or the reason it is not: only the exact value "eligible" counts (review P1-1)
    ej = json.load(open(swe + "/eligibility.json")).get("ids", {}) if os.path.exists(swe + "/eligibility.json") else {}
    st = {i: ("yes" if v == "eligible" else "no") for i, v in ej.items()}
    st.update({i: "yes" for i in lines(swe + "/next21-eligible.txt")})
    for p in (swe + "/elig-rolling.tsv", swe + "/1c/elig-1c.tsv"):
        for l in lines(p):
            f = l.split("\t")
            if len(f) >= 4 and f[3] in ("yes", "no"):
                st[f[0]] = "unavailable" if f[1] in ("NOPULL", "PULLFAIL") else f[3]
    dec = {i: v for i, v in st.items() if i in meta}
    print(f"eligibility filter, FROM THE TASKS CHECKED SO FAR ({len(dec)} decided of {len(meta)}), NOT THE WHOLE SET: "
          f"eligible {sum(v == 'yes' for v in dec.values())}, ineligible {sum(v == 'no' for v in dec.values())}, "
          f"unavailable (image) {sum(v == 'unavailable' for v in dec.values())}")
    by = collections.defaultdict(collections.Counter)
    for i, v in dec.items():
        by[meta[i]["repo"]][v] += 1
    for r in sorted(by, key=lambda k: -sum(by[k].values())):
        c = by[r]
        print(f"  {r:28s} decided {sum(c.values()):3d}: eligible {c['yes']}, ineligible {c['no']}, unavailable {c['unavailable']}")


def added_removed(patch):
    out = []
    for l in (patch or "").splitlines():
        if (l.startswith("+") and not l.startswith("+++")) or (l.startswith("-") and not l.startswith("---")):
            out.append(l[0] + "".join(l[1:].split()))
    return out


def main(ledger, verified, order, N=100):
    L = [dict(zip(("seq", "task", "stratum", "role", "status", "dir", "t0", "note"), l.rstrip("\n").split("\t")))
         for l in open(ledger) if l.strip() and not l.startswith("#")]
    stops = [l[2:].strip() for l in open(ledger) if l.startswith("# STOP")]      # v5 (#8)
    gold, meta = {}, {}
    if os.path.exists(verified):
        for l in open(verified):
            r = json.loads(l)
            gold[r["instance_id"]] = r.get("patch", "")
            meta[r["instance_id"]] = {"repo": r.get("repo", "?"), "difficulty": r.get("difficulty", "?")}
    swe = os.path.dirname(os.path.dirname(order))     # .../swe/1c/ORDER... -> .../swe
    read_stream = load_stream_reader()
    builds = [l[2:].strip() for l in open(ledger) if l.startswith("# build ")]
    print("arm B " + ("; ".join(builds) if builds else "build: not recorded in this ledger (our published runs name it in their README)"))
    cnt = collections.Counter(x["status"] for x in L)
    print(f"ledger lines {len(L)}: " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())))
    prim = [x for x in L if x["role"] == "primary"]
    pv = sum(1 for x in prim if x["status"] == "valid")
    print(f"retained: {pv} of the original {N} primary ids are valid pairs; replaced or not run: "
          + (", ".join(f"{x['task']}[{x['stratum']}] ({x['status']})" for x in prim if x["status"] != "valid") or "none"))
    rep = [x for x in L if x["role"] == "replacement"]
    print(f"replacements {len(rep)}: " + (", ".join(f"{x['task']}[{x['stratum']}]" for x in rep) or "none"))
    for st in ("holdout", "setup-invalid", "incomplete"):
        print(f"  {st}: " + (", ".join(f"{x['task']}[{x['stratum']}]" for x in L if x["status"] == st) or "none"))
    pairs, spend = [], {"A": 0.0, "B": 0.0}
    for x in L:
        rows = {}
        rp = os.path.join(x["dir"], "results.jsonl")
        if os.path.exists(rp):
            for l in open(rp):
                r = json.loads(l)
                if r["task_id"] == x["task"]:
                    rows[r["arm"]] = r
        for a in "AB":
            spend[a] += rowcost(rows.get(a))     # every attempt, incl. holdout/setup
        if x["status"] == "valid" and set(rows) == {"A", "B"}:
            pairs.append((x, rows))
    n = len(pairs)
    print(f"valid pairs {n}/{N}; estimated spend over ALL attempts (kit estimate, not the bill): plain ${spend['A']:.2f}, Agent OS ${spend['B']:.2f}")
    vid = [x["task"] for x, _ in pairs]
    dup = sorted(i for i, c in collections.Counter(vid).items() if c > 1)
    print(f"distinct-ids check (r7 N1): {len(set(vid))} distinct of {len(vid)} valid pairs: " + ("PASS" if not dup else f"FAIL, repeated {dup}"))
    if n == 0:
        print("no valid pairs"); mix_tables(pairs, meta, swe); return
    a_ = b_ = c_ = d_ = 0   # both pass, B-only, A-only, neither  (a,b,c,d in Newcombe's orientation: first=B)
    bys = collections.defaultdict(lambda: [0, 0, 0, 0])
    pa = pb = 0
    for x, rows in pairs:
        A, B = bool(rows["A"]["pass"]), bool(rows["B"]["pass"])
        pa += A; pb += B
        i = 0 if (A and B) else 1 if (B and not A) else 2 if (A and not B) else 3
        (a_, b_, c_, d_) = tuple(v + (j == i) for j, v in enumerate((a_, b_, c_, d_)))
        bys[x["stratum"]][i] += 1
    print(f"pass: plain {pa}/{n} = {100*pa/n:.1f}% | Agent OS {pb}/{n} = {100*pb/n:.1f}%")
    print(f"discordant: B-only {b_}, A-only {c_}; both pass {a_}, neither {d_}")
    D, lo, hi = newcombe_paired(a_, b_, c_, d_)
    print(f"difference B - A (unweighted) = {100*D:+.1f} points, Newcombe paired 95% [{100*lo:+.1f}, {100*hi:+.1f}]"
          + ("   (no discordant pairs)" if b_ + c_ == 0 else ""))
    k, m = b_, b_ + c_
    if m:
        l, h = cp_ci(k, m)
        print(f"B-only share of discordant pairs {k}/{m} = {k/m:.2f}, Clopper-Pearson 95% [{l:.2f}, {h:.2f}]")
    else:
        print("B-only share of discordant pairs: no discordant pairs")
    fids, fper, fother, noinit = flagged_pairs(pairs)
    print(f"contamination (r7; scan kinds {'/'.join(FLAGKINDS)} in either arm): {len(fids)} flagged pair(s) of {n}; flagged sessions "
          f"plain {fper['A']}, Agent OS {fper['B']}; ids: " + (", ".join(fids) or "none"))
    print(f"  other scan kinds (not flagging, counted): plain {dict(fother['A']) or 'none'}, Agent OS {dict(fother['B']) or 'none'}"
          + (f"; sessions with no init event (workspace unknown, OUT not decidable): {noinit}" if noinit else ""))
    if n >= N and stops:
        print(f"NO CONFIRMATORY TEST: the ledger has {len(stops)} STOP line(s) (first: {stops[0]}); every STOP is final (r7 L63, v5).")
    elif n >= N and dup:
        print(f"NO CONFIRMATORY TEST: the distinct-ids check FAILED ({dup}); a person decides (r7 N1).")
    elif n >= N:
        p1 = mcnemar_exact(b_, c_)
        print(f"CONFIRMATORY TEST (one, r5 §2): exact two-sided McNemar p = {p1:.4f} (alpha 0.05) on {n} valid pairs")
        keep = [(x, r) for x, r in pairs if x["task"] not in set(fids)]
        ka, kb, kc, kd = table(keep)
        p2 = mcnemar_exact(kb, kc)
        if keep:
            D2, lo2, hi2 = newcombe_paired(ka, kb, kc, kd)
            print(f"SENSITIVITY (r7), without the {len(fids)} flagged pair(s): {len(keep)} pairs, B-only {kb}, A-only {kc}; "
                  f"difference B - A = {100*D2:+.1f} points, Newcombe paired 95% [{100*lo2:+.1f}, {100*hi2:+.1f}]; exact McNemar p = {p2:.4f}")
        sgn = lambda v: (v > 0) - (v < 0)
        agree = bool(keep) and sgn(b_ - c_) == sgn(kb - kc) and (p1 <= 0.05) == (p2 <= 0.05)
        print("claim condition (r7): primary and sensitivity agree in direction and in the p <= 0.05 decision: "
              + ("YES" if agree else "NO (no claim is made)"))
    else:
        print(f"INCOMPLETE ({n} < {N} valid pairs): descriptive only. NO p-value is reported and no claim is made (r5 §8).")
    w, tot = 0.0, 0
    for st, (a, b, c, d) in sorted(bys.items()):
        ns = a + b + c + d
        print(f"  stratum {st}: {ns} pairs, B-only {b}, A-only {c}, diff {100*(b-c)/ns:+.1f} points")
        w += POOL[st] * (b - c) / ns; tot += POOL[st]
    missing = [s for s in POOL if s not in bys]
    print(f"strata-weighted difference (pool weights over strata present{', missing ' + str(missing) if missing else ''}): {100*w/tot:+.1f} points")
    cost = {a: sum(rowcost(r[a]) for _, r in pairs) for a in "AB"}
    noted = sum(1 for _, r in pairs for a in "AB" if r[a].get("cost_note"))
    solved = {"A": pa, "B": pb}
    print("cost (sum of the kit's per-request estimates, NOT reconciled with the Console bill; valid pairs only): "
          f"plain ${cost['A']:.2f} (${cost['A']/n:.3f}/task, " + (f"${cost['A']/pa:.2f}/solved" if pa else "no solved task") + ") | "
          f"Agent OS ${cost['B']:.2f} (${cost['B']/n:.3f}/task, " + (f"${cost['B']/pb:.2f}/solved" if pb else "no solved task") + ")")
    print(f"  (cost = sum of the per-request estimates; {noted} session(s) carry a kit cost note, e.g. output not attributable across served models)")
    mix = {a: collections.Counter() for a in "AB"}
    kinds = {a: collections.Counter() for a in "AB"}
    for _, rows in pairs:
        for a in "AB":
            for q in rows[a].get("requests") or []:
                mix[a][(q.get("call_kind"), q.get("served_model"))] += 1
    for a in "AB":
        print(f"served-model mix {('plain', 'Agent OS')[a == 'B']} (call kind, model: calls): "
              + ", ".join(f"{k[0]}/{k[1]} {v}" for k, v in sorted(mix[a].items(), key=str)))
    mo = ma = 0
    ph = collections.defaultdict(lambda: [0, 0])
    for x, _ in pairs:
        s = os.path.join(x["dir"], x["task"], "stream-yesaos.jsonl")
        if not os.path.exists(s):
            continue
        mains = read_stream(s)[0]
        for model, p in mains:
            ma += 1; mo += "opus" in str(model).lower()
            ph[p][0] += 1; ph[p][1] += "opus" in str(model).lower()
    print(f"Opus share, Agent OS main replies (unit: API replies, de-duplicated by message id; NOT assistant events, which are more): {mo}/{ma}" + (f" = {100*mo/ma:.1f}%" if ma else "") + " | by phase: "
          + ", ".join(f"{p} {v[1]}/{v[0]}" for p, v in sorted(ph.items())))
    sim = {"A": [], "B": []}
    for x, rows in pairs:
        g = added_removed(gold.get(x["task"]))
        for a in "AB":
            pp = os.path.join(x["dir"], x["task"], f"prediction-{U[a]}.diff")
            if g and os.path.exists(pp):
                sim[a].append(difflib.SequenceMatcher(None, added_removed(open(pp, errors="replace").read()), g).ratio())
    for a in "AB":
        if sim[a]:
            print(f"patch similarity vs official fix, {('plain', 'Agent OS')[a == 'B']}: mean {statistics.mean(sim[a]):.3f}, "
                  f"median {statistics.median(sim[a]):.3f} over {len(sim[a])} patches (description only; not recall)")
    to = [(x["task"], a) for x, rows in pairs for a in "AB" if rows[a].get("timeout")]
    print(f"sessions that timed out (scored FAIL): {len(to)} {to}")
    mix_tables(pairs, meta, swe)
    print("The full stream scan listing (every flagged session and kind) is run1c-stream-scan-v5.py, run after this read-out; its totals go in the report.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    v = a[a.index("--verified") + 1] if "--verified" in a else os.path.expanduser("~/aob-run/swe/verified.jsonl")
    o = a[a.index("--order") + 1] if "--order" in a else os.path.expanduser("~/aob-run/swe/1c/ORDER-1c-strata.tsv")
    nn = int(a[a.index("--n") + 1]) if "--n" in a else 100
    main(a[0], v, o, nn)
