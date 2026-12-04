"""T-32: G-SPEND-N executed over the 45-source S-table (GREEN as built, every mutation RED with its own line) and
G-ON-HOOKS executed with nonces (GREEN as built; noop, hollow and ctx-only RED). $0: replays against the loopback mock."""
import json
from concurrent.futures import ThreadPoolExecutor

import shutil

import pytest

import spendgates as SG

# Environment-bound (2026-11-30): G-SPEND-N and G-ON-HOOKS run the stub agent, whose shell prefix is Linux
# `unshare`. Skipped with the reason printed where it is absent; never a silent skip.
NEEDS_UNSHARE = pytest.mark.skipif(shutil.which("unshare") is None,
                                   reason="environment-bound: the stub agent's shell sandbox needs Linux unshare (the box test machine); macOS has none")


@NEEDS_UNSHARE
def test_t32_g_spend_n_green_as_built(tmp_path):
    green, rec = SG.g_spend_n(tmp_path)
    assert green, rec["summary"]
    assert rec["summary"].startswith("G-SPEND-N: GREEN; sites in fixture 45, enumerated 45")
    assert rec["T_box"] == 1 and all(v == [] for v in rec["checks"].values())
    assert json.loads((tmp_path / "g-spend-n.json").read_text())["run_id"] == rec["run_id"]


def test_t32_every_mutation_red_with_its_line():
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(SG.MUTATIONS, ex.map(SG.run_mutation, SG.MUTATIONS)))
    bad = {k: v for k, v in got.items() if not v[0]}
    assert not bad, bad
    for k in ("drop-source", "drop-replay", "on-hooks-noop"):           # the three the item names
        assert got[k][1].startswith(SG.MUTATIONS[k][1])


@NEEDS_UNSHARE
@pytest.mark.parametrize("mode,want", [(None, None), ("noop", "hooks exit 0 but inject nothing"),
                                       ("hollow", "hooks exit 0 but inject nothing"),
                                       ("ctx-only", "remediation not injected")])
def test_t32_g_on_hooks(tmp_path, mode, want):
    green, rec = SG.g_on_hooks(tmp_path, mode=mode)
    assert green == (want is None) and rec["red"] == ([want] if want else [])
    if want is None:
        assert rec["hooks_exit_0"] and rec["n_ctx_body_indexes"][0] == 0 and rec["n_rem_after_tool_output"]
