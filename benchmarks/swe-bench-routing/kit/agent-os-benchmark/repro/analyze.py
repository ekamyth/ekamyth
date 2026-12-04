#!/usr/bin/env python3
"""The A/B run's analysis, EXACTLY per the claim rule v0 with AMENDMENTS 1-5 (sha256 7836837a…).
Pure stdlib.

    python3 analyze.py <results.jsonl> --claim-rule-sha <sha> [--shuffle-sha <sha>]

Reads <results.jsonl> (one row per (task, arm), written by mac_smoke/run_pair.py), the run.json beside it (the seed
and the task order) and rates.json (beside this file). Prints a plain report and writes analysis.json beside the
results file. Exit 2 = refused, nothing written.

- AMENDMENT 5: the starting model is the run's SETTING (run_pair.py --starting-model, default claude-fable-5-2),
  READ from run.json `starting_model`, never a constant here. No recorded starting_model, or a row whose
  `starting_model` differs from it, withholds the claims (INCOMPLETE).
- AMENDMENT 4: "same model" = the same STARTING model (AMENDMENT 5: the recorded one); arm B runs as shipped, no pin. Every request of both arms is recorded with its `call_kind`
  and its SERVED model (what answered, not what was requested) and is priced at that served model's row (an unpriced or unknown served model: that request's cost, so the row's, is UNKNOWN
  -> AMENDMENT 3). The report prints, per arm x call kind x served model, the requests and their cost, and the share
  of B's requests served by a model other than the starting model; the same table is in analysis.json.
- AMENDMENT 3: ANY arm, finished or killed, with no usable usage (a null or missing token count) -> cost UNKNOWN. A
  killed arm (`timeout` or `turn_capped`, both a FAIL) whose served model or cache-write TTL is AMBIGUOUS -> cost
  UNKNOWN, never priced at a dearest bound (that would push R one way depending on which arm it hit).
- AMENDMENT 2: a killed arm is priced from its streamed usage (`tokens`) at the same list rows; no streamed usage (or
  no rate row) -> UNKNOWN. A task with either arm UNKNOWN is excluded from R only (it stays in D), counted per arm;
  > 10% of paired tasks excluded -> R "not estimable". b = c = 0 -> `ci_degenerate`, the CI printed flagged, NO
  quality claim: "no difference shown".
- AMENDMENT 1: the pack is PACK.json sha256 3a148b86…; the 3 ids that fail packcheck are READ from the pack record
  (pack/packcheck-failures.json; refused unless exactly 3), excluded before the run and listed with the reason; the
  run set is the other 84, sorted by id, then shuffled once with seed 20261122.
- Pairing: a task counts only if BOTH arms reached a terminal result (`pass` true/false; a timeout is a fail). Any other
  row (INVALID, not-run: `pass` null) carries only identity fields; its task is reported and excluded.
- D = B - A pass rate, 95% CI by Newcombe's paired score method 10 (Newcombe 1998, Stat Med 17:2635); exact McNemar.
- R = VOD_B / VOD_A (VOD = passes / total list-rate cost), paired bootstrap over tasks, 10,000 resamples, seed
  20261122, percentile interval; > 2.5% undefined resamples -> "not estimable".
- FLAGGED (PREREGISTRATION of SWE-bench Run 1): > 10% of the tasks STARTED in an arm (its rows that are not `not-run`)
  have outcome INVALID, in EITHER arm -> verdict FLAGGED: numbers only, no claim, whatever else the rows say.
- Verdict: < 20 paired -> PILOT; else, unless the rows are the rule's run (its pack, and run.json's order is the run
  set in the seeded shuffle), INCOMPLETE; else CLAIM. Only CLAIM prints claim lines.
- Cost: each row's `list_rate_cost_usd` is RE-COMPUTED from its `tokens` x rates.json and FLAGGED when it differs by
  > $0.0001. VOD uses the row's own `list_rate_cost_usd` (priced per request by the run); the recompute is the check.
  A killed arm's null cost is priced from its tokens (`row_cost`), only when nothing about it is ambiguous.
"""
import argparse
import hashlib
import json
import math
import random
import re
import statistics
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

CLAIM_RULE_SHA = "7836837abdbf4a467dfea89d2629e553c4a1efe3b309185fa817fc11513cc8fa"   # v0 + AMENDMENTS 1-5
CALL_KINDS = ("main", "sub-agent", "compaction", "background", "unknown")
PACK_SHA = "3a148b861a2a3263bb6698d836bb90238fd8d89bb3e6404eab783307593aa1b1"
RUN_SET = 84
PACKCHECK_RECORD = Path(__file__).resolve().parent / "pack" / "packcheck-failures.json"
EXCLUDED_COUNT = 3


def pre_run_excluded(path=None):
    """AMENDMENT 1's pre-run exclusion, READ from the pack record (the ids whose reference solution fails packcheck's
    oracle check): -> {id: reason}. Refuses unless the record holds exactly EXCLUDED_COUNT (3) ids."""
    path = Path(path or PACKCHECK_RECORD)
    try:
        ex = json.loads(path.read_text()).get("excluded")
    except (OSError, ValueError, AttributeError) as e:
        raise Refused(f"the pack record {path} cannot be read ({e})")
    if not (isinstance(ex, dict) and len(ex) == EXCLUDED_COUNT and all(isinstance(k, str) and isinstance(v, str)
                                                                       for k, v in ex.items())):
        raise Refused(f"the pack record {path} must list exactly {EXCLUDED_COUNT} excluded ids with a reason each "
                      f"(AMENDMENT 1); it lists {len(ex) if isinstance(ex, dict) else 'none'}")
    return ex

SEED, RESAMPLES, MIN_PAIRED, MARGIN, UNDEFINED_MAX = 20261122, 10_000, 20, -0.05, 0.025
R_EXCLUDED_MAX_PCT = 10        # AMENDMENT 2: more than 10% of paired tasks excluded from R -> R "not estimable"
Z = statistics.NormalDist().inv_cdf(0.975)
TOL = Decimal("0.0001")
US_GEO = Decimal("1.1")         # the run prices an inference_geo "us" response x1.1; a row does not record its geo
COST_LABEL = "list-rate estimate; run on subscription, not billed"
NO_DIFFERENCE = "no difference shown at this sample size"
IDENTITY = ("run_id", "task_id", "pack_sha", "arm", "user", "pass")
FIELDS = IDENTITY + ("met", "total", "junit_path", "wall_s", "timeout", "rate_limit_wait_s", "rate_limit_429s",
                     "tokens", "served_models", "requests", "list_rate_cost_usd", "cost_basis")
TOKENS = ("input", "output", "cache_read", "cache_write")
HERE = Path(__file__).resolve().parent


class Refused(Exception):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load(path):
    """-> the rows, in file order. Refuses a bad line, a missing field, a duplicate (task, arm), a mixed pack_sha or
    run_id. A terminal row (`pass` a bool) must carry every field; any other row only the identity fields."""
    rows, seen = [], set()
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError as e:
            raise Refused(f"line {i}: not JSON ({e.msg})")
        if not isinstance(r, dict):
            raise Refused(f"line {i}: not a JSON object")
        if "junit_path" not in r and "junit" in r:      # run_pair.py v1 writes the field as `junit`
            r["junit_path"] = r["junit"]
        if "pass" in r and not isinstance(r["pass"], (bool, type(None))):
            raise Refused(f"line {i}: pass must be true, false or null")
        terminal = isinstance(r.get("pass"), bool)
        missing = [f for f in (FIELDS if terminal else IDENTITY) if f not in r]
        if missing:
            raise Refused(f"line {i}: missing field(s): {', '.join(missing)}")
        if r["arm"] not in ("A", "B"):
            raise Refused(f"line {i}: arm {r['arm']!r} is not A or B")
        key = (r["task_id"], r["arm"])
        if key in seen:
            raise Refused(f"line {i}: duplicate (task, arm) {key[0]} {key[1]}")
        seen.add(key)
        if terminal:
            t = r["tokens"]
            if not (t is None or isinstance(t, dict) and all(
                    t.get(k) is None or isinstance(t[k], int) and not isinstance(t[k], bool) and t[k] >= 0
                    for k in TOKENS + ("cache_write_5m",))):
                raise Refused(f"line {i}: each token count must be a non-negative integer, or null (no usable usage)")
            if r.get("usage_ambiguous") is not None and not isinstance(r["usage_ambiguous"], str):
                raise Refused(f"line {i}: usage_ambiguous must be a reason string or null")
            if not (isinstance(r["served_models"], list) and all(isinstance(m, str) for m in r["served_models"])):
                raise Refused(f"line {i}: served_models must be a list of strings")
            reqs = r["requests"]
            if not (isinstance(reqs, list) and all(
                    isinstance(q, dict) and q.get("call_kind") in CALL_KINDS and isinstance(q.get("served_model"), str)
                    and q["served_model"] and (q.get("cost_usd") is None or _num(q["cost_usd"])) for q in reqs)):
                raise Refused(f"line {i}: requests must be a list of {{call_kind in {', '.join(CALL_KINDS)}, "
                              "served_model (a string, `unknown` when not determined), cost_usd (number or null)}")
            if not isinstance(r["timeout"], bool) or not all(_num(r[f]) for f in (
                    "wall_s", "rate_limit_wait_s", "rate_limit_429s")):
                raise Refused(f"line {i}: timeout must be a bool, wall_s and the rate-limit fields numbers")
            if r["list_rate_cost_usd"] is not None and not _num(r["list_rate_cost_usd"]):
                raise Refused(f"line {i}: list_rate_cost_usd must be a number or null")
            if r.get("turn_capped") not in (None, True, False):
                raise Refused(f"line {i}: turn_capped must be a bool")
            if killed(r) and r["pass"]:
                raise Refused(f"line {i}: pass is true on a killed arm (a timeout or turn cap is a fail)")
        rows.append(r)
    if not rows:
        raise Refused("no rows")
    for f in ("pack_sha", "run_id"):
        vals = sorted({str(r[f]) for r in rows})
        if len(vals) > 1:
            raise Refused(f"mixed {f}: {', '.join(vals)}")
    return rows


def killed(row):
    """AMENDMENT 3: a timed-out or turn-capped arm (the run's row says so with `timeout` or `turn_capped`)."""
    return bool(row.get("timeout") or row.get("turn_capped"))


def usable(row):
    """AMENDMENT 3: the row carries a usable usage: every token count present and a non-negative integer."""
    t = row.get("tokens")
    return isinstance(t, dict) and all(isinstance(t.get(k), int) and not isinstance(t.get(k), bool) for k in TOKENS)


def killed_cost(row, rates):
    """-> (USD float or None, basis) for a killed arm, priced exactly from its streamed usage at the list rows, or
    UNKNOWN when anything about the usage is ambiguous (AMENDMENT 3): no streamed usage; the run flagged it
    (`usage_ambiguous`); more than one served model (the tokens are not split per model); Haiku 5.5 (its row depends
    on each request's prompt size, which the row does not carry); cache writes with no 5m/1h split
    (`tokens.cache_write_5m`); no rate row. Never a bound: a dearest-bound price would push R one way, by whichever
    arm it hit."""
    t = row["tokens"]
    if not sum(t[k] for k in TOKENS):
        return None, "killed arm, no streamed usage"
    if row.get("usage_ambiguous"):
        return None, f"killed arm, usage ambiguous: {row['usage_ambiguous']}"
    models = sorted({canonical(m) for m in row["served_models"]})
    if len(models) != 1:
        return None, f"killed arm, served model ambiguous: {', '.join(models) or 'none in the row'}"
    if models[0] not in rates:
        return None, f"killed arm, {models[0]}: no rate row in rates.json"
    if models[0] == "claude-haiku-5-5":
        return None, "killed arm, Haiku 5.5: its price row depends on each request's prompt size, not in the row"
    w5 = t.get("cache_write_5m")
    if t["cache_write"] and not (isinstance(w5, int) and not isinstance(w5, bool) and 0 <= w5 <= t["cache_write"]):
        return None, "killed arm, cache-write TTL ambiguous: no 5m/1h split in the row"
    q = rates[models[0]]
    w5 = w5 or 0
    cost = (t["input"] * q[0] + w5 * q[1] + (t["cache_write"] - w5) * q[2] + t["cache_read"] * q[3]
            + t["output"] * q[4]) / Decimal(1_000_000)
    return float(cost), "streamed usage"


def row_cost(row, rates):
    """-> (cost USD float or None = UNKNOWN, basis). ANY arm with no usable usage is UNKNOWN (AMENDMENT 3), whatever
    cost it reports. Otherwise the row's own `list_rate_cost_usd` when it has one; a killed arm has none (no result
    event), so it is priced from its streamed usage by `killed_cost`."""
    if not usable(row):
        return None, "no usable usage: a token count is null or missing"
    if row["list_rate_cost_usd"] is not None:
        return float(row["list_rate_cost_usd"]), "run"
    if not killed(row):
        return None, "no list_rate_cost_usd"
    return killed_cost(row, rates)


def pair(rows):
    """-> (paired [(task_id, A row, B row)], excluded [{task_id, A, B}]) in first-seen task order."""
    by = {}
    for r in rows:
        by.setdefault(r["task_id"], {})[r["arm"]] = r

    def state(r):
        if r is None:
            return "absent"
        if isinstance(r["pass"], bool):
            return "pass" if r["pass"] else ("fail (timeout)" if r["timeout"] else
                                             "fail (turn cap)" if r.get("turn_capped") else "fail")
        return str(r.get("outcome") or "not terminal")

    paired, excluded = [], []
    for tid, arms in by.items():
        a, b = arms.get("A"), arms.get("B")
        if a is not None and b is not None and isinstance(a["pass"], bool) and isinstance(b["pass"], bool):
            paired.append((tid, a, b))
        else:
            excluded.append({"task_id": tid, "A": state(a), "B": state(b)})
    return paired, excluded


def order_record(results, shuffle_sha=None, excluded=()):
    """-> (order or None, its sha256 over "".join(id + "\\n") or None, gaps, starting model or None): the run.json beside
    the results, checked against AMENDMENT 1 (seed 20261122; the 84-id run set, sorted by id, then shuffled once) and
    AMENDMENT 5 (a recorded starting_model, whatever its value). A gap withholds the claims.
    Refuses an unreadable run.json, or a --shuffle-sha that is not the recorded order's."""
    p = Path(results).parent / "run.json"
    if not p.exists():
        return None, None, ["the task order is not recorded (no run.json beside the results)"], None
    try:
        run = json.loads(p.read_text())
    except json.JSONDecodeError as e:
        raise Refused(f"run.json: not JSON ({e.msg})")
    order = run.get("order") if isinstance(run, dict) else None
    if not (isinstance(order, list) and order and all(isinstance(t, str) for t in order)):
        return None, None, ["the task order is not recorded (run.json has no order)"], None
    sha = hashlib.sha256("".join(t + "\n" for t in order).encode()).hexdigest()
    if shuffle_sha is not None and shuffle_sha != sha:
        raise Refused(f"--shuffle-sha {shuffle_sha} is not the sha256 of run.json's order ({sha})")
    gaps, start = [], run.get("starting_model")
    if not (isinstance(start, str) and start):
        gaps.append(f"run.json records no starting_model (got {start!r}; AMENDMENT 5)")
        start = None
    if run.get("seed") != SEED:
        gaps.append(f"run.json seed {run.get('seed')!r} is not {SEED}")
    want = sorted(set(order))
    random.Random(SEED).shuffle(want)
    if order != want:
        gaps.append(f"the order is not its ids sorted, then shuffled with seed {SEED}")
    if len(set(order)) != RUN_SET:
        gaps.append(f"the order has {len(set(order))} distinct ids, not the run set's {RUN_SET}")
    bad = sorted(set(order) & set(excluded))
    if bad:
        gaps.append(f"the order holds pre-run-excluded id(s) {', '.join(bad)}")
    return order, sha, gaps, start


# ---- cost recompute -------------------------------------------------------------------------------------------

def load_rates(path=HERE / "rates.json"):
    doc = json.loads(Path(path).read_text())
    return {m: tuple(Decimal(x) for x in q) for m, q in doc["rows"].items()}


def canonical(model):
    return re.sub(r"-\d{8}$", "", model)


def recompute(row, rates):
    """-> (lo, hi, notes): the row's list-rate cost from its own tokens, Decimal $, at standard speed and global geo.
    A row's tokens are summed over its requests and models, so where the row cannot say which served model or which
    cache-write TTL a token went to, each token class is bounded on its own, at its cheapest and its dearest rate over
    those choices (lo == hi otherwise). (None, None, notes) when a model has no rate row."""
    models = sorted({canonical(m) for m in row["served_models"]})
    if not models:
        return None, None, ["no served model in the row"]
    t, notes, quotes = row["tokens"], [], []
    for m in models:
        if m not in rates:
            return None, None, [f"{m}: no rate row in rates.json"]
        if m == "claude-haiku-5-5":
            notes.append("Haiku 5.5 priced at its up-to-100k (standard) row: the row has no per-request tokens")
        quotes.append(rates[m])
    if len(models) > 1:
        notes.append(f"{len(models)} served models, tokens not split per model: bounded per token class over them")
    if t["cache_write"]:
        notes.append("cache writes not split 5m/1h in the row: bounded over both")

    def bound(pick):
        return (t["input"] * pick(q[0] for q in quotes) + t["cache_write"] * pick(q[w] for q in quotes for w in (1, 2))
                + t["cache_read"] * pick(q[3] for q in quotes) + t["output"] * pick(q[4] for q in quotes)) \
            / Decimal(1_000_000)
    return bound(min), bound(max), notes


def cost_check(rows, rates):
    """-> one entry per terminal row: status ok / ok-if-us-geo (above the recompute, within its x1.1: only an
    inference_geo "us" response explains it, and the row does not record its geo) / MISMATCH (outside both by
    > $0.0001) / unverifiable (no recompute or no reported cost)."""
    out = []
    for r in rows:
        if not isinstance(r["pass"], bool):
            continue
        lo, hi, notes = recompute(r, rates) if usable(r) else (None, None, ["no usable usage in the row"])
        rep = r["list_rate_cost_usd"]
        if lo is None or rep is None:
            status = "unverifiable"
            if rep is None:
                notes = notes + ["no list_rate_cost_usd in the row"]
        else:
            d = Decimal(str(rep))
            status = ("ok" if lo - TOL <= d <= hi + TOL else "ok-if-us-geo" if hi < d <= hi * US_GEO + TOL
                      else "MISMATCH")
        out.append({"task_id": r["task_id"], "arm": r["arm"], "reported": rep, "status": status,
                    "recomputed": None if lo is None else [float(lo), float(hi)], "notes": notes})
    return out


# ---- statistics -----------------------------------------------------------------------------------------------

def wilson(x, n):
    """Wilson score 95% interval for x/n."""
    p = x / n
    c = Z * math.sqrt(Z * Z + 4 * x * (1 - p))
    return (2 * x + Z * Z - c) / (2 * (n + Z * Z)), (2 * x + Z * Z + c) / (2 * (n + Z * Z))


def newcombe10(a, b, c, d):
    """Newcombe (1998) method 10: 95% CI for p1 - p2, p1 = (a+b)/n, p2 = (a+c)/n, from the paired table
    (a both +, b first only, c second only, d neither). phi = (ad - bc)/sqrt(efgh), 0 when a margin is empty."""
    n = a + b + c + d
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n)
    l2, u2 = wilson(a + c, n)
    den = (a + b) * (c + d) * (a + c) * (b + d)
    phi = (a * d - b * c) / math.sqrt(den) if den else 0.0
    dl = math.sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    du = math.sqrt(max(0.0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return p1 - p2 - dl, p1 - p2 + du


def mcnemar_exact(b, c):
    """Exact two-sided McNemar p: 2 x P(X <= min(b, c)), X ~ Binomial(b + c, 1/2), capped at 1."""
    n = b + c
    if n == 0:
        return 1.0
    tail = Fraction(sum(math.comb(n, i) for i in range(min(b, c) + 1)), 2 ** n)
    return float(min(Fraction(1), 2 * tail))


def percentile(xs, q):
    """Linear interpolation between order statistics (Hyndman-Fan type 7) of the sorted list xs."""
    h = (len(xs) - 1) * q
    i = math.floor(h)
    return xs[i] if i + 1 >= len(xs) else xs[i] + (h - i) * (xs[i + 1] - xs[i])


def vod_ratio(pa, ca, pb, cb):
    """VOD_B / VOD_A from summed passes and costs, or None when an arm has 0 passes or 0 cost."""
    if pa == 0 or pb == 0 or ca <= 0 or cb <= 0:
        return None
    return (pb / cb) / (pa / ca)


def r_estimable(undefined):
    return undefined <= UNDEFINED_MAX * RESAMPLES


def bootstrap_r(pass_a, cost_a, pass_b, cost_b):
    """Paired bootstrap over tasks: -> (undefined count, sorted defined R values)."""
    rng, n, undefined, rs = random.Random(SEED), len(pass_a), 0, []
    for _ in range(RESAMPLES):
        idx = [rng.randrange(n) for _ in range(n)]
        r = vod_ratio(sum(pass_a[i] for i in idx), sum(cost_a[i] for i in idx),
                      sum(pass_b[i] for i in idx), sum(cost_b[i] for i in idx))
        if r is None:
            undefined += 1
        else:
            rs.append(r)
    return undefined, sorted(rs)


def claims(n, d_ci, r_ci, degenerate=False):
    """-> (verdict, claim lines) exactly as the rule fixes them. No discordant pairs: no claim at all (AMENDMENT 2)."""
    if n < MIN_PAIRED:
        return "PILOT", []
    if degenerate:
        return "CLAIM", [NO_DIFFERENCE]
    lo, hi = d_ci
    out = []
    noninferior = lo > MARGIN
    if noninferior:
        out.append("B is non-inferior on quality")
    if lo > 0:
        out.append("B is better on quality")
    if noninferior and r_ci is not None and r_ci[0] > 1:
        out.append("B gives more verified outcomes per dollar")
    if hi < 0:
        out.append("B is worse on quality")
    return "CLAIM", out or [NO_DIFFERENCE]


def _median(xs):
    return statistics.median(xs) if xs else None


def describe(paired, arm, costs):
    rs = [a if arm == "A" else b for _, a, b in paired]
    cs = [costs[(r["task_id"], arm)][0] for r in rs]
    return {"passes": sum(r["pass"] for r in rs), "n": len(rs), "timeouts": sum(r["timeout"] for r in rs),
            "turn_capped": sum(bool(r.get("turn_capped")) for r in rs),
            "median_wall_s": _median([r["wall_s"] for r in rs]),
            "median_tokens": {k: _median([r["tokens"][k] for r in rs if usable(r)]) for k in TOKENS},
            "median_tokens_total": _median([sum(r["tokens"][k] for k in TOKENS) for r in rs if usable(r)]),
            "rate_limit_wait_s_total": sum(r["rate_limit_wait_s"] for r in rs),
            "rate_limit_wait_s_median": _median([r["rate_limit_wait_s"] for r in rs]),
            "rate_limit_429s_total": sum(r["rate_limit_429s"] for r in rs),
            "list_rate_cost_usd_total": None if None in cs else sum(cs)}


def served_table(paired, start):
    """AMENDMENT 4 (start: the recorded starting model, AMENDMENT 5; None if unrecorded): -> {"rows": [{arm, call_kind, served_model, requests, unstreamed, cost_usd, unpriced}], "b_other_share":
    ...} over the paired tasks' requests, by (arm, call kind, served model). `cost_usd` sums the priced requests;
    `unpriced` counts the requests whose cost is UNKNOWN; `unstreamed` counts aggregate records (usage Claude Code
    billed but never streamed, one record per model per task). The share is B's requests whose served model is not
    the starting model, over all of B's requests (`unknown` served models are counted in the base and listed apart)."""
    acc = {}
    for _, a, b in paired:
        for arm, r in (("A", a), ("B", b)):
            for q in r["requests"]:
                e = acc.setdefault((arm, q["call_kind"], canonical(q["served_model"])),
                                   {"requests": 0, "unstreamed": 0, "cost_usd": 0.0, "unpriced": 0})
                e["requests"] += 1
                e["unstreamed"] += bool(q.get("aggregate"))
                if q["cost_usd"] is None:
                    e["unpriced"] += 1
                else:
                    e["cost_usd"] += q["cost_usd"]
    rows = [dict(arm=k[0], call_kind=k[1], served_model=k[2], **v) for k, v in sorted(
        acc.items(), key=lambda kv: (kv[0][0], CALL_KINDS.index(kv[0][1]), kv[0][2]))]
    b = [e for e in rows if e["arm"] == "B"]
    total = sum(e["requests"] for e in b)
    other = sum(e["requests"] for e in b if e["served_model"] not in (start, "unknown"))
    unknown = sum(e["requests"] for e in b if e["served_model"] == "unknown")
    return {"starting_model": start, "rows": rows, "b_requests": total, "b_other_model_requests": other,
            "b_unknown_model_requests": unknown, "b_other_model_share": other / total if total else None}


def analyze(results, claim_rule_sha, shuffle_sha=None, rates_path=HERE / "rates.json"):
    if claim_rule_sha != CLAIM_RULE_SHA:
        raise Refused(f"this script implements claim rule v0 with AMENDMENTS 1-5, sha256 {CLAIM_RULE_SHA}; "
                      f"got {claim_rule_sha!r}")
    rows = load(results)
    # AMENDMENT 1's pack record applies to the pack run only; any other run (e.g. SWE-bench) has no pre-run exclusion.
    excluded_ids = pre_run_excluded() if rows and rows[0]["pack_sha"] == PACK_SHA else {}
    order, order_sha, gaps, start = order_record(results, shuffle_sha, excluded_ids)
    other_start = sorted({str(r["starting_model"]) for r in rows if "starting_model" in r} - {start})
    if start and other_start:
        gaps.append(f"row(s) record starting_model {', '.join(other_start)}, not run.json's {start} (AMENDMENT 5)")
    if rows[0]["pack_sha"] != PACK_SHA:
        gaps.append(f"pack_sha {rows[0]['pack_sha']} is not the rule's pack {PACK_SHA}")
    ran_excluded = sorted({r["task_id"] for r in rows if r["task_id"] in excluded_ids})
    if ran_excluded:
        gaps.append(f"row(s) for pre-run-excluded id(s) {', '.join(ran_excluded)}: not analysed")
    rows_in = [r for r in rows if r["task_id"] not in excluded_ids]
    outside = [] if order is None else sorted({r["task_id"] for r in rows_in} - set(order))
    if outside:
        gaps.append(f"{len(outside)} task(s) with rows are not in the recorded order: {', '.join(outside[:5])}"
                    + (" ..." if len(outside) > 5 else ""))
    invalid = {arm: [f"{r['task_id']}: {r.get('reason')}" for r in rows_in
                     if r["arm"] == arm and r.get("outcome") == "INVALID"] for arm in ("A", "B")}
    paired, excluded = pair(rows_in)
    n = len(paired)
    b_only = sum(1 for _, a, b in paired if b["pass"] and not a["pass"])
    a_only = sum(1 for _, a, b in paired if a["pass"] and not b["pass"])
    both = sum(1 for _, a, b in paired if a["pass"] and b["pass"])
    d = d_ci = None
    if n:
        d = (b_only - a_only) / n
        d_ci = newcombe10(both, b_only, a_only, n - both - b_only - a_only)   # first = B, second = A

    rates = load_rates(rates_path)
    costs = {(x["task_id"], x["arm"]): row_cost(x, rates) for _, a, b in paired for x in (a, b)}
    unknown = {arm: [f"{t}: {why}" for (t, k), (c, why) in costs.items() if k == arm and c is None] for arm in "AB"}
    r_excluded = {"A": unknown["A"], "B": unknown["B"], "tasks": sum(
        1 for t, _, _ in paired if costs[(t, "A")][0] is None or costs[(t, "B")][0] is None)}
    r_paired = [(t, a, b) for t, a, b in paired if costs[(t, "A")][0] is not None and costs[(t, "B")][0] is not None]
    priced = [{"task_id": t, "arm": k, "cost": c, "basis": why} for (t, k), (c, why) in costs.items()
              if c is not None and why != "run"]
    r = r_ci = None
    undefined, r_note = None, None
    if not n:
        r_note = "no paired tasks"
    elif 100 * r_excluded["tasks"] > R_EXCLUDED_MAX_PCT * n:
        r_note = (f"not estimable: {r_excluded['tasks']}/{n} paired tasks have an UNKNOWN cost (A {len(unknown['A'])}, "
                  f"B {len(unknown['B'])}), excluded from R: > {R_EXCLUDED_MAX_PCT}%")
    else:
        cols = [[int(a["pass"]) for _, a, _ in r_paired], [costs[(t, "A")][0] for t, _, _ in r_paired],
                [int(b["pass"]) for _, _, b in r_paired], [costs[(t, "B")][0] for t, _, _ in r_paired]]
        r = vod_ratio(*(sum(c) for c in cols))
        undefined, rs = bootstrap_r(*cols)
        if r is None:
            r_note = "not estimable: an arm has 0 passes or 0 cost in the sample"
        elif not r_estimable(undefined):
            r_note = f"not estimable: {undefined}/{RESAMPLES} resamples undefined (> 2.5%)"
        else:
            r_ci = (percentile(rs, 0.025), percentile(rs, 0.975))

    ci_degenerate = bool(n) and a_only == b_only == 0
    verdict, lines = claims(n, d_ci, r_ci, ci_degenerate)
    if verdict == "CLAIM" and gaps:
        verdict, lines = "INCOMPLETE", []
    flagged = {}
    for arm in "AB":
        started = [r for r in rows_in if r["arm"] == arm and not str(r.get("outcome") or "").startswith("not-run")]
        bad = sum(1 for r in started if r.get("outcome") == "INVALID")
        flagged[arm] = [bad, len(started)]
    if any(bad * 10 > total for bad, total in flagged.values()):
        verdict, lines = "FLAGGED", []
    checks = cost_check(rows_in, rates)
    return {"claim_rule_sha256": CLAIM_RULE_SHA, "order_sha256": order_sha,
            "pack_sha": rows[0]["pack_sha"], "run_id": rows[0]["run_id"],
            "script_sha256": sha256(__file__), "rates_sha256": sha256(rates_path), "results_sha256": sha256(results),
            "pre_run_excluded": excluded_ids, "incomplete": gaps,
            "n_paired": n, "both_pass": both, "a_only": a_only, "b_only": b_only, "neither": n - both - a_only - b_only,
            "D": d, "D_ci95_newcombe10": d_ci, "ci_degenerate": ci_degenerate,
            "mcnemar_exact_p": mcnemar_exact(a_only, b_only) if n else None,
            "R": r, "R_ci95_bootstrap": r_ci, "R_note": r_note, "R_excluded": r_excluded,
            "priced_from_stream": priced, "bootstrap": {
                "resamples": RESAMPLES, "seed": SEED, "undefined": undefined, "interval": "percentile, type 7"},
            "verdict": verdict, "claims": lines, "excluded": excluded, "invalid": invalid, "flagged": flagged,
            "descriptive": {"A": describe(paired, "A", costs), "B": describe(paired, "B", costs)},
            "served_models": served_table(paired, start),
            "cost_label": COST_LABEL, "cost_check": checks,
            "cost_flags": sum(1 for c in checks if c["status"] == "MISMATCH")}


def _ci(ci, fmt):
    return "n/a" if ci is None else f"[{ci[0]:{fmt}}, {ci[1]:{fmt}}]"


def report(res):
    degenerate = (" DEGENERATE: no discordant pairs (b = c = 0), the CI is from the margins alone (Newcombe's"
                  " interval is degenerate here)") if res["ci_degenerate"] else ""
    inv = res["invalid"]
    trailer = (f"n={res['n_paired']} A-only={res['a_only']} B-only={res['b_only']} | "
               f"INVALID A={len(inv['A'])} B={len(inv['B'])} | "
               f"D 95% CI {_ci(res['D_ci95_newcombe10'], '+.4f')} (Newcombe m10){degenerate} | "
               f"R 95% CI {_ci(res['R_ci95_bootstrap'], '.4f')}"
               + (f" ({res['R_note']})" if res["R_note"] else "") + " | "
               f"claim-rule {res['claim_rule_sha256']} | shuffle {res['order_sha256'] or 'NOT RECORDED'} | "
               f"pack {res['pack_sha']} | script {res['script_sha256']} | results {res['results_sha256']}")
    out = [f"A/B analysis, claim rule v0 with AMENDMENTS 1-5 (run {res['run_id']})", "",
           f"pre-run excluded (AMENDMENT 1, decided before any result): {len(res['pre_run_excluded'])}"]
    out += [f"  {t}: {why}" for t, why in res["pre_run_excluded"].items()]
    out.append("")
    for arm in ("A", "B"):
        s = res["descriptive"][arm]
        cost = s["list_rate_cost_usd_total"]
        out.append(f"arm {arm}: {s['passes']}/{s['n']} pass, {s['timeouts']} timeout(s), {s['turn_capped']} turn-capped; median wall "
                   f"{'n/a' if s['median_wall_s'] is None else format(s['median_wall_s'], '.1f')} s; median tokens/task {s['median_tokens_total']} {s['median_tokens']}; "
                   f"rate-limit wait {s['rate_limit_wait_s_total']} s total (median {s['rate_limit_wait_s_median']}"
                   f" s), {s['rate_limit_429s_total']} x 429; list-rate cost "
                   f"{'n/a' if cost is None else f'${cost:.4f}'} ({res['cost_label']})")
    d = res["D"]
    out += ["", f"paired tasks n={res['n_paired']}: both pass {res['both_pass']}, A-only {res['a_only']}, "
                f"B-only {res['b_only']}, neither {res['neither']}",
            f"D = B - A = {'n/a' if d is None else f'{d:+.4f}'}, 95% CI {_ci(res['D_ci95_newcombe10'], '+.4f')} "
            f"(Newcombe paired score, method 10){degenerate}; exact McNemar p = {res['mcnemar_exact_p']}",
            f"R = VOD_B / VOD_A = {'n/a' if res['R'] is None else format(res['R'], '.4f')}, 95% CI "
            f"{_ci(res['R_ci95_bootstrap'], '.4f')} (paired bootstrap, {RESAMPLES} resamples, seed {SEED}, "
            f"undefined {res['bootstrap']['undefined']})" + (f"; {res['R_note']}" if res["R_note"] else "")]
    rx = res["R_excluded"]
    out += ["", f"excluded from R only (AMENDMENTS 2, 3: a cost is UNKNOWN; the task stays in D): {rx['tasks']} task(s); "
                f"arm A {len(rx['A'])}, arm B {len(rx['B'])}"]
    out += [f"  {arm} {why}" for arm in ("A", "B") for why in rx[arm]]
    out += [f"killed arm priced from its streamed usage (exact, never a bound): {len(res['priced_from_stream'])}"]
    out += [f"  {c['arm']} {c['task_id']}: ${c['cost']:.4f} ({c['basis']})" for c in res["priced_from_stream"]]
    if res["excluded"]:
        out += ["", f"excluded (not both arms terminal): {len(res['excluded'])}"]
        out += [f"  {e['task_id']}: A {e['A']}, B {e['B']}" for e in res["excluded"]]
    st = dict(res["served_models"])
    st["starting_model"] = st["starting_model"] or "(not recorded)"
    out += ["", f"served model by call kind (AMENDMENT 4; starting model {st['starting_model']} in both arms; paired "
                "tasks' requests; each priced at its served model's row; unstreamed = usage Claude Code billed but "
                "never streamed, one record per model per task)",
            f"  {'arm':<4}{'call kind':<12}{'served model':<22}{'requests':>9}{'unstreamed':>11}{'unpriced':>9}{'cost':>12}"]
    out += [f"  {e['arm']:<4}{e['call_kind']:<12}{e['served_model']:<22}{e['requests']:>9}{e['unstreamed']:>11}"
            f"{e['unpriced']:>9}{'$' + format(e['cost_usd'], '.4f'):>12}" for e in st["rows"]]
    share = st["b_other_model_share"]
    out += [f"  share of B's requests served by a model other than {st['starting_model']}: "
            f"{'n/a' if share is None else format(share, '.1%')} ({st['b_other_model_requests']}/{st['b_requests']}"
            f"; {st['b_unknown_model_requests']} with an unknown served model)"]
    out += ["", f"INVALID rows: A {len(inv['A'])}, B {len(inv['B'])}"]
    out += [f"  {arm} {why}" for arm in ("A", "B") for why in inv[arm]]
    bad = [c for c in res["cost_check"] if c["status"] != "ok"]
    out += ["", f"cost recompute: {len(res['cost_check']) - len(bad)} ok, "
                f"{sum(c['status'] == 'ok-if-us-geo' for c in bad)} ok-if-us-geo (x{US_GEO}), "
                f"{res['cost_flags']} MISMATCH, "
                f"{sum(c['status'] == 'unverifiable' for c in bad)} unverifiable (tolerance $0.0001)"]
    out += [f"  {c['status']} {c['task_id']} {c['arm']}: reported {c['reported']}, recomputed {c['recomputed']}"
            + (f" ({'; '.join(c['notes'])})" if c["notes"] else "") for c in bad]
    out.append("")
    gaps = "; ".join(res["incomplete"])
    if res["verdict"] == "FLAGGED":
        out.append("FLAGGED: INVALID " + ", ".join(f"{a} {x}/{y}" for a, (x, y) in res["flagged"].items())
                   + f" of the tasks started, > 10% in an arm: numbers only, no claim"
                   + (f" (also: {gaps})" if gaps else "") + f" | {trailer}")
    elif res["verdict"] == "PILOT":
        out.append(f"PILOT: {res['n_paired']} paired task(s) < {MIN_PAIRED}: numbers only, no claim"
                   + (f" (also INCOMPLETE: {gaps})" if gaps else "") + f" | {trailer}")
    elif res["verdict"] == "INCOMPLETE":
        out.append(f"INCOMPLETE: {gaps}: numbers only, no claim | {trailer}")
    else:
        out += [f"CLAIM: {c} | {trailer}" for c in res["claims"]]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results")
    ap.add_argument("--claim-rule-sha", required=True)
    ap.add_argument("--shuffle-sha", default=None)
    a = ap.parse_args(argv)
    try:
        res = analyze(Path(a.results), a.claim_rule_sha, a.shuffle_sha)
    except (Refused, OSError) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(report(res))
    (Path(a.results).parent / "analysis.json").write_text(json.dumps(res, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
