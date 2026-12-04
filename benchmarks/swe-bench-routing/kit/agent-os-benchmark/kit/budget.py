"""The spend bound (§6g, r8): C, N_RUN, the reserves, pre-launch admission and settlement.

Money is Decimal throughout, so `0 + 105.8304 + 12.8 == 118.6304` exactly (T-11's boundary case). At the Fable start
(2026-11-23) one unit needs $118.63040: the default $30 budget admits no unit."""
from decimal import Decimal as D

WINDOW = 200000                 # the pinned and gate-verified context window
MAX_OUT = 8192                  # CLAUDE_CODE_MAX_OUTPUT_TOKENS, sent as max_tokens
N_RUN = 15                      # forwarded requests per task run (G-REQ-CEIL)
PIN = "claude-fable-5-2"        # both arms START on Fable (2026-11-23); was claude-sonnet-5
SMALL_FAST = "claude-haiku-4-5"
M = D(1000000)

# public_rates.json ca15aa87: fable-5-2 1h cache write 16.0/M, out 40/M; haiku-4-5 1h 2.0/M, out 5/M.
C_PIN = D(WINDOW) * D("16.0") / M + D(MAX_OUT) * D("40.0") / M         # 3.52768
C_SMALL = D(WINDOW) * D("2.0") / M + D(64000) * D("5.0") / M           # 0.72
C = max(C_PIN, C_SMALL)
C_1M = D(1000000) * D("16.0") / M + D(MAX_OUT) * D("40.0") / M         # 16.32768
X_BREACH = C_1M - C                                                     # 12.80000
W_RUN = N_RUN * C                                                       # 52.9152
W_PAIR = 2 * W_RUN                                                      # 105.8304

UNIT_ORDER = ["S1:t1", "S1:t2", "S1:t3", "AA:1", "S2:t1", "S2:t2", "S2:t3", "AA:2"]


def reserve(unit):
    """Every box unit is two task runs (a pair, or an A/A pair); the box has no no-op unit."""
    return W_PAIR


def admits(spent_settled, unit, budget):
    return D(spent_settled) + reserve(unit) + X_BREACH <= D(budget)


def admit_order(budget, settle_unit):
    """Walk the fixed unit order; the first unit not admitted ends the run (no later, smaller unit is tried).
    `settle_unit(unit) -> (cost, stop)` runs a unit and returns its settled cost and a stop reason or None."""
    spent, ran = D(0), []
    for unit in UNIT_ORDER:
        if not admits(spent, unit, budget):
            return ran, spent, f"stop before {unit}: {spent} + {W_PAIR} + {X_BREACH} > {D(budget)}"
        cost, stop = settle_unit(unit)
        spent += D(cost)
        ran.append(unit)
        if stop:
            return ran, spent, stop
    return ran, spent, None


class Stop(Exception):
    """Settlement stop: exit 3 with the stated reason; `charged` is what goes into spent_settled."""
    def __init__(self, reason, charged):
        super().__init__(reason)
        self.reason, self.charged = reason, D(charged)


def settle_run(run, price):
    """Settle one task run (§6g "Settlement"). `run` holds what collect read: `result` (the final result event or
    None), `gate` (the parsed gate.jsonl lines, or None if missing/unreadable), `arm`, and in ON `meter` (rows or None).
    `price(model_usage) -> Decimal|None` prices modelUsage at pinned rates (None: a model with no rate).
    Returns the run cost, or raises Stop."""
    gate = run.get("gate")
    if gate is None:
        raise Stop("usage incomplete: gate log unreadable", W_RUN + X_BREACH)
    forwarded = [g for g in gate if g.get("decision") == "forwarded"]
    served = {g.get("forwarded_index") for g in gate if g.get("decision") == "served"}
    if any(g.get("forwarded_index") not in served for g in forwarded):
        raise Stop("usage incomplete: a forwarded request has no served line", W_RUN + X_BREACH)
    breach = any(g.get("breach") for g in gate)
    result = run.get("result")
    if breach:
        # Priced at the served usage; with no usable result the run's whole bound is charged.
        cost = price(result.get("modelUsage") or {}) if result else None
        raise Stop("the 200k pin did not hold", W_RUN + X_BREACH if cost is None else cost)
    if result is None:
        raise Stop("usage incomplete", W_RUN)
    if run.get("arm") == "on" and run.get("meter") is None:
        raise Stop("usage incomplete: Agent OS meter unreadable", W_RUN)
    usage = result.get("modelUsage") or {}
    for model in usage:
        if model not in (PIN, SMALL_FAST):
            served_cost = price({model: usage[model]})
            raise Stop("served model ≠ requested model", max(served_cost or W_RUN, W_RUN))
    cost = price(usage)
    if cost is None:
        raise Stop("served model ≠ requested model", W_RUN)
    cost = max(cost, D(str(result.get("total_cost_usd") or 0)))
    window = (usage.get(PIN) or {}).get("contextWindow")
    if window is not None and window != WINDOW:
        raise Stop("200k setting not honoured", cost)
    if len(forwarded) > N_RUN:
        raise Stop(f"the spend bound did not hold: requests {len(forwarded)} > N_RUN {N_RUN}", cost)
    # The meter sees every request the proxy sent to the gate, the ones the gate refused locally included: a meter
    # row with no gate line is a call that went around the gate.
    seen = [g for g in gate if g.get("path") == "/v1/messages"]
    if run.get("arm") == "on" and len(run["meter"]) != len(seen):
        raise Stop("the spend bound did not hold: requests (meter ≠ gate)", cost)
    if cost > W_RUN:
        raise Stop("the spend bound did not hold: run cost", cost)
    return cost


def stopped_reason(gate):
    """The row's `stopped` value from gate.jsonl (§8b): the first refusal names it."""
    for g in gate or []:
        if g.get("breach"):
            return "200k-breach"
        why = g.get("why") or ""
        if g.get("decision") == "refused":
            if why.startswith("kit request ceiling"):
                return "request-ceiling"
            if why.startswith("200k unverifiable"):
                return "200k-unverifiable"
            if why.startswith("200k pin"):
                return "200k"
    return None
