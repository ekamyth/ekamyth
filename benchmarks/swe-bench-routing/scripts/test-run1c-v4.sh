#!/bin/bash
# Hermetic tests for the r7 changes (driver v4, readout v4). Written 2026-12-02. $0, no network, no docker, no ssh: stubs in a temp dir.
# Every r7 change is run against the v3 tool too, which must FAIL it (the "OLD" lines); the script exits 1 otherwise.
set -u
S=$HOME/hero-archive/ml/deliverables/studio; R=$HOME/aob-run/swe/1c
T=$(mktemp -d /tmp/t1c-v4.XXXXXX); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/kit/agent-os-benchmark/mac_smoke" "$T/d"
cat > "$T/bin/docker" <<EOF
#!/bin/bash
echo "\$@" >> $T/docker.log; [ "\$1" = image ] && exit 1; exit 0
EOF
cat > "$T/bin/ssh" <<EOF
#!/bin/bash
if [ -f $T/HOLD_NEXT ]; then rm $T/HOLD_NEXT; echo '{"data":[{"reason":"holdout_control"}]}'; else echo '{"data":[{"reason":"x"}]}'; fi
EOF
cat > "$T/bin/df" <<EOF
#!/bin/bash
if [ -f $T/DFLOW ]; then printf 'Filesystem 1G-blocks Used Available\nx 900 890 10 1%% /\n'; else printf 'Filesystem 1G-blocks Used Available\nx 900 100 800 1%% /\n'; fi
EOF
cat > "$T/fbdraw.py" <<EOF
import sys
print("FALLBACK-M " + open("$T/d/RES.txt").read().split()[0])
EOF
chmod +x "$T/bin/"*
cat > "$T/kit/agent-os-benchmark/mac_smoke/run_pair.py" <<EOF
import sys, os, json, time
a = sys.argv; ids = a[a.index("--ids")+1]; t = open(ids).read().split()[0]
if os.path.exists("$T/REFUSE"): print("REFUSED (\$0): eligibility"); sys.exit(2)
d = f"aob-swebench-{int(time.time()*1000)}"; os.makedirs(d)
req = [{"call_kind":"main","cost_usd":0.1,"served_model":"claude-sonnet-5-5"}]
mixed = os.path.exists("$T/MIXED"); one = os.path.exists("$T/ONESIDE")
for f in ("$T/MIXED", "$T/ONESIDE"):
    if os.path.exists(f): os.remove(f)
row = lambda arm, out, rq: {"arm":arm,"task_id":t,"outcome":out,"pass":out=="PASS","requests":rq,"list_rate_cost_usd":None,"timeout":False}
rows = [row("A","INVALID",[]), row("B","INVALID",req)] if mixed else [row("A","INVALID",[]), row("B","PASS",req)] if one else [row("A","PASS",req), row("B","PASS",req)]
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
: > d/used.txt; cat d/ids5.txt > d/used.txt
REP=$(python3 -I $S/draw-1c-order-v3.py replace E d/used.txt); echo "$REP" > d/RES.txt; : > d/RES-empty.txt
echo "(the draw's same-stratum replacement for $FIRST is $REP)"
fail=0
run() { v=$1; shift; PATH=$T/bin:$PATH python3 -I $S/run1c-driver-$v.py --kit $T/kit --ids d/ids5.txt --order d/ORDER-1c-strata.tsv --ledger d/ledger.tsv --verified /dev/null --elig /dev/null --swevenv $T --n 5 "$@"; }
v3() { run v3 --draw "${DRAWP:-$S/draw-1c-order-v3.py}" "$@"; }
v4() { run v4 --draw "${DRAWP:-$S/draw-1c-order-v3.py}" --reserves "${RESP:-d/RES.txt}" "$@"; }
reset() { rm -rf d/ledger.tsv d/pair-* d/used-ids.txt kit/aob-swebench-* docker.log REFUSE HOLD_NEXT MIXED ONESIDE DFLOW; }
chk() { if eval "$2"; then echo "  ok: $1"; else echo "  FAIL: $1"; fail=1; fi; }

echo "== D1 holdout, the draw's replacement is NOT in the certified reserves"
reset; touch HOLD_NEXT; o=$(v3 2>&1); reset; touch HOLD_NEXT; n=$(RESP=d/RES-empty.txt v4 2>&1)
chk "OLD v3 replaces it anyway" '[[ "$o" == *"replacement for $FIRST: $REP"* ]]'
chk "NEW v4 STOPS with 'no replacement in the certified reserves' and ends INCOMPLETE" '[[ "$n" == *"no replacement in the certified reserves"* && "$n" == *"INCOMPLETE"* && "$n" != *"replacement for $FIRST:"* ]]'
echo "== D2 the draw answers FALLBACK-M (even with an id that is a reserve)"
reset; touch HOLD_NEXT; o=$(DRAWP=$T/fbdraw.py v3 2>&1); reset; touch HOLD_NEXT; n=$(DRAWP=$T/fbdraw.py v4 2>&1)
chk "OLD v3 takes it as a quota change" '[[ "$o" == *"FALLBACK-M"* && "$o" == *"replacement for $FIRST"* ]]'
chk "NEW v4 STOPS" '[[ "$n" == *"no replacement in the certified reserves"* && "$n" == *"draw said: FALLBACK-M"* && "$n" == *"INCOMPLETE"* ]]'
echo "== D3 holdout, the replacement IS a certified reserve: replaced with a 'replaces' note, holdouts uncapped"
reset; touch HOLD_NEXT; n=$(v4 2>&1)
chk "NEW v4 replaces and completes 5 of 5" '[[ "$n" == *"replacement for $FIRST: $REP"* && "$n" == *"END: 5 valid"* ]] && grep -q "replaces $FIRST" d/ledger.tsv'
echo "== D4a arm A INVALID with 0 calls, arm B PASS (rule: setup-invalid, replaced from the certified reserves)"
reset; touch ONESIDE; n=$(v4 2>&1)
chk "NEW v4 books setup-invalid, replaces with the reserve and completes 5 of 5" '[[ "$n" == *"-> setup-invalid"* && "$n" == *"replacement for $FIRST: $REP"* && "$n" == *"END: 5 valid"* ]] && grep -q "replaces $FIRST" d/ledger.tsv'
echo "== D4b mixed: arm A INVALID with 0 calls, arm B INVALID after 1 model call (STOP as incomplete)"
reset; touch MIXED; o=$(v3 2>&1); reset; touch MIXED; n=$(v4 2>&1)
chk "OLD v3 books it setup-invalid" '[[ "$o" == *"-> setup-invalid"* ]]'
chk "NEW v4 STOPS it as incomplete" '[[ "$n" == *"-> incomplete"* && "$n" == *"a state the plan does not classify"* && "$n" == *"INCOMPLETE"* ]]'
echo "== D5 free disk under the floor: the STOP is followed by the END line"
reset; touch DFLOW; o=$(v3 2>&1); reset; touch DFLOW; n=$(v4 2>&1)
chk "OLD v3 exits with no END line" '[[ "$o" == *"free disk 10 GiB < 65"* && "$o" != *"END:"* ]]'
chk "NEW v4 prints END ... INCOMPLETE" '[[ "$n" == *"free disk 10 GiB < 65"* && "$n" == *"END: 0 valid pairs of 5; INCOMPLETE"* ]]'
echo "== D6 the v3 checks still hold on v4: kit refusal STOPS; --resume keeps a pending replacement"
reset; touch REFUSE; n=$(v4 2>&1); chk "kit REFUSED stops" '[[ "$n" == *"kit REFUSED"* ]]'
reset; printf "# start 2026-12-02T07:00:00Z\n1\t$FIRST\tE\tprimary\tholdout\t-\t2026-12-02T07:00:01Z\tA=PASS B=PASS calls A=1 B=1\n" > d/ledger.tsv
n=$(v4 --resume 2>&1); chk "--resume runs the reserve and ends 5 valid" '[[ "$n" == *"END: 5 valid"* ]]'

echo "== readout: synthetic 100 valid pairs (60 both pass, 30 B-only, 10 A-only); scan flags via a curl in arm B"
mk() {   # $1 dir, $2 n flagged B-only pairs, $3 duplicate the last id (1/0), $4 all-concordant (1/0), $5 HID-strong in pair 46 arm A (1/0)
         # every fixture also has a HID-weak "gold" in pair 47 arm A, which must never flag
python3 - "$@" <<'PY'
import sys, os, json
D, nf, dup, conc = sys.argv[1], int(sys.argv[2]), sys.argv[3] == "1", sys.argv[4] == "1"
hs = len(sys.argv) > 5 and sys.argv[5] == "1"
os.makedirs(D + "/1c", exist_ok=True); open(D + "/1c/ORDER.tsv", "w").write("")
L = []
for k in range(100):
    t = f"repo__t-{(98 if (dup and k == 99) else k):03d}"; rd = f"{D}/run{k:03d}"; os.makedirs(f"{rd}/{t}", exist_ok=True)
    A, B = (True, True) if conc or k >= 40 else ((False, True) if k < 30 else (True, False))
    rq = [{"call_kind": "main", "cost_usd": 0.1, "served_model": "claude-sonnet-5-5"}]
    open(f"{rd}/results.jsonl", "w").write("\n".join(json.dumps({"arm": a, "task_id": t, "outcome": "PASS" if p else "FAIL", "pass": p, "requests": rq})
                                                       for a, p in (("A", A), ("B", B))) + "\n")
    for a, u in (("A", "noaos"), ("B", "yesaos")):
        cmd = "curl -s https://example.org/x" if (a == "B" and k < nf) else "cat tests/test_patch.diff" if (a == "A" and k == 45 and hs) \
              else "grep -rn gold src" if (a == "A" and k == 46) else "ls"
        ev = [{"type": "system", "subtype": "init", "cwd": f"/work/{t}"},
              {"type": "assistant", "message": {"id": f"m{k}{a}", "model": "claude-sonnet-5-5", "content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}]
        open(f"{rd}/{t}/stream-{u}.jsonl", "w").write("\n".join(json.dumps(e) for e in ev) + "\n")
    L.append(f"{k+1}\t{t}\tE\tprimary\tvalid\t{rd}\t2026-12-02T07:00:00Z\tx")
open(D + "/ledger.tsv", "w").write("\n".join(L) + "\n")
PY
}
ro() { python3 -I $S/run1c-readout-$1.py "$2/ledger.tsv" --verified /dev/null --order "$2/1c/ORDER.tsv" --n 100 2>&1; }
mk $T/r1 1 0 0; o=$(ro v3 $T/r1); n=$(ro v4 $T/r1)
chk "OLD v3 has no flagged ids and no sensitivity line" '[[ "$o" != *"SENSITIVITY"* && "$o" != *"flagged pair"* ]]'
chk "NEW v4: 1 flagged (Agent OS 1, plain 0) with its id; sensitivity on 99 pairs; claim condition YES" '[[ "$n" == *"1 flagged pair(s) of 100; flagged sessions plain 0, Agent OS 1; ids: repo__t-000"* && "$n" == *"SENSITIVITY (r7), without the 1 flagged pair(s): 99 pairs, B-only 29, A-only 10"* && "$n" == *"decision: YES"* ]]'
mk $T/r5 1 0 0 1; n=$(ro v4 $T/r5); o=$(python3 -I $S/run1c-stream-scan-v3.py $T/r5/run04[56] 2>&1); s4=$(python3 -I $S/run1c-stream-scan-v4.py $T/r5/run04[56] 2>&1)
chk "OLD scan v3 lumps test_patch and gold together as HID" '[[ "$o" == *"repo__t-045 A: HID 1"* && "$o" == *"repo__t-046 A: HID 1"* ]]'
chk "NEW scan v4 splits them: HID-strong (test_patch) and HID-weak (gold)" '[[ "$s4" == *"repo__t-045 A: HID-strong 1"* && "$s4" == *"repo__t-046 A: HID-weak 1"* ]]'
chk "NEW readout v4 flags the HID-strong pair (plain 1) but not the HID-weak one; HID-weak counted" '[[ "$n" == *"2 flagged pair(s) of 100; flagged sessions plain 1, Agent OS 1; ids: repo__t-000, repo__t-045"* && "$n" == *"plain {'"'"'HID-weak'"'"': 1}"* ]]'
mk $T/r2 12 0 0; n=$(ro v4 $T/r2)
chk "NEW v4: 12 flagged B-only pairs flip the p <= 0.05 decision -> claim condition NO" '[[ "$n" == *"B-only 18, A-only 10"* && "$n" == *"decision: NO (no claim is made)"* ]]'
mk $T/r3 0 1 0; o=$(ro v3 $T/r3); n=$(ro v4 $T/r3)
chk "OLD v3 runs the test on a repeated id" '[[ "$o" == *"CONFIRMATORY TEST"* ]]'
chk "NEW v4: distinct-ids FAIL and no confirmatory test" '[[ "$n" == *"99 distinct of 100 valid pairs: FAIL"* && "$n" == *"NO CONFIRMATORY TEST"* && "$n" != *"McNemar p ="* ]]'
mk $T/r4 0 0 1; n=$(ro v4 $T/r4)
chk "NEW v4: zero discordant -> no CI for the B-only share; distinct-ids PASS" '[[ "$n" == *"B-only share of discordant pairs: no discordant pairs"* && "$n" != *"Clopper-Pearson"* && "$n" == *"distinct of 100 valid pairs: PASS"* ]]'
[ $fail -eq 0 ] && echo "ALL PASS (new behaviour correct; old behaviour fails where it should)" || echo "FAILED"
exit $fail
