"""The gate registry (NO FALSE GREEN, 2026-11-22): every gate the kit reports is named here, once, as either
IMPLEMENTED (it performs its check; `red_test` names the test that shows it RED on a broken input) or NOT IMPLEMENTED
(it reports exactly that and BLOCKS the paid door; `reason` says what is missing).

`where`: lifecycle (recorded in plan.json by `Run.check`), runtime (the request gate refuses requests; it never writes
a pass), paid-door (checked before a paid launch; it only ever refuses in this build)."""
IMPLEMENTED, NOT_IMPLEMENTED = "IMPLEMENTED", "NOT IMPLEMENTED"


def _g(where, red_test, check):
    return {"status": IMPLEMENTED, "where": where, "red_test": red_test, "check": check}


def _ni(where, reason):
    return {"status": NOT_IMPLEMENTED, "where": where, "reason": reason}


REGISTRY = {
    "G-NOT-ROOT": _g("lifecycle", "test_red_not_root", "arms.root_reds"),
    "G-KIT-MANIFEST": _g("lifecycle", "test_red_kit_manifest", "arms.kit_manifest_reds"),
    "G-BINARY-PIN": _g("lifecycle", "test_red_binary_pin", "main.binary_reds"),
    "G-TOOLS": _g("lifecycle", "test_red_tools", "preflight.argv_reds"),
    "G-SPEND-TOOLCRED": _g("lifecycle", "test_red_toolcred", "preflight.cred_reds + arms.key_store_reds"),
    "G-200K-PIN": _g("lifecycle", "test_red_200k_pin", "spendgates.pin_static (+ the replayed contextWindow in "
                                                       "G-SPEND-N, + the runtime pin in the request gate)"),
    "G-PACK-PY": _g("lifecycle", "test_red_pack_py", "main.pack_py_reds"),
    "G-ARMS": _g("lifecycle", "test_red_arms", "arms.isolation_available"),
    "G-PACK-SHIM": _g("lifecycle", "test_red_pack_shim", "arms.shim_reds + arms.pack_shim_reds (a probe per arm)"),
    "G-SPEND-AOS-NAMES": _g("lifecycle", "test_red_spend_aos_names", "arms.g_spend_aos"),
    "G-SELFTEST-R4": _g("lifecycle", "test_red_selftest", "main.selftest_reds (selftest.run)"),
    "G-TRUSTED-PASS": _g("lifecycle", "test_red_trusted_pass", "selftest.trusted_pass_reds"),
    "G-ON-HOOKS": _g("lifecycle", "test_red_on_hooks", "spendgates.g_on_hooks (stand-in hooks, D-AOS)"),
    "G-SPEND-N": _g("lifecycle", "test_red_spend_n", "main.spend_n_reds (spendgates.g_spend_n; stand-in ON arm)"),
    "G-PACK": _g("lifecycle", "test_red_pack", "main.pack_reds"),
    "PACK-CHECK": _g("lifecycle", "test_red_pack_check", "main.survivor_reds"),
    "G-OFF-BYPASS": _g("lifecycle", "test_red_off_bypass", "main.off_bypass_reds"),
    "G-SPEND-REQ": _g("runtime", "test_red_spend_req", "spend/gate.py (shape, tools, 200k, ceiling)"),
    "G-REQ-CEIL": _g("runtime", "test_red_req_ceil", "spend/gate.py ceiling"),
    "G-MAC-ISO": _g("paid-door", "test_red_mac_iso", "preflight.g_mac_iso"),
    "PHASE-5": _g("paid-door", "test_red_phase5", "main.phase5 (refuses a non-mock launch)"),
    "G-SPEND-AOS": _ni("lifecycle", "the real Agent OS profile is not read: rows 17 (wheel profile `preview`) and 18 "
                                    "(codification_auto paused) and the OFF switches through Agent OS's own CLI need "
                                    "the wheel venv and `hero setup --check` in a fresh home-b (D-AOS); "
                                    "G-SPEND-AOS-NAMES covers only the names/presence part against the stand-in"),
    "G-ON-REAL-WHEEL": _ni("lifecycle", "G-ON-HOOKS and the ON arm of G-SPEND-N run the kit's stand-in hooks and "
                                        "proxy (D-AOS), not the real Agent OS hooks and proxy; the real-hook nonce "
                                        "proof and the real-proxy request-count replay need the wheel venv"),
    "G-SEC04-M6": _ni("paid-door", "the SEC-04 cross-account services check (M6) is not built"),
}


def lifecycle():
    return sorted(n for n, g in REGISTRY.items() if g["where"] == "lifecycle")


def not_implemented():
    return sorted(n for n, g in REGISTRY.items() if g["status"] == NOT_IMPLEMENTED)


def paid_door_reds():
    """One red line per NOT IMPLEMENTED gate: the paid door refuses (exit 2, 0 paid calls) while this is non-empty."""
    return [f"{n} NOT IMPLEMENTED: {REGISTRY[n]['reason']}" for n in not_implemented()]
