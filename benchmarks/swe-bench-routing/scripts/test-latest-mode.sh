#!/bin/bash
# Hermetic test for the public kit's arm B build modes. $0: no network, no docker, no ssh (stubs in a temp dir).
#   Part 0, the top script: its argument block (extracted) rejects missing, empty and malformed --reproduce/--wheel-sha values; the
#           helper is pinned (AB_SHA = this armb-build.sh) and checked before it is sourced; a changed helper fails that check; the
#           helper sourced from the README's copied layout (~/.../deliverables/studio/) defines armb_build.
#   Part 1, armb-build.sh (with a synthetic YHOME): latest mode records the build; --reproduce passes on a match and refuses on a
#           mismatch; installed != running refuses; no answer refuses; an unset YHOME refuses; the home is quoted for the remote shell.
#   Part 2, run1c-driver-v5.py: the build lines are written at the start; a build change DURING a pair (incl. the final pair) makes
#           that pair incomplete and STOPs (END INCOMPLETE); no change runs every pair; a resume on the same build continues; a
#           resume on another build, or of a ledger without a build record, is refused with a STOP and END; mutation control: the
#           driver with both checks removed does NOT stop; without the flags the driver behaves as before; the read-out's first line.
# Exit 1 on any failure. Run from anywhere: bash scripts/test-latest-mode.sh
set -u
D=$(cd "$(dirname "$0")" && pwd) || exit 1; DATA=$D/../data/swe/1c
T=$(mktemp -d /tmp/t-latest.XXXXXX) || exit 1; [ -d "$T" ] || exit 1; trap 'rm -rf "$T"' EXIT
fail=0; chk() { if eval "$2"; then echo "  ok: $1"; else echo "  FAIL: $1"; fail=1; fi; }
TOP=$D/FOUNDER-run1c-100-20261202.sh

echo "== Part 0: the top script"
sed -n '/^# ARGS-BEGIN/,/^# ARGS-END/p' "$TOP" > "$T/args.sh"
args() { bash "$T/args.sh" "$@" >/dev/null 2>&1; echo $?; }
chk "the argument block was extracted" '[ -s "$T/args.sh" ]'
chk "--reproduce with no value -> exit 2" '[ "$(args --reproduce)" = 2 ]'
chk "--reproduce \"\" -> exit 2" '[ "$(args --reproduce "")" = 2 ]'
chk "--reproduce not 12 hex -> exit 2" '[ "$(args --reproduce F6D3E2900AE3)" = 2 ] && [ "$(args --reproduce f6d3e2900ae)" = 2 ]'
chk "--wheel-sha with no value / malformed / with a newline -> exit 2" '[ "$(args --wheel-sha)" = 2 ] && [ "$(args --wheel-sha abc)" = 2 ] && [ "$(args --wheel-sha "$(printf "%064d\nx" 0)")" = 2 ]'
chk "well-formed values -> exit 0" '[ "$(args --reproduce f6d3e2900ae3 --wheel-sha 1094e39442acd52712cae6ed78835104c3c15d1412fc60a68b11f10295226a89 --go)" = 0 ]'
chk "--resume without --go -> exit 2" '[ "$(args --resume)" = 2 ]'
pin=$(sed -n 's/^AB=\$ST\/armb-build.sh; *AB_SHA=\([0-9a-f]\{64\}\).*/\1/p' "$TOP")
chk "the helper is pinned: AB_SHA = this armb-build.sh" '[ "$pin" = "$(shasum -a 256 "$D/armb-build.sh" | cut -d" " -f1)" ]'
chk "the helper is checked (chk) BEFORE it is sourced, and sourced from \$AB" '[ "$(grep -n "chk \"\$AB\" \"\$AB_SHA\"" "$TOP" | cut -d: -f1)" -lt "$(grep -n "^\. \"\$AB\"" "$TOP" | cut -d: -f1)" ]'
eval "$(sed -n '/^sha_ok() {/p' "$TOP")"
cp "$D/armb-build.sh" "$T/changed-helper.sh"; echo '# x' >> "$T/changed-helper.sh"
chk "a changed helper fails the pin (sha_ok)" '! sha_ok "$T/changed-helper.sh" "$pin" && sha_ok "$D/armb-build.sh" "$pin"'
mkdir -p "$T/home/hero-archive/ml/deliverables/studio"; cp "$TOP" "$T/home/hero-archive/ml/deliverables/"; cp "$D/armb-build.sh" "$T/home/hero-archive/ml/deliverables/studio/"
chk "the README layout (helper in deliverables/studio/): sourcing \$AB defines armb_build" '( ST=$T/home/hero-archive/ml/deliverables/studio; AB=$ST/armb-build.sh; . "$AB"; type armb_build >/dev/null 2>&1 )'

echo "== Part 1: armb-build.sh"
VER_LINE=""; HZ=""; SEEN="$T/ssh-cmds"
S() { echo "$1" >> "$SEEN"; case "$1" in *--version*) [ -n "$VER_LINE" ] && echo "$VER_LINE" ;; *healthz*) [ -n "$HZ" ] && echo "$HZ" ;; esac; return 0; }
. "$D/armb-build.sh"
YHOME="/Users/synthetic arm"
VER_LINE="ekamyth 0.1.37rc6 (build 0769e81fe33b)"; HZ='{"runtime":{"source_commit":"0769e81fe33b32bafeec4d2e5375920f0d48b509"}}'
o=$(armb_build 2>&1); r=$?; chk "latest: installed = running -> recorded '0.1.37rc6 0769e81fe33b'" '[ $r = 0 ] && [ "$o" = "0.1.37rc6 0769e81fe33b" ]'
chk "the home is quoted for the remote shell (a space survives)" 'grep -q "^/Users/synthetic\\\\ arm/.local/bin/hero --version" "$SEEN"'
o=$(armb_build 0769e81fe33b 2>&1); r=$?; chk "--reproduce on the same build passes" '[ $r = 0 ] && [ "$o" = "0.1.37rc6 0769e81fe33b" ]'
o=$(armb_build f6d3e2900ae3 2>&1); r=$?; chk "--reproduce on another build refuses" '[ $r != 0 ] && [[ "$o" == *"--reproduce f6d3e2900ae3, but arm B runs build 0769e81fe33b"* ]]'
HZ='{"runtime":{"source_commit":"cd3d9bde3937443d0f13e61c3ab8969a0f63618e"}}'
o=$(armb_build 2>&1); r=$?; chk "installed != running refuses" '[ $r != 0 ] && [[ "$o" == *"is not the running proxy"* ]]'
HZ='{"ok":true}'
o=$(armb_build 2>&1); r=$?; chk "a proxy that does not report its commit refuses" '[ $r != 0 ] && [[ "$o" == *"did not report its build"* ]]'
VER_LINE=""; HZ='{"runtime":{"source_commit":"0769e81fe33b32bafeec4d2e5375920f0d48b509"}}'
o=$(armb_build 2>&1); r=$?; chk "no installed version refuses" '[ $r != 0 ]'
VER_LINE="ekamyth 0.1.37rc6 (build 0769e81fe33b)"
o=$(YHOME="" armb_build 2>&1); r=$?; chk "an unset YHOME refuses (no fixed home fallback)" '[ $r != 0 ] && [[ "$o" == *"YHOME"* ]]'

echo "== Part 2: run1c-driver-v5.py"
mkdir -p "$T/bin" "$T/kit/agent-os-benchmark/mac_smoke" "$T/d" || exit 1
B1=0769e81fe33b32bafeec4d2e5375920f0d48b509; B2=cd3d9bde3937443d0f13e61c3ab8969a0f63618e
cat > "$T/bin/ssh" <<EOF
#!/bin/bash
case "\$*" in *healthz*) echo "{\"runtime\":{\"source_commit\":\"\$(cat $T/COMMIT)\"}}" ;; *) echo '{"data":[{"reason":"x"}]}' ;; esac
EOF
printf '#!/bin/bash\nexit 0\n' > "$T/bin/docker"
printf '#!/bin/bash\nprintf "Filesystem 1G-blocks Used Available\\nx 900 100 800 1%%%% /\\n"\n' > "$T/bin/df"
chmod +x "$T/bin/"*
cat > "$T/kit/agent-os-benchmark/mac_smoke/run_pair.py" <<EOF
import sys, os, json, time
a = sys.argv; t = open(a[a.index("--ids")+1]).read().split()[0]
d = f"aob-swebench-{int(time.time()*1000)}"; os.makedirs(d)
req = [{"call_kind":"main","cost_usd":0.1,"served_model":"claude-sonnet-5-5"}]
row = lambda arm: {"arm":arm,"task_id":t,"outcome":"PASS","pass":True,"requests":req,"list_rate_cost_usd":None,"timeout":False}
open(d+"/results.jsonl","w").write(json.dumps(row("A"))+"\n"+json.dumps(row("B"))+"\n")
n = int(open("$T/NPAIR").read()) + 1 if os.path.exists("$T/NPAIR") else 1; open("$T/NPAIR","w").write(str(n))
if os.path.exists("$T/FLIP_AT") and int(open("$T/FLIP_AT").read()) == n: open("$T/COMMIT","w").write("$B2\n")
EOF
cp "$DATA/ORDER-1c-strata.tsv" "$T/d/"
awk -F'\t' '$1=="E"{print $2}' "$T/d/ORDER-1c-strata.tsv" | head -3 > "$T/d/ids3.txt"
awk -F'\t' '$1=="E"{print $2}' "$T/d/ORDER-1c-strata.tsv" | sed -n 4p > "$T/d/RES.txt"
python3 -I - "$D/run1c-driver-v5.py" "$T/driver-mutant.py" <<'PY'
import sys
s = open(sys.argv[1]).read()
for start in ("    if a.arm_b_build:\n        now_b = armb_commit()\n", "        after_b = armb_commit() if a.arm_b_build else None\n"):
    i = s.index(start); j = s.index('results from two builds are not one run"); break\n', i) + len('results from two builds are not one run"); break\n')
    s = s[:i] + s[j:]
open(sys.argv[2], "w").write(s)
PY
cd "$T" || exit 1
drv() { f=$1; shift; PATH=$T/bin:$PATH python3 -I -B "$f" --kit $T/kit --ids d/ids3.txt --draw "$D/draw-1c-order-v3.py" --reserves d/RES.txt \
  --order d/ORDER-1c-strata.tsv --ledger d/ledger.tsv --verified /dev/null --elig /dev/null --swevenv $T --n 3 "$@"; }
reset() { rm -rf d/ledger.tsv d/pair-* d/used-ids.txt kit/aob-swebench-* FLIP_AT NPAIR; echo $B1 > COMMIT; }
LB="ekamyth 0.1.37rc6 (build 0769e81fe33b); mode latest; wheel sha256 not given"
B=(--arm-b-build 0769e81fe33b --arm-b-label "$LB")
reset; o=$(drv "$D/run1c-driver-v5.py" "${B[@]}" 2>&1)
chk "no build change: 3 pairs, END COMPLETE" '[[ "$o" == *"== pair 3"* && "$o" == *"END: 3 valid pairs of 3; COMPLETE"* && "$o" != *"build changed"* ]]'
chk "the ledger carries the build line and the machine-readable build-commit line" 'grep -q "^# build $LB" d/ledger.tsv && grep -q "^# build-commit 0769e81fe33b$" d/ledger.tsv'
reset; echo 1 > FLIP_AT; o=$(drv "$D/run1c-driver-v5.py" "${B[@]}" 2>&1)
chk "build changed DURING pair 1: that pair is incomplete, STOP, no pair 2, END INCOMPLETE" '[[ "$o" == *"STOP build changed during pair 1"* && "$o" != *"== pair 2"* && "$o" == *"END: 0 valid pairs of 3; INCOMPLETE"* ]] && grep -q "	incomplete	.*build changed during the pair" d/ledger.tsv'
reset; echo 3 > FLIP_AT; o=$(drv "$D/run1c-driver-v5.py" "${B[@]}" 2>&1)
chk "build changed during the FINAL pair: it does not count; END 2 of 3 INCOMPLETE" '[[ "$o" == *"STOP build changed during pair 3"* && "$o" == *"END: 2 valid pairs of 3; INCOMPLETE"* ]]'
chk "the STOP is a ledger line" 'grep -q "^# STOP build changed" d/ledger.tsv'
reset; drv "$D/run1c-driver-v5.py" "${B[@]}" >/dev/null 2>&1; grep -v '^# END' d/ledger.tsv | sed '$d' > d/l2 && mv d/l2 d/ledger.tsv
o=$(drv "$D/run1c-driver-v5.py" "${B[@]}" --resume 2>&1)
chk "a crashed run resumed on the SAME build continues to END COMPLETE" '[[ "$o" == *"END: 3 valid pairs of 3; COMPLETE"* && "$o" != *"resume refused"* ]]'
reset; drv "$D/run1c-driver-v5.py" "${B[@]}" >/dev/null 2>&1; grep -v '^# END' d/ledger.tsv | sed '$d' > d/l2 && mv d/l2 d/ledger.tsv; echo $B2 > COMMIT
o=$(drv "$D/run1c-driver-v5.py" --arm-b-build cd3d9bde3937 --arm-b-label x --resume 2>&1)
chk "a resume on ANOTHER build is refused: STOP + END INCOMPLETE, no new pair" '[[ "$o" == *"STOP resume refused: this ledger was started on build 0769e81fe33b and arm B now runs cd3d9bde3937"* && "$o" == *"INCOMPLETE"* && "$o" != *"== pair"* ]]'
reset; drv "$D/run1c-driver-v5.py" >/dev/null 2>&1; grep -v '^# END' d/ledger.tsv | sed '$d' > d/l2 && mv d/l2 d/ledger.tsv
o=$(drv "$D/run1c-driver-v5.py" "${B[@]}" --resume 2>&1)
chk "a resume of a ledger WITHOUT a build record is refused (start a new run)" '[[ "$o" == *"STOP resume refused: this ledger has no single build record"* && "$o" != *"== pair"* ]]'
reset; echo 1 > FLIP_AT; o=$(drv "$T/driver-mutant.py" "${B[@]}" 2>&1)
chk "MUTATION CONTROL: with both checks removed the run does NOT stop (the test detects a missing check)" '[ "$(cmp -s "$T/driver-mutant.py" "$D/run1c-driver-v5.py"; echo $?)" = 1 ] && [[ "$o" == *"== pair 3"* && "$o" != *"build changed"* ]]'
reset; echo 1 > FLIP_AT; o=$(drv "$D/run1c-driver-v5.py" 2>&1)
chk "without --arm-b-build the driver behaves as before (no build check, no build line)" '[[ "$o" == *"== pair 3"* && "$o" != *"build changed"* ]] && ! grep -q "^# build" d/ledger.tsv'
reset; drv "$D/run1c-driver-v5.py" "${B[@]}" >/dev/null 2>&1; mkdir -p swe/1c; cp d/ORDER-1c-strata.tsv swe/1c/
o=$(python3 -I -B "$D/run1c-readout-v5.py" d/ledger.tsv --verified /dev/null --order swe/1c/ORDER-1c-strata.tsv --n 3 2>&1 | head -1)
chk "the read-out's first line names the build" '[[ "$o" == "arm B build ekamyth 0.1.37rc6 (build 0769e81fe33b); mode latest"* ]]'
[ $fail = 0 ] && echo "ALL PASS" || { echo "SOME FAILED"; exit 1; }
