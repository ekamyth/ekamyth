"""run_pair.py §1l (v1.11, --api-key; the operator, 2026-11-27): the A/B run on REAL API KEYS. Each arm's claude
authenticates through the apiKeyHelper the operator places; the kit never reads the key. $0 and hermetic: the real
main(), preflight(), api_key_preflight(), Watch, aob-arm's key_helper and proof_replay, with fake runners, a fake pack,
a fake arm stream and tmp homes; nothing runs sudo, `security`, Claude Code or a provider.
One test (or more) per requirement: 1 the mode + exclusivity; 2a the helper (and the auth source); 2b the
keychain's two non-secret attributes and every refusal; 3 the run window and keys in run.json; 4 the Console
cross-check; 5 the Run 2/3 ids file; 6 the checks back ON; and a mutation control (the same-workspace refusal).
§1l.6 (Run 4, v1.12): arm B's proxy LaunchAgent env by key NAME (aob-arm proxy_env, run in-process against a tmp home
with a real plist) and the first task's init-event MCP parity, each refusal, and one mutation control per assert."""
import calendar
import hashlib
import importlib.machinery
import importlib.util
import json
import plistlib
import re
import sqlite3
import subprocess
import time
from decimal import Decimal as D
from pathlib import Path

import pytest

import test_swebench as TS

KIT = Path(__file__).resolve().parent.parent
RPP = KIT / "mac_smoke" / "run_pair.py"
FABLE = "claude-fable-5-2"
fx = TS.fx                                                        # the SWE-bench fixture (fake docker + harness)


def _load(name, path, old=None, new=None):
    src = path.read_text()
    if old is not None:
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    spec = importlib.util.spec_from_loader(name, loader=None, origin=str(path))
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = str(path)
    exec(compile(src, str(path), "exec"), mod.__dict__)
    return mod


RP = _load("run_pair", RPP)
ARM = _load("aob_arm", KIT / "mac_smoke" / "cmd" / "aob-arm")
PR = _load("proof_replay", KIT / "mac_smoke" / "proof_replay.py")

# The 20 Run 1 ids, in order (aob-run/swe/RUN1-IDS.txt, used by Run 2 and Run 3): sha256 626a5231....
RUN1_IDS = ["django__django-12209", "django__django-11551", "django__django-13810", "sympy__sympy-23824",
            "astropy__astropy-13977", "matplotlib__matplotlib-24870", "django__django-12308", "django__django-13590",
            "django__django-16901", "django__django-11848", "scikit-learn__scikit-learn-14053", "django__django-15731",
            "astropy__astropy-7671", "django__django-12774", "django__django-11292", "sympy__sympy-19783",
            "sympy__sympy-18189", "django__django-11532", "sympy__sympy-13372", "django__django-11734"]
RUN1_SHA = "626a5231afd76d9d2f0b7abee03d53dbb3a8c8babd509e8a34d9fb232b918928"


def dump(label='"Ekamyth AB noaos"', comment='"ab-noaos"'):
    """What `security find-generic-password -s <svc>` (no -w) prints: the attributes, never the secret."""
    lines = ['keychain: "/Users/x/Library/Keychains/login.keychain-db"', "version: 512", 'class: "genp"',
             "attributes:", '    0x00000007 <blob>=%s' % label, '    "acct"<blob>="x"',
             '    "cdat"<timedate>=0x32303236  "20261127000000Z\\000"', '    "desc"<blob>=<NULL>',
             '    "icmt"<blob>=%s' % comment, '    "svce"<blob>="ekamyth-ab-x"']
    return ("\n".join(lines) + "\n").encode()


GOOD = {"noaos": dump(), "yesaos": dump('"Ekamyth AB yesaos"', '"ab-yesaos"')}


# What aob-arm's proxy_env answers for an as-shipped arm B with no floor and neither EXACT key (§1l.6a).
PENV_OK = {"plist": "ok", "keys": ["HERO_HOME", "HERO_NATIVE_SESSION_AUTH", "HERO_ROUTE_CLASSIFY"],
           "equals": {"HERO_ROUTE_MAIN_TURNS": None, "HERO_MAIN_SHAPE_ACT": None}, "floor": {},
           "running": {"state": "ok", "started_utc": "2026-11-27T17:00:00Z", "plist_mtime_utc": "2026-11-27T16:00:00Z",
                       "started_after_plist": True}}
# What aob-arm's upstream_creds answers for a proxy holding no credential of its own (§1l.6c).
CREDS_OK = {"plist": "ok", "hero_home": "default", "relocated": [], "api_key_env": 0,
            "keys_json": {"state": "absent", "count": 0}, "pool": {"state": "absent", "count": 0},
            "oauth": {"state": "absent", "count": 0}}
# What aob-arm's served_creds answers for 4 dispatched calls all served by one credential (§1l.6d).
SERVED_OK = {"state": "ok", "tokens": ["3f2a9c1e"] * 4, "modes": ["byo_key"]}
PID = "48213"                                    # the fake listener's pid: it must never leave aob-arm


class FakeSh:
    """aob-arm's sh() (lsof, then ps lstart), faked: nothing real runs. pids: lsof -t's output; offset: the listener's
    start in seconds from NOW (the tests write the plist just before, so +120 is later than its mtime, -120 earlier)."""

    def __init__(self):
        self.pids, self.offset, self.calls = PID + "\n", 120, []

    def __call__(self, argv, env):
        self.calls.append(argv)
        assert env["LC_ALL"] == "C" and "PATH" in env
        if argv[0] == ARM.LSOF:
            assert argv == [ARM.LSOF, "-nP", "-iTCP:8084", "-sTCP:LISTEN", "-t"], argv
            return subprocess.CompletedProcess(argv, 0 if self.pids.strip() else 1, self.pids.encode(), b"")
        assert argv == [ARM.PS, "-o", "lstart=", "-p", self.pids.split()[0]], argv
        out = time.strftime(ARM.LSTART, time.localtime(time.time() + self.offset))
        return subprocess.CompletedProcess(argv, 0, out.encode() + b"\n", b"")


@pytest.fixture(autouse=True)
def fake_sh(monkeypatch):
    """Hermetic: every aob-arm module the tests load (this file's and test_swebench's) gets the fake lsof/ps."""
    f = FakeSh()
    monkeypatch.setattr(ARM, "sh", f)
    monkeypatch.setattr(TS.ARM, "sh", f)
    return f


class Runner:
    """The operator-side runner: the launcher's `true` answers 0; the keychain read answers dumps[user] (or rc); the
    proxy_env verb answers PENV_OK, or, given home, runs aob-arm's own proxy_env in-process against that tmp home; the
    check verb answers helpers[user] (default RP.HELPER, the keychain form); key_meta, given homes[user], runs aob-arm's
    own key_meta in-process against that tmp home, else answers that there is no key file."""

    def __init__(self, dumps=None, rc=None, home=None, served=None, helpers=None, homes=None):
        self.dumps, self.rc, self.argvs, self.home, self.out = dict(GOOD, **(dumps or {})), rc or {}, [], home, []
        self.served = served
        self.helpers = dict({u: RP.HELPER % u for _, u in RP.ARMS}, **(helpers or {}))
        self.homes = homes or {}

    def __call__(self, argv, stdin=b"", timeout=None):
        self.argvs.append(argv)
        if any(b'"%s"' % v in stdin for v in (b"check", b"key_meta")):
            arm = next(u for _, u in RP.ARMS if any(u in a for a in argv))
            if b'"check"' in stdin:
                out = {"user": arm, "api_key_helper": self.helpers[arm]}
            elif arm in self.homes:
                out = ARM.key_meta(arm, str(self.homes[arm]), "/bin/sh", json.loads(stdin))
            else:
                out = {"user": arm, "key_file": {"present": False}, "meta": None}
            return 0, (json.dumps(out) + "\n").encode(), b""
        if any(b'"%s"' % v in stdin for v in (b"proxy_env", b"upstream_creds", b"served_creds")):
            req = json.loads(stdin)
            verb = req["verb"]
            canned = {"proxy_env": PENV_OK, "upstream_creds": CREDS_OK,
                      "served_creds": self.served or SERVED_OK}[verb]
            got = getattr(ARM, verb)("yesaos", str(self.home), "/bin/sh", req) if self.home else \
                {"user": "yesaos", verb: canned}
            self.out.append(json.dumps(got, sort_keys=True))
            return 0, self.out[-1].encode() + b"\n", b""
        if RP.KEYCHAIN in argv or any(RP.KEYCHAIN in a for a in argv):
            user = next(u for _, u in RP.ARMS if any(f"ekamyth-ab-{u}" in a for a in argv))
            return (self.rc[user], b"", b"security: SecKeychainSearchCopyNext: not found") if user in self.rc \
                else (0, self.dumps[user], b"")
        return 0, b"", b""


def keychain_preflight(runner, launcher="sudo"):
    said = []
    RP.MODE["launcher"] = launcher
    try:
        bad, keys = RP.api_key_preflight(runner, said.append)
    finally:
        RP.MODE["launcher"] = "sudo"
    return bad, keys, "\n".join(said)


# ---- check 1: --api-key, exclusive with --subscription / --no-subscription ------------------------------------------

@pytest.mark.parametrize("other", ["--subscription", "--no-subscription"])
def test_api_key_with_a_subscription_flag_refuses(other, capsys):
    with pytest.raises(SystemExit) as e:
        RP.main(["--api-key", other, "--tasks", "x", "--pack", "y"], runner=None, spawn=None)
    assert e.value.code == 2 and "exclusive" in capsys.readouterr().err


def test_subscription_stays_the_default():
    a = RP.argparse.Namespace(api_key=False)
    rec = {}
    assert RP.auth_setting(a, rec, {}).startswith("OFF under --subscription") and rec == {"auth": "subscription"}


# ---- check 2(a): the helper string, exactly, and a subscription fallback refused --------------------------------------

def test_aob_arm_reports_only_the_expected_helper(tmp_path):
    f = tmp_path / "settings.json"
    want = "/usr/bin/security find-generic-password -s ekamyth-ab-noaos -w"
    assert ARM.HELPER % "noaos" == RP.HELPER % "noaos" == want
    f.write_text(json.dumps({"apiKeyHelper": want, "env": {"X": "1"}}))
    assert ARM.key_helper(str(f), "noaos") == want
    assert ARM.key_helper(str(f), "yesaos") == "not the expected helper"          # the other arm's item
    f.write_text(json.dumps({"apiKeyHelper": "echo sk-ant-SECRET"}))
    assert ARM.key_helper(str(f), "noaos") == "not the expected helper"           # never the content itself
    f.write_text(json.dumps({"env": {}}))
    assert ARM.key_helper(str(f), "noaos") is None
    assert ARM.key_helper(str(tmp_path / "none.json"), "noaos") == "absent"


def check_out(user, helper):
    return {"user": user, "isolated": 1, "no_site": 1, "settings": None, "version": RP.CC_VERSION + " (Claude Code)",
            "help": " ".join(RP.FLAGS), "pytest": [RP.PYTEST_VERSION],
            "snap": {n: ("absent" if n == RP.MCP else "absent") for n in RP.PROTECTED},
            "base_url": "http://127.0.0.1:8083" if user == "yesaos" else None, "api_key_helper": helper}


def run_preflight(monkeypatch, user, helper, api_key=True):
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)
    out = json.dumps(check_out(user, helper)).encode() + b"\n"
    return RP.preflight(lambda argv, stdin=b"", timeout=None: (0, out, b""), user, subscription=True,
                        api_key=api_key)[0]


@pytest.mark.parametrize("user", ["noaos", "yesaos"])
def test_the_exact_helper_passes(monkeypatch, user):
    assert run_preflight(monkeypatch, user, RP.HELPER % user) == []


@pytest.mark.parametrize("helper,why", [("not the expected helper", "not the expected helper"),
                                        ("/usr/bin/security find-generic-password -s ekamyth-ab-yesaos -w", "yesaos"),
                                        (None, "subscription login"), ("absent", "absent")])
def test_a_wrong_or_missing_helper_refuses(monkeypatch, helper, why):
    bad = run_preflight(monkeypatch, "noaos", helper)
    assert len(bad) == 1 and "apiKeyHelper" in bad[0] and why in bad[0], bad


def test_subscription_mode_does_not_check_the_helper(monkeypatch):
    assert run_preflight(monkeypatch, "noaos", None, api_key=False) == []


def test_the_init_events_key_source_is_recorded_not_gated():
    w = RP.Watch()
    assert w(json.dumps({"type": "system", "subtype": "init", "apiKeySource": "apiKeyHelper"})) is None
    assert w.key_source == "apiKeyHelper"
    w2 = RP.Watch()
    w2(json.dumps({"type": "system", "subtype": "init"}))
    assert w2.key_source is None


# ---- check 2(b): the keychain item's two non-secret attributes -------------------------------------------------------

@pytest.mark.parametrize("launcher", ["sudo", "ssh"])
def test_distinct_keys_and_workspaces_pass_and_never_ask_for_the_secret(launcher):
    r = Runner()
    bad, keys, said = keychain_preflight(r, launcher)
    assert bad == [], bad
    assert keys == {"A": {"user": "noaos", "key_name": "Ekamyth AB noaos", "workspace": "ab-noaos"},
                    "B": {"user": "yesaos", "key_name": "Ekamyth AB yesaos", "workspace": "ab-yesaos"}}
    reads = [a for a in r.argvs if any(RP.KEYCHAIN in x for x in a)]
    assert len(reads) == 2 and all("-w" not in a and not any(" -w" in x for x in a) for a in reads)
    if launcher == "sudo":
        assert reads[0] == ["/usr/bin/sudo", "-n", "-u", "noaos", "/usr/bin/env", "-i", "HOME=/Users/noaos",
                            "PATH=/usr/bin:/bin:/usr/sbin:/sbin", "/usr/bin/security", "find-generic-password", "-s",
                            "ekamyth-ab-noaos"]
    else:
        assert reads[0][-1] == ("/usr/bin/env -i HOME=/Users/noaos PATH=/usr/bin:/bin:/usr/sbin:/sbin "
                                "/usr/bin/security find-generic-password -s ekamyth-ab-noaos")
    assert "key name 'Ekamyth AB noaos', workspace 'ab-noaos'" in said


def test_only_labl_and_icmt_are_kept():
    got = RP.key_attrs(dump('0x45414220  "EAB key"', '"ws"') + b'    "gena"<blob>="sk-ant-not-kept"\n')
    assert got == {"key_name": "EAB key", "workspace": "ws"}


def check_same_workspace(rp):
    r = Runner({"yesaos": dump('"Ekamyth AB yesaos"', '"AB-NOAOS"')})          # same workspace, another case
    rp.MODE["launcher"] = "sudo"
    bad, keys = rp.api_key_preflight(r, lambda s: None)
    assert len(bad) == 1 and "same workspace" in bad[0], bad


def test_the_same_workspace_refuses():
    check_same_workspace(RP)


def test_the_same_key_name_refuses():
    bad, _, _ = keychain_preflight(Runner({"yesaos": dump('"Ekamyth AB noaos"', '"ab-yesaos"')}))
    assert len(bad) == 1 and "same key name" in bad[0], bad


KEY_SECRET = b"SECRET-NEVER-READ"
KEY_OPENS = {"on": False, "hooked": False, "paths": []}


def key_home(root, user, mode=0o600, **meta):
    """A synthetic FILE_HELPER home, root/user: the key file (KEY_SECRET, which nothing may read) at mode, and meta.json
    holding meta (default: the operator's names for user)."""
    home = root / user
    for rel in (ARM.KEY_FILE, ARM.KEY_META):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
    (home / ARM.KEY_FILE).write_bytes(KEY_SECRET)
    (home / ARM.KEY_FILE).chmod(mode)
    (home / ARM.KEY_META).write_text(json.dumps(meta or {"key_name": user, "workspace": "Default (%s account)" % user}))
    return home


def file_runner(homes):
    return Runner(helpers={u: RP.FILE_HELPER % u for _, u in RP.ARMS}, homes=homes)


def keychain_reads(runner, user):
    return [argv for argv in runner.argvs if any(RP.KEYCHAIN in a for a in argv) and any(user in a for a in argv)]


def test_the_keychain_helper_still_reads_the_keychain_attributes():
    runner = Runner()
    bad, keys, said = keychain_preflight(runner)
    assert bad == [], bad
    assert "Ekamyth AB noaos" in repr(keys) and "Ekamyth AB yesaos" in repr(keys), keys
    assert "key source: keychain" in said and "key source: file" not in said, said
    assert all(keychain_reads(runner, u) for _, u in RP.ARMS), runner.argvs


def test_a_good_key_file_passes_by_lstat_and_meta_never_reading_the_key(tmp_path):
    runner = file_runner({u: key_home(tmp_path, u) for _, u in RP.ARMS})
    bad, keys, said = keychain_preflight(runner)
    assert bad == [], bad
    assert "key source: file" in said and "key source: keychain" not in said, said
    assert all("Default (%s account)" % u in repr(keys) for _, u in RP.ARMS) and "Ekamyth AB" not in repr(keys), keys
    assert not any(keychain_reads(runner, u) for _, u in RP.ARMS), runner.argvs
    assert KEY_SECRET.decode() not in said and KEY_SECRET.decode() not in repr(keys)


def test_a_group_readable_key_file_refuses(tmp_path):
    homes = {u: key_home(tmp_path, u, 0o644 if u == "noaos" else 0o600) for _, u in RP.ARMS}
    bad, _, _ = keychain_preflight(file_runner(homes))
    assert len(bad) == 1 and "arm A (noaos), step (b)" in bad[0] and "0600" in bad[0], bad


def test_a_key_looking_name_is_dropped_so_it_never_reaches_the_record(tmp_path):
    for i, pasted in enumerate(("sk-ant-api03-" + "A" * 90, "A" * 60)):
        ws = key_home(tmp_path / ("ws%d" % i), "noaos", key_name="noaos", workspace=pasted)
        assert ARM.key_meta("noaos", str(ws), "/bin/sh", {})["meta"] == {"key_name": "noaos", "workspace": None}
        homes = {u: key_home(tmp_path / str(i), u) for _, u in RP.ARMS}
        key_home(tmp_path / str(i), "noaos", key_name=pasted, workspace="Default (noaos account)")
        assert ARM.key_meta("noaos", str(homes["noaos"]), "/bin/sh", {})["meta"]["key_name"] is None
        bad, keys, said = keychain_preflight(file_runner(homes))
        assert len(bad) == 1 and "arm A (noaos)" in bad[0], bad
        assert not any("A" * 40 in s for s in [said, repr(keys)] + bad), (said, bad)
    for name in ("noaos", "yesaos", "Default (noaos account)", "Default (yesaos account)", "Ekamyth AB noaos"):
        home = key_home(tmp_path / "real", "noaos", key_name=name, workspace=name)
        assert ARM.key_meta("noaos", str(home), "/bin/sh", {})["meta"] == {"key_name": name, "workspace": name}


def test_key_meta_never_opens_the_key_file(tmp_path):
    import os
    import sys

    def hook(event, args):  # audit hooks cannot be removed, so this one records only while the test turns it on
        if KEY_OPENS["on"] and event == "open" and isinstance(args[0], (str, bytes)):
            KEY_OPENS["paths"].append(os.fsdecode(args[0]))
    if not KEY_OPENS["hooked"]:
        sys.addaudithook(hook)
        KEY_OPENS["hooked"] = True
    home = key_home(tmp_path, "noaos")
    KEY_OPENS["paths"], KEY_OPENS["on"] = [], True
    try:
        out = ARM.key_meta("noaos", str(home), "/bin/sh", {})
    finally:
        KEY_OPENS["on"] = False
    assert out["key_file"]["present"] and out["meta"] == {"key_name": "noaos", "workspace": "Default (noaos account)"}
    assert any(p.endswith(ARM.KEY_META) for p in KEY_OPENS["paths"]), KEY_OPENS["paths"]  # the hook sees opens
    assert not any(p.endswith(".config/ekamyth-ab/key") for p in KEY_OPENS["paths"]), KEY_OPENS["paths"]


def test_snap_never_includes_the_key_file_or_its_bytes(tmp_path):
    out = ARM.snap("noaos", str(key_home(tmp_path, "noaos")), "/bin/sh", {})
    assert sorted(out["snap"]) == sorted(ARM.PROTECTED), out
    assert KEY_SECRET.decode() not in json.dumps(out) and "ekamyth-ab" not in json.dumps(out), out


@pytest.mark.parametrize("label,comment,what", [("<NULL>", '"ab-yesaos"', "label (-l, the Console key name)"),
                                                ('"Ekamyth AB yesaos"', "<NULL>", "comment (-j, the workspace)"),
                                                ('""', '"ab-yesaos"', "label")])
def test_a_missing_attribute_refuses(label, comment, what):
    bad, keys, said = keychain_preflight(Runner({"yesaos": dump(label, comment)}))
    assert len(bad) == 1 and "arm B (yesaos), step (b)" in bad[0] and what in bad[0], bad
    assert "FAIL" in said


def test_a_missing_item_refuses():
    bad, _, _ = keychain_preflight(Runner(rc={"noaos": 44}))
    assert len(bad) == 1 and "no keychain item ekamyth-ab-noaos" in bad[0], bad


def test_mutation_control_same_workspace_goes_red_without_the_check():
    mut = _load("run_pair_mut", RPP, '(("key_name", "key name"), ("workspace", "workspace"))',
                '(("key_name", "key name"),)')
    with pytest.raises(AssertionError):
        check_same_workspace(mut)                     # the check removed: the same workspace is no longer refused


# ---- checks 1/3/6: the run through main(): run.json, rows, the checks back ON ----------------------------------------

@pytest.fixture
def run(tmp_path, monkeypatch):
    """-> go(*flags, typed=GEO_LINE): run_pair.main(--api-key) over a fake 2-task pack, every step answered here."""
    pack = tmp_path / "pack"
    (pack / "tasks").mkdir(parents=True)
    (pack / "PACK.json").write_text(json.dumps({"tasks": ["t1", "t2"], "sources": {}}))
    ids = tmp_path / "ids.txt"
    ids.write_text("t1\nt2\n")
    task = {"dir": tmp_path, "id": "t", "instr": "Fix it.", "test_files": ["test_x.py"], "f2p": [], "tops": []}
    seen = {}
    monkeypatch.setattr(RP, "load_task", lambda d, p=None: dict(task, id=Path(d).name))
    monkeypatch.setattr(RP, "env_files", lambda t: {})
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)
    monkeypatch.setattr(RP, "auth_preflight", lambda runner, say: pytest.fail("the subscription check ran"))

    def preflight(runner, user, subscription=False, api_key=False):
        seen[user] = api_key
        return [], {}, None
    monkeypatch.setattr(RP, "preflight", preflight)
    monkeypatch.setattr(RP, "snap_changes", lambda runner, start: [])
    monkeypatch.setattr(RP, "grade_arm", lambda *a, **k: ("PASS", "1/1 fail-to-pass met"))
    stamps = iter(["2026-11-27T18:00:00Z", "2026-11-27T19:30:00Z"])
    monkeypatch.setattr(RP, "utc_now", lambda: next(stamps))

    mcp = {}                                                     # §1l.6b: the init event's mcp_servers per user

    def agent(spawn, runner, user, payload, clock, gate=None, wall_s=None, watch=None):
        init = {"type": "system", "subtype": "init", "apiKeySource": "apiKeyHelper", "mcp_servers": []}
        if user in mcp:
            init = {k: v for k, v in init.items() if k != "mcp_servers"} if mcp[user] is None else \
                dict(init, mcp_servers=mcp[user])
        lines = [json.dumps(init) + "\n"]
        lines += TS_stream(FABLE)
        for line in lines:
            watch(line)
        return "".join(lines).encode(), None, 1
    monkeypatch.setattr(RP, "agent", agent)

    def go(*flags, typed=RP.GEO_LINE, dumps=None, home=None, mcp_servers=None, served=None):
        said, out = [], tmp_path / f"out{len(list(tmp_path.glob('out*')))}"
        mcp.clear()
        mcp.update(mcp_servers or {})
        rc = RP.main(["--api-key", "--tasks", str(ids), "--pack", str(pack), "--launcher", "ssh", "--out", str(out),
                      *flags], runner=Runner(dumps, home=home, served=served), ask=lambda p: typed,
                     say=said.append, spawn=None)
        rj = json.loads((out / "run.json").read_text()) if (out / "run.json").exists() else None
        res = out / "results.jsonl"
        rows = [json.loads(x) for x in res.read_text().splitlines()] if res.exists() else []
        return rc, "\n".join(said), rj, rows, seen
    return go


def TS_stream(model):
    usage = {"input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    return [json.dumps({"type": "assistant", "parent_tool_use_id": None,
                        "message": {"id": "m1", "model": model, "usage": usage}}) + "\n",
            json.dumps({"type": "result", "subtype": "success", "num_turns": 1, "modelUsage": {model: {
                "inputTokens": 100, "outputTokens": 10, "cacheReadInputTokens": 0,
                "cacheCreationInputTokens": 0}}}) + "\n"]


ISO_Z = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")


def test_the_api_key_run_records_the_window_keys_and_checks(run):
    rc, said, rj, rows, seen = run("--go", "--limits-set")
    assert rc == 0, said
    assert seen == {"noaos": True, "yesaos": True}                    # 2(a): the helper checked in both arms
    assert rj["auth"] == "api-key" and rj["api_key_helper"] == RP.HELPER
    assert (rj["window_utc_start"], rj["window_utc_end"]) == ("2026-11-27T18:00:00Z", "2026-11-27T19:30:00Z")
    assert rj["api_keys"]["A"] == {"user": "noaos", "key_name": "Ekamyth AB noaos", "workspace": "ab-noaos"}
    assert rj["api_keys"]["B"]["workspace"] == "ab-yesaos"
    assert rj["checks_on"] == list(RP.API_KEY_ON) and rj["checks_off"] == list(RP.API_KEY_OFF)
    assert rj["limits_set"] is True and rj["geo_confirmed"] == RP.GEO_LINE
    assert rj["cost_basis"] == RP.COST_BASIS_API
    assert len(rows) == 4 and {r["cost_basis"] for r in rows} == {RP.COST_BASIS_API}
    assert {r["api_key_source"] for r in rows} == {"apiKeyHelper"}
    assert all(r["list_rate_cost_usd"] is not None for r in rows)    # the usage x list-rate cross-check, unchanged
    assert "Console window (UTC): 2026-11-27T18:00:00Z .. 2026-11-27T19:30:00Z" in said
    assert "on API keys" in said and "OFF under --api-key" in said


def test_the_real_clock_is_iso_z():
    assert ISO_Z.match(_load("rp_clock", RPP).utc_now())


def test_go_without_limits_set_refuses_at_0(run):
    rc, said, rj, rows, _ = run("--go")
    assert rc == 2 and "--limits-set" in said and rj is None and rows == []


def test_a_wrong_residency_line_refuses_at_0(run):
    rc, said, rj, rows, _ = run("--go", "--limits-set", typed="yes")
    assert rc == 2 and "data-residency line did not match" in said and rj is None


def test_a_shared_workspace_stops_before_task_1(run):
    rc, said, rj, rows, _ = run("--go", "--limits-set", dumps={"yesaos": dump('"other"', '"ab-noaos"')})
    assert rc == 2 and rows == [] and "same workspace" in rj["stopped"]
    assert "window_utc_start" not in rj                                # nothing ran: no window


def test_the_dry_run_names_the_checks_on_and_off(run):
    rc, said, rj, rows, _ = run()
    assert rc == 0 and "DRY RUN" in said and rj is None
    for c in RP.API_KEY_ON + RP.API_KEY_OFF:
        assert c in said


def test_item6_the_on_and_off_lists_cover_subscription_off():
    """Every check --subscription turned off is either back ON under --api-key or still OFF with its reason."""
    assert len(RP.API_KEY_ON) + len(RP.API_KEY_OFF) == len(RP.SUBSCRIPTION_OFF)
    assert any("spend limit" in c for c in RP.API_KEY_ON) and any("GEO_LINE" in c for c in RP.API_KEY_ON)
    assert any("cross-check" in c for c in RP.API_KEY_ON)


# ---- check 5: the same 20 tasks (the Run 2/3 ids file) ---------------------------------------------------------------

def test_the_run1_ids_file_is_the_one_runs_2_and_3_used():
    raw = "".join(i + "\n" for i in RUN1_IDS).encode()
    assert hashlib.sha256(raw).hexdigest() == RUN1_SHA and len(RUN1_IDS) == 20


def test_swebench_ids_run_under_api_key(fx, monkeypatch):
    """--swebench --ids under --api-key: the ids file is taken unchanged, the run's window and keys recorded."""
    monkeypatch.setattr(RP, "ensure_cmd", lambda: None)
    monkeypatch.setattr(RP, "auth_preflight", lambda r, s: pytest.fail("the subscription check ran"))
    monkeypatch.setattr(RP, "preflight", lambda r, u, subscription=False, api_key=False: ([], {}, None)
                        if api_key else pytest.fail("no helper check"))
    monkeypatch.setattr(RP.SW, "N_RUN1", 1)
    e = fx.root / "elig.json"
    order, osha = RP.SW.order(fx.insts)
    RP.SE.write(e, RP.SW.sha256(fx.dataset), osha, {TS.I3: "no-fix: x", TS.I1: "eligible", TS.I2: "gold: y"})
    ids = fx.root / "ids.txt"
    ids.write_text(TS.I1 + "\n")
    clock, said = TS.Clock(), []
    arms = TS.Arms(RP, fx.root, clock, {"noaos": "fix", "yesaos": "fix"})
    write_plist(arms.homes["yesaos"], STOCK)                          # §1l.6a: aob-arm's own verb reads it
    plain = TS.stream
    monkeypatch.setattr(TS, "stream", lambda model=FABLE: plain(model).replace(
        b'"subtype": "init"}', b'"subtype": "init", "mcp_servers": []}'))
    kc = Runner()

    def runner(argv, stdin=b"", timeout=None):
        mine = argv[-1] == RP.TRUE or any(RP.KEYCHAIN in x for x in argv)
        return kc(argv, stdin, timeout) if mine else arms(argv, stdin, timeout)
    rc = RP.main(["--swebench", str(fx.dataset), "--elig", str(e), "--ids", str(ids), "--launcher", "ssh",
                  "--api-key", "--limits-set", "--out", "out", "--go"], runner=runner, ask=lambda p: RP.GEO_LINE,
                 say=said.append, spawn=arms.spawn, clock=clock)
    rj = json.loads(Path("out/run.json").read_text())
    assert rc == 0, "\n".join(said)
    assert rj["mode"] == "swebench" and rj["auth"] == "api-key" and rj["order"] == [TS.I1] and rj["ids_file"] == str(ids)
    assert ISO_Z.match(rj["window_utc_start"]) and ISO_Z.match(rj["window_utc_end"])
    assert rj["api_keys"]["B"]["key_name"] == "Ekamyth AB yesaos"
    assert rj["arm_b_proxy_env"]["keys"] == sorted(STOCK) and rj["mcp_parity"]["ok"] is True
    assert rj["arm_b_proxy_env"]["running"]["started_after_plist"] is True
    assert (rj["arm_b_upstream_creds"]["api_key"], rj["arm_b_upstream_creds"]["oauth"],
            rj["arm_b_upstream_creds"]["pool"]) == (1, 0, 0)


# ---- check 4: the Console cross-check, within 3% per arm -------------------------------------------------------------

@pytest.mark.parametrize("kit,unpriced,console,want", [
    (10.0, 0, None, "not measured (no Console figure"),
    (10.0, 1, D("10"), "not measured (1 stream"),
    (10.29, 0, D("10"), "PASS within 3%"),
    (9.71, 0, D("10"), "PASS within 3%"),
    (10.31, 0, D("10"), "FAIL within 3%"),
    (0.0, 0, D("0"), "PASS within 3%"),
    (0.01, 0, D("0"), "FAIL within 3%")])
def test_console_check(kit, unpriced, console, want):
    assert PR.console_check(kit, unpriced, console).startswith(want)


def test_proof_replay_prints_the_cross_check_per_arm(tmp_path, capsys):
    out = tmp_path / "out"
    (out / "t1").mkdir(parents=True)
    for _, u in RP.ARMS:
        (out / "t1" / f"stream-{u}.jsonl").write_text("".join(TS_stream(FABLE)))
    (out / "run.json").write_text(json.dumps({"auth": "api-key", "window_utc_start": "2026-11-27T18:00:00Z",
                                              "window_utc_end": "2026-11-27T19:30:00Z",
                                              "api_keys": {"A": {"key_name": "kA", "workspace": "wA"},
                                                           "B": {"key_name": "kB", "workspace": "wB"}}}))
    w = RP.Watch(None, RP.run_setting(FABLE, RP.load_card(RP.RATES))["quotes"])
    for line in TS_stream(FABLE):
        w(line)
    kit = w.account(RP.parse_stream("".join(TS_stream(FABLE)).encode())[0], FABLE)[1]
    PR.main([str(out), "--console-usd-a", str(kit)])
    text = capsys.readouterr().out
    assert "window (UTC) 2026-11-27T18:00:00Z .. 2026-11-27T19:30:00Z" in text
    a = next(x for x in text.splitlines() if x.startswith("  ARM A (key 'kA'"))
    b = next(x for x in text.splitlines() if x.startswith("  ARM B (key 'kB'"))
    assert "PASS within 3%" in a and "not measured" in b and "PASS" not in b


def test_proof_replay_bills_an_incomplete_pairs_stream_too(tmp_path, capsys):
    out = tmp_path / "out"
    (out / "t1").mkdir(parents=True)
    (out / "t1" / "stream-noaos.jsonl").write_text("".join(TS_stream(FABLE)))     # arm B never ran
    PR.main([str(out), "--console-usd-a", "0"])
    a = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("  ARM A"))
    assert "1 stream(s)" in a and "FAIL within 3%" in a                # the Console bills it; $0 does not match


def test_a_negative_console_figure_refuses():
    with pytest.raises(SystemExit):
        PR.main(["x", "--console-usd-a", "-1"])


# ---- §1l.6a (Run 4): arm B's proxy LaunchAgent env, by key NAME only -----------------------------------------------

SECRET = "sk-ant-api03-FAKE-NOT-A-KEY-7f3c9e"         # a secret-looking VALUE: it must never reach any output
SHIPPED = {"HERO_HOME": "{home}/.hero", "HERO_ROUTE_CLASSIFY": "1", "HERO_NATIVE_SESSION_AUTH": SECRET}
FLOOR_KEY = "HERO_ROUTE_CODEX_AGENTIC_FLOOR_TIER"
STOCK = dict(SHIPPED, **{FLOOR_KEY: ""})     # hero/proxy/service.py::_macos_plist always writes the floor key; "" = off


def write_plist(home, env):
    """The proxy LaunchAgent as hero/proxy/service.py writes it; "{home}" in a value is the arm's (tmp) home."""
    f = Path(home) / ARM.PROXY_PLIST
    f.parent.mkdir(parents=True, exist_ok=True)
    env = {k: v.replace("{home}", str(home)) if isinstance(v, str) else v for k, v in env.items()}
    f.write_bytes(plistlib.dumps({"Label": RP.PROXY_LABEL, "ProgramArguments": ["hero", "proxy", "--port", "8084"],
                                  "EnvironmentVariables": env}))
    return home


def proxy_check(rp, tmp_path, env, main_turns=None, shape_act=None, monkeypatch=None):
    """-> (failures, record, everything printed or returned): rp's proxy_env_preflight over aob-arm's real verb."""
    home = write_plist(tmp_path / "yesaos", env) if env is not None else tmp_path / "yesaos"
    r, said = Runner(home=home), []
    rp.ensure_cmd = lambda: None
    rp.MODE["launcher"] = "sudo"
    a = rp.argparse.Namespace(arm_b_main_turns=main_turns, arm_b_shape_act=shape_act)
    bad, rec = rp.proxy_env_preflight(a, r, said.append)
    return bad, rec, "\n".join(said + bad + r.out) + json.dumps(rec)


def test_the_proxy_env_shipped_without_floor_or_exact_keys_passes(tmp_path):
    bad, rec, text = proxy_check(RP, tmp_path, SHIPPED)
    assert bad == [] and {k: rec[k] for k in ("plist", "keys", "declared", "equals", "floor")} == {
        "plist": "ok", "keys": sorted(SHIPPED), "declared": {"HERO_ROUTE_MAIN_TURNS": False, "HERO_MAIN_SHAPE_ACT": False},
        "equals": {"HERO_ROUTE_MAIN_TURNS": None, "HERO_MAIN_SHAPE_ACT": None}, "floor": {}}
    assert "HERO_NATIVE_SESSION_AUTH" in text and SECRET not in text           # the name, never the value


def check_empty_floor_passes(rp, tmp_path, value=""):
    bad, rec, text = proxy_check(rp, tmp_path, dict(SHIPPED, **{FLOOR_KEY: value}))
    assert bad == [] and rec["floor"] == {FLOOR_KEY: False} and FLOOR_KEY in rec["keys"], bad
    assert "empty (off)" in text


@pytest.mark.parametrize("value", ["", "  "])
def test_the_stock_plist_with_an_empty_floor_key_passes(tmp_path, value):
    check_empty_floor_passes(RP, tmp_path, value)                     # empty = off


def check_floor_refuses(rp, tmp_path):
    bad, rec, text = proxy_check(rp, tmp_path, dict(SHIPPED, **{FLOOR_KEY: SECRET}))
    assert len(bad) == 1 and FLOOR_KEY in bad[0] and "HERO_ROUTE_*FLOOR*" in bad[0] and "non-empty" in bad[0], bad
    assert rec["floor"] == {FLOOR_KEY: True} and SECRET not in text
    arm = json.loads(Runner(home=write_plist(tmp_path / "f2", dict(SHIPPED, **{FLOOR_KEY: SECRET})))(
        ["x"], json.dumps({"verb": "proxy_env", "expect": {}}).encode())[1])
    assert arm["proxy_env"]["floor"] == {FLOOR_KEY: True}               # a bool: no value, length or prefix


def test_a_floor_key_refuses(tmp_path):
    check_floor_refuses(RP, tmp_path)


@pytest.mark.parametrize("key", ["HERO_ROUTE_FLOOR", "HERO_ROUTE_MAIN_FLOOR_TIER"])
def test_any_route_floor_shape_with_a_value_refuses(tmp_path, key):
    bad, _, text = proxy_check(RP, tmp_path, dict(SHIPPED, **{key: "tierQ7"}))
    assert len(bad) == 1 and key in bad[0] and "tierQ7" not in text


FLOOR_LINE = "floor = [k for k, nonempty in rec[\"floor\"].items() if nonempty]"


def test_mutation_control_floor_goes_red_without_the_check(tmp_path):
    mut = _load("run_pair_mut_floor", RPP, FLOOR_LINE, "floor = []")
    with pytest.raises(AssertionError):
        check_floor_refuses(mut, tmp_path)               # the check removed: a non-empty floor is no longer refused
    old = _load("run_pair_mut_presence", RPP, FLOOR_LINE, "floor = list(rec[\"floor\"])")
    with pytest.raises(AssertionError):
        check_empty_floor_passes(old, tmp_path / "p")    # the old presence-only rule: the stock empty key refuses


@pytest.mark.parametrize("key,kw,flag", [("HERO_ROUTE_MAIN_TURNS", "main_turns", "--arm-b-main-turns"),
                                         ("HERO_MAIN_SHAPE_ACT", "shape_act", "--arm-b-shape-act")])
def test_an_exact_key_mismatch_refuses(tmp_path, key, kw, flag):
    bad, rec, text = proxy_check(RP, tmp_path, dict(SHIPPED, **{key: SECRET}), **{kw: "4"})
    assert len(bad) == 1 and key in bad[0] and "not the value " + flag in bad[0], bad
    assert rec["equals"][key] is False and rec["declared"][key] is True and SECRET not in text


@pytest.mark.parametrize("key,kw", [("HERO_ROUTE_MAIN_TURNS", "main_turns"), ("HERO_MAIN_SHAPE_ACT", "shape_act")])
def test_an_exact_key_present_but_undeclared_refuses(tmp_path, key, kw):
    bad, rec, text = proxy_check(RP, tmp_path, dict(SHIPPED, **{key: SECRET}))
    assert len(bad) == 1 and key in bad[0] and "must be ABSENT" in bad[0], bad
    assert rec["equals"][key] is False and SECRET not in text


@pytest.mark.parametrize("key,kw", [("HERO_ROUTE_MAIN_TURNS", "main_turns"), ("HERO_MAIN_SHAPE_ACT", "shape_act")])
def test_an_exact_key_declared_but_absent_refuses(tmp_path, key, kw):
    bad, rec, _ = proxy_check(RP, tmp_path, SHIPPED, **{kw: "4"})
    assert len(bad) == 1 and key in bad[0] and "is declared but" in bad[0] and rec["equals"][key] is None, bad


def test_exact_keys_equal_to_their_declarations_pass_and_only_a_bool_returns(tmp_path):
    # The declared value is a marker no timestamp can contain (it was "12", which the output's UTC times hold at 12:xx).
    env = dict(SHIPPED, HERO_ROUTE_MAIN_TURNS="zq9-mode", HERO_MAIN_SHAPE_ACT=SECRET)
    bad, rec, text = proxy_check(RP, tmp_path, env, main_turns="zq9-mode", shape_act=SECRET)
    assert bad == [] and rec["equals"] == {"HERO_ROUTE_MAIN_TURNS": True, "HERO_MAIN_SHAPE_ACT": True}
    arm_out = json.loads(Runner(home=write_plist(tmp_path / "y2", env))(
        ["x"], json.dumps({"verb": "proxy_env", "expect": {}}).encode())[1])
    assert SECRET not in json.dumps(arm_out) and "zq9-mode" not in json.dumps(arm_out)     # aob-arm returns names + bools


def test_no_readable_plist_refuses(tmp_path):
    bad, rec, _ = proxy_check(RP, tmp_path, None)
    assert len(bad) == 1 and "absent" in bad[0] and rec["plist"] == "absent", bad


def test_the_proxy_env_refusal_stops_before_task_1(run, tmp_path):
    home = write_plist(tmp_path / "yh", dict(SHIPPED, HERO_ROUTE_CODEX_AGENTIC_FLOOR_TIER=SECRET))
    rc, said, rj, rows, _ = run("--go", "--limits-set", home=home)
    assert rc == 2 and rows == [] and "HERO_ROUTE_CODEX_AGENTIC_FLOOR_TIER" in rj["stopped"]
    assert "window_utc_start" not in rj and "HERO_ROUTE_CODEX_AGENTIC_FLOOR_TIER" in rj["arm_b_proxy_env"]["keys"]
    assert SECRET not in said and SECRET not in json.dumps(rj)


def test_the_run4_flags_are_refused_only_by_the_no_subscription_task_smoke(capsys):
    # §1m (2026-11-28): Run 4 runs on subscriptions, so the Run 4 flags go with the A/B run in BOTH auth modes;
    # only the --no-subscription --task smoke (no arm-B proxy, no A/B) refuses them.
    for flag in (["--arm-b-main-turns", "3"], ["--arm-b-shape-act", "1"], ["--expect-mcp", "any"]):
        with pytest.raises(SystemExit) as e:
            RP.main(["--no-subscription", "--tasks", "x", "--pack", "y", *flag], runner=None, spawn=None)
        assert e.value.code == 2 and "not the --no-subscription --task smoke" in capsys.readouterr().err
        try:                                  # on the subscription A/B run the flag is accepted (parsing passes)
            RP.main(["--tasks", "x", "--pack", "y", *flag], runner=None, spawn=None)
        except SystemExit as e2:
            assert "not the --no-subscription --task smoke" not in capsys.readouterr().err, e2
        except Exception:
            pass                              # it gets past argument parsing and fails later on the fake paths
        capsys.readouterr()


# ---- §1l.6b (Run 4): the first task's init-event mcp_servers, identical in both arms --------------------------------

def test_watch_records_mcp_names_and_status_only():
    w = RP.Watch()
    w(json.dumps({"type": "system", "subtype": "init", "mcp_servers": [
        {"name": "zeta", "status": "connected", "tools": ["t"], "url": "https://x"}, {"name": "alpha", "status": "failed"}]}))
    assert w.mcp == [{"name": "alpha", "status": "failed"}, {"name": "zeta", "status": "connected"}]
    w2 = RP.Watch()
    w2(json.dumps({"type": "system", "subtype": "init"}))
    assert w2.mcp == "not reported" and RP.Watch().mcp is None


def rows(a, b):
    return [{"arm": "A", "task_id": "t1", "mcp_servers": a}, {"arm": "B", "task_id": "t1", "mcp_servers": b}]


X, Y = [{"name": "claude.ai Gmail", "status": "connected"}], [{"name": "other", "status": "connected"}]


def test_identical_empty_mcp_passes():
    why, rec = RP.mcp_parity(rows([], []), "none")
    assert why is None and rec["ok"] is True and (rec["A"], rec["B"], rec["task"]) == ([], [], "t1")


@pytest.mark.parametrize("a,b", [([], X), (X, []), (X, X)])
def test_non_empty_mcp_while_expected_none_refuses(a, b):
    why, rec = RP.mcp_parity(rows(a, b), "none")
    assert why and "--expect-mcp none" in why and "claude.ai Gmail" in why and rec["ok"] is False


def check_mcp_mismatch(rp):
    why, _ = rp.mcp_parity(rows(X, Y), "any")
    assert why and "differ" in why and "A: claude.ai Gmail; B: other" in why, why


def test_an_mcp_mismatch_refuses():
    check_mcp_mismatch(RP)
    assert RP.mcp_parity(rows(X, list(X)), "any")[0] is None                # --expect-mcp any: equal passes


def test_mutation_control_mcp_mismatch_goes_red_without_the_check():
    mut = _load("run_pair_mut_mcp", RPP, 'elif got["A"] != got["B"]:', "elif False:")
    with pytest.raises(AssertionError):
        check_mcp_mismatch(mut)                          # the check removed: different MCP sets are no longer refused


@pytest.mark.parametrize("a,b,what", [(None, [], "was not seen"), ([], "not reported", "did not report")])
def test_unverified_mcp_refuses(a, b, what):
    why, _ = RP.mcp_parity(rows(a, b), "any")
    assert why and "unverified" in why and what in why


def test_an_mcp_mismatch_stops_the_run_invalid_before_task_2(run):
    rc, said, rj, rows_, _ = run("--go", "--limits-set", mcp_servers={"yesaos": X})
    assert rc == 3 and "INVALID: MCP servers present" in said
    first, second = rj["order"]                                         # the seeded order: task 1, task 2
    assert [r["outcome"] for r in rows_ if r["task_id"] == second] == ["not-run: mcp-parity"] * 2
    assert len([r for r in rows_ if r["task_id"] == first and r["outcome"] == "PASS"]) == 2  # task 1's rows stand
    assert rj["mcp_parity"]["task"] == first
    assert rj["mcp_parity"]["ok"] is False and rj["mcp_parity"]["B"] == X and rj["invalid"].startswith("MCP servers")
    assert rj["stopped"].startswith("mcp-parity") and rj["window_utc_end"]


def test_identical_empty_mcp_runs_every_task(run):
    rc, said, rj, rows_, _ = run("--go", "--limits-set")
    assert rc == 0 and rj["mcp_parity"] == {"task": rj["order"][0], "expect": "none", "A": [], "B": [], "ok": True,
                                            "reason": None}
    assert "invalid" not in rj and len(rows_) == 4
    assert all(r["mcp_servers"] == [] for r in rows_) and rj["expect_mcp"] == "none"


# ---- §1l.6a (Run 4): DISK = RUNNING, the :8084 proxy started after the plist last changed --------------------------

def test_a_proxy_started_after_the_plist_passes_and_only_timestamps_leave(tmp_path, fake_sh):
    bad, rec, text = proxy_check(RP, tmp_path, STOCK)
    r = rec["running"]
    assert bad == [] and r["state"] == "ok" and r["started_after_plist"] is True, bad
    assert RP.ISO_Z.fullmatch(r["started_utc"]) and RP.ISO_Z.fullmatch(r["plist_mtime_utc"])
    assert r["started_utc"] > r["plist_mtime_utc"] and PID not in text and "lstart" not in text
    assert [c[0] for c in fake_sh.calls] == [ARM.LSOF, ARM.PS]


def check_restart_refuses(rp, tmp_path, fake_sh):
    fake_sh.offset = -120                                # the proxy started BEFORE the plist was written
    bad, rec, text = proxy_check(rp, tmp_path, STOCK)
    assert len(bad) == 1 and RP.PROXY_RESTART in bad[0] and rec["running"]["started_after_plist"] is False, bad
    assert PID not in text


def test_a_proxy_started_before_the_plist_changed_refuses(tmp_path, fake_sh):
    check_restart_refuses(RP, tmp_path, fake_sh)


def test_mutation_control_restart_goes_red_without_the_check(tmp_path, fake_sh):
    mut = _load("run_pair_mut_restart", RPP, 'elif rec["plist"] == "ok" and r["started_after_plist"] is not True:',
                "elif False:")
    with pytest.raises(AssertionError):
        check_restart_refuses(mut, tmp_path, fake_sh)     # the check removed: a stale service is no longer refused


def test_no_proxy_listening_refuses(tmp_path, fake_sh):
    fake_sh.pids = ""
    bad, rec, _ = proxy_check(RP, tmp_path, STOCK)
    assert len(bad) == 1 and "arm B proxy not running" in bad[0] and rec["running"]["state"] == "not running", bad
    assert rec["running"]["started_utc"] is None and [c[0] for c in fake_sh.calls] == [ARM.LSOF]


def test_two_listeners_refuse(tmp_path, fake_sh):
    fake_sh.pids = PID + "\n" + "48214\n"
    bad, rec, text = proxy_check(RP, tmp_path, STOCK)
    assert len(bad) == 1 and "ambiguous" in bad[0] and PID not in text, bad


# ---- §1l.6c (Run 4): exactly one upstream credential, the arm's own API key; no OAuth, no pool ----------------------

def store(path, table, rows=0):
    """A SQLite store with the owner's table name (its other columns do not matter: only COUNT(*) is asked)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path)
    c.execute(f"CREATE TABLE {table} (id TEXT, display_label TEXT, artifact_ref TEXT)")
    c.executemany(f"INSERT INTO {table} VALUES (?, ?, ?)",
                  [(f"id-{i}", f"me+{i}@example.com", SECRET) for i in range(rows)])
    c.commit()
    c.close()


def creds_check(rp, tmp_path, env=None, keys=None, pool=None, oauth=None, subscription=False):
    """-> (failures, record, everything printed or returned): rp's upstream_creds_preflight over aob-arm's real verb
    against a tmp arm home: the plist (env, default STOCK), HERO_HOME/keys.json (keys: a dict, or raw bytes), and the
    two pools (pool/oauth: a row count, or raw bytes for a broken file)."""
    home = write_plist(tmp_path / "yesaos", STOCK if env is None else env)
    hh = home / ".hero"
    hh.mkdir(exist_ok=True)
    if keys is not None:
        (hh / "keys.json").write_bytes(keys if isinstance(keys, bytes) else json.dumps(keys).encode())
    for v, name, table in ((pool, "credential_profiles.db", "credential_profile"),
                           (oauth, "native_sessions.db", "native_provider_session")):
        if isinstance(v, bytes):
            (hh / name).write_bytes(v)
        elif v is not None:
            store(hh / name, table, v)
    r, said = Runner(home=home), []
    rp.ensure_cmd = lambda: None
    rp.MODE["launcher"] = "sudo"
    bad, rec = rp.upstream_creds_preflight(r, said.append, subscription=subscription)
    return bad, rec, "\n".join(said + bad + r.out) + json.dumps(rec)


def test_exactly_one_api_key_the_arms_own_passes(tmp_path):
    bad, rec, text = creds_check(RP, tmp_path, pool=0, oauth=0, keys={"openai": ""})     # stores present, empty
    assert bad == [] and (rec["api_key"], rec["oauth"], rec["pool"]) == (1, 0, 0), bad
    assert rec["api_key_stored"] == {"env": 0, "keys_json": 0} and rec["states"] == {
        "keys_json": "ok", "pool": "ok", "oauth": "ok"} and SECRET not in text


def test_no_stores_at_all_passes(tmp_path):
    bad, rec, _ = creds_check(RP, tmp_path)
    assert bad == [] and rec["states"] == {"keys_json": "absent", "pool": "absent", "oauth": "absent"}, bad


def test_zero_api_keys_refuses(monkeypatch):
    """0: the arm's own key is its apiKeyHelper, which the proxy only forwards; with no helper the arm has no API key
    and §1l.2a refuses it (the stores cannot hold the arm's own key, so 0 is decided there)."""
    bad = run_preflight(monkeypatch, "yesaos", None)
    assert len(bad) == 1 and "apiKeyHelper" in bad[0] and "unset" in bad[0], bad


@pytest.mark.parametrize("env,keys,n", [(dict(STOCK, ANTHROPIC_API_KEY=SECRET), None, 2),
                                        (STOCK, {"anthropic_api_key": SECRET}, 2),
                                        (dict(STOCK, OPENAI_API_KEY=SECRET), {"gemini": SECRET, "google": SECRET}, 3)])
def test_a_stored_provider_key_makes_more_than_one_and_refuses(tmp_path, env, keys, n):
    bad, rec, text = creds_check(RP, tmp_path, env=env, keys=keys)
    assert len(bad) == 1 and f"{n} upstream API keys, not exactly 1" in bad[0] and rec["api_key"] == n, bad
    assert SECRET not in text


def test_an_empty_provider_key_env_is_not_a_key(tmp_path):
    bad, rec, _ = creds_check(RP, tmp_path, env=dict(STOCK, ANTHROPIC_API_KEY=""))
    assert bad == [] and rec["api_key"] == 1


def check_oauth_refuses(rp, tmp_path):
    bad, rec, text = creds_check(rp, tmp_path, oauth=2)
    assert len(bad) == 1 and "2 subscription/OAuth session(s)" in bad[0] and rec["oauth"] == 2, bad
    assert SECRET not in text and "example.com" not in text and "id-0" not in text


def test_any_oauth_session_refuses(tmp_path):
    check_oauth_refuses(RP, tmp_path)


def test_mutation_control_oauth_goes_red_without_the_check(tmp_path):
    mut = _load("run_pair_mut_oauth", RPP, '        elif rec["oauth"] and rec["oauth"] > max_oauth:\n', "        elif False:\n")
    with pytest.raises(AssertionError):
        check_oauth_refuses(mut, tmp_path)               # the check removed: a pooled subscription is not refused


def test_any_pooled_profile_refuses(tmp_path):
    bad, rec, text = creds_check(RP, tmp_path, pool=1)
    assert len(bad) == 1 and "1 pooled credential profile(s)" in bad[0] and rec["pool"] == 1, bad
    assert SECRET not in text and "example.com" not in text


@pytest.mark.parametrize("kw,what", [({"keys": b"{not json"}, "keys_json unreadable"),
                                     ({"keys": b"[1, 2]"}, "keys_json malformed"),
                                     ({"oauth": b"this is not a sqlite file at all, just bytes " * 40},
                                      "oauth unreadable"),
                                     ({"pool": "no-table"}, "pool malformed")])
def test_an_unreadable_or_malformed_store_refuses(tmp_path, kw, what):
    if kw.get("pool") == "no-table":                     # a SQLite file without the owner's table
        (tmp_path / "yesaos" / ".hero").mkdir(parents=True)
        store(tmp_path / "yesaos" / ".hero" / "credential_profiles.db", "something_else", 1)
        kw = {}
    bad, rec, _ = creds_check(RP, tmp_path, **kw)
    assert len(bad) == 1 and "cannot be counted" in bad[0] and what in bad[0], bad


@pytest.mark.parametrize("env,what", [(dict(STOCK, HERO_NATIVE_SESSION_DB=SECRET), "HERO_NATIVE_SESSION_DB"),
                                      (dict(STOCK, HERO_HOME="/elsewhere/.hero"), "outside the arm's home"),
                                      (dict(STOCK, HERO_HOME="relative/.hero"), "not absolute")])
def test_a_store_the_check_cannot_see_refuses(tmp_path, env, what):
    bad, _, text = creds_check(RP, tmp_path, env=env)
    assert len(bad) == 1 and what in bad[0] and SECRET not in text, bad


def test_no_plist_refuses_the_count(tmp_path):
    r = Runner(home=tmp_path)
    RP.ensure_cmd = lambda: None
    bad, rec = RP.upstream_creds_preflight(r, lambda s: None)
    assert len(bad) == 1 and "cannot be counted" in bad[0] and rec["plist"] == "absent", bad


def test_an_oauth_pool_stops_the_run_before_task_1(run, tmp_path):
    home = write_plist(tmp_path / "yh", STOCK)
    store(home / ".hero" / "native_sessions.db", "native_provider_session", 1)
    rc, said, rj, rows_, _ = run("--go", "--limits-set", home=home)
    assert rc == 2 and rows_ == [] and "subscription/OAuth" in rj["stopped"] and rj["arm_b_upstream_creds"]["oauth"] == 1
    assert "window_utc_start" not in rj and SECRET not in said and SECRET not in json.dumps(rj)


# ---- §1l.6d (Run 4): one served credential over the run, from arm B's meter journal, opaque per call ---------------

IN_RUN = calendar.timegm((2026, 11, 27, 18, 30, 0, 0, 0, 0))       # inside the run fixture's window 18:00..19:30Z
RAW_ID = "nsess_me@example.com_7Q"                                  # a raw id/label: it must never leave the arm


def meter_row(ts=IN_RUN, mode="byo_key", profile="", native="", dispatched=1):
    return {"ts": ts, "dispatch_count": dispatched, "credential_mode": mode, "credential_profile_id": profile,
            "native_session_id": native, "model": FABLE, "session_context": SECRET, "auth_mode": "enterprise"}


def write_meter(home, rows, torn=b""):
    hh = Path(home) / ".hero"
    hh.mkdir(parents=True, exist_ok=True)
    (hh / "meter.jsonl").write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows) + torn)
    return home


def served(rp, tmp_path, rows=None, env=None):
    """-> (why, record, everything printed or returned): rp's served_creds_check over aob-arm's real verb."""
    home = write_plist(tmp_path / "yesaos", STOCK if env is None else env)
    if rows is not None:
        write_meter(home, rows)
    r, said = Runner(home=home), []
    rp.ensure_cmd = lambda: None
    rp.MODE["launcher"] = "sudo"
    why, rec = rp.served_creds_check(r, said.append, {"window_utc_start": "2026-11-27T18:00:00Z",
                                                       "window_utc_end": "2026-11-27T19:30:00Z"})
    return why, rec, "\n".join(said + r.out) + json.dumps(rec) + (why or "")


def test_one_served_credential_passes_and_only_opaque_tokens_leave(tmp_path):
    rows = [meter_row(native=RAW_ID, mode="native_session") for _ in range(3)]
    rows += [meter_row(ts=IN_RUN - 7200, native="other"), meter_row(native="other2", dispatched=0)]  # out / undispatched
    why, rec, text = served(RP, tmp_path, rows)
    assert why is None and rec["measured"] is True and (rec["calls"], rec["distinct"]) == (3, 1), rec
    assert rec["modes"] == ["native_session"] and all(RP.SERVED_TOKEN.fullmatch(t) for t in rec["tokens"])
    assert RAW_ID not in text and "example.com" not in text and SECRET not in text and "other" not in text


def check_two_credentials_invalid(rp, tmp_path):
    rows = [meter_row(mode="native_session", native=RAW_ID), meter_row(mode="native_session", native=RAW_ID + "x")]
    why, rec, text = served(rp, tmp_path, rows)
    assert why and why.startswith("credential-rotated") and rec["distinct"] == 2, (why, rec)
    assert RAW_ID not in text and "example.com" not in text


def test_two_served_credentials_are_invalid(tmp_path):
    check_two_credentials_invalid(RP, tmp_path)


def test_mutation_control_rotation_goes_red_without_the_check(tmp_path):
    mut = _load("run_pair_mut_rotated", RPP, 'if rec["distinct"] is not None and rec["distinct"] > 1:', "if False:")
    with pytest.raises(AssertionError):
        check_two_credentials_invalid(mut, tmp_path)     # the check removed: a rotated credential is not INVALID


def test_a_caller_key_and_a_pooled_profile_are_two_credentials(tmp_path):
    why, rec, _ = served(RP, tmp_path, [meter_row(), meter_row(mode="byo_key", profile="credprof_abcdefgh12")])
    assert why and rec["distinct"] == 2 and rec["modes"] == ["byo_key"]


@pytest.mark.parametrize("rows,env,what", [(None, None, "the meter journal is absent"),
                                           ([], None, "no dispatched call in the run window"),
                                           ([meter_row(dispatched=0)], None, "no dispatched call in the run window"),
                                           ([meter_row()], dict(STOCK, HERO_METER_LOG=SECRET), "relocated")])
def test_no_meter_evidence_is_not_measured_never_a_pass(tmp_path, rows, env, what):
    why, rec, text = served(RP, tmp_path, rows, env)
    assert why is None and rec["measured"] is False and rec["distinct"] is None and what in rec["note"], rec
    assert "not measured" in text and SECRET not in text


def test_a_torn_last_line_is_not_a_row(tmp_path):
    home = write_meter(write_plist(tmp_path / "yesaos", STOCK), [meter_row()], torn=b'{"ts": 1, "dispatch')
    out = json.loads(Runner(home=home)(["x"], json.dumps({"verb": "served_creds", "start": "2026-11-27T18:00:00Z",
                                                          "end": "2026-11-27T19:30:00Z"}).encode())[1])
    assert out["served_creds"]["state"] == "ok" and len(out["served_creds"]["tokens"]) == 1


def test_a_rotated_credential_marks_the_run_invalid(run):
    rc, said, rj, rows_, _ = run("--go", "--limits-set", served={"state": "ok", "tokens": ["aaaaaaaa", "bbbbbbbb"],
                                                                   "modes": ["native_session"]})
    assert rc == 3 and rj["invalid"].startswith("credential-rotated") and "INVALID: credential-rotated" in said
    assert rj["served_cred_labels"]["distinct"] == 2 and len(rows_) == 4       # every task ran; the run is INVALID


def test_one_served_credential_records_and_passes(run):
    rc, said, rj, rows_, _ = run("--go", "--limits-set")
    assert rc == 0 and "invalid" not in rj and rj["served_cred_labels"]["distinct"] == 1
    assert rj["served_cred_labels"]["calls"] == 4


def test_an_unmeasured_run_says_so(run):
    rc, said, rj, _, _ = run("--go", "--limits-set", served={"state": "absent", "tokens": [], "modes": []})
    assert rc == 0 and "invalid" not in rj and rj["served_cred_labels"]["measured"] is False
    assert "not measured: the meter journal is absent" in said


# §1m (2026-11-28): Run 4 on subscriptions: ONE subscription account per arm, no pool rotation.
def test_subscription_one_session_no_keys_no_pool_passes(tmp_path):
    bad, rec, text = creds_check(RP, tmp_path, oauth=1, subscription=True)
    assert bad == [] and (rec["api_key"], rec["oauth"], rec["pool"], rec["mode"]) == (0, 1, 0, "subscription"), bad
    assert SECRET not in text and "id-0" not in text


def test_subscription_no_stored_session_passes(tmp_path):
    bad, rec, _ = creds_check(RP, tmp_path, subscription=True)
    assert bad == [] and rec["api_key"] == 0, bad


def test_subscription_two_sessions_is_pool_rotation_and_refuses(tmp_path):
    bad, rec, text = creds_check(RP, tmp_path, oauth=2, subscription=True)
    assert len(bad) == 1 and "2 subscription/OAuth session(s)" in bad[0] and "more than 1" in bad[0], bad
    assert SECRET not in text and "id-0" not in text


def test_subscription_a_stored_api_key_refuses(tmp_path):
    bad, rec, text = creds_check(RP, tmp_path, env=dict(STOCK, ANTHROPIC_API_KEY=SECRET), subscription=True)
    assert len(bad) == 1 and "1 upstream API keys, not exactly 0" in bad[0] and rec["api_key"] == 1, bad
    assert SECRET not in text


def test_subscription_a_pooled_profile_refuses(tmp_path):
    bad, rec, _ = creds_check(RP, tmp_path, pool=1, subscription=True)
    assert len(bad) == 1 and "1 pooled credential profile(s)" in bad[0], bad


def test_subscription_unreadable_session_store_refuses(tmp_path):
    bad, rec, _ = creds_check(RP, tmp_path, oauth=b"not a sqlite file", subscription=True)
    assert bad and any("cannot be counted" in x or "unreadable" in x for x in bad), bad


def test_mutation_control_subscription_rotation_goes_red_without_the_check(tmp_path):
    mut = _load("run_pair_mut_sub_oauth", RPP, "        max_oauth = 1 if subscription else 0\n",
                "        max_oauth = 99\n")
    bad, rec, _ = creds_check(mut, tmp_path, oauth=2, subscription=True)
    assert bad == []                                     # the bound removed: pool rotation is no longer refused


# review 2026-11-28 P1-3: an identity-free meter row proves no account
def test_identity_free_token_is_the_hash_of_three_empty_fields():
    import hashlib as _h
    assert RP.IDENTITY_FREE_TOKEN == _h.sha256(json.dumps(["", "", ""]).encode()).hexdigest()[:8]


def test_served_creds_identity_free_rows_are_not_measured(monkeypatch):
    rec = {"window_utc_start": "2026-11-28T00:00:00Z", "window_utc_end": "2026-11-28T01:00:00Z"}
    monkeypatch.setattr(RP, "arm_json", lambda *a, **k: {"served_creds": {
        "state": "ok", "tokens": [RP.IDENTITY_FREE_TOKEN] * 3, "modes": ["other"]}})
    why, out = RP.served_creds_check(None, lambda s: None, rec)
    assert why is None and out["measured"] is False and "identity-free" in out["state"], out


def test_served_creds_with_a_mode_still_measures_one(monkeypatch):
    import hashlib as _h
    tok = _h.sha256(json.dumps(["native_session", "", "sess-x"]).encode()).hexdigest()[:8]
    rec = {"window_utc_start": "2026-11-28T00:00:00Z", "window_utc_end": "2026-11-28T01:00:00Z"}
    monkeypatch.setattr(RP, "arm_json", lambda *a, **k: {"served_creds": {"state": "ok", "tokens": [tok] * 3,
                                                                          "modes": ["native_session"]}})
    why, out = RP.served_creds_check(None, lambda s: None, rec)
    assert why is None and out["measured"] is True and out["distinct"] == 1


# Run 4 addendum 2 (2026-11-28): on subscriptions "one account" is a STATED BOUND
def _served(monkeypatch, tokens):
    rec = {"window_utc_start": "2026-11-28T00:00:00Z", "window_utc_end": "2026-11-28T01:00:00Z"}
    monkeypatch.setattr(RP, "arm_json", lambda *a, **k: {"served_creds": {"state": "ok", "tokens": tokens,
                                                                          "modes": ["native_session"]}})
    return RP.served_creds_check(None, lambda s: None, rec, subscription=True)


def test_forwarded_login_token_is_native_session_with_no_ids():
    import hashlib as _h
    assert RP.FORWARDED_LOGIN_TOKEN == _h.sha256(json.dumps(["native_session", "", ""]).encode()).hexdigest()[:8]


def test_subscription_all_forwarded_rows_give_the_stated_bound(monkeypatch):
    why, rec = _served(monkeypatch, [RP.FORWARDED_LOGIN_TOKEN] * 4)
    assert why is None and rec["bound"] == "one" and rec["measured"] is False
    assert rec["account"] == "not identified (forwarded login)" and rec["note"] == RP.ACCOUNT_BOUND_LABEL


def test_subscription_a_pooled_session_row_is_invalid(monkeypatch):
    import hashlib as _h
    pooled = _h.sha256(json.dumps(["native_session", "", "sess-pool-1"]).encode()).hexdigest()[:8]
    why, rec = _served(monkeypatch, [RP.FORWARDED_LOGIN_TOKEN, pooled])
    assert why and "INVALID" in why and rec["bound"] is None


def test_subscription_a_second_mode_is_invalid(monkeypatch):
    import hashlib as _h
    key = _h.sha256(json.dumps(["byo_key", "", ""]).encode()).hexdigest()[:8]
    why, rec = _served(monkeypatch, [RP.FORWARDED_LOGIN_TOKEN, key])
    assert why and "INVALID" in why


def test_subscription_a_missing_mode_is_invalid(monkeypatch):
    why, rec = _served(monkeypatch, [RP.FORWARDED_LOGIN_TOKEN, RP.IDENTITY_FREE_TOKEN])
    assert why and "INVALID" in why and rec["bound"] is None


def test_api_key_mode_keeps_the_measured_check(monkeypatch):
    rec = {"window_utc_start": "2026-11-28T00:00:00Z", "window_utc_end": "2026-11-28T01:00:00Z"}
    monkeypatch.setattr(RP, "arm_json", lambda *a, **k: {"served_creds": {"state": "ok",
                        "tokens": [RP.FORWARDED_LOGIN_TOKEN] * 2, "modes": ["native_session"]}})
    why, out = RP.served_creds_check(None, lambda s: None, rec)
    assert "bound" not in out and out["measured"] is True and out["distinct"] == 1
