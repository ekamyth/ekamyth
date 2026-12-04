#!/usr/bin/env python3
"""PROOF KIT: replay a run's saved streams (<out>/<task>/stream-<user>.jsonl) through the (fixed) Watch accounting and
print, per arm: whole-bill list-rate $, main-model switch count, cold-call count, cache writes by served model.
Usage: proof_replay.py <out_dir> [--starting-model M] [--console-usd-a $ --console-usd-b $]   ($0: reads files only,
never calls a model)
run_pair §1l (--api-key): the usage x list-rate sum above (deduped per message id, unchanged) is the CROSS-CHECK of the
operator's Console figure per arm's workspace over run.json's window: --console-usd-a/-b -> PASS/FAIL within 3% per arm,
over EVERY stream of that arm (an incomplete pair's too: the Console bills it). No figure = "not measured", never PASS."""
import argparse
import importlib.machinery
import importlib.util
import json
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOLERANCE = Decimal("0.03")      # §1l.4: the kit's list-rate sum within 3% of the Console's figure, per arm


def load_rp():
    sys.path[:0] = [str(HERE.parent / "kit"), str(HERE.parent / "spend")]
    spec = importlib.util.spec_from_loader("run_pair", importlib.machinery.SourceFileLoader("run_pair", str(HERE / "run_pair.py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def summarise(records):
    """records: Watch.records (stream order). -> main-model switches, cold calls, cache writes by served model."""
    calls = [r for r in records if not r["aggregate"]]
    main = [r["served_model"] for r in calls if r["call_kind"] == "main"]
    return {"calls": len(calls), "main_calls": len(main),
            "main_model_switches": sum(1 for a, b in zip(main, main[1:]) if a != b),
            "main_calls_by_model": dict(Counter(main)),
            "calls_by_kind_model": {f"{k}|{m}": n for (k, m), n in Counter((r["call_kind"], r["served_model"]) for r in calls).items()},
            "zero_cache_read_calls": sum(1 for r in calls if r["tokens"]["cache_read"] == 0),
            "cache_write_by_model": dict(sum((Counter({r["served_model"]: r["tokens"]["cache_write"]}) for r in calls), Counter())),
            "aggregate_usd": round(sum(r["cost_usd"] or 0 for r in records if r["aggregate"]), 4)}


def console_check(kit_usd, unpriced, console):
    """§1l.4 -> "PASS ..." / "FAIL ..." / "not measured ...": the kit's usage x list-rate sum against the operator's
    Console figure for that arm's workspace. Never PASS without a Console figure or with an unpriced stream."""
    if console is None:
        return "not measured (no Console figure given)"
    if unpriced:
        return f"not measured ({unpriced} stream(s) of this arm have no list-rate price)"
    kit = Decimal(str(kit_usd))
    off = abs(kit - console)
    ok = off == 0 if console == 0 else off <= TOLERANCE * console
    pct = "n/a" if console == 0 else f"{100 * off / console:.2f}%"
    return f"{'PASS' if ok else 'FAIL'} within 3%: kit ${kit:.4f} vs Console ${console:.4f} (off {pct})"


def usd(text):
    try:
        v = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"not a dollar figure: {text!r}")
    if not v.is_finite() or v < 0:
        raise argparse.ArgumentTypeError(f"not a dollar figure >= 0: {text!r}")
    return v


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--starting-model", default="claude-fable-5-2")
    ap.add_argument("--console-usd-a", type=usd, help="§1l: the Console's cost for arm A's workspace over the window")
    ap.add_argument("--console-usd-b", type=usd, help="§1l: the Console's cost for arm B's workspace over the window")
    a = ap.parse_args(argv)
    RP = load_rp()
    cfg = RP.run_setting(a.starting_model, RP.load_card(RP.RATES))
    graded = {}
    rj = Path(a.out) / "results.jsonl"
    if rj.exists():
        for line in rj.read_text().splitlines():
            r = json.loads(line)
            graded[(r.get("task_id"), r.get("arm"))] = r.get("outcome")
    arms = {}
    bill = {arm: [Decimal(0), 0, 0] for arm, _ in RP.ARMS}   # §1l.4, every stream of the arm: [list-rate $, unpriced, n]
    for tdir in sorted(p for p in Path(a.out).iterdir() if p.is_dir()):
        for arm, user in RP.ARMS:
            f = tdir / f"stream-{user}.jsonl"
            if f.exists():
                w = RP.Watch(None, cfg["quotes"])
                for line in f.read_text().splitlines():
                    w(line)
                c = w.account(RP.parse_stream(f.read_bytes())[0], cfg["model"], residual_as=cfg["model"])[1]  # keep the documented UPPER BOUND (residual at the requested model)
                bill[arm][0] += c if c is not None else 0
                bill[arm][1] += c is None
                bill[arm][2] += 1
        if not all((tdir / f"stream-{u}.jsonl").exists() for _, u in RP.ARMS):
            continue  # an incomplete pair (one arm never ran) is not costed
        for arm, user in RP.ARMS:
            f = tdir / f"stream-{user}.jsonl"
            w = RP.Watch(None, cfg["quotes"])
            for line in f.read_text().splitlines():
                w(line)
            results, _ = RP.parse_stream(f.read_bytes())
            tok, cost, why = w.account(results, cfg["model"], residual_as=cfg["model"])  # the UPPER BOUND, as the PRICING RULE line says
            s = summarise(w.records)
            one = {r["served_model"] for r in w.records if not r["aggregate"]}
            pt = None  # POINT estimate: residual priced at the served model's rate, only when ONE model served every streamed call
            mu = results[0].get("modelUsage") if len(results) == 1 and isinstance(results[0].get("modelUsage"), dict) else {}
            others = {RP.canonical(m) for m in mu} - {RP.canonical(cfg["model"])} - {RP.canonical(m) for m in one}
            if len(one) == 1 and not others:  # a third model in modelUsage (e.g. a background Haiku) => point undefined
                w2 = RP.Watch(None, cfg["quotes"])
                for line in f.read_text().splitlines():
                    w2(line)
                _, pc, _ = w2.account(results, cfg["model"], residual_as=next(iter(one)))
                pt = None if pc is None else float(pc)
            s.update(task=tdir.name, kit_outcome=graded.get((tdir.name, arm)), usd=None if cost is None else float(cost), why=why, point_usd=pt)
            arms.setdefault(arm, []).append(s)
    out = lambda m: float(cfg["quotes"][m][4])
    served = {m for rows in arms.values() for r in rows for m in list(r["main_calls_by_model"]) + list(r["cache_write_by_model"])}
    dear = max(out(m) for m in served | {a.starting_model})
    print("PRICING RULE: residual output (modelUsage output beyond streamed output) is priced at the REQUESTED model's "
          "output rate and cache-write residual at the 1h rate, the dear side. The whole-bill $ is an UPPER BOUND for "
          "arm B only while the requested model's output rate >= every model actually SERVED in the replayed rows: "
          + ("holds" if out(a.starting_model) >= dear else "DOES NOT HOLD for this start model"))
    print("POINT ESTIMATE: residual output priced at the SERVED model's rate, defined only when one model served every "
          "streamed call and modelUsage lists no third model. It ASSUMES the residual under the requested model's key was "
          "served by that same model; that is not observable in the stream.")
    for arm, rows in arms.items():
        for s in rows:
            print(json.dumps(s, sort_keys=True))
        tot = sum(s["usd"] or 0 for s in rows)
        pts = [s["point_usd"] for s in rows]
        if all(x is not None for x in pts) and sum(pts) > tot + 1e-9:
            print(f"WARNING ARM {arm}: the point estimate (${sum(pts):.2f}) EXCEEDS the 'upper bound' (${tot:.2f}): the served "
                  "model is dearer than the requested one; the upper-bound label does not hold for this arm")
        point = (f"${sum(pts):.2f}" if all(x is not None for x in pts)
                 else f"n/a ({sum(x is None for x in pts)} of {len(pts)} tasks had more than one served model)")
        print(f"ARM {arm}: tasks {len(rows)}  whole-bill list-rate (upper bound) ${tot:.2f}  point estimate {point}  main switches "
              f"{sum(s['main_model_switches'] for s in rows)}  zero-cache-read calls (incl. each task's first) {sum(s['zero_cache_read_calls'] for s in rows)}  "
              f"cache writes by model {dict(sum((Counter(s['cache_write_by_model']) for s in rows), Counter()))}")

    print("SERVED MODEL BY CALL KIND (calls; share of that kind's calls), per arm: the evidence of routing by work shape:")
    for arm, rows in arms.items():
        tot = Counter()
        for s in rows:
            for km, n in s["calls_by_kind_model"].items():
                tot[tuple(km.split("|", 1))] += n
        kinds = sorted({k for k, _ in tot})
        for k in kinds:
            of_kind = sum(n for (kk, _), n in tot.items() if kk == k)
            cells = ", ".join(f"{m} {n} ({100 * n / of_kind:.0f}%)" for (kk, m), n in sorted(tot.items()) if kk == k)
            print(f"  ARM {arm} {k}: {of_kind} calls: {cells}")
    print("TURNS (main-model calls per task) | outcome as the kit recorded it | pass/fail only if the harness graded it:")
    by = {arm: {s["task"]: s for s in rows} for arm, rows in arms.items()}
    for task in sorted(set().union(*[set(v) for v in by.values()])):
        cells = [f"{arm}: {by[arm][task]['main_calls']} turns, {by[arm][task]['kit_outcome']}" if task in by[arm] else f"{arm}: -"
                 for arm in sorted(by)]
        print(f"  {task}: " + " | ".join(cells))
    rec = {}
    try:
        rec = json.loads((Path(a.out) / "run.json").read_text())
    except (OSError, ValueError):
        pass
    print(f"CONSOLE CROSS-CHECK (run_pair §1l): auth {rec.get('auth', 'not recorded')}; window (UTC) "
          f"{rec.get('window_utc_start', 'not recorded')} .. {rec.get('window_utc_end', 'not recorded')}; the kit's "
          "usage x list-rate sum (deduped per message id) over every stream of the arm, within 3% of the Console:")
    keys = rec.get("api_keys") if isinstance(rec.get("api_keys"), dict) else {}
    for arm, _ in RP.ARMS:
        k = keys.get(arm) if isinstance(keys.get(arm), dict) else {}
        kit, unpriced, n = bill[arm]
        print(f"  ARM {arm} (key {k.get('key_name', 'not recorded')!r}, workspace {k.get('workspace', 'not recorded')!r}, "
              f"{n} stream(s)): " + console_check(kit, unpriced, getattr(a, f"console_usd_{arm.lower()}")))


if __name__ == "__main__":
    main()
