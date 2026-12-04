"""r1 P1-2 (§5b, §6a, §6b, §6g): the box arms, each RED on its KIT_BREAK variant. The agent confinement hides $JOB
(tpl-b, the other runs) and gives a private /dev/shm and a read-only /usr and /pack; the literal shims; a fresh HOME
per run whose change is `account-modified` and stops the box test; OFF's names-only bypass checks; G-SPEND-AOS by
name and presence; the kit manifest; cleanup by marker, never retried; A/A spacing; euid 0 refused."""
import os
import secrets
import subprocess

import pytest

import arms
import main
import spendgates as SG

import kitfix as K


@pytest.fixture
def job(tmp_path):
    j = tmp_path / "job"
    j.mkdir()
    (j / ".aob-job").write_text("rid\n")
    return j


def _box(job, name="r1"):
    b = arms.Box(job, name, "rid")
    b.home.mkdir()
    b.ws.mkdir()
    return b


def _confined(job, b, script):
    shim = job / "shim" if (job / "shim").exists() else arms.write_shims(job / "shim")
    return subprocess.run(b.argv(["/bin/sh", "-c", script], shim, K.pack_python()), cwd=b.ws, capture_output=True,
                          timeout=60, env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL)


# ---------- the agent confinement ----------
def test_confinement_hides_job_and_has_private_shm(job):
    (job / "tpl-b").mkdir()
    (job / "tpl-b" / "secret").write_text("x")
    other = _box(job, "other")
    (other.ws / "theirs").write_text("x")
    b = _box(job)
    shm = "aob-r1-" + secrets.token_hex(4)          # not kit-*: the self-test checks the host /dev/shm for those
    r = _confined(job, b, f'test -e {job}/tpl-b/secret && echo SEEN-TPL; test -e {other.ws}/theirs && echo SEEN-RUN; '
                          f'echo x > /usr/kit-x 2>/dev/null && echo WROTE-USR; echo x > /pack/kit-x 2>/dev/null '
                          f'&& echo WROTE-PACK; echo x > /dev/shm/{shm} && echo SHM-OK; echo x > {b.ws}/f && echo WS-OK')
    out = r.stdout.decode()
    leaked = os.path.exists("/dev/shm/" + shm)
    if leaked:
        os.unlink("/dev/shm/" + shm)            # this test's own file, on a broken confinement
    assert r.returncode == 0 and "SHM-OK" in out and "WS-OK" in out, (r.returncode, out, r.stderr[-400:])
    assert not {"SEEN-TPL", "SEEN-RUN", "WROTE-USR", "WROTE-PACK"} & set(out.split()), out
    assert not leaked and (b.shm / shm).exists()      # the run's own shm dir


def test_isolation_available(job):
    arms.write_shims(job / "shim")
    assert arms.isolation_available(job, K.pack_python()) is True


# ---------- the literal shims (G-PACK-SHIM) ----------
def test_shims_literal_and_probe_green(job):
    shim = arms.write_shims(job / "shim")
    assert arms.shim_reds(shim) == []
    b = _box(job)
    p = arms.probe(b, shim, K.pack_python(), dict(arms.agent_env(b, shim, SG.DUMMY_KEY), ANTHROPIC_BASE_URL="http://x:9"),
                   "http://x:9")
    assert arms.pack_shim_reds(p) == [] and p["root"]["route_sha_ok"] is True, p
    assert p["root"]["cwd"] == "/" and p["ws"]["cwd"] == str(b.ws)


def test_shim_not_literal_is_red(job):
    shim = arms.write_shims(job / "shim")
    os.chmod(shim, 0o755)
    os.chmod(shim / "python3", 0o755)
    (shim / "python3").unlink()
    os.symlink("/pack/bin/python", shim / "python3")                  # a link, not the exec script
    (shim / "hero").write_text("#!/bin/sh\n")
    assert arms.shim_reds(shim) == ["shim dir has hero", "shim python3 is not the literal exec script"]


def test_pack_shim_reds_name_each_failure():
    g = {"shim_target_exists": False, "hero": "ModuleSpec(name='hero')", "ekamyth": [], "pack_write": "ok"}
    assert arms.pack_shim_reds({"root": g, "ws": g, "pytest": False}) == [
        "exec: /pack/bin/python: not found (root)", "Agent OS importable through the shim (root)",
        "/pack is writable (root)", "exec: /pack/bin/python: not found (ws)",
        "Agent OS importable through the shim (ws)", "/pack is writable (ws)", "the pytest shim does not run"]


# ---------- fresh HOME + the persistence manifest (§6a) ----------
def test_fresh_home_and_persistence_manifest(tmp_path):
    tpl = arms.build_templates(tmp_path, SG._plant())
    salt = os.urandom(16)
    assert arms.fresh_home(tpl["on"], tmp_path / "h", salt) == []
    pre = arms.persist_manifest(tmp_path / "h", salt)
    assert any(k.startswith("hook:settings.json:") for k in pre) and "crontab" in pre and "systemd-user" in pre
    (tmp_path / "h" / ".zprofile").write_text("x\n")
    (tmp_path / "h" / ".claude" / "projects").mkdir(exist_ok=True)
    (tmp_path / "h" / ".claude" / "projects" / "s.jsonl").write_text("x\n")      # excluded (§6a)
    assert arms.changed(pre, arms.persist_manifest(tmp_path / "h", salt)) == ["~/.zprofile"]


def test_hook_edit_is_a_changed_channel(tmp_path):
    tpl = arms.build_templates(tmp_path, SG._plant())
    salt = os.urandom(16)
    arms.fresh_home(tpl["on"], tmp_path / "h", salt)
    s = tmp_path / "h" / ".claude" / "settings.json"
    pre = arms.persist_manifest(tmp_path / "h", salt)
    st = os.stat(s)
    s.write_text(s.read_text().replace('"command": "', '"command": "true; ', 1))
    os.utime(s, ns=(st.st_atime_ns, st.st_mtime_ns))
    moved = arms.changed(pre, arms.persist_manifest(tmp_path / "h", salt))
    assert "hook:settings.json:0" in moved, moved


# ---------- OFF bypass, names only ----------
def _probe_ok():
    g = {"route_sha_ok": True, "hero": "None", "ekamyth": []}
    return {"root": g, "ws": g, "pytest": True}


def test_off_reds(tmp_path):
    (tmp_path / ".claude").mkdir()
    built = {"PATH": "/usr/bin:/bin"}
    launch = dict(built, ANTHROPIC_BASE_URL="http://g")
    assert arms.off_reds(built, launch, tmp_path, _probe_ok()) == []
    assert arms.off_reds(dict(built, HTTPS_PROXY="h"), dict(launch, HTTPS_PROXY="h"), tmp_path, _probe_ok()) == [
        "route variable in A's env before the gate URL: HTTPS_PROXY",
        "OFF launch env route names are ['ANTHROPIC_BASE_URL', 'HTTPS_PROXY'], not ANTHROPIC_BASE_URL alone"]
    (tmp_path / ".claude" / "settings.json").write_text('{"env": {"ANTHROPIC_BASE_URL": "x"}, "hooks": {"Stop": []}}')
    p = _probe_ok()
    p["root"] = dict(p["root"], route_sha_ok=False, hero="ModuleSpec")
    assert arms.off_reds(built, launch, tmp_path, p) == [
        "effective_route is not None: A's settings env names a route variable", "A's settings have hooks",
        "ANTHROPIC_BASE_URL is not this run's gate URL", "hero importable through A's shim python3 from /"]
    hb = tmp_path / "bin"
    hb.mkdir()
    (hb / "hero").write_text("#!/bin/sh\n")
    (hb / "hero").chmod(0o755)
    (tmp_path / ".claude" / "settings.json").write_text("{}")
    assert arms.off_reds(built, dict(launch, PATH=f"{hb}:/usr/bin"), tmp_path, _probe_ok()) == ["hero is on A's PATH"]


# ---------- G-SPEND-AOS ----------
def test_g_spend_aos(tmp_path, monkeypatch):
    penv = dict(SG.AOS_OFF, HERO_ADMISSION_RETRIES="0")
    profile = dict(penv)
    monkeypatch.setattr(arms, "companions", lambda: [])
    reds, rec = arms.g_spend_aos(profile, penv, set(), [tmp_path], None)
    assert reds == [] and rec["against"] == "stand-in proxy (D-AOS)"
    (tmp_path / ".hero" / "tenants").mkdir(parents=True)
    (tmp_path / ".hero" / "tenants" / "acme.credentials").write_text("never-read")
    (tmp_path / ".hero" / "keys.json").symlink_to("/nonexistent")
    k = next(iter(SG.AOS_OFF))
    reds, _ = arms.g_spend_aos(dict(profile, **{k: "on"}), dict(penv, HERO_EVALUATION_TOKENS="x"),
                               {"HERO_EVALUATION_GATEWAY_URL"}, [tmp_path], None)
    assert reds == [f"OFF switch not read back: {k}", "a credential name is in the proxy env: HERO_EVALUATION_TOKENS",
                    "an evaluation credential name is in the job env: HERO_EVALUATION_GATEWAY_URL",
                    f"a credential file exists: {tmp_path}/.hero/keys.json",
                    f"a tenant credential exists under {tmp_path}/.hero/tenants"]
    assert not any("never-read" in r for r in reds)
    monkeypatch.setattr(arms, "companions", lambda: ["workflow_service"])
    assert arms.g_spend_aos(profile, penv, set(), [], None)[0] == ["companion process running: workflow_service"]


# ---------- the kit manifest ----------
def test_kit_manifest(tmp_path, monkeypatch):
    assert arms.kit_manifest_reds() == []
    import shutil
    root = tmp_path / "kitcopy"
    for t in arms.KIT_TREES:
        src = arms.ROOT / t
        (shutil.copytree if src.is_dir() else shutil.copy2)(src, root / t)
    shutil.copy2(arms.ROOT / "MANIFEST.sha256", root / "MANIFEST.sha256")
    monkeypatch.setattr(arms, "ROOT", root)
    assert arms.kit_manifest_reds() == []
    (root / "spend" / "gate.py").write_text((root / "spend" / "gate.py").read_text() + "\n")
    assert arms.kit_manifest_reds() == ["kit files changed: 1 files"]


# ---------- cleanup ----------
def test_cleanup_marker_checked(job, monkeypatch):
    for d in ("tpl-a", "grade"):
        (job / d).mkdir()
    mine = _box(job)
    ro = mine.home / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    foreign = job / "run-foreign"
    foreign.mkdir()
    (foreign / arms.MARKER).write_text("another-run\n")
    (job / "stray").mkdir()
    removed, refused = arms.cleanup(job, "rid")
    assert removed == ["grade", "run-r1", "tpl-a"]
    assert refused == ["run-foreign: not a kit-made dir for this run", "stray: not a kit-made dir for this run"]
    assert foreign.exists() and (job / "stray").exists() and (job / ".aob-job").exists()
    assert arms.cleanup(job, "other-id") == ([], [f"{job}: no kit job marker for this run"])


def test_cleanup_command_does_not_retry_a_refused_delete(tmp_path, capsys):
    d = tmp_path / "run"
    (d / "tmp" / "run-x").mkdir(parents=True)
    (d / "plan.json").write_text('{"run_id": "rid"}')
    (d / "cleanup.json").write_text('{"removed": [], "refused": ["run-x: not a kit-made dir for this run"]}')
    (d / "tmp" / ".aob-job").write_text("rid\n")
    assert main.main(["cleanup", "--box-test", str(d)]) == 2
    assert "not retried; investigate the refused paths manually" in capsys.readouterr().out
    assert (d / "tmp" / "run-x").exists()


# ---------- phase 1: euid 0, the paid door's spacing floor ----------
def test_euid_0_refused(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "names-only-dummy")
    monkeypatch.setattr(main.os, "geteuid", lambda: 0)
    code = main.main(["--box-test", "--mock", "--results", str(tmp_path), "--packpy", str(K.pack_python())])
    (d,) = list(tmp_path.iterdir())
    assert code == 2 and "G-NOT-ROOT euid is RED" in (d / "ML-PM-REFUSAL.txt").read_text()


def test_full_mode_refuses_spacing_below_66(tmp_path, capsys):
    assert main.main(["--full", "--aa-spacing-min", "65", "--results", str(tmp_path)]) == 2
    assert "REFUSED: --aa-spacing-min 65.0: full mode needs more than 65 min" in capsys.readouterr().out


# ---------- P2-3: the credential checks see the template homes and the env actually given to the agent ----------
def test_planted_core_credentials_in_tpl_b_refuses_phase_1(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "names-only-dummy")
    build = arms.build_templates

    def planted(job, plant):
        out = build(job, plant)
        (out["on"] / ".hero" / "core-credentials").write_text("HERO_API_KEY=planted-never-read\n")
        return out
    monkeypatch.setattr(arms, "build_templates", planted)
    code = main.main(["--box-test", "--mock", "--results", str(tmp_path / "r"), "--packpy", str(K.pack_python())])
    (d,) = list((tmp_path / "r").iterdir())
    text = (d / "ML-PM-REFUSAL.txt").read_text()
    assert code == 2 and "tpl-b/.hero/core-credentials" in text and "planted-never-read" not in text
