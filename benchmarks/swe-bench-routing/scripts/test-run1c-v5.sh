#!/bin/bash
# Hermetic tests for driver/scan/readout v5 (third independent plan read: #5, #6, #8, disk P1; approved
# 2026-12-02). Written 2026-12-02. $0, no network, no docker, no ssh: stubs in a temp dir.
# Part 1: each new case runs on v4 (must FAIL it: the "OLD" lines) and on v5 (must pass). Part 2: the whole v4 suite
# (test-run1c-v4.sh) re-run with the v5 tools in place of the v4 ones (regression). Exit 1 on any failure.
set -u
S=$HOME/hero-archive/ml/deliverables/studio; R=$HOME/aob-run/swe/1c
T=$(mktemp -d /tmp/t1c-v5.XXXXXX); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/kit/agent-os-benchmark/mac_smoke" "$T/d"
cat > "$T/bin/docker" <<EOF
#!/bin/bash
echo "\$@" >> $T/docker.log; if [ "\$1" = image ]; then [ -f $T/CACHED ] && exit 0; exit 1; fi; exit 0
EOF
cat > "$T/bin/ssh" <<EOF
#!/bin/bash
if [ -f $T/HOLD_NEXT ]; then rm $T/HOLD_NEXT; echo '{"data":[{"reason":"holdout_control"}]}'; else echo '{"data":[{"reason":"x"}]}'; fi
EOF
cat > "$T/bin/df" <<EOF
#!/bin/bash
if [ -f $T/DFLOW ]; then printf 'Filesystem 1G-blocks Used Available\nx 900 890 10 1%% /\n'; else printf 'Filesystem 1G-blocks Used Available\nx 900 100 800 1%% /\n'; fi
EOF
chmod +x "$T/bin/"*
cat > "$T/kit/agent-os-benchmark/mac_smoke/run_pair.py" <<EOF
import sys, os, json, time
a = sys.argv; ids = a[a.index("--ids")+1]; t = open(ids).read().split()[0]
d = f"aob-swebench-{int(time.time()*1000)}"; os.makedirs(d)
req = [{"call_kind":"main","cost_usd":0.1,"served_model":"claude-sonnet-5-5"}]
post = os.path.exists("$T/POSTCALL")
if post: os.remove("$T/POSTCALL")
row = lambda arm, out, rq: {"arm":arm,"task_id":t,"outcome":out,"pass":out=="PASS","requests":rq,"list_rate_cost_usd":None,"timeout":False}
rows = [row("A","PASS",req), row("B","INVALID",req)] if post else [row("A","PASS",req), row("B","PASS",req)]
open(d+"/results.jsonl","w").write("\n".join(json.dumps(r) for r in rows)+"\n")
EOF
cp "$R/SEED-1c.txt" "$R/ORDER-1c-strata.tsv" "$T/d/"
python3 - "$T" <<'PY'
import sys
T = sys.argv[1]
o = [l.rstrip("\n").split("\t") for l in open(T + "/d/ORDER-1c-strata.tsv") if l.strip()]
open(T + "/d/elig-1c.tsv", "w").write("\n".join(f"{i}\tTrue\tFalse\tyes" for s, i in o) + "\n")
E = [i for s, i in o if s == "E"][:5]
open(T + "/d/ids5.txt", "w").write("\n".join(E) + "\n"); open(T + "/d/IDS-1c-100.txt", "w").write("\n".join(E) + "\n")
PY
export ONEC_DIR=$T/d; cd "$T"; FIRST=$(head -1 d/ids5.txt)
cat d/ids5.txt > d/used.txt
REP=$(python3 -I $S/draw-1c-order-v3.py replace E d/used.txt); echo "$REP" > d/RES.txt
echo "(the draw's same-stratum replacement for $FIRST is $REP)"
fail=0
drv() { v=$1; shift; PATH=$T/bin:$PATH python3 -I $S/run1c-driver-$v.py --kit $T/kit --ids d/ids5.txt --draw $S/draw-1c-order-v3.py --reserves d/RES.txt --order d/ORDER-1c-strata.tsv --ledger d/ledger.tsv --verified /dev/null --elig /dev/null --swevenv $T --n 5 "$@"; }
reset() { rm -rf d/ledger.tsv d/pair-* d/used-ids.txt kit/aob-swebench-* docker.log HOLD_NEXT POSTCALL DFLOW CACHED; }
chk() { if eval "$2"; then echo "  ok: $1"; else echo "  FAIL: $1"; fail=1; fi; }

echo "== Part 1"
echo "== N1 (#5) holdout AND arm B INVALID after a model call on pair 1"
reset; touch HOLD_NEXT POSTCALL; o=$(drv v4 2>&1); reset; touch HOLD_NEXT POSTCALL; n=$(drv v5 2>&1)
chk "OLD v4 books it holdout and replaces it" '[[ "$o" == *"-> holdout"* && "$o" == *"replacement for $FIRST: $REP"* ]]'
chk "NEW v5 STOPS it as incomplete (post-call INVALID), no replacement, END INCOMPLETE" '[[ "$n" == *"-> incomplete"* && "$n" == *"INVALID after a model call"* && "$n" != *"replacement for"* && "$n" == *"END: 0 valid pairs of 5; INCOMPLETE"* ]]'
echo "== N2 (disk P1) image already cached, free disk 10 GiB"
reset; touch CACHED DFLOW; o=$(drv v4 2>&1); reset; touch CACHED DFLOW; n=$(drv v5 2>&1)
chk "OLD v4 runs pairs below the floor" '[[ "$o" != *"< 65"* && "$o" == *"== pair 1"* ]]'
chk "NEW v5 STOPS before pair 1 and prints END INCOMPLETE" '[[ "$n" == *"free disk 10 GiB < 65 before pair $FIRST"* && "$n" != *"== pair"* && "$n" == *"END: 0 valid pairs of 5; INCOMPLETE"* ]]'
echo "== N3 (#8) --resume on a ledger that already STOPPED (4th setup failure) and has its END line"
mkled() { printf "# start 2026-12-02T07:00:00Z\n1\t$FIRST\tE\tprimary\tsetup-invalid\t-\t2026-12-02T07:00:01Z\timage pull failed twice\n# STOP: a 4th setup failure (r5 §4): the run stops and is reported\n# END: 0 valid pairs of 5; INCOMPLETE (descriptive only)\n" > d/ledger.tsv; }
reset; mkled; o=$(drv v4 --resume 2>&1); reset; mkled; n=$(drv v5 --resume 2>&1); rc=$?
chk "OLD v4 revives it to COMPLETE" '[[ "$o" == *"END: 5 valid pairs of 5; COMPLETE"* ]]'
chk "NEW v5 refuses (rc != 0, no pair run, ledger unchanged)" '[[ $rc -ne 0 && "$n" == *"already has an END line"* && "$n" != *"== pair"* ]] && [ "$(grep -c "^# END" d/ledger.tsv)" = 1 ]'
reset; printf "# start 2026-12-02T07:00:00Z\n1\t$FIRST\tE\tprimary\tvalid\t-\t2026-12-02T07:00:01Z\tA=PASS B=PASS calls A=1 B=1\n" > d/ledger.tsv
n=$(drv v5 --resume 2>&1); chk "control: a crashed ledger (no END line) still resumes on v5 and ends 5 valid" '[[ "$n" == *"END: 5 valid pairs of 5; COMPLETE"* ]]'

echo "== N4 (#8, readout) 100 valid pairs but the ledger carries a STOP line"
python3 - "$T/r6" <<'PY'
import sys, os, json
D = sys.argv[1]; os.makedirs(D + "/1c", exist_ok=True); open(D + "/1c/ORDER.tsv", "w").write("")
L = ["# start 2026-12-02T07:00:00Z"]
for k in range(100):
    t = f"repo__t-{k:03d}"; rd = f"{D}/run{k:03d}"; os.makedirs(f"{rd}/{t}", exist_ok=True)
    A, B = (True, True) if k >= 40 else ((False, True) if k < 30 else (True, False))
    rq = [{"call_kind": "main", "cost_usd": 0.1, "served_model": "claude-sonnet-5-5"}]
    open(f"{rd}/results.jsonl", "w").write("\n".join(json.dumps({"arm": a, "task_id": t, "outcome": "PASS" if p else "FAIL", "pass": p, "requests": rq}) for a, p in (("A", A), ("B", B))) + "\n")
    for u in ("noaos", "yesaos"):
        ev = [{"type": "system", "subtype": "init", "cwd": f"/Users/yesaos/ws/{t}"},
              {"type": "assistant", "message": {"id": f"m{k}{u}", "model": "claude-sonnet-5-5", "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}}]
        open(f"{rd}/{t}/stream-{u}.jsonl", "w").write("\n".join(json.dumps(e) for e in ev) + "\n")
    L.append(f"{k+1}\t{t}\tE\t{'primary' if k else 'replacement'}\tvalid\t{rd}\t2026-12-02T07:00:00Z\tx")
    if k == 0:
        L.append("# STOP: a 4th setup failure (r5 §4): the run stops and is reported")
open(D + "/ledger.tsv", "w").write("\n".join(L) + "\n")
PY
ro() { python3 -I $S/run1c-readout-$1.py "$2/ledger.tsv" --verified /dev/null --order "$2/1c/ORDER.tsv" --n 100 2>&1; }
o=$(ro v4 $T/r6); n=$(ro v5 $T/r6)
chk "OLD readout v4 runs the confirmatory test" '[[ "$o" == *"CONFIRMATORY TEST (one"* && "$o" == *"McNemar p ="* ]]'
chk "NEW readout v5: NO CONFIRMATORY TEST, names the STOP, no p-value" '[[ "$n" == *"NO CONFIRMATORY TEST: the ledger has 1 STOP line(s) (first: STOP: a 4th setup failure"* && "$n" != *"McNemar p ="* ]]'
sed -i '' '/^# STOP/d' $T/r6/ledger.tsv; n=$(ro v5 $T/r6)
chk "control: the same ledger without the STOP line gets the test on v5" '[[ "$n" == *"CONFIRMATORY TEST (one"* && "$n" == *"McNemar p ="* ]]'

echo "== N5 (#6) relative reads that leave the workspace"
mkdir -p $T/s/run/repo__t-001 $T/s/run/repo__t-002
python3 - "$T/s/run" <<'PY'
import sys, json
D = sys.argv[1]
def w(t, u, inputs):
    ev = [{"type": "system", "subtype": "init", "cwd": f"/Users/yesaos/ws/{t}"}] + [
          {"type": "assistant", "message": {"id": f"m{i}", "content": [{"type": "tool_use", "name": n, "input": x}]}} for i, (n, x) in enumerate(inputs)]
    open(f"{D}/{t}/stream-{u}.jsonl", "w").write("\n".join(json.dumps(e) for e in ev) + "\n")
w("repo__t-001", "noaos", [("Read", {"file_path": "../answer.diff"})])                 # A: tool path escapes
w("repo__t-001", "yesaos", [("Bash", {"command": "cat ../../other/x.py"})])            # B: Bash token escapes
w("repo__t-002", "noaos", [("Read", {"file_path": "src/a.py"}), ("Bash", {"command": "cat src/../setup.py; python -c 'from .. import x'; git diff a..b"})])   # stays inside
w("repo__t-002", "yesaos", [("Bash", {"command": "ls"})])
PY
o=$(python3 -I $S/run1c-stream-scan-v4.py $T/s/run 2>&1); n=$(python3 -I $S/run1c-stream-scan-v5.py $T/s/run 2>&1)
chk "OLD scan v4 sees no OUT for ../ reads" '[[ "$o" != *"A: OUT"* && "$o" != *"B: OUT"* ]]'
chk "NEW scan v5 flags OUT for the tool path (A) and the Bash token (B), outside prefix /Users" '[[ "$n" == *"repo__t-001 A: OUT 1 | outside prefixes: /Users x1"* && "$n" == *"repo__t-001 B: OUT 1 | outside prefixes: /Users x1"* ]]'
chk "NEW scan v5: src/a.py, src/../setup.py, from .. import, a..b stay inside (no flag on t-002)" '[[ "$n" != *"repo__t-002"* ]]'

echo "== Part 2: the v4 suite with the v5 tools (regression)"
sed -e 's/run v4 --draw/run v5 --draw/' -e 's/ro v4 \$T/ro v5 $T/g' -e 's/run1c-stream-scan-v4\.py/run1c-stream-scan-v5.py/g' \
    -e 's/t1c-v4\.XXXXXX/t1c-v5r.XXXXXX/' $S/test-run1c-v4.sh > $T/reg.sh
[ "$(grep -c 'run v5 --draw' $T/reg.sh)" = 1 ] && [ "$(grep -c 'ro v5 \$T' $T/reg.sh)" = 5 ] && [ "$(grep -c 'ro v4 \$T' $T/reg.sh)" = 0 ] || { echo "  FAIL: regression rewrite"; fail=1; }
r=$(bash $T/reg.sh 2>&1); echo "$r" | grep -E "^  (ok|FAIL)" | sed 's/^/  [v4 suite on v5]/'
chk "the v4 suite passes with the v5 tools (OLD lines still run on v3)" '[[ "$r" == *"ALL PASS"* ]]'
[ $fail -eq 0 ] && echo "ALL PASS (v5 correct; v4 fails where it should; v4 suite green on v5)" || echo "FAILED"
exit $fail
