"""Pre-flight (§6a, §6c, §5d): every check here is free, reads NAMES and PRESENCE only for credentials (never a value,
never a credential file's bytes), never executes the agent binary, and refuses with exit 2 and $0 spent.

`Refuse(msg)` carries the exact refusal line; `main.py` prints it in the §6g refusal block."""
import hashlib
import json
import os
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
TOOLS = json.loads((ROOT / "spend" / "tools.json").read_text())

PIN_VERSION = "2.1.283"
PIN_SHA = "1859583ce32920595c61ef868bee52e1b1594f7486db209935e01f1e5e804ae2"
# names the Agent OS direct provider adapters read (aos:direct-provider-adapters) + Core's tenant key (row 18)
KEY_NAMES = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "HERO_API_KEY")
MAC_ISO_FIELDS = ("option_id", "hidden_checks", "acceptance_text_sha256", "pack_sha256", "wheel_sha256",
                  "t18_mac_run_id", "t33_id_aware_outcome", "t5_new02_run_id", "reviewer_actor_id")
MAC_ISO_MSG = "G-MAC-ISO is not closed for this pack and wheel"
SEC04_MSG = "G-SEC04-M6 NOT IMPLEMENTED: SEC-04 cross-account services check (M6) not built"
ACTIONS = ("publishable", "upload", "paid-launch")


class Refuse(Exception):
    pass


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---------- §6c the binary pin (a file read; the binary is not executed in this build) ----------
def binary_pin(exe):
    """exe: <pkg>/bin/claude.exe; the version is read from <pkg>/package.json. -> record, or Refuse."""
    exe = Path(exe)
    try:
        version = json.loads((exe.parent.parent / "package.json").read_text())["version"]
        got = sha_file(exe)
    except (OSError, ValueError, KeyError) as e:
        raise Refuse(f"Claude Code binary not readable: {type(e).__name__}")
    if version != PIN_VERSION or got != PIN_SHA:
        raise Refuse(f"Claude Code binary is not the pinned {PIN_VERSION} (sha256 {PIN_SHA[:8]}…{PIN_SHA[-4:]}): "
                     f"version {version}, sha256 {got[:8]}…{got[-4:]}")
    return {"version": version, "sha256": got, "path": str(exe), "executed": False}


# ---------- §6c the closed tool list ----------
def tool_reds(names):
    """Names advertised (a census) or named in an argv: unknown -> red (never passed); not-allowed -> red."""
    out = []
    for n in names:
        if n in TOOLS["not_allowed"]:
            out.append(f"not-allowed tool advertised: {n}")
        elif n not in TOOLS["allowed"]:
            out.append(f"unclassified tool: {n}")
    return out


def argv_reds(argv):
    """The frozen argv: --tools is exactly the allow-list, --disallowedTools exactly the not-allowed list."""
    def after(flag):
        if flag not in argv:
            return None
        i = argv.index(flag) + 1
        j = i
        while j < len(argv) and not argv[j].startswith("--"):
            j += 1
        return argv[i:j]
    reds = []
    t = after("--tools")
    tools = t[0].split(",") if t else []
    reds += tool_reds(tools)
    if sorted(tools) != sorted(TOOLS["allowed"]):
        reds.append(f"--tools is not the allow-list: {','.join(tools) or '(absent)'}")
    d = after("--disallowedTools") or []
    if sorted(d) != sorted(TOOLS["not_allowed"]):
        reds.append("--disallowedTools is not the not-allowed list")
    return reds


# ---------- §6a credentials: names and presence only ----------
def cred_reds(job_env_names, agent_env_names, proxy_env_names=(), homes=()):
    reds = []
    for n in KEY_NAMES:
        if n in job_env_names:
            reds.append(f"a provider key is set in the job environment: {n}")
        if n in proxy_env_names:
            reds.append(f"a provider key is set in the ON proxy environment: {n}")
    if "CLAUDE_CODE_OAUTH_TOKEN" not in job_env_names:
        reds.append("not signed in: CLAUDE_CODE_OAUTH_TOKEN is not set")
    for n in agent_env_names:
        if n.startswith("HERO_TEST_"):
            reds.append(f"{n} is in the agent's environment (proxy env only)")
        if n in KEY_NAMES:
            reds.append(f"a provider key is in the agent's environment: {n}")
    for h in homes:
        for p in (Path(h, ".hero", "core-credentials"), Path(h, ".hero", "keys.json")):
            if os.path.lexists(p):     # presence only: never opened
                reds.append(f"a credential file exists: {p}")
    return reds


def proxy_env_reds(proxy_env, gate_url):
    if proxy_env.get("HERO_TEST_MODE") != "1" or proxy_env.get("HERO_TEST_UPSTREAM_BASE") != gate_url:
        return ["HERO_TEST_UPSTREAM_BASE is not this run's request-gate URL"]
    return []


# ---------- §5d G-MAC-ISO and G-SEC04-M6 ----------
def grader_only_path(p):
    """A grader-only pack path, anchored: `tasks/<id>/tests/…`, `tasks/<id>/solution/…` or `tasks/<id>/task.toml`
    (convert.py's set). Anything else (`./tasks/…`, `tasks/A/B/environment/…`, `/w/…`, `..`) is not outside /w."""
    parts = p.split("/")
    if len(parts) < 3 or parts[0] != "tasks" or any(x in ("", ".", "..") for x in parts):
        return False
    return parts[2:] == ["task.toml"] or (parts[2] in ("tests", "solution") and len(parts) > 3)


def g_mac_iso(action, kit_root, run_pack_sha, run_wheel_sha, pack_json, release_manifest_sha):
    """Before `publishable: true`, `upload` and a full/quick paid launch. -> None, or Refuse(MAC_ISO_MSG)."""
    assert action in ACTIONS
    kit_root = Path(kit_root)
    rec_p, man_p = kit_root / "gates" / "g-mac-iso.json", kit_root / "MANIFEST.sha256"

    def no(why):
        e = Refuse(MAC_ISO_MSG)
        e.why = why
        raise e
    if not rec_p.is_file():
        no("record missing")
    if not man_p.is_file() or sha_file(man_p) != release_manifest_sha:
        no("MANIFEST.sha256 is not the release tag's")
    pins = {}
    for line in man_p.read_text().splitlines():
        if "  " in line:
            s, p = line.split("  ", 1)
            pins[p] = s
    if pins.get("gates/g-mac-iso.json") != sha_file(rec_p):
        no("record sha is not the pinned one")
    try:
        rec = json.loads(rec_p.read_text())
    except ValueError:
        no("record unreadable")
    if any(not rec.get(f) for f in MAC_ISO_FIELDS):
        no("a field is empty")
    if rec["pack_sha256"] != run_pack_sha:
        no("pack sha mismatch")
    if rec["wheel_sha256"] != run_wheel_sha:
        no("wheel sha mismatch")
    if rec["hidden_checks"] == "grader-only":
        go = pack_json.get("grader_only") or []
        if not go or not all(grader_only_path(p) for p in go):
            no("grader-only claimed but the pack has no grader-only set outside /w")
    elif rec["hidden_checks"] != "option-E":
        no("hidden_checks is neither grader-only nor option-E")
    if rec["t33_id_aware_outcome"] != "fail":
        no("t33 id-aware forger did not come out FAIL")
    try:
        authors = set(json.loads((kit_root / "AUTHORS.json").read_text()))
    except (OSError, ValueError):
        no("AUTHORS.json unreadable")
    if rec["reviewer_actor_id"] in authors:
        no("reviewer is an author or builder")
    return None


def g_sec04_m6(action, mac):
    """Any paid Mac launch (quick or full) and any publication -> refuse until M6 lands. No waiver exists."""
    if action in ("publishable", "upload") or (action == "paid-launch" and mac):
        raise Refuse(SEC04_MSG)
