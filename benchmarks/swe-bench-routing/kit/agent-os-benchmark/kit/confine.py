"""The grader confinement, Linux backend (§4b, CONFINE_R3, exactly as specified). There is no unconfined mode.

`grader_argv(stage, argv, tmp, ...)` builds the launcher argv; `run_stage(...)` runs it with close_fds=True, the fixed
env and cwd=<tmp>. If any mount step fails the stage fails (set -e), which the caller reads as GRADER ERROR."""
import os
import subprocess

SYS_RO = ["/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64"]
ETC_FILES = ["ld.so.cache", "passwd", "group", "nsswitch.conf", "localtime"]
DEV_FILES = ["null", "zero", "random", "urandom"]

ENV_STAGE1 = {"PATH": "/usr/bin:/bin", "HOME": "/h", "TMPDIR": "/tmp", "LANG": "C.UTF-8"}
ENV_STAGE2 = dict(ENV_STAGE1, PATH="/pack/bin:/usr/bin:/bin", PYTHONDONTWRITEBYTECODE="1",
                  PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HERO_BEACON="off")

# Positional args: $1 mp, $2 uid, $3 gid, $4 "rw" spec, $5 "ro" spec (newline-separated "src\tdst"), $6 fd-sweep flag,
# $7 the stage's fixed env (KEY=VALUE words), then "--" and the argv. Steps numbered as §4b.
CONFINE_R3 = r'''set -e
mp=$1; uid=$2; gid=$3; rw=$4; ro=$5; sweep=$6; fixed=$7; shift 7; [ "$1" = "--" ] && shift
mount -t tmpfs -o mode=0755 tmpfs "$mp"                                   # 1
for p in /usr /bin /sbin /lib /lib32 /lib64; do                          # 2
  [ -e "$p" ] || continue
  if [ -L "$p" ]; then ln -s "$(readlink "$p")" "$mp$p"; continue; fi
  mkdir -p "$mp$p"; mount --bind "$p" "$mp$p"; mount -o remount,bind,ro "$mp$p"
done
mkdir -p "$mp/etc"
for f in ld.so.cache passwd group nsswitch.conf localtime; do
  [ -e "/etc/$f" ] || continue
  touch "$mp/etc/$f"; mount --bind "/etc/$f" "$mp/etc/$f"; mount -o remount,bind,ro "$mp/etc/$f"
done
mkdir -p "$mp/dev"; mount -t tmpfs -o mode=0755,nosuid tmpfs "$mp/dev"   # 3
for f in null zero random urandom; do touch "$mp/dev/$f"; mount --bind "/dev/$f" "$mp/dev/$f"; done
mkdir -p "$mp/dev/shm"; ln -s /proc/self/fd "$mp/dev/fd"
bind() { # src dst ro?
  if [ -d "$1" ]; then mkdir -p "$mp$2"; else mkdir -p "$(dirname "$mp$2")"; touch "$mp$2"; fi
  mount --bind "$1" "$mp$2"
  [ "$3" = ro ] && mount -o remount,bind,ro "$mp$2"
  return 0
}
printf '%s\n' "$rw" | while IFS="$(printf '\t')" read -r s d; do [ -n "$s" ] && bind "$s" "$d" rw; done   # 4
printf '%s\n' "$ro" | while IFS="$(printf '\t')" read -r s d; do [ -n "$s" ] && bind "$s" "$d" ro; done   # 5
mkdir -p "$mp/proc" "$mp/.old"; mount -t proc -o nosuid,nodev,noexec proc "$mp/proc"   # 6
mount -o remount,bind,ro,nosuid "$mp/dev"; mount -o remount,bind,ro "$mp"   # 7
cd "$mp"
pivot_root . .old; umount -l /.old; cd /w                                  # 8
if [ "$sweep" = 1 ]; then                                                  # 9
  for f in /proc/self/fd/*; do n=${f##*/}; [ "$n" -gt 2 ] && eval "exec $n>&-"; done
fi
# shellcheck disable=SC2086
exec /usr/bin/env -i $fixed /usr/bin/unshare --user --map-user="$uid" --map-group="$gid" -- "$@"   # 10
'''


def grader_argv(argv, mp, rw, ro, env, sweep=True):
    """rw/ro: [(host_src, ns_dst)]. The ns paths are the fixed /w /g /k /tmp /h /out /pack /kc /dev/shm."""
    spec = lambda pairs: "\n".join(f"{s}\t{d}" for s, d in pairs)
    return (["unshare", "--user", "--map-root-user", "--mount", "--pid", "--fork", "--net", "--ipc", "--kill-child",
             "--propagation", "private", "sh", "-c", CONFINE_R3, "sh", mp, str(os.getuid()), str(os.getgid()),
             spec(rw), spec(ro), "1" if sweep else "0", " ".join(f"{k}={v}" for k, v in env.items()), "--"]
            + list(argv))


def stage_mounts(stage, tmp, packpy=None, kc=None, pack_targets=()):
    t = lambda d: os.path.join(tmp, d)
    if stage == 1:
        return [(t("w"), "/w"), (t("t"), "/tmp")], [(t("g"), "/g"), (t("k"), "/k")]
    ro = [(packpy, "/pack"), (kc, "/kc"), (t("k"), "/k")] + [(p, p) for p in pack_targets]   # /k: the sha-checked preexec + grade_child
    return ([(t("w"), "/w"), (t("t"), "/tmp"), (t("h"), "/h"), (t("out"), "/out"), (t("shm"), "/dev/shm")], ro)


def run_stage(stage, argv, tmp, stdin=None, timeout=900, packpy=None, kc=None, pack_targets=(), sweep=True,
              pass_fds=()):
    """-> (rc|None on timeout, stdout bytes, stderr bytes). rc None: the outer unshare was killed (--kill-child takes
    the whole pid namespace down) -> GRADER ERROR."""
    rw, ro = stage_mounts(stage, tmp, packpy, kc, pack_targets)
    mp = os.path.join(tmp, "root")
    os.makedirs(mp, exist_ok=True)
    env = ENV_STAGE1 if stage == 1 else ENV_STAGE2
    launcher_env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8"}   # unshare/mount/pivot_root only
    p = subprocess.Popen(grader_argv(argv, mp, rw, ro, env, sweep),
                         stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp, env=launcher_env,
                         close_fds=True, pass_fds=pass_fds)
    try:
        out, err = p.communicate(stdin, timeout=timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        return None, b"", b"timeout"

