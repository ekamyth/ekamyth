"""§6c binary pin + closed tool list, §6a names-only credentials, §5d G-MAC-ISO (T-35) and G-SEC04-M6 (T-36)."""
import hashlib
import os
import json
import shutil

import pytest

import main
import preflight as P
import spendgates as SG

# Environment-bound (2026-11-30): these two read the pinned Claude Code binary itself. Skipped, with the reason
# printed, when it is not installed at main.REAL_BINARY; never a silent skip.
NEEDS_PINNED_BINARY = pytest.mark.skipif(
    not os.path.isfile(main.REAL_BINARY),
    reason=f"environment-bound: needs Claude Code {P.PIN_VERSION} installed at {main.REAL_BINARY}")


# ---------- the binary pin (read, never executed) ----------
def _pkg(tmp_path, exe_bytes, version=P.PIN_VERSION):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "claude.exe").write_bytes(exe_bytes)
    (tmp_path / "package.json").write_text(json.dumps({"version": version}))
    return tmp_path / "bin" / "claude.exe"


@NEEDS_PINNED_BINARY
def test_binary_pin_real_binary_is_read_not_run():
    rec = P.binary_pin(main.REAL_BINARY)
    assert rec == {"version": "2.1.283", "sha256": P.PIN_SHA, "path": main.REAL_BINARY, "executed": False}


def test_binary_pin_wrong_bytes_or_version_refuses(tmp_path):
    (tmp_path / "a").mkdir()
    exe = _pkg(tmp_path / "a", b"not the pinned binary")
    with pytest.raises(P.Refuse, match=r"is not the pinned 2\.1\.283 \(sha256 1859583c…4ae2\)"):
        P.binary_pin(exe)
    (tmp_path / "b").mkdir()
    exe = _pkg(tmp_path / "b", b"x", version="2.1.284")
    with pytest.raises(P.Refuse, match="version 2.1.284"):
        P.binary_pin(exe)


@NEEDS_PINNED_BINARY
def test_binary_pin_one_flipped_byte_refuses(tmp_path):
    (tmp_path / "pkg" / "bin").mkdir(parents=True)
    exe = tmp_path / "pkg" / "bin" / "claude.exe"
    shutil.copyfile(main.REAL_BINARY, exe)
    (tmp_path / "pkg" / "package.json").write_text(json.dumps({"version": P.PIN_VERSION}))
    with open(exe, "r+b") as f:
        f.seek(4096)
        b = f.read(1)
        f.seek(4096)
        f.write(bytes([b[0] ^ 1]))
    with pytest.raises(P.Refuse):
        P.binary_pin(exe)


# ---------- the closed tool list ----------
def test_allowlist():
    assert P.argv_reds(SG.frozen_argv(SG.INSTR, 3)) == []
    assert P.tool_reds(["FooLoop"]) == ["unclassified tool: FooLoop"]
    assert P.tool_reds(["Workflow"]) == ["not-allowed tool advertised: Workflow"]
    assert P.tool_reds(SG.TOOLS["allowed"]) == []
    argv = SG.frozen_argv(SG.INSTR, 3)
    i = argv.index("--tools") + 1
    bad = argv[:i] + [argv[i] + ",FooLoop"] + argv[i + 1:]
    assert "unclassified tool: FooLoop" in P.argv_reds(bad)
    j = argv.index("--disallowedTools")
    assert "--disallowedTools is not the not-allowed list" in P.argv_reds(argv[:j + 1] + argv[j + 2:])


# ---------- credentials: names and presence only ----------
def test_cred_names_only(tmp_path):
    ok = P.cred_reds({"CLAUDE_CODE_OAUTH_TOKEN", "PATH"}, main.arms.ALLOW, {"HERO_TEST_MODE"})
    assert ok == []
    assert "not signed in: CLAUDE_CODE_OAUTH_TOKEN is not set" in P.cred_reds({"PATH"}, [])
    assert P.cred_reds({"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"}, []) == \
        ["a provider key is set in the job environment: ANTHROPIC_API_KEY"]
    assert P.cred_reds({"CLAUDE_CODE_OAUTH_TOKEN"}, ["HERO_TEST_UPSTREAM_BASE"]) == \
        ["HERO_TEST_UPSTREAM_BASE is in the agent's environment (proxy env only)"]
    (tmp_path / ".hero").mkdir()
    (tmp_path / ".hero" / "keys.json").symlink_to("/nonexistent")       # presence only: a dangling link still counts
    assert P.cred_reds({"CLAUDE_CODE_OAUTH_TOKEN"}, [], homes=[tmp_path]) == \
        [f"a credential file exists: {tmp_path}/.hero/keys.json"]
    assert P.proxy_env_reds({"HERO_TEST_MODE": "1", "HERO_TEST_UPSTREAM_BASE": "http://127.0.0.1:1"},
                            "http://127.0.0.1:1") == []
    assert P.proxy_env_reds({"HERO_TEST_MODE": "1", "HERO_TEST_UPSTREAM_BASE": "http://127.0.0.1:2"},
                            "http://127.0.0.1:1")


# ---------- T-35 G-MAC-ISO: a check, never a waiver ----------
PACK = {"grader_only": ["tasks/A/tests/fail_to_pass.json", "tasks/A/solution/overlay/x.py"]}


def _closed(root, **over):
    rec = {"option_id": "a", "hidden_checks": "grader-only", "acceptance_text_sha256": "e" * 64,
           "pack_sha256": "p" * 64, "wheel_sha256": "w" * 64, "t18_mac_run_id": "r18", "t33_id_aware_outcome": "fail",
           "t5_new02_run_id": "r5", "reviewer_actor_id": "test-reviewer"}
    rec.update(over)
    (root / "gates").mkdir(exist_ok=True)
    (root / "gates" / "g-mac-iso.json").write_text(json.dumps(rec))
    s = hashlib.sha256((root / "gates" / "g-mac-iso.json").read_bytes()).hexdigest()
    (root / "MANIFEST.sha256").write_text(f"{s}  gates/g-mac-iso.json\n")
    (root / "AUTHORS.json").write_text(json.dumps(["test-builder"]))
    return hashlib.sha256((root / "MANIFEST.sha256").read_bytes()).hexdigest()


def _why(root, man, action, pack=PACK, psha="p" * 64, wsha="w" * 64):
    try:
        P.g_mac_iso(action, root, psha, wsha, pack, man)
    except P.Refuse as e:
        assert str(e) == P.MAC_ISO_MSG
        return e.why
    return None


@pytest.mark.parametrize("action", P.ACTIONS)
def test_t35_states(tmp_path, action):
    man = _closed(tmp_path)
    assert _why(tmp_path, man, action) is None                                  # positive control: closed passes
    assert _why(tmp_path, "0" * 64, action) == "MANIFEST.sha256 is not the release tag's"
    assert _why(tmp_path, man, action, psha="q" * 64) == "pack sha mismatch"
    assert _why(tmp_path, man, action, wsha="q" * 64) == "wheel sha mismatch"
    assert _why(tmp_path, man, action, pack={"grader_only": ["tasks/A/environment/tests/t.py"]}).startswith(
        "grader-only claimed")
    assert _why(tmp_path, man, action, pack={}).startswith("grader-only claimed")
    for over, want in (({"t33_id_aware_outcome": "pass"}, "t33 id-aware forger did not come out FAIL"),
                       ({"reviewer_actor_id": "test-builder"}, "reviewer is an author or builder"),
                       ({"t18_mac_run_id": ""}, "a field is empty"),
                       ({"hidden_checks": "trust-me"}, "hidden_checks is neither grader-only nor option-E")):
        m = _closed(tmp_path, **over)
        assert _why(tmp_path, m, action) == want
    man = _closed(tmp_path)
    (tmp_path / "gates" / "g-mac-iso.json").write_text((tmp_path / "gates" / "g-mac-iso.json").read_text() + " ")
    assert _why(tmp_path, man, action) == "record sha is not the pinned one"
    (tmp_path / "gates" / "g-mac-iso.json").unlink()
    assert _why(tmp_path, man, action) == "record missing"


@pytest.mark.parametrize("path", ["./tasks/A/environment/t.py", "tasks/A/B/environment/t.py", "/w/tests/t.py",
                                  "tasks/A/tests/../environment/t.py", "tasks/A/tests", "tasks//tests/t.py"])
def test_t35_grader_only_is_anchored(tmp_path, path):
    """r1 P2-5: a grader-only claim holds only for tasks/<id>/(tests|solution)/… or tasks/<id>/task.toml."""
    man = _closed(tmp_path)
    assert _why(tmp_path, man, "paid-launch", pack={"grader_only": PACK["grader_only"] + [path]}).startswith(
        "grader-only claimed")


def test_t35_n3_grader_only_option_e_passes_without_set(tmp_path):
    man = _closed(tmp_path, hidden_checks="option-E")
    assert _why(tmp_path, man, "paid-launch", pack={}) is None


def test_t35_box_full_quick_refuse_and_no_waiver(capsys):
    assert main.main(["--full"]) == 2
    assert P.MAC_ISO_MSG in capsys.readouterr().out
    for flag in ("--waive", "--waive-mac-iso", "--waiver"):
        with pytest.raises(SystemExit) as e:
            main.main(["--full", flag])
        assert e.value.code == 2


# ---------- T-36 G-SEC04-M6 ----------
def test_t36_sec04():
    for action in ("publishable", "upload"):
        with pytest.raises(P.Refuse, match="SEC-04 cross-account services check"):
            P.g_sec04_m6(action, mac=False)
    with pytest.raises(P.Refuse):
        P.g_sec04_m6("paid-launch", mac=True)
    assert P.g_sec04_m6("paid-launch", mac=False) is None            # the box run is not a Mac launch
