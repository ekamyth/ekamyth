#!/usr/bin/env python3
"""Field run: the same agent jobs, straight to Anthropic vs through Ekamyth Agent OS.
Calls your deployed copy of the demo app (/api/agent?mode=both). Hard spend stop. Writes one JSON per run.

Usage:  DEMO_URL=https://<your-app>.vercel.app python3 study/run_study.py [spend_cap_usd]   (default cap $3.50)
Runs already on disk are reused, not re-run; delete results/runs/ to start fresh."""
import json, os, sys, time, urllib.request

DEMO_URL = os.environ.get("DEMO_URL", "").rstrip("/")
if not DEMO_URL:
    sys.exit("Set DEMO_URL to your deployed demo app, e.g. DEMO_URL=https://<your-app>.vercel.app")
BASE = DEMO_URL + "/api/agent"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "runs")
CAP_USD = float(sys.argv[1]) if len(sys.argv) > 1 else 3.5
PLAN = (  # (model, task, repeats)
    [("claude-fable-5-1", t, 5) for t in ("billing", "triage", "summary")]
    + [("claude-opus-5-5", t, 3) for t in ("billing", "triage", "summary")]
    + [("claude-fable-5-1", "forbidden", 1)]
)
os.makedirs(OUT, exist_ok=True)
spent = 0.0
for model, task, reps in PLAN:
    for i in range(1, reps + 1):
        name = f"{model}__{task}__{i}.json"
        path = os.path.join(OUT, name)
        if os.path.exists(path):
            d = json.load(open(path))
        else:
            if spent >= CAP_USD:
                print(f"STOP: spend cap ${CAP_USD} reached (${spent:.3f})"); sys.exit(0)
            url = f"{BASE}?mode=both&task={task}&model={model}"
            t0 = time.time()
            try:
                d = json.load(urllib.request.urlopen(url, timeout=320))
            except Exception as e:
                d = {"error": f"{type(e).__name__}: {e}"}
            d["_meta"] = {"model": model, "task": task, "rep": i, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                          "wall_s": round(time.time() - t0, 1)}
            json.dump(d, open(path, "w"), indent=1)
        c = d.get("comparison") or {}
        a, b = c.get("cost_direct") or 0, c.get("cost_agentos")
        spent += a + (b if b is not None else a)   # unknown agentos price -> count the direct cost (upper bound)
        print(f"{name:45s} direct ${a:.4f}  agentos {('$%.4f' % b) if b is not None else 'n/a'}  "
              f"models {c.get('models_direct')} -> {c.get('models_agentos')}  total ${spent:.3f}", flush=True)
print(f"DONE total spend ~${spent:.3f}")
