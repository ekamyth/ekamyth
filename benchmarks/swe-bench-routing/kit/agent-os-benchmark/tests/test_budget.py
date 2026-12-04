"""T-11, T-29: the spend constants at the verified 200k window, admission and settlement (§6g)."""
import random
from decimal import Decimal as D

import pytest

import budget as B
import price

import kitfix as K


# The Fable pin (2026-11-23): the first unit needs W_pair + X_breach = $118.6304; the default $30 admits none.
FIRST = B.W_PAIR + B.X_BREACH


def test_t29_constants():
    assert (B.C, B.W_RUN, B.W_PAIR, B.X_BREACH) == (D("3.52768"), D("52.9152"), D("105.8304"), D("12.80000"))
    assert FIRST == D("118.6304") > 30
    assert 16 * B.C * 2 + B.X_BREACH == D("125.68576") > FIRST      # N_RUN 16 would not guarantee the first pair


def _walk(budget, per_run):
    return B.admit_order(D(budget), lambda u: (2 * D(per_run), None))        # a unit is two task runs


def test_t11_admission():
    bud = FIRST + D("0.3424")
    assert B.admits(D("0.3424"), "S1:t2", bud) and not B.admits(D("0.34241"), "S1:t2", bud)
    ran, spent, stop = _walk("0", "0")
    assert ran == [] and stop.startswith("stop before S1:t1")
    assert _walk("30", "0")[0] == []                                  # the default budget admits no unit at Fable
    assert _walk(bud, "0.10")[0] == ["S1:t1", "S1:t2"]
    assert _walk(bud, "0.50")[0] == ["S1:t1"] and _walk(bud, "5")[0] == ["S1:t1"]
    assert all(u.split(":")[0] in ("S1", "S2", "AA") for u in B.UNIT_ORDER)      # no paid no-op unit on the box


def _run(arm="off", n=3, served=1000, window=200000, model=B.PIN, meter=True, result=True, refused=0):
    gate = [{"path": "/v1/messages", "decision": "forwarded", "forwarded_index": k} for k in range(n)]
    gate += [{"decision": "served", "forwarded_index": k, "served_input": served,
              "breach": "200k pin did not hold" if served > 200000 else None} for k in range(n)]
    gate += [{"path": "/v1/messages", "decision": "refused", "why": "kit request ceiling"} for _ in range(refused)]
    mu = {model: {"inputTokens": served * n, "outputTokens": 10, "contextWindow": window}}
    return {"arm": arm, "gate": gate, "result": {"modelUsage": mu, "total_cost_usd": 0} if result else None,
            "meter": ([{}] * (n + refused) if meter else None) if arm == "on" else None}


def _stop(run):
    try:
        B.settle_run(run, price.cost)
    except B.Stop as s:
        return s.reason, s.charged
    return None


def test_t11_settlement():
    price.load(K.ROOT.parent / "hero" / "efficiency" / "public_rates.json")
    assert _stop(_run()) is None
    assert _stop(dict(_run(), result=None)) == ("usage incomplete", B.W_RUN)
    assert _stop(dict(_run(), gate=None)) == ("usage incomplete: gate log unreadable", B.W_RUN + B.X_BREACH)
    assert _stop(_run(arm="on", meter=False)) == ("usage incomplete: Agent OS meter unreadable", B.W_RUN)
    assert _stop(_run(served=250000, n=1))[0] == "the 200k pin did not hold"
    assert _stop(_run(window=1000000))[0] == "200k setting not honoured"
    assert _stop(_run(n=16))[0] == "the spend bound did not hold: requests 16 > N_RUN 15"
    r = _run(arm="on")
    r["meter"] = r["meter"] + [{}]                                    # a call that went around the gate
    assert _stop(r)[0] == "the spend bound did not hold: requests (meter ≠ gate)"
    assert _stop(_run(arm="on", refused=2)) is None                   # locally refused requests are metered too
    reason, charged = _stop(_run(model="claude-haiku-4-5[1m]"))
    assert reason == "served model ≠ requested model" and charged >= B.W_RUN


def test_t29_fuzz_past_the_bound(tmp_path):
    """Traces drawn PAST the bound (k up to 2*N_RUN requests, counted and served input up to 1M) through the gate's
    decision function, then settlement: <= N_RUN forwarded, nothing counted above 200k forwarded, every served breach
    flagged and stops the run, every run <= W_run + X_breach, and the generator does reach past every bound."""
    import gate as G
    price.load(K.ROOT.parent / "hero" / "efficiency" / "public_rates.json")
    rng = random.Random(20261121)
    g = G.Gate(str(tmp_path / "g.jsonl"), upstream="http://127.0.0.1:9")
    past = over = breaches = 0
    for _ in range(20000):
        g.forwarded, g.stopped = 0, None
        k = rng.randint(1, 2 * B.N_RUN)
        past += k > B.N_RUN
        gl, served_sum = [], 0
        for _ in range(k):
            counted = rng.choice([rng.randint(1, 200000), rng.randint(200001, 1000000)])
            g._count = lambda req, h, n=counted: n
            ok, why, n = g.decide({"model": B.PIN, "max_tokens": 8192}, {}, {})
            if not ok:
                over += (why or "").startswith("200k pin")
                gl.append({"path": "/v1/messages", "decision": "refused", "why": why})
                continue
            assert n <= 200000
            served = counted if rng.random() < 0.9 else rng.randint(counted, 1000000)
            br = served > 200000
            breaches += br
            if br:
                g.stopped = "breach"
            served_sum += served
            k = len([x for x in gl if x["decision"] == "forwarded"])
            gl.append({"path": "/v1/messages", "decision": "forwarded", "forwarded_index": k})
            gl.append({"decision": "served", "forwarded_index": k, "served_input": served,
                       "breach": "200k pin did not hold" if br else None})
        fwd = [x for x in gl if x["decision"] == "forwarded"]
        assert len(fwd) <= B.N_RUN
        mu = {B.PIN: {"inputTokens": served_sum, "outputTokens": 8192 * len(fwd), "contextWindow": 200000}}
        got = _stop({"arm": "off", "gate": gl, "result": {"modelUsage": mu}})
        if any(x.get("breach") for x in gl):
            assert got and got[0] == "the 200k pin did not hold"
            assert got[1] <= B.W_RUN + B.X_BREACH
        else:
            assert got is None and B.settle_run({"arm": "off", "gate": gl, "result": {"modelUsage": mu}},
                                                price.cost) <= B.W_RUN
    assert past and over and breaches


def test_rates_pin_is_the_full_sha(monkeypatch):
    """r1 P2-2: a rate card whose sha256 shares the pinned 8-hex prefix but not the rest is refused."""
    class H:
        def __init__(self, raw):
            pass

        def hexdigest(self):
            return price.RATES_SHA[:8] + "0" * 56
    monkeypatch.setattr(price.hashlib, "sha256", H)
    with pytest.raises(SystemExit, match="refused: public_rates.json is not the pinned"):
        price.load(K.ROOT.parent / "hero" / "efficiency" / "public_rates.json")


def test_forwarded_without_served_line_charges_the_bound():
    """r1 P2-4: the forwarded line is written before the first upstream byte; a stream that never logged its served
    line (the gate died mid-stream) is charged W_run + X_breach, never settled at the result's usage."""
    run = _run()
    run["gate"] = [g for g in run["gate"] if not (g["decision"] == "served" and g["forwarded_index"] == 1)]
    assert _stop(run) == ("usage incomplete: a forwarded request has no served line", B.W_RUN + B.X_BREACH)
