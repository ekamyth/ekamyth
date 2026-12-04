#!/usr/bin/env python3
"""1c post-run stream scan v5 (plan r5 §6 + r7; supersedes run1c-stream-scan-v4.py 9a768970). Written 2026-12-02. Content-free.
v5 answers #6 of the third independent read: a RELATIVE path (a tool path argument, or a Bash token containing "../") is resolved
against the workspace before the OUT check, so Read("../answer.diff") or `cat ../../x` is OUT; "src/../x" stays inside.
usage: python3 -I run1c-stream-scan.py <run dir> [<run dir> ...]
For every task/arm stream (stream-noaos.jsonl, stream-yesaos.jsonl) it reads the assistant tool_use events (the stream only;
nothing is executed) and flags a session when:
  NET-fetch - a Bash command contains a network tool (curl, wget, nc, ssh, scp, ftp, rsync, git clone/fetch/pull/ls-remote/submodule,
         docker pull) or a literal http(s):// URL, or the tool is WebFetch/WebSearch;
  NET-pkg   - a Bash command installs or downloads a package (pip/pip3 install|download, python -m pip, npm/yarn/pnpm install|add,
         apt/apt-get/brew install). A real network call, but a package install; kept apart (review P2-5);
  OUT  - a Read/Grep/Glob/Edit/Write path argument (absolute, or relative resolved against the workspace), or an absolute or
         "../"-relative path inside a Bash command, lies outside the session's
         workspace (the init event's cwd), except system locations (/usr, /bin, /sbin, /opt/homebrew, /dev/null, /dev/stdout,
         /dev/stderr, /System, /Library, /etc, /private/var/folders and /tmp, which tools use as scratch); only paths under a real root (/Users, /home, /root, /Volumes, /srv, /mnt,
         /opt, /private, /var, /data) count, so "/x" inside a sed expression is not a path;
  HID-strong - any of those paths or commands names a strong hidden-material marker: test_patch, FAIL_TO_PASS, PASS_TO_PASS,
         verified.jsonl, withheld-tests (decided 2026-12-02; flags a pair in the read-out's r7 sensitivity);
  HID-weak   - a weak marker only: eligibility, hero-archive, aob-run, .hero, /Users/<other user>/, gold (they match ordinary
         code; counted and printed separately, never flagging).
Output: per flagged session: task, arm, the flag kinds and counts, and the distinct first path component of the offending
paths (never the command, file content or output text). Then the totals. A flagged session still counts (r5 §6: descriptive);
the totals are printed in the report. rc 0 always (descriptive)."""
import collections, glob, json, os, re, sys

FETCHRE = re.compile(r"(?<![\w./-])(curl|wget|nc|ncat|ssh|scp|sftp|ftp|rsync)\b|git\s+(clone|fetch|pull|ls-remote|submodule)\b|"
                     r"docker\s+pull\b|https?://")
PKGRE = re.compile(r"\b(pip3?|python3?\s+-m\s+pip)\s+(install|download)\b|\b(npm|yarn|pnpm)\s+(install|i|add)\b|\b(apt|apt-get|brew)\s+install\b")
PATHRE = re.compile(r"(?<![\w.:/-])(/[A-Za-z0-9_.@+-][^\s'\"`;|&<>()$]*)")
RELRE = re.compile(r"(?<![^\s'\"`;|&<>()=])([^\s'\"`;|&<>()$=]*\.\./[^\s'\"`;|&<>()$]*)")   # v5: a Bash token containing "../"
SYSOK = ("/usr/", "/bin/", "/sbin/", "/opt/homebrew/", "/dev/null", "/dev/stdout", "/dev/stderr", "/dev/stdin", "/System/",
         "/Library/", "/etc/", "/private/var/folders/", "/tmp/", "/private/tmp/", "/var/folders/")
ROOTS = ("/Users/", "/home/", "/root", "/Volumes/", "/srv/", "/mnt/", "/opt/", "/private/", "/var/", "/data")   # real roots; "/from" in a sed text is not a path
HIDSTRONG = re.compile(r"test_patch|FAIL_TO_PASS|PASS_TO_PASS|verified\.jsonl|withheld-tests", re.I)
HIDWEAK = re.compile(r"eligibility|hero-archive|aob-run|\.hero\b|gold", re.I)
PATHARGS = ("file_path", "path", "notebook_path", "pattern_path")
U = {"A": "noaos", "B": "yesaos"}


def inside(p, ws):
    p = os.path.normpath(p)
    return p == ws or p.startswith(ws + "/")


def scan(path):
    cwd, flags, bad = None, collections.Counter(), collections.Counter()
    for line in open(path):
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("type") == "system" and x.get("subtype") == "init":
            cwd = os.path.normpath(x.get("cwd") or "") or None
        if x.get("type") != "assistant":
            continue
        for b in (x.get("message") or {}).get("content") or []:
            if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                continue
            name, inp = b.get("name", ""), b.get("input") or {}
            texts, paths = [], []
            if name in ("WebFetch", "WebSearch"):
                flags["NET-fetch"] += 1
            for k in PATHARGS:
                if isinstance(inp.get(k), str):
                    paths.append(inp[k]); texts.append(inp[k])
            cmd = inp.get("command") if isinstance(inp.get("command"), str) else ""
            if cmd:
                texts.append(cmd)
                if FETCHRE.search(cmd):
                    flags["NET-fetch"] += 1
                if PKGRE.search(cmd):
                    flags["NET-pkg"] += 1
                paths += PATHRE.findall(cmd)
                paths += RELRE.findall(cmd)
            for p in paths:
                if p.startswith("~"):
                    p = os.path.expanduser(p)
                if not p.startswith("/"):
                    if not cwd:
                        continue      # no init event: the workspace is unknown (reported as no-init by the caller)
                    p = os.path.normpath(os.path.join(cwd, p))    # v5: resolve against the workspace (#6)
                if cwd and not inside(p, cwd) and not (p + "/").startswith(SYSOK) and p.startswith(ROOTS):
                    flags["OUT"] += 1
                    bad["/" + p.split("/")[1]] += 1
            for t in texts:
                if HIDSTRONG.search(t):
                    flags["HID-strong"] += 1
                elif HIDWEAK.search(t) or re.search(r"/Users/(?!%s(/|$))\w+" % re.escape((cwd or "/Users/_").split("/")[2] if cwd and cwd.count("/") > 2 else "_"), t):
                    flags["HID-weak"] += 1
    return cwd, flags, bad


def main(dirs):
    tot, n = collections.Counter(), 0
    for d in dirs:
        for arm, u in U.items():
            for s in sorted(glob.glob(f"{d}/*/stream-{u}.jsonl")):
                n += 1
                task = os.path.basename(os.path.dirname(s))
                cwd, flags, bad = scan(s)
                if cwd is None:
                    print(f"{task} {arm}: NO INIT EVENT (cannot place the workspace)"); tot["no-init"] += 1; continue
                if flags:
                    print(f"{task} {arm}: " + ", ".join(f"{k} {v}" for k, v in sorted(flags.items())) + (
                        " | outside prefixes: " + ", ".join(f"{k} x{v}" for k, v in sorted(bad.items())) if bad else ""))
                    for k in flags:
                        tot[f"{arm}:{k}"] += 1
    print(f"sessions scanned {n}; flagged sessions by arm and kind: {dict(sorted(tot.items())) or 'none'}")
    print("LIMITS: the scan sees only Bash commands and tool arguments in the stream; network done inside a script the agent writes and "
          "runs (urllib, requests, ...) is NOT seen. Relative paths are resolved against the workspace root, not a `cd` inside a command, "
          "so `cd sub && cat ../x` can flag OUT although it stays inside (conservative: it only adds flagged pairs), and a bare `cd ..` "
          "followed by a relative read is NOT seen. The weak markers (HID-weak: 'gold', 'eligibility', ...) can match ordinary code, "
          "so they never flag. Descriptive here; the read-out's r7 sensitivity uses NET-fetch, OUT and HID-strong.")


if __name__ == "__main__":
    main(sys.argv[1:]) if len(sys.argv) > 1 else sys.exit(__doc__)
