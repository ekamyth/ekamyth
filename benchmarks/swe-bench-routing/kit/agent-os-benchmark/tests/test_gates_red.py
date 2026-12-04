"""r2 NO-FALSE-GREEN: one test per IMPLEMENTED gate (kit/gates.py REGISTRY `red_test`), each calling the gate's real check
on a broken input and requiring RED (a non-empty list of reds / a refusal). Where cheap, a positive control shows the
same check green on a good input, so the test cannot pass by the check being always-red."""
import shutil
import types

import pytest

import arms
import gate as G
import gates
import main
import packpy
import preflight as P
import selftest

# Environment-bound (2026-11-30): G-ON-HOOKS runs the stub agent, whose shell prefix is Linux `unshare`.
NEEDS_UNSHARE = pytest.mark.skipif(shutil.which("unshare") is None,
                                   reason="environment-bound: the stub agent's shell sandbox needs Linux unshare (the box test machine); macOS has none")
import spendgates as SG

import kitfix as K
from test_gate import Up, _post


def test_red_not_root():
    assert arms.root_reds(0) and arms.root_reds(1000) == []


def test_red_kit_manifest(tmp_path, monkeypatch):
    root = tmp_path / "kitcopy"
    for t in arms.KIT_TREES:
        src = arms.ROOT / t
        (shutil.copytree if src.is_dir() else shutil.copy2)(src, root / t)
    shutil.copy2(arms.ROOT / "MANIFEST.sha256", root / "MANIFEST.sha256")
    monkeypatch.setattr(arms, "ROOT", root)
    assert arms.kit_manifest_reds() == []
    with open(root / "kit" / "arms.py", "a") as f:
        f.write("# edited\n")
    assert arms.kit_manifest_reds()


def test_red_binary_pin(tmp_path):
    (tmp_path / "bin").mkdir()
    exe = tmp_path / "bin" / "claude.exe"
    exe.write_bytes(b"not the pinned binary")
    (tmp_path / "package.json").write_text('{"version": "2.1.283"}')
    assert main.binary_reds(str(exe), {})
    assert main.binary_reds(str(tmp_path / "missing"), {})


def test_red_tools():
    assert P.argv_reds(SG.frozen_argv(SG.INSTR, 3)) == []
    assert P.argv_reds(SG._argv_with(add=("Workflow",))(SG.INSTR, 3))


def test_red_toolcred(tmp_path):
    assert P.cred_reds({"ANTHROPIC_API_KEY"}, [])
    (tmp_path / ".hero").mkdir()
    (tmp_path / ".hero" / "keys.json").write_text("never-read")
    assert arms.key_store_reds([tmp_path])


def test_red_200k_pin():
    assert SG.pin_static(SG.FROZEN_ENV) == [] and SG.pin_static({})


def test_red_pack_py(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "python").symlink_to("/usr/bin/true")      # runs, prints nothing: the check can't read a verdict
    assert main.pack_py_reds(tmp_path, {})


def test_red_arms(tmp_path):
    assert arms.isolation_available(tmp_path, tmp_path / "no-such-packpy") is False


def test_red_pack_shim(tmp_path):
    assert arms.shim_reds(arms.write_shims(tmp_path / "s")) == []
    (tmp_path / "s").chmod(0o755)
    (tmp_path / "s" / "hero").write_text("#!/bin/sh\n")
    assert arms.shim_reds(tmp_path / "s")
    good = {"shim_target_exists": True, "hero": "None", "ekamyth": [], "pack_write": "denied"}
    ok = {"root": good, "ws": good, "pytest": True}
    assert arms.pack_shim_reds(ok) == []
    assert arms.pack_shim_reds(dict(ok, pytest=False))
    assert arms.pack_shim_reds(dict(ok, ws=dict(good, hero="<module>")))
    assert arms.pack_shim_reds(dict(ok, root=dict(good, pack_write="allowed")))
    assert arms.pack_shim_reds({"error": "probe failed"})


def test_red_spend_aos_names(tmp_path, monkeypatch):
    monkeypatch.setattr(arms, "companions", lambda: [])
    penv = dict(SG.AOS_OFF, HERO_ADMISSION_RETRIES="0")
    assert arms.g_spend_aos(dict(penv), penv, set(), [], None)[0] == []
    k = next(iter(SG.AOS_OFF))
    assert arms.g_spend_aos(dict(penv, **{k: "on"}), penv, set(), [], None)[0]


def test_red_selftest():
    assert main.selftest_reds({"rows": {"r": 1}, "fails": []}) == []
    assert main.selftest_reds({"rows": {"r": 1}, "fails": ["a forger passed"]})
    assert main.selftest_reds({"rows": {}, "fails": []})


def test_red_trusted_pass():
    assert selftest.trusted_pass_reds({"rows": {}, "fails": []})
    assert selftest.trusted_pass_reds({"rows": {"HONEST": {"reward": 1}}, "fails": []})


@NEEDS_UNSHARE
def test_red_on_hooks(tmp_path):
    assert main.on_hooks_reds(types.SimpleNamespace(dir=tmp_path), None) == []
    assert main.on_hooks_reds(types.SimpleNamespace(dir=tmp_path), "noop")


def test_red_spend_n(tmp_path, monkeypatch):
    real = SG.g_spend_n
    monkeypatch.setattr(SG, "g_spend_n", lambda d: real(d, **SG.MUTATIONS["drop-source"][0]()))
    reds = main.spend_n_reds(types.SimpleNamespace(dir=tmp_path))[0]
    assert reds and any("on:remediate-stop" in r for r in reds)


def test_red_pack():
    assert main.pack_reds("a", "a", []) == []
    assert main.pack_reds("a", "b", [])
    assert main.pack_reds(None, None, ["tasks/T-a/instruction.md"])


def test_red_pack_check():
    assert main.survivor_reds(["T-a"]) == [] and main.survivor_reds([])


def test_red_off_bypass():
    assert main.off_bypass_reds("r", 3, 3) == [] and main.off_bypass_reds("r", 2, 3)


def test_red_spend_req(tmp_path):
    u = Up(str(tmp_path / "gate.jsonl"))
    try:
        u.release.set()
        with G.Gate(str(tmp_path / "gate.jsonl"), upstream=u.url) as g:
            assert _post(g.url, ("Bash", "Read"))[0] == 200
            assert _post(g.url, ("Bash", "Workflow"))[0] == 400
    finally:
        u.close()


def test_red_req_ceil(tmp_path):
    u = Up(str(tmp_path / "gate.jsonl"))
    try:
        u.release.set()
        with G.Gate(str(tmp_path / "gate.jsonl"), upstream=u.url, ceiling=1) as g:
            assert _post(g.url)[0] == 200
            assert _post(g.url)[0] == 400
    finally:
        u.close()


def test_red_mac_iso(tmp_path):
    with pytest.raises(P.Refuse):
        P.g_mac_iso("paid-launch", tmp_path, None, None, {}, None)


def test_red_phase5(tmp_path):
    run = main.Run(K.args(tmp_path / "res", mock=False))
    with pytest.raises(main.Exit) as e:
        main.phase5(run, None, [], [], 1)
    txt = "\n".join(e.value.lines)
    assert e.value.code == 2 and main.SPEND_RULE in txt
    assert all(r in txt for r in gates.paid_door_reds())
