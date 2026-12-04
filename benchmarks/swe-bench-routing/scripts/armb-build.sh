# Sourced (after its sha256 check) by FOUNDER-run1c-100-20261202.sh. Needs the caller's S() (ssh to arm B as yesaos) and YHOME (arm B's
# home, which the caller reads from the account database).
# armb_build [<repro12>] prints "<version> <commit12>": arm B's INSTALLED build (`hero --version`, "(build <12>)") and the RUNNING proxy's
# commit (healthz?verbose=1 runtime.source_commit). It fails unless both answer and they are the same build, and, given <repro12>
# (--reproduce), unless that build is <repro12>.
armb_build() {
  local v j iv ib rb qh repro=${1:-}
  [ -n "${YHOME:-}" ] || { echo "arm B's home (YHOME) is not set" >&2; return 1; }
  qh=$(printf '%q' "$YHOME")
  v=$(S "$qh/.local/bin/hero --version 2>/dev/null | head -1") || return 1
  j=$(S 'curl -s -m 5 "http://127.0.0.1:8084/healthz?verbose=1"') || return 1
  iv=$(printf '%s' "$v" | sed -n 's/^ekamyth \([^ ]*\) .*/\1/p')
  ib=$(printf '%s' "$v" | sed -n 's/.*(build \([0-9a-f]\{12\}\)).*/\1/p')
  rb=$(printf '%s' "$j" | /usr/bin/python3 -I -c 'import json,sys; print(((json.load(sys.stdin).get("runtime") or {}).get("source_commit") or "")[:12])' 2>/dev/null)
  [ -n "$iv" ] && [ ${#ib} = 12 ] && [ ${#rb} = 12 ] || { echo "arm B did not report its build (installed: ${v:-no answer}; running: ${rb:-no answer})" >&2; return 1; }
  [ "$ib" = "$rb" ] || { echo "arm B's installed build $ib is not the running proxy's $rb: restart the proxy" >&2; return 1; }
  [ -z "$repro" ] || [ "$ib" = "$repro" ] || { echo "--reproduce $repro, but arm B runs build $ib ($iv)" >&2; return 1; }
  echo "$iv $ib"
}
