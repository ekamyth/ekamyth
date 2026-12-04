#!/bin/bash
# RUN 1c, r6 amendment (plan PLAN-run1c-r5-mlpm-20261201.md): 100 paired SWE-bench Verified tasks, plain Claude Code (arm A) vs Agent OS
# (arm B) on the Agent OS build installed in arm B (README step 4 installs the latest release; --reproduce <build12> pins one). NO verdict, NO retry. Written 2026-12-01; it supersedes earlier versions.
# Derived from earlier benchmark run scripts.
#   bash FOUNDER-run1c-100-20261202.sh        checks the frozen files and arm B (the wheel is NOT installed here), then ROLLING over the 100 + 20
#                                             reserve ids: pull one image, provenance pre-run check on that id (YES; any NO refuses --go),
#                                             delete the image (floor 65 GiB free, free GiB printed per id); lists one built workspace; then the
#                                             kit's $0 dry run on the 100 and on the 20 (both must return rc 0). Prints the paid line. Spends nothing.
#   bash FOUNDER-run1c-100-20261202.sh --go   re-checks, then runs the pairs one at a time through run1c-driver-v5.py (holdout and setup
#                                             replacements, caps, dispatch cutoff, image removed after each pair), then the read-out and the scan.
#   ... --go --resume                         continues an interrupted run from its ledger (the original 24 h window start is kept).
# Caps: run caps plain $100, Agent OS $100 (2026-12-03: a ceiling, not a target); Console limits are the hard stops; wall window 24 h (2026-12-03) (cost caps unchanged); no new pair starts in the last
# 20 min or when either estimated spend is within $2 of its cap. Nothing else heavy may run on this Mac during the paid run.
# Written for macOS /bin/bash 3.2.
set -u
# ARGS-BEGIN (the test extracts this block)
GO=""; RESUME=""; REPRO=""; WSHA=""; U="usage: $0 [--reproduce <build12>] [--wheel-sha <sha256>] [--go [--resume]]"
while [ $# -gt 0 ]; do
  case "$1" in
    --go) GO=--go ;;
    --resume) RESUME=--resume ;;
    --reproduce|--wheel-sha) { [ $# -ge 2 ] && [ -n "$2" ]; } || { echo "$1 needs a value"; echo "$U"; exit 2; }
      if [ "$1" = --reproduce ]; then REPRO=$2; else WSHA=$2; fi; shift ;;
    *) echo "$U"; exit 2 ;;
  esac; shift
done
[ -z "$RESUME" ] || [ -n "$GO" ] || { echo "$U"; exit 2; }
[ -z "$REPRO" ] || [[ "$REPRO" =~ ^[0-9a-f]{12}$ ]] || { echo "--reproduce takes a 12-hex build commit"; exit 2; }
[ -z "$WSHA" ] || [[ "$WSHA" =~ ^[0-9a-f]{64}$ ]] || { echo "--wheel-sha takes a 64-hex sha256 (it is recorded as you give it, not verified)"; exit 2; }
# ARGS-END
# Arm B build. Default mode uses the build installed in arm B (step 4 of the README installs the latest release): the runner checks
# installed = running and records that build (version, build commit; a --wheel-sha you give is recorded, not verified); it does not
# check release freshness or update anything. It checks the running build before and after every pair and on --resume, and STOPs
# on a change. --reproduce <build12>: refuse unless arm B runs exactly that build (our 1c-s run: f6d3e2900ae3 = 18.2.3, wheel 1094e394...).
KIT=$HOME/aob-run/proof-kit-8012101a            # detached worktree at the pinned kit commit 8012101ae4c3
A1C=$HOME/aob-run/swe/1c; DEL=$HOME/hero-archive/ml/deliverables; ST=$DEL/studio
# Pinned files. A value of FILL means the plan's section 10 blank is not filled yet: the script refuses.
EXCL=$HOME/aob-run/RUN-SMALL-1821-PARTB-IDS-23-20261130.txt;   EXCL_SHA=4521da9e9577241df2c316e4884987df87a834c3f4efc032d5b1bab7fa465a37
SEEDF=$A1C/SEED-1c.txt;           SEED_SHA=fd25b54104c841eb3899eeccfe17286dfe5ea374e777d71fc17f3750f32e9250
ORDF=$A1C/ORDER-1c-strata.tsv;    ORD_SHA=1e522ebbf74ee52c02670a8684d0d9f1d09f032074ab703cc0fe27a6aa595217
IDS100=$A1C/IDS-1c-100.txt;       IDS100_SHA=dd2096dd93bc82d73901662aef9c07aae1e1e7e6523e7b08010b0f7159b555a0
RESF=$A1C/IDS-1c-RESERVES-20.txt; RES_SHA=61534dbba3195e710619fecb2761903ad3467e27050e5ad12e7b8016f6f10621
SUBF=$A1C/SUBSTITUTIONS-1c-100.txt;  SUB_SHA=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
ELIGK=$A1C/ELIG-KIT-1c-v2.json;   ELIGK_SHA=4f8aeeb6354d9f3c2fc0d8dec2a778f8472ff82771adfa7f2366b5cda2ec5d97   # the kit's own eligibility record, covering all 120 ids once decided
DRAW=$ST/draw-1c-order-v3.py;     DRAW_SHA=f544e41b9bd12cae01a0e29f74471fc6d3f914771a74d44c287834e69a7491af
PROV=$ST/provenance-prerun-check.py;  PROV_SHA=3bdbb773c2b2648b9e2e4f64f7ecd29f467ca2ec72e9de5954bddb031b1d5b6a
DRV=$ST/run1c-driver-v5.py;       DRV_SHA=14cde89f311a2ab4999ebd75df88cf21dcaefe548372d0fdee9e5f3bc7af59e3
RDO=$ST/run1c-readout-v5.py;      RDO_SHA=67816781d00eda0a2f29cd669f44c89aa7954602388ad6bc521c5cd52299af8f
SCAN=$ST/run1c-stream-scan-v5.py; SCAN_SHA=95b360fd19e368002433f400c4844cd665623173f32fb9487cbf93dc692089fb
PBR=$ST/partB-recheck-readout.py; PBR_SHA=05610c92f423730bf78aeb41e87a542f66a35362a276869f9d4843cd277ede76     # imported by the read-out for the stream reader
AB=$ST/armb-build.sh;             AB_SHA=7a44f8b5a70d2685c41c81b57ecbf276d5e0d1ab8a915e79494c6112a686ee11    # the arm B build reader, sourced below
YHOME=$(/usr/bin/python3 -I -c 'import pwd; print(pwd.getpwnam("yesaos").pw_dir)') || { echo "STOP: no yesaos account"; exit 1; }; [ -n "$YHOME" ] && [ -d "$YHOME" ] || { echo "STOP: yesaos home not found or not a directory: ${YHOME:-empty}"; exit 1; }; PL=$YHOME/Library/LaunchAgents/com.ekamyth.hero-proxy.plist   # arm B's home, from the account database
LEDGER=$A1C/RUN-LEDGER-1c-studio.tsv
S() { /usr/bin/perl -e 'alarm 60; exec @ARGV' ssh -o BatchMode=yes -o ConnectTimeout=10 yesaos@localhost "$@"; }
sha_ok() { [ "$(shasum -a 256 "$1" 2>/dev/null | cut -d' ' -f1)" = "$2" ] && [ "$2" != FILL ]; }
chk() { sha_ok "$1" "$2" || { echo "STOP: $3 is not the frozen file (or its pin is still FILL): $1"; exit 1; }; }
chk "$EXCL" "$EXCL_SHA" "the exclusion manifest (the 23 ids of 1b)"
chk "$SEEDF" "$SEED_SHA" "the seed file"; chk "$ORDF" "$ORD_SHA" "the order file"
chk "$IDS100" "$IDS100_SHA" "the 100-id file"; chk "$RESF" "$RES_SHA" "the reserve id file"; chk "$SUBF" "$SUB_SHA" "the substitutions file"
chk "$ELIGK" "$ELIGK_SHA" "the kit eligibility record"
chk "$DRAW" "$DRAW_SHA" "the draw tool v3"; chk "$PROV" "$PROV_SHA" "the provenance pre-run check"
chk "$DRV" "$DRV_SHA" "the pair driver"; chk "$RDO" "$RDO_SHA" "the read-out"; chk "$SCAN" "$SCAN_SHA" "the stream scan"; chk "$PBR" "$PBR_SHA" "the stream reader"; chk "$AB" "$AB_SHA" "the arm B build reader"
sha_ok "$KIT/SHA256SUMS" db560ec76e4877592e9e12be9ea23acc2c81ea6b07b273ff416bde1db7782134 && (cd "$KIT" && shasum -a 256 -c --status SHA256SUMS) && [ "$(cd "$KIT" && find agent-os-benchmark hero -type f ! -path "*/__pycache__/*" ! -name .DS_Store | LC_ALL=C sort)" = "$(cut -c67- "$KIT/SHA256SUMS")" ] || { echo "STOP: the kit worktree is not at 8012101ae4c3"; exit 1; }
[ "$(wc -l < "$IDS100" | tr -d ' ')" = 100 ] && [ "$(wc -l < "$RESF" | tr -d ' ')" = 20 ] || { echo "STOP: the id files do not have 100 and 20 ids"; exit 1; }
[ "$(sort "$IDS100" "$RESF" | uniq -d | wc -l | tr -d ' ')" = 0 ] && [ "$(sort "$IDS100" "$RESF" "$EXCL" | uniq -d | wc -l | tr -d ' ')" = 0 ] \
  || { echo "STOP: the 100 and the reserves overlap, or one of them overlaps the 23 of 1b"; exit 1; }
echo "frozen files verified: manifest (23), seed, order, 100 ids, reserves (20), substitutions, kit eligibility record, draw v3, provenance check, driver, read-out, scan, kit 8012101ae4c3"
echo "substitutions: $( [ -s "$SUBF" ] && cat "$SUBF" | tr '\n' ';' || echo none)"

. "$AB"                                          # pinned and checked above (chk), like every other script
ab=$(armb_build "$REPRO") || { echo "STOP: arm B's build is not confirmed (reason above). This script never installs."; exit 1; }
BVER=${ab% *}; BUILD=${ab#* }; MODE=${REPRO:+reproduce $REPRO}; MODE=${MODE:-latest}
echo "arm B build: $BVER (build $BUILD), installed = running; mode: $MODE; wheel sha256: ${WSHA:-not given}"

mode=$(S "p=\$(/usr/sbin/lsof -nP -iTCP:8084 -sTCP:LISTEN -t 2>/dev/null | head -1); [ -n \"\$p\" ] || { echo NOLISTENER; exit 0; }
  e=\$(ps eww -o command= -p \$p 2>/dev/null); [ -n \"\$e\" ] || { echo UNREADABLE; exit 0; }
  [ -f $PL ] && /usr/bin/plutil -lint -s $PL >/dev/null 2>&1 || { echo UNREADABLE; exit 0; }
  n=\$(printf '%s' \"\$e\" | grep -o -E '(^| )HERO_ROUTE_MAIN_TURNS=[^ ]*' | wc -l | tr -d ' ')
  t=\$(printf '%s' \"\$e\" | grep -o -E '(^| )HERO_ROUTE_MAIN_TURNS=[^ ]*' | head -1 | sed 's/^ //')
  pv=\$(/usr/bin/plutil -extract EnvironmentVariables.HERO_ROUTE_MAIN_TURNS raw -o - $PL 2>&1); prc=\$?
  [ \$prc -eq 0 ] || printf '%s' \"\$pv\" | grep -q -F 'No value at that key path' || { echo UNREADABLE; exit 0; }
  [ \"\$n\" -le 1 ] || { echo AMBIGUOUS; exit 0; }
  if [ -z \"\$t\" ] && [ \$prc -ne 0 ]; then echo ABSENT
  elif [ \"\$t\" = HERO_ROUTE_MAIN_TURNS=sticky ] && [ \$prc -eq 0 ] && [ \"\$pv\" = sticky ]; then echo STICKY
  else echo DISAGREE; fi"); mrc=$?
[ $mrc -eq 0 ] || { echo "STOP: could not read arm B's main-turn mode (ssh exit $mrc)"; exit 1; }
MTV=""; MT=()
case "$mode" in
  ABSENT) echo "main-turn mode: sticky, the product default" ;;
  STICKY) echo "main-turn mode: sticky, set by the kit's operator (not the product default)"; MT=(--arm-b-main-turns sticky); MTV=sticky ;;
  *) echo "STOP: arm B's main-turn mode is not 'no override' or exactly 'sticky' in both the plist and the running proxy ($mode)"; exit 1 ;;
esac

SWEV=$HOME/hero-archive/ml/swebench-verified/venv
export PATH="$SWEV/bin:$PATH"          # the grader calls a bare `python`
VER=$HOME/aob-run/swe/verified.jsonl

if [ "$GO" != --go ]; then
  echo "== rolling images + provenance (one id at a time: pull, provenance pre-run check on that id, delete the image; floor 65 GiB free)"
  echo "   THIS TAKES ABOUT 3-5 HOURS for 120 ids and prints one progress line per id (k/120 with free GiB). It is not hung. Spends nothing."
  nno=0; k=0; TMPI=$(mktemp /tmp/run1c-id.XXXXXX)
  for id in $(cat "$IDS100" "$RESF"); do
    k=$((k+1)); img="swebench/sweb.eval.x86_64.${id/__/_1776_}:latest"
    free=$(df -g /System/Volumes/Data | tail -1 | awk '{print $4}')
    [ "$free" -ge 65 ] || { echo "STOP: free disk ${free} GiB < 65 before pulling $id ($k of 120)"; rm -f "$TMPI"; exit 1; }
    had=0; docker image inspect "$img" >/dev/null 2>&1 && had=1
    if [ $had -eq 0 ]; then
      docker pull -q --platform linux/amd64 "$img" >/dev/null 2>&1 || { sleep 30; docker pull -q --platform linux/amd64 "$img" >/dev/null 2>&1; } \
        || { echo "$k $id: image pull failed twice (NO; the driver would count this id as a setup failure)"; nno=$((nno+1)); continue; }
    fi
    printf '%s\n' "$id" > "$TMPI"
    out=$(python3 -I "$PROV" "$KIT/agent-os-benchmark" "$VER" "$TMPI" 2>&1); prc=$?
    echo "$k/120 free ${free} GiB: $(echo "$out" | head -1)"
    [ $prc -eq 0 ] || { nno=$((nno+1)); echo "$out" | head -3; }
    if [ $k -eq 1 ]; then
      echo "== one built workspace (the first id), as the agent sees it: file count, and any name that looks like hidden material"
      python3 -I - "$KIT" "$VER" "$id" <<'PY'
import io, json, re, sys, tarfile, tempfile
kit, ds, iid = sys.argv[1:4]
sys.path[:0] = [kit + "/agent-os-benchmark/kit", kit + "/agent-os-benchmark/kit/confine"]
import swebench as SW
inst = next(r for r in map(json.loads, open(ds)) if r["instance_id"] == iid)
with tempfile.TemporaryDirectory() as tmp:
    data, _ = SW.workspace(inst, tmp)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        names = tf.getnames()
bad = [n for n in names if re.search(r"test_patch|FAIL_TO_PASS|PASS_TO_PASS|\.orig$|\.rej$|gold|\.hero|verified\.jsonl", n, re.I)]
print(f"{iid}: {len(names)} entries; top level: {sorted({n.split('/')[0] for n in names})[:25]}")
print("hidden-material-looking names: " + (", ".join(bad[:10]) if bad else "none"))
sys.exit(1 if bad else 0)
PY
      [ $? -eq 0 ] || { echo "STOP: the built workspace holds a name that looks like hidden material. Nothing is spent."; rm -f "$TMPI"; exit 1; }
    fi
    [ $had -eq 1 ] || docker rmi "$img" >/dev/null 2>&1
  done
  rm -f "$TMPI"
  [ $nno -eq 0 ] || { echo "STOP: $nno id(s) with a NO or a failed pull above. Nothing is spent. Fix the cause, or open an issue on this repository with this output."; exit 1; }
  echo "PROVENANCE PRE-RUN: 120 ids, 0 NO"
  cd "$KIT" || { echo "STOP: no kit at $KIT"; exit 1; }
  echo "kit commit: $(git -C "$KIT" rev-parse --short=12 HEAD)"
  for f in "$IDS100" "$RESF"; do
    echo "== kit \$0 dry run ($(basename "$f"))"
    python3 agent-os-benchmark/mac_smoke/run_pair.py --swebench "$VER" --elig "$ELIGK" --launcher ssh --api-key ${MT[@]+"${MT[@]}"} --ids "$f" --wall-cap-h 12; rc=$?
    [ $rc -eq 0 ] || { echo "STOP: the dry run on $(basename "$f") refused (rc $rc). Fix the cause, or open an issue on this repository with the output."; exit $rc; }
  done
  echo
  echo "THE \$0 CHECKS ARE CLEAN. RUN 1c on arm B build $BVER ($BUILD, mode $MODE): up to 100 pairs plus replacements, plain \$100 and Agent OS \$100 as"
  echo "the hard stops (each account's Console limit as you set it), wall window 24 h, no verdict, no retry. Run nothing else heavy on this Mac meanwhile."
  echo "The one command:"
  echo "  bash $DEL/$(basename "$0")${REPRO:+ --reproduce $REPRO}${WSHA:+ --wheel-sha $WSHA} --go"
  exit 0
fi

# --go
[ -z "$RESUME" ] && [ -e "$LEDGER" ] && { echo "STOP: $LEDGER exists. To continue that run: bash $0 --go --resume. Otherwise preserve this ledger and select a new run separately."; exit 1; }
echo "== RUN 1c --go $(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 -I "$DRV" --kit "$KIT" --ids "$IDS100" --reserves "$RESF" --draw "$DRAW" --order "$ORDF" --ledger "$LEDGER" --verified "$VER" \
  --elig "$ELIGK" --swevenv "$SWEV" --n 100 --cap-a 100 --cap-b 100 --window-h 24 --cutoff-min 20 --margin 2 ${MTV:+--main-turns "$MTV"} ${RESUME:+--resume} \
  --arm-b-build "$BUILD" --arm-b-label "ekamyth $BVER (build $BUILD); mode $MODE; wheel sha256 ${WSHA:-not given}"
drc=$?
echo "== read-out (counts, shares and estimated $; the kit's estimate is NOT the Console bill: reconcile against each org's Console before anything is quoted)"
python3 -I "$RDO" "$LEDGER" --verified "$VER" --order "$ORDF" --n 100
echo "== stream scan (r5 section 6): network fetches and reads outside the workspace; descriptive"
python3 -I "$SCAN" $(grep -v '^#' "$LEDGER" | cut -f6 | grep -v '^-$' | sort -u)
echo "driver exit $drc (0 = 100 valid pairs; 3 = INCOMPLETE, descriptive only). Ledger: $LEDGER"
echo "Save this output with the run ledger. Nothing was installed or changed on arm B."
exit $drc
