"""run_pair.py §1h: Claude Code 2.1.330 hides --max-turns from --help. A hidden
VALUE flag passes the arm pre-flight only on the parse probe (`claude -p <flag>`, no value: exactly `error: option
'<flag> <...>' argument missing`); anything else, a hidden boolean flag, or a probe that hangs past 10 s refuses.
$0: a fake `claude` executable under a tmp home; aob-arm's real check and probe verbs run it; run_pair's real
preflight() reads what they return. No sudo, no network, no model."""
import hashlib
import importlib.machinery
import importlib.util
import json
import time
from pathlib import Path

import pytest

MAC = Path(__file__).resolve().parent.parent / "mac_smoke"


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RP = _load("run_pair", MAC / "run_pair.py")
ARM = _load("aob_arm", MAC / "cmd" / "aob-arm")

FAKE = r'''#!/usr/bin/python3
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(here, "cfg.json")))
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
a = sys.argv[1:]
if a == ["--version"]:
    print("2.1.330 (Claude Code)")
elif a == ["--help"]:
    print("Usage: claude [options] [command] [prompt]\nOptions:")
    for fl in cfg["flags"]:
        if fl not in cfg["hidden"]:
            print("  %s <x>  something" % fl)
elif len(a) == 2 and a[0] == "-p":
    if cfg["probe"] == "missing":
        sys.stderr.write("error: option '%s <turns>' argument missing\n" % a[1])
    elif cfg["probe"] == "unknown":
        sys.stderr.write("error: unknown option '%s'\n" % a[1])
    else:
        time.sleep(60)
    sys.exit(1)
else:
    sys.exit(2)
'''


@pytest.fixture
def arm_home(tmp_path):
    """-> make(hidden, probe): a fake arm home (its claude, its pinned pytest) and the calls its claude saw."""
    home = tmp_path / "noaos"
    b = home / ".local" / "bin"
    b.mkdir(parents=True)
    (home / "aob-pytest" / f"pytest-{RP.PYTEST_VERSION}.dist-info").mkdir(parents=True)
    (b / "claude").write_text(FAKE)
    (b / "claude").chmod(0o755)

    def make(hidden, probe):
        (b / "cfg.json").write_text(json.dumps({"flags": RP.FLAGS, "hidden": hidden, "probe": probe}))
        return str(home), lambda: [json.loads(x) for x in (b / "calls.jsonl").read_text().splitlines()]
    return make


def preflight(monkeypatch, home):
    """run_pair.preflight for noaos, each arm step answered by aob-arm's real verb (in-process, as noaos, this home).
    -> (the failures about --help or the probe, the verbs sent, every arm step's argv)."""
    verbs, argvs = [], []

    def runner(argv, stdin=b"", timeout=None):
        if argv[:1] == [RP.SUDO] and argv[1:] in (["-v"], ["-n", "-v"]):
            return 0, b"", b""
        argvs.append(list(argv))
        req = json.loads(stdin)
        verbs.append(req["verb"])
        out = ARM.VERBS[req["verb"]]("noaos", home, "/bin/zsh", req)
        return 0, json.dumps(out).encode() + b"\n", b""
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)      # the CMD walk is its own tests' (it needs the Mac paths)
    bad, _, _ = RP.preflight(runner, "noaos", subscription=True)
    return [x for x in bad if "--help" in x], verbs, argvs


# (a) hidden --max-turns + the 'argument missing' probe -> PASS
def test_a_hidden_value_flag_with_the_argument_missing_probe_passes(arm_home, monkeypatch):
    home, calls = arm_home(["--max-turns"], "missing")
    bad, verbs, argvs = preflight(monkeypatch, home)
    assert bad == []
    assert verbs == ["check", "probe"] and argvs == [RP.arm_argv("noaos")] * 2   # the same launcher + env -i path
    assert calls() == [["--version"], ["--help"], ["-p", "--max-turns"]]          # no value, nothing else run


# (b) hidden + 'unknown option' -> FAIL, naming the probe
def test_b_hidden_value_flag_with_unknown_option_fails(arm_home, monkeypatch):
    home, calls = arm_home(["--max-turns"], "unknown")
    bad, verbs, _ = preflight(monkeypatch, home)
    assert verbs == ["check", "probe"] and len(bad) == 1
    assert "does not list --max-turns, and its parse probe `claude -p --max-turns`" in bad[0]
    assert "unknown option" in bad[0] and "rc 1" in bad[0]


# (c) listed -> PASS unchanged: no probe at all
def test_c_listed_flags_pass_unchanged_with_no_probe(arm_home, monkeypatch):
    home, calls = arm_home([], "unknown")
    bad, verbs, _ = preflight(monkeypatch, home)
    assert bad == [] and verbs == ["check"] and calls() == [["--version"], ["--help"]]


# (d) a hidden boolean flag -> FAIL, never probed
@pytest.mark.parametrize("flag", ["--verbose", "-p"])
def test_d_hidden_boolean_flag_fails_without_a_probe(arm_home, monkeypatch, flag):
    home, calls = arm_home([flag], "missing")
    bad, verbs, _ = preflight(monkeypatch, home)
    assert bad == [f"noaos: `claude --help` does not list {flag} (a boolean flag: no model-free probe can show it)"]
    assert verbs == ["check"] and calls() == [["--version"], ["--help"]]


# (e) the probe hanging -> FAIL after 10 s
def test_e_a_hanging_probe_fails_after_10_s(arm_home, monkeypatch):
    home, calls = arm_home(["--max-turns"], "hang")
    t = time.monotonic()
    bad, verbs, _ = preflight(monkeypatch, home)
    took = time.monotonic() - t
    assert 10 <= took < 30, took
    assert ARM.PROBE_S == RP.PROBE_S == 10
    assert len(bad) == 1 and "parse probe `claude -p --max-turns`" in bad[0] and "timeout after 10 s" in bad[0]


@pytest.mark.parametrize("out,rc", [
    ("error: option '--max-turns <turns>' argument missing", 0),              # exit 0 is no parse error
    ("error: option '--max-turns <turns>' argument missing\nmore\n", 1),      # not the whole output
    ("x error: option '--max-turns <turns>' argument missing\n", 1),
    ("error: option '--model <turns>' argument missing\n", 1),               # another flag's message
    ("error: option '--max-turns' argument missing\n", 1),                   # no <...>
    ("", 1), ("timeout after 10 s", None)])
def test_only_the_exact_message_with_a_nonzero_exit_passes(monkeypatch, out, rc):
    def runner(argv, stdin=b"", timeout=None):
        if argv[:1] == [RP.SUDO] and argv[1:] in (["-v"], ["-n", "-v"]):
            return 0, b"", b""
        req = json.loads(stdin)
        if req["verb"] == "check":
            return 0, json.dumps({"user": "noaos", "version": "2.1.330 (Claude Code)", "help": "  --model <m>",
                                  "pytest": [RP.PYTEST_VERSION]}).encode(), b""
        return 0, json.dumps({"user": "noaos", "probe": {f: {"rc": rc, "out": out} for f in req["flags"]}}).encode(), b""
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)
    bad = [x for x in RP.preflight(runner, "noaos", subscription=True)[0]
           if x.startswith("noaos: `claude --help` does not list --max-turns,")]
    assert len(bad) == 1 and "parse probe" in bad[0]


@pytest.mark.parametrize("flags", [[], ["--max-turns=5"], ["-p"], ["x"], ["--max-turns", 3], "--max-turns",
                                   ["--a"] * 17])
def test_the_probe_verb_refuses_anything_but_bare_long_flags(flags, tmp_path):
    with pytest.raises(SystemExit) as e:
        ARM.probe("noaos", str(tmp_path), "/bin/zsh", {"verb": "probe", "flags": flags})
    assert e.value.code == 97


def test_value_flags_are_flags_and_the_pin_is_the_command():
    assert set(RP.VALUE_FLAGS) <= set(RP.FLAGS) and not {"-p", "--verbose"} & set(RP.VALUE_FLAGS)
    assert ARM.VERBS["probe"] is ARM.probe
    assert hashlib.sha256((MAC / "cmd" / "aob-arm").read_bytes()).hexdigest() == RP.CMD_SHA256
