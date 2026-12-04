"""modelUsage x the pinned public rates (§6g, §7b). The rate card is hero/efficiency/public_rates.json, sha-pinned."""
import hashlib
import json
from decimal import Decimal as D
from pathlib import Path

RATES_SHA = "ca15aa87e59f00d30e9db29cdd553cc3974687892d98ed14b8287bea25daa5c3"   # the pinned public_rates.json (§6g)
_RATES = None


def load(path):
    global _RATES
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != RATES_SHA:
        raise SystemExit(f"refused: public_rates.json is not the pinned {RATES_SHA}")
    _RATES = json.loads(raw)["models"]
    return _RATES


def cost(model_usage, rates=None):
    """Price a Claude Code `result.modelUsage` dict; None if any model has no rate (settlement charges W_run)."""
    rates = rates if rates is not None else _RATES
    total = D(0)
    for model, u in model_usage.items():
        r = rates.get(model)
        if r is None:
            return None
        total += (D(u.get("inputTokens", 0)) * D(str(r["in_per_mtok"]))
                  + D(u.get("outputTokens", 0)) * D(str(r["out_per_mtok"]))
                  + D(u.get("cacheReadInputTokens", 0)) * D(str(r["cache_read_per_mtok"]))
                  + D(u.get("cacheCreationInputTokens", 0)) * D(str(r["cache_creation_per_mtok"]))) / D(1000000)
    return total
