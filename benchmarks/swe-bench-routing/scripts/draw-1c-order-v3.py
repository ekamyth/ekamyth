#!/usr/bin/env python3
"""1c draw v3 (plan PLAN-run1c-r5-mlpm-20261201.md with the r6 amendment: N = 100). Content-free. Supersedes draw-1c-order-v2.py
(sha d2b363af...) once these bytes are approved; the seed, the order file and the old 40-id files are NOT touched.
  seed      writes SEED-1c.txt (refuses if it exists)
  order     writes ORDER-1c-strata.tsv: per stratum a seeded shuffle of the pool (refuses if it exists)
  next      prints the next id whose eligibility is still needed, or nothing when 100 + 20 reserves are decided
  ids       writes IDS-1c-100.txt, IDS-1c-RESERVES-20.txt and SUBSTITUTIONS-1c-100.txt (refuses if any exists)
  replace S [USED]   prints the replacement for stratum S (E|M|H): the next eligible task of S in order that is not in the
            primary 100 and not in the USED file (one id per line: every id already run, failed or replaced). That is the
            stratum's block 11-12 reserve first, then the next eligible task beyond block 12. If a task that decides it is not
            yet checked: prints "NEED-ELIGIBILITY <id>" and exits 3. If S has none left: falls back to the next eligible
            M task and prints "FALLBACK-M <id>" (quota change, to be printed in the report); refuses (exit 1) if M is exhausted too.
  status    prints, per stratum, eligible / ineligible / unavailable / undecided counts in order position
Pool = SWE-bench Verified minus the 23 ids of 1b (which include the 1b smoke id and its 2 gate reserves).
Strata from the dataset `difficulty`: E '<15 min fix', M '15 min - 1 hour', H '1-4 hours' + '>4 hours'.
Eligibility never changes the order. A task is ELIGIBLE (gold passes, empty fails), INELIGIBLE (graded, not eligible, or a
grading error) or UNAVAILABLE (image pull failed twice: a tsv row with NOPULL or PULLFAIL in column 2). INELIGIBLE and
UNAVAILABLE are both skipped in order and the next task of the SAME stratum takes the place; they are counted apart.
Primary 100 = blocks 1-10 (40 E, 50 M, 10 H); reserves = blocks 11-12 (8 E, 10 M, 2 H), each block in the fixed pattern below.
If a stratum has fewer eligible tasks than it needs, the shortfall is filled by the next eligible M tasks in order beyond
M's own quota; each such slot is written to SUBSTITUTIONS-1c.txt (slot, stratum, id) and the quota change is printed.
Env ONEC_DIR overrides the directory of the seed/order/eligibility/output files (tests only)."""
import json, os, random, secrets, sys

H = os.path.expanduser("~/aob-run")
D = os.environ.get("ONEC_DIR", H + "/swe/1c")
SEED, ORDER = D + "/SEED-1c.txt", D + "/ORDER-1c-strata.tsv"
IDS, RES, SUB, ELIG = D + "/IDS-1c-100.txt", D + "/IDS-1c-RESERVES-20.txt", D + "/SUBSTITUTIONS-1c-100.txt", D + "/elig-1c.tsv"
PATTERN = "EMEMHEMEMM"   # one block of 10: 4 E, 5 M, 1 H
NEED = {"E": 48, "M": 60, "H": 12}   # 12 blocks
STRAT = {"<15 min fix": "E", "15 min - 1 hour": "M", "1-4 hours": "H", ">4 hours": "H"}
UNAVAIL = ("NOPULL", "PULLFAIL")

def lines(p):
    return [l.strip() for l in open(p) if l.strip()]

def excluded():
    return set(lines(H + "/RUN-SMALL-1821-PARTB-IDS-23-20261130.txt"))

def known():   # id -> "yes" | "no" | "unavailable"; anything else is undecided
    # eligibility.json "ids" maps id -> "eligible" or the reason it is not: only the exact value "eligible" counts (review P1-1)
    k = {i: ("yes" if v == "eligible" else "no") for i, v in json.load(open(H + "/swe/eligibility.json"))["ids"].items()}
    k.update({i: "yes" for i in lines(H + "/swe/next21-eligible.txt")})
    for p in (H + "/swe/elig-rolling.tsv", ELIG):
        if os.path.exists(p):
            for l in lines(p):
                f = l.split("\t")
                if len(f) >= 4 and f[3] in ("yes", "no"):
                    k[f[0]] = "unavailable" if f[1] in UNAVAIL else f[3]
    return k

def strata():
    s = {"E": [], "M": [], "H": []}
    for l in lines(ORDER):
        st, i = l.split("\t")
        s[st].append(i)
    return s

def new(p):
    if os.path.exists(p):
        sys.exit(f"refusing: {p} exists")
    return open(p, "w")

def walk(st, k, order, need, skip=()):
    """eligible ids of stratum st in order position, up to `need`; returns (ids, first undecided id or None, exhausted)."""
    got = []
    for i in order[st]:
        if len(got) == need:
            return got, None, False
        if i in skip:
            continue
        if i not in k:
            return got, i, False
        if k[i] == "yes":
            got.append(i)
    return got, None, len(got) < need

def plan(k, order):
    """-> (picks per stratum, undecided id or None, shortfall slots). A short stratum's shortfall comes from M beyond M's quota."""
    pick, short = {}, {}
    for st in "EH":
        got, und, exh = walk(st, k, order, NEED[st])
        if und:
            return None, und, None
        pick[st] = got
        short[st] = NEED[st] - len(got)
    extra = sum(short.values())
    got, und, exh = walk("M", k, order, NEED["M"] + extra)
    if und:
        return None, und, None
    if exh:
        sys.exit(f"refusing: M has only {len(got)} eligible, needs {NEED['M'] + extra}")
    pick["M"], pick["M+"] = got[:NEED["M"]], got[NEED["M"]:]
    return pick, None, short

cmd = sys.argv[1] if len(sys.argv) > 1 else ""
os.makedirs(D, exist_ok=True)
if cmd == "seed":
    new(SEED).write(secrets.token_hex(16) + "\n")
elif cmd == "order":
    rng = random.Random(int(lines(SEED)[0], 16))
    ex, pool = excluded(), {"E": [], "M": [], "H": []}
    for l in open(H + "/swe/verified.jsonl"):
        r = json.loads(l)
        if r["instance_id"] not in ex:
            pool[STRAT[r["difficulty"]]].append(r["instance_id"])
    with new(ORDER) as f:
        for st in "EMH":
            ids = sorted(pool[st])
            rng.shuffle(ids)
            f.writelines(f"{st}\t{i}\n" for i in ids)
elif cmd in ("next", "ids"):
    pick, und, short = plan(known(), strata())
    if und:
        if cmd == "next":
            print(und)
            sys.exit(0)
        sys.exit(f"refusing: {und} is undecided")
    if cmd == "ids":
        extra = list(pick["M+"])
        slots = {}   # (stratum, index) -> (id, substituted-from)
        out, subs = [], []
        idx = {"E": 0, "M": 0, "H": 0}
        for n in range(12):
            for c in PATTERN:
                j = idx[c]; idx[c] += 1
                if c in "EH" and j >= len(pick[c]):
                    i = extra.pop(0)
                    subs.append(f"slot {len(out)+1}\t{c}->M\t{i}")
                else:
                    i = pick[c][j]
                out.append(i)
        for p in (IDS, RES, SUB):
            if os.path.exists(p):
                sys.exit(f"refusing: {p} exists")
        with new(IDS) as f:
            f.writelines(i + "\n" for i in out[:100])
        with new(RES) as f:
            f.writelines(i + "\n" for i in out[100:])
        with new(SUB) as f:
            f.writelines(s + "\n" for s in subs)
        if subs:
            print("SUBSTITUTIONS (quota changed):\n" + "\n".join(subs))
elif cmd == "replace":
    st = (sys.argv[2:3] or [""])[0]
    if st not in ("E", "M", "H"):
        sys.exit(__doc__)
    used = set(lines(sys.argv[3])) if len(sys.argv) > 3 else set()
    used |= set(lines(IDS))
    k, order = known(), strata()
    for s in (st, "M") if st != "M" else ("M",):
        got, und, exh = walk(s, k, order, 1, skip=used)
        if und:
            print(f"NEED-ELIGIBILITY {und}")
            sys.exit(3)
        if got:
            print(got[0] if s == st else f"FALLBACK-M {got[0]}")
            sys.exit(0)
    sys.exit("refusing: no eligible replacement left (stratum and M exhausted)")  # exit status 1; the report prints it
elif cmd == "status":
    k, order = known(), strata()
    for st in "EMH":
        c = {"yes": 0, "no": 0, "unavailable": 0, "undecided": 0}
        for i in order[st]:
            c[k.get(i, "undecided")] += 1
        print(st, f"of {len(order[st])} in order:", c)
else:
    sys.exit(__doc__)
