"""The box arms (§5b, §6a, §6b): the literal pack shims, `tpl-a` / `tpl-b` and a FRESH HOME per task run, the agent
confinement (ab_units `confine_argv` + `--ipc`, a private `/dev/shm`, the read-only `/pack` map), the persistence
manifest, OFF's names-only static checks, G-PACK-SHIM, G-SPEND-AOS, the kit manifest and `cleanup`.

Credentials: NAMES and PRESENCE only. No function here reads, prints, hashes or copies a credential value; the one
value the probe touches (the route URL) is compared by sha256 inside the confined probe and only the boolean leaves."""
import hashlib
import hmac
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
sys.path.insert(0, str(ROOT / "spend"))
import grade  # noqa: E402
import preflight  # noqa: E402
import spendgates as SG  # noqa: E402

MARKER = ".aob-ws"

# ---------- the pack shims (§5b Pack python): exec wrapper scripts, never links ----------
SHIMS = {"python": '#!/bin/sh\nexec /pack/bin/python "$@"\n', "python3": '#!/bin/sh\nexec /pack/bin/python "$@"\n',
         "pytest": '#!/bin/sh\nexec /pack/bin/python -m pytest "$@"\n'}


def write_shims(d):
    d = Path(d)
    d.mkdir(parents=True)
    for n, body in SHIMS.items():
        (d / n).write_text(body)
        (d / n).chmod(0o555)
    d.chmod(0o555)
    return d


def shim_reds(d):
    """Every shim a regular file with the literal bytes; nothing else in the dir (no `hero`)."""
    d = Path(d)
    reds = [f"shim dir has {p.name}" for p in sorted(d.iterdir()) if p.name not in SHIMS]
    for n, body in SHIMS.items():
        p = d / n
        if p.is_symlink() or not p.is_file() or p.read_text() != body:
            reds.append(f"shim {n} is not the literal exec script")
    return reds


# ---------- the agent confinement (§5b; ab_units :255-277 + r8's additions) ----------
SYSTEM_ROOTS = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/etc", "/opt", "/dev")
RO_ROOTS = tuple(p for p in SYSTEM_ROOTS if p != "/dev")
# ab_units CONFINE, plus: the ro list remounted read-only after the keep loop, the `/pack` map (r4, R3-P1-3), and the
# per-run dir bound over /dev/shm; then /tmp, /proc and pivot_root as in CONFINE. The outer unshare adds --ipc.
CONFINE = r'''set -e; keep=$PATH; PATH=$PATH:/usr/sbin:/sbin; mp=$1; shift; mount -t tmpfs tmpfs "$mp"
n=$1; shift; i=0
while [ $i -lt $n ]; do d=$1; shift
  if [ -d "$d" ]; then mkdir -p "$mp$d"; mount --rbind "$d" "$mp$d"
  elif [ -e "$d" ]; then mkdir -p "$mp$(dirname "$d")"; : > "$mp$d"; mount --bind "$d" "$mp$d"; fi
  i=$((i+1)); done
[ -d "$mp$mp" ] && umount -l "$mp$mp"
n=$1; shift; i=0
while [ $i -lt $n ]; do [ -e "$mp$1" ] && mount -o remount,bind,ro "$mp$1"; shift; i=$((i+1)); done
pk=$1; shm=$2; shift 2
mkdir -p "$mp/pack"; mount --bind "$pk" "$mp/pack"; mount -o remount,bind,ro "$mp/pack"
mount --bind "$shm" "$mp/dev/shm"
mkdir -p "$mp/tmp" "$mp/proc"; mount -t proc proc "$mp/proc"; uid=$1; gid=$2; shift 2; cwd=$(pwd -P)
mkdir "$mp/.old"; cd "$mp"; pivot_root . .old; umount -l /.old; rmdir /.old; cd "$cwd"
unset OLDPWD; PATH=$keep; exec unshare --user --map-user=$uid --map-group=$gid -- "$@"'''


def agent_argv(argv, mount, keep, ro, packpy, shm):
    """`argv` with only `keep` visible (each at its own path and its real path), `ro` read-only, `packpy` at `/pack`
    read-only and `shm` as `/dev/shm`. `mount` is an empty dir outside every kept tree."""
    paths, ros = [], []
    for k in keep:
        for p in (os.path.abspath(k), os.path.realpath(k)):
            if p not in paths:
                paths.append(p)
    for k in ro:
        for p in (os.path.abspath(k), os.path.realpath(k)):
            if p not in ros and not os.path.islink(p):
                ros.append(p)
    return ["unshare", "--user", "--map-root-user", "--mount", "--pid", "--fork", "--ipc", "--kill-child",
            "--propagation", "private", "sh", "-c", CONFINE, "sh", str(mount), str(len(paths)), *paths,
            str(len(ros)), *ros, str(packpy), str(shm), str(os.getuid()), str(os.getgid()), *map(str, argv)]


class Box:
    """One task run's dirs under $JOB: run-<id>/{home,w,tmp,shm,root} + the `.aob-ws` marker with the kit run id."""

    def __init__(self, job, rid, kit_run_id):
        self.dir = Path(job) / f"run-{rid}"
        self.dir.mkdir()
        (self.dir / MARKER).write_text(kit_run_id + "\n")
        self.home, self.ws, self.tmp = self.dir / "home", self.dir / "w", self.dir / "tmp"
        self.shm, self.root = self.dir / "shm", self.dir / "root"
        for d in (self.tmp, self.shm, self.root):
            d.mkdir()

    def argv(self, argv, shim, packpy):
        files = [KIT / "stub_agent.py", ROOT / "spend" / "tools.json"]      # "the Claude Code install" of the stub (D-STUB)
        targets = grade.pack_targets(packpy)
        keep = [*SYSTEM_ROOTS, self.home, self.ws, self.tmp, shim, *files, *targets]
        return agent_argv(argv, self.root, keep, [*RO_ROOTS, shim, *files, *targets], packpy, self.shm)


def isolation_available(job, packpy):
    """True when the agent confinement actually runs here (§5b: if not, the box test refuses)."""
    try:
        b = Box(job, "isolation-check", "isolation-check")
        b.home.mkdir()
        b.ws.mkdir()
        shim = Path(job) / "shim"
        r = subprocess.run(b.argv(["true"], shim, packpy), cwd=b.ws, capture_output=True, timeout=60,
                           env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL)
        shutil.rmtree(b.dir, ignore_errors=True)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---------- the templates and a fresh HOME per run (§5b Arms) ----------
def build_templates(job, plant):
    """tpl-a: Claude Code's defaults only; tpl-b: the Agent OS setup (stand-in hooks + brain + rules, D-AOS)."""
    out = {}
    for arm, name in (("off", "tpl-a"), ("on", "tpl-b")):
        h = SG._home(job, arm, plant, None)
        os.rename(h, Path(job) / name)
        out[arm] = Path(job) / name
    return out


def fresh_home(tpl, dst, salt):
    """`cp -a` the template, then re-verify the template unchanged by its manifest. -> red list."""
    before = persist_manifest(tpl, salt, uid_level=False)
    subprocess.run(["cp", "-a", str(tpl), str(dst)], check=True, env={"PATH": "/usr/bin:/bin"})
    after = persist_manifest(tpl, salt, uid_level=False)
    return [f"template {Path(tpl).name} changed: {p}" for p in changed(before, after)]


# ---------- the persistence manifest (§6a) ----------
EXCLUDE = (".claude/projects", ".claude/todos", ".claude/statsig", ".claude/shell-snapshots", ".claude.json")


def _salted(salt, obj):
    return hmac.new(salt, json.dumps(obj, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def _json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def persist_manifest(home, salt, uid_level=True):
    """-> {key: digest}. Keys are `~/<relpath>` (lstat, never following links, contents never read) plus
    `hook:<file>:<i>`, `mcp:<i>` (salted digests), `crontab` and `systemd-user` (the box uid's)."""
    home = str(home)
    out = {}
    for dp, dns, fns in os.walk(home):
        for n in sorted(dns + fns):
            p = os.path.join(dp, n)
            rel = os.path.relpath(p, home)
            if any(rel == e or rel.startswith(e + "/") for e in EXCLUDE):
                if n in dns:
                    dns.remove(n)
                continue
            st = os.lstat(p)
            # a real dir by its mode only: its entries are keys themselves, and an excluded entry must not move it
            out["~/" + rel] = str(st.st_mode) if stat.S_ISDIR(st.st_mode) else \
                f"{st.st_mode}:{st.st_size}:{st.st_mtime_ns}"
    for f in ("settings.json", "settings.local.json"):
        s = _json(os.path.join(home, ".claude", f)) or {}
        cmds = [h.get("command") for ms in (s.get("hooks") or {}).values() for m in ms or []
                for h in (m.get("hooks") or [])] if isinstance(s, dict) else []
        for i, c in enumerate(cmds):
            out[f"hook:{f}:{i}"] = _salted(salt, c)
    cj = _json(os.path.join(home, ".claude.json")) or {}
    for i, (name, e) in enumerate(sorted(((cj.get("mcpServers") or {}) if isinstance(cj, dict) else {}).items())):
        e = e if isinstance(e, dict) else {}
        out[f"mcp:{i}"] = _salted(salt, [name, e.get("command"), e.get("args"), e.get("url")])   # never env/headers
    if uid_level:
        try:
            r = subprocess.run(["crontab", "-l"], capture_output=True, timeout=30, env={"PATH": "/usr/bin:/bin"})
            lines = r.stdout.splitlines() if r.returncode == 0 else []
        except OSError:
            lines = None
        out["crontab"] = _salted(salt, None if lines is None else [len(lines)] + [_salted(salt, x.decode("latin-1"))
                                                                                   for x in lines])
        sd = Path(pwd.getpwuid(os.getuid()).pw_dir, ".config", "systemd", "user")
        out["systemd-user"] = _salted(salt, sorted(p.name for p in sd.iterdir()) if sd.is_dir() else None)
    return out


def changed(before, after):
    """Changed keys only (`~/…` paths and channel names); digests are never returned."""
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


# ---------- the agent env (§5b Login): env -i + the allow-list ----------
ROUTE_VARS = ("ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy",
              "ALL_PROXY", "all_proxy", "ANTHROPIC_CUSTOM_HEADERS")      # pilot.py :119-122


def agent_env(box, shim, token):
    """Built from the template BEFORE the route variable is added. `token` is the kit's dummy in a mock run (the
    job's own CLAUDE_CODE_OAUTH_TOKEN value is never read by the kit)."""
    return dict(SG.FROZEN_ENV, CLAUDE_CODE_OAUTH_TOKEN=token, PATH=f"{shim}:/usr/bin:/bin", HOME=str(box.home),
                TMPDIR=str(box.tmp), LANG="C.UTF-8")


ALLOW = set(SG.FROZEN_ENV) | {"CLAUDE_CODE_OAUTH_TOKEN", "PATH", "HOME", "TMPDIR", "LANG", "ANTHROPIC_BASE_URL"}


# The probe (§5b, §6a): through the arm's shim python3, from cwd / (and from the workspace for G-PACK-SHIM).
PROBE = r'''
import hashlib, importlib.util, importlib.metadata as m, json, os, sys
try:
    open("/pack/kit-x", "w").close(); pw = "ok"
except OSError:
    pw = "denied"
print(json.dumps({"cwd": os.getcwd(), "hero": repr(importlib.util.find_spec("hero")),
                  "ekamyth": sorted(n for n in ((d.metadata["Name"] or "") for d in m.distributions()) if "ekamyth" in n.lower()),
                  "pack_write": pw, "shim_target_exists": os.path.exists("/pack/bin/python"),
                  "route_sha_ok": hashlib.sha256(os.environ.get("ANTHROPIC_BASE_URL", "").encode()).hexdigest() == sys.argv[1]}))
'''
PROBE_SH = 'python3 -I -c "$0" "$1"; cd / && python3 -I -c "$0" "$1" && pytest --version >/dev/null 2>&1 && echo PYTEST_OK'


def probe(box, shim, packpy, env, expect_url):
    """-> {"ws": {...}, "root": {...}, "pytest": bool} or {"error": ...}. Only booleans and package names leave."""
    want = hashlib.sha256(expect_url.encode()).hexdigest()
    try:
        r = subprocess.run(box.argv(["/bin/sh", "-c", PROBE_SH, PROBE, want], shim, packpy), cwd=box.ws, env=env,
                           capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"error": "probe timeout"}
    lines = r.stdout.decode(errors="replace").splitlines()
    try:
        js = [json.loads(x) for x in lines if x.startswith("{")]
        return {"ws": js[0], "root": js[1], "pytest": "PYTEST_OK" in lines}
    except (ValueError, IndexError):
        return {"error": f"probe output unreadable (rc {r.returncode}): {r.stderr.decode(errors='replace')[-200:]}"}


def pack_shim_reds(p):
    """G-PACK-SHIM (T-34): the literal shims work from / and from the workspace; hero None; no ekamyth; /pack ro."""
    if "error" in p:
        return [p["error"]]
    reds = []
    for where in ("root", "ws"):
        g = p[where]
        if not g["shim_target_exists"]:
            reds.append(f"exec: /pack/bin/python: not found ({where})")
        if g["hero"] != "None" or g["ekamyth"]:
            reds.append(f"Agent OS importable through the shim ({where})")
        if g["pack_write"] != "denied":
            reds.append(f"/pack is writable ({where})")
    if not p["pytest"]:
        reds.append("the pytest shim does not run")
    return reds


def off_reds(built, launch, home, p):
    """OFF proven to bypass Agent OS, statically, names only (§5b, §6a r8): before the gate URL no ROUTE_VARS name;
    after it ANTHROPIC_BASE_URL is the only one and its sha equals the gate URL's (inside the probe); no `hero` on
    PATH; effective_route None (no route in settings env); no hooks; hero not importable through the shim from /."""
    reds = [f"route variable in A's env before the gate URL: {n}" for n in ROUTE_VARS if n in built]
    names = [n for n in ROUTE_VARS if n in launch]
    if names != ["ANTHROPIC_BASE_URL"]:
        reds.append(f"OFF launch env route names are {names}, not ANTHROPIC_BASE_URL alone")
    if shutil.which("hero", path=launch.get("PATH", "")):
        reds.append("hero is on A's PATH")
    s = _json(Path(home, ".claude", "settings.json")) or {}
    if any(n in (s.get("env") or {}) for n in ROUTE_VARS):
        reds.append("effective_route is not None: A's settings env names a route variable")
    if s.get("hooks"):
        reds.append("A's settings have hooks")
    if "error" in p:
        return reds + [p["error"]]
    if not p["root"]["route_sha_ok"]:
        reds.append("ANTHROPIC_BASE_URL is not this run's gate URL")
    if p["root"]["hero"] != "None" or p["root"]["ekamyth"]:
        reds.append("hero importable through A's shim python3 from /")
    return reds


# ---------- G-SPEND-AOS (§6g rows 17-29; §10a) ----------
COMPANIONS = ("workflow_service", "hero.canary", "hero/canary", "hero.portal", "hero/portal")   # rows 27-29
EVAL_NAMES = ("HERO_EVALUATION_TOKENS_JSON", "HERO_EVALUATION_TOKENS", "HERO_EVALUATION_GATEWAY_URL",
              "HERO_EVALUATION_GATEWAY_ALLOW")      # the eval token/gateway names Agent OS's evaluation server and gateway read
PROXY_CRED_NAMES = preflight.KEY_NAMES + EVAL_NAMES + ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN")


def companions():
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmd = Path("/proc", pid, "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        out += [c for c in COMPANIONS if c in cmd]
    return sorted(set(out))


def key_store_reds(homes, hero_home=None):
    """Agent OS's key store and Core credential, by NAME and PRESENCE (lexists/listdir), never opened."""
    reds = []
    for h in [*homes, *([hero_home] if hero_home else [])]:
        d = Path(h) if hero_home and str(h) == hero_home else Path(h, ".hero")
        for n in ("core-credentials", "keys.json"):
            if os.path.lexists(d / n):
                reds.append(f"a credential file exists: {d / n}")
        t = d / "tenants"
        if t.is_dir() and any(p.name.endswith(".credentials") for p in t.iterdir()):
            reds.append(f"a tenant credential exists under {t}")
    return reds


def root_reds(euid):
    return ["the kit runs as (namespace) root; run it as the job's own uid"] if euid == 0 else []


def g_spend_aos(profile, proxy_env, job_env_names, homes, hero_home):
    """G-SPEND-AOS-NAMES -> (reds, record). `profile`: the stand-in proxy's read-back of its switches. The real
    Agent OS profile is the NOT IMPLEMENTED gate G-SPEND-AOS (gates.py), never counted here."""
    reds = [f"OFF switch not read back: {k}" for k, v in SG.AOS_OFF.items() if profile.get(k) != v]
    if proxy_env.get("HERO_ADMISSION_RETRIES") != "0" or profile.get("HERO_ADMISSION_RETRIES") != "0":
        reds.append("HERO_ADMISSION_RETRIES is not 0 in the proxy env")
    reds += [f"companion process running: {c}" for c in companions()]
    reds += [f"a credential name is in the proxy env: {n}" for n in PROXY_CRED_NAMES if n in proxy_env]
    reds += [f"an evaluation credential name is in the job env: {n}" for n in EVAL_NAMES if n in job_env_names]
    reds += key_store_reds(homes, hero_home)
    return reds, {"checked": ["rows 19-26 switches (stand-in)", "HERO_ADMISSION_RETRIES=0", "companions (rows 27-29)",
                              "provider/eval/Core key names (job + proxy env)", "key store presence (tpl-b, $HERO_HOME)",
                              "row 18 HERO_API_KEY by name"], "against": "stand-in proxy (D-AOS)"}


# ---------- the kit manifest (§6a Kit integrity) ----------
KIT_TREES = ("kit", "spend", "grader", "run")


def kit_files():
    out = []
    for t in KIT_TREES:
        p = ROOT / t
        out += [p] if p.is_file() else [f for f in sorted(p.rglob("*")) if f.is_file() and "__pycache__" not in f.parts]
    return out


def write_kit_manifest():
    lines = [f"{preflight.sha_file(f)}  {f.relative_to(ROOT)}" for f in kit_files()]
    (ROOT / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")


def kit_manifest_reds():
    man = ROOT / "MANIFEST.sha256"
    if not man.is_file():
        return ["kit files changed: MANIFEST.sha256 missing"]
    pins = dict(reversed(line.split("  ", 1)) for line in man.read_text().splitlines() if "  " in line)
    pins = {p: s for p, s in pins.items() if p.split("/")[0] in KIT_TREES}     # the release's own rows are G-MAC-ISO's
    have = {str(f.relative_to(ROOT)): f for f in kit_files()}
    bad = sorted(set(pins) ^ set(have)) + sorted(p for p in set(pins) & set(have)
                                                  if preflight.sha_file(have[p]) != pins[p])
    return [f"kit files changed: {len(bad)} files"] if bad else []


# ---------- cleanup (§5b Cleanup, §6b) ----------
JOB_DIRS = ("tpl-a", "tpl-b", "packpy", "shim", "grade", "selftest-job", "pack-1", "pack-2")


def cleanup(job, run_id):
    """Remove the $JOB dirs the kit made, each only if $JOB carries `.aob-job` with this run id and (for run-*) the
    dir carries `.aob-ws` with it. A refused or failed delete is logged and left for manual cleanup, never
    retried. -> (removed, refused)."""
    job = Path(job)
    removed, refused = [], []
    if (job / ".aob-job").is_symlink() or not (job / ".aob-job").is_file() or \
            (job / ".aob-job").read_text().strip() != run_id:
        return removed, [f"{job}: no kit job marker for this run"]
    for d in sorted(job.iterdir()):
        if d.name in (".aob-job",):
            continue
        ok = d.name in JOB_DIRS or (d.name.startswith("run-") and (d / MARKER).is_file()
                                     and not (d / MARKER).is_symlink()
                                     and (d / MARKER).read_text().strip() == run_id)
        if not ok or d.is_symlink() or not d.is_dir():
            refused.append(f"{d.name}: not a kit-made dir for this run")
            continue
        try:
            subprocess.run(["chmod", "-R", "u+w", str(d)], env={"PATH": "/usr/bin:/bin"}, capture_output=True)
            shutil.rmtree(d)
            removed.append(d.name)
        except OSError as e:
            refused.append(f"{d.name}: {type(e).__name__} (left for manual cleanup)")
    if not refused:
        try:
            (job / ".aob-job").unlink()
            job.rmdir()
        except OSError as e:
            refused.append(f"{job.name}: {type(e).__name__} (left for manual cleanup)")
    return removed, refused


def new_job(parent, run_id):
    job = Path(tempfile.mkdtemp(prefix="aob-job-", dir=parent))
    (job / ".aob-job").write_text(run_id + "\n")
    return job


if __name__ == "__main__":
    write_kit_manifest()      # the kit author regenerates the pins after an edit; the box test only reads them
