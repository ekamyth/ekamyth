#!/bin/bash
# PROOF KIT: start run_pair.py DETACHED (its own session, survives the launching session ending), with the swebench venv
# FIRST on PATH (the harness calls a bare "python"), and leave a LIVE-RUN note so a handover can name the live run.
# Usage: run-detached.sh <out_dir> <log_file> <run_pair.py args...>      (nothing is passed through a shell: argv as given)
# It does NOT add --go: pass it yourself when you mean the paid run.
set -eu
OUT=$1; LOG=$2; shift 2
VENV="$HOME/hero-archive/ml/swebench-verified/venv/bin"
HERE=$(cd "$(dirname "$0")" && pwd)
[ -x "$VENV/python" ] || { echo "no swebench venv at $VENV" >&2; exit 2; }
"$VENV/python" -c 'import swebench' || { echo "swebench not importable in $VENV" >&2; exit 2; }
NOTE="$OUT.LIVE-RUN.txt"
printf 'started %s\nhost %s\nout %s\nlog %s\nargs %s\nkit head %s\n' "$(date)" "$(hostname)" "$OUT" "$LOG" "$*" \
  "$(git -C "$HERE" rev-parse HEAD 2>/dev/null || echo unknown)" > "$NOTE"
PATH="$VENV:$PATH" PYTHONDONTWRITEBYTECODE=1 nohup python3 "$HERE/run_pair.py" --out "$OUT" "$@" > "$LOG" 2>&1 < /dev/null &
echo "pid $!" >> "$NOTE"
disown 2>/dev/null || true
echo "detached: pid $! ; note $NOTE ; log $LOG"
