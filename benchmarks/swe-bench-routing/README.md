# SWE-bench Verified A/B, run 1c: run it like we did (v1)

This folder is the public reproduction kit for our run 1c-s (Mac Studio): 100 SWE-bench Verified tasks, each run twice on one Mac,
plus our results: the S100 snapshot, its ledger and the per-pair results in `results/1c-s-mac-studio/S100/`. Some files differ from the exact bytes we ran, because we removed private references from comments
and text before publishing. Every difference is listed in `CHANGES-vs-run.md`, with the sha256 of each file as we ran it.

- Arm A is plain Claude Code.
- Arm B is Claude Code with Ekamyth Agent OS installed. Step 4 installs the latest release by default; the runner records whichever
  build is installed and running (it does not check that the build is the newest, or update it).

Both arms use the same starting model, and the official SWE-bench harness grades them.

**v1 is our own setup, published as is.** It runs on macOS only, and it needs two user accounts, a fixed folder layout and some
manual setup. Expect friction. v2, a one-command runner with free naming, follows.

The account names (noaos, yesaos), the port (8084) and the folder layout (`~/aob-run`, `~/hero-archive/ml/...`, and in each
arm's home `~/aob-smoke` for task workspaces and `~/aob-pytest` for the pinned pytest) are fixed so the files you run match the published
checksums; free naming comes in v2. (The kit fixes them in `agent-os-benchmark/mac_smoke/run_pair.py`: `ARMS` (search by name),
`PROXY_PORT` (search by name).) This is our exact layout; v2 removes it.

**Edit nothing.** The scripts check each other's sha256 and refuse to run if any pinned file differs. `SHA256SUMS` lists every
payload file here except itself; `kit/SHA256SUMS` lists every kit file, and its own digest is pinned in the top script.
Copy with `cp -R` in Terminal, not with Finder or an archive tool that adds `._*` files. Extra payload files stop the run; the inventory check ignores `__pycache__` contents and `.DS_Store`.

> **How this differs from the run we ran.** The top script here is the one we ran on the Mac Studio
> (sha256 `bccf878d99f08f2e55b6b2ab5b9e7056701e213471a7d3f5dca61256dfd4f338`: plain $100 and Agent OS $100 run caps, a 24 h window,
> ledger `RUN-LEDGER-1c-studio.tsv`), changed in two steps. **v1.1 (a logic change):** arm B's build is no longer pinned: the
> script runs on the build installed in arm B (step 4 installs the latest release) and records it, `--reproduce <build>` restores an
> exact pin, and the run checks the running build before and after every pair and on resume (step 4); the driver gained those checks
> and the read-out a build line. **v1 (public scrubbing, plus the documented home-lookup logic change),** eighteen lines (the line
> numbers here are v1's; v1.1 moved them): lines 29 to 35 pin the new sha256 of the
> files we edited and line 47 pins the digest of the edited kit's `kit/SHA256SUMS`; lines 36 and 58 read arm B's home folder
> from the account database instead of writing it out (and stop if it is missing); lines 3, 4 and 12 (comments) and lines 78,
> 126, 133, 144 and 154 (messages) drop internal names, references and handoffs. The Studio script
> already checked the kit file by file against `kit/SHA256SUMS` (an earlier variant, sha256 `a63408fc…`, checked it by git commit,
> which only works in our private repository). `CHANGES-vs-run.md` lists every changed file, the v1 changed lines (historical line numbers) and the v1.1 additions (current line numbers). One later line still prints `kit commit:` from git; without a git checkout it prints a blank and a git
> error message, which is harmless: nothing stops there.

## What is in this folder

| Path here | What it is |
|---|---|
| `scripts/FOUNDER-run1c-100-20261202.sh` | The one script you run: no arguments = the $0 check, `--go` = the paid run |
| `scripts/run1c-driver-v5.py` | Runs the pairs one at a time and writes the ledger |
| `scripts/run1c-readout-v5.py` | The read-out: its statistics were written before any 1c data; v1.1 added only a build-label line |
| `scripts/run1c-stream-scan-v5.py` | The contamination scan over every session's stream (after the run) |
| `scripts/draw-1c-order-v3.py` | The draw: the order, the 100 ids, the 20 reserves |
| `scripts/provenance-prerun-check.py` | Checks each task's workspace and prompt hold no hidden test material |
| `scripts/partB-recheck-readout.py` | The stream reader the read-out imports |
| `scripts/armb-build.sh` | Reads arm B's installed and running build (sourced by the top script) |
| `scripts/test-latest-mode.sh` | The $0 hermetic test of the build modes: `bash scripts/test-latest-mode.sh` must print `ALL PASS` |
| `scripts/test-run1c-v5.sh`, `scripts/test-run1c-v4.sh` | The $0 hermetic tests for the tools above |
| `data/swe/1c/` | Seed, stratified order, 100 ids, 20 reserves, substitutions (empty), the kit eligibility record, the eligibility checks of the 1c pass |
| `data/swe/` | Our earlier eligibility records; the draw tool reads them to pick a replacement from the reserves, and the read-out reads them for its counts |
| `data/RUN-SMALL-1821-PARTB-IDS-23-20261130.txt` | The 23 ids of the earlier run 1b, excluded from the draw |
| `plan/PLAN-run1c-r5-mlpm-20261201.md` | The pre-registered plan (r5 with the r6 and r7 amendments in the same file) |
| `plan/AMENDMENT-run1c-publication-snapshots-mlpm-20261202.md` | When results are published, and the caveats printed on each |
| `plan/AMENDMENT-run1c-s-continue-to-100-mlpm-20261203.md` | Why the run stopped at 74 valid pairs and how it was continued to 100 |
| `results/1c-s-mac-studio/` | Our results: `S100/` holds the S100 snapshot page, its ledger, the per-pair results (`runs/`) and the read-out run from them |
| `results/1c-s-mac-studio/S100/RECONCILIATION-S100.md` | Reported bills, per-arm kit checks (B outside 3%), and an exploratory residual allocation; no validated cost-saving result |
| `CHANGES-vs-run.md` | Every file that differs from the bytes we ran, with the as-run sha256 |
| `results/1e-mac-studio/` | Run 1e (0.1.37rc6, the routing release): `S100/` holds its snapshot page, ledger, per-pair results (`runs/`), the read-out run from them and descriptive tables |
| `kit/agent-os-benchmark/`, `kit/hero/efficiency/public_rates.json` | The A/B kit of commit 8012101ae4c3 with private references removed (see `CHANGES-vs-run.md`), and the public list-rate card it prices with |
| `kit/SHA256SUMS` | Every kit file's sha256, checked by the script before anything runs |
| `grader/requirements.txt` | The grader venv's exact packages |

The dataset is not included; step 5 rebuilds it byte for byte from the public source.

## Setup

### 1. A Mac and Docker

- macOS on Apple Silicon. Docker Desktop, with x86_64 emulation enabled.
- Free disk: we recommend about 100 GB. The scripts stop below 65 GiB (that floor is in the code).
- Each task image is pulled before its pair and removed after it. Image sizes vary by task; we did not publish a size inventory.

**Other machines may see a different eligible set.** Ours comes from the x86_64 SWE-bench images run under emulation on Apple
Silicon. The eligibility record in `data/swe/1c/`
lists which tasks passed with the official fix and failed with an empty patch, on our machine.

### 2. Two user accounts, named exactly `noaos` and `yesaos`

Create both with System Settings > Users & Groups. Then:

- **Remote Login on.** Use System Settings > General > Sharing.
- **One ssh key per account, from your own account.** `ssh -o BatchMode=yes noaos@localhost true` and the same for
  `yesaos` must both succeed with no prompt. Both host keys must already be in your `known_hosts`.

### 3. Claude Code in each account

- Install Claude Code **2.1.330** with the native installer, as each user, so that `~/.local/bin/claude` exists in both
  homes.
- Give each account its own API key, in its own Console workspace.
  - Follow `kit/agent-os-benchmark/mac_smoke/FOUNDER-STEPS-api-keys.md`, sections 0–3: the workspace, the key, the
    `apiKeyHelper` setting and the probe.
  - The kit never reads a key. It checks only the `apiKeyHelper` string and the key's non-secret name.
- **Set the spend limits in your Console:** **$100** on arm A's workspace and **$100** on arm B's (what we set). **These are the run's hard
  stops.** The scripts also stop dispatching when their own running estimate gets within $2 of either cap, but that estimate prices
  calls with the kit's list-rate card, not with what the Agent OS build you run actually does, so on the latest build it can be wrong
  in either direction: only your Console limits are a guarantee.

### 4. Agent OS in `yesaos` only

**First, sign up at https://ekamyth.ai.** Agent OS needs an access ID from your account to run; without it, arm B won't work.
Sign up once (free), then do the install below as `yesaos`.

**By default, install the latest Agent OS.** As `yesaos`, install it with the public installer, which follows
https://install.ekamyth.ai/latest.json:

    curl -fsSL https://install.ekamyth.ai/install.sh | HERO_PROXY_PORT=8084 sh

Then, as `yesaos`, check that the proxy listens on the port the script needs (`lsof -nP -iTCP:8084 -sTCP:LISTEN` must show one
listener; with none, the script will STOP). `yesaos` must stay logged in (fast user switching) so its proxy keeps running.

The script does not pin a build, and it does not check that the build is the newest or install or update anything: it uses the
build installed in `yesaos`. It reads arm B's **installed** build (`hero --version` from `yesaos`'s `~/.local/bin`) and the
**running** proxy's build (`http://127.0.0.1:8084/healthz?verbose=1`), refuses unless they are the same build, and writes that
build into the ledger's first lines and the read-out's first line. It reads the running build again before and after every pair
(including the last) and when you `--resume`; a pair across which the build changed does not count, and the run STOPs, because
results from two builds are not one run. These checks happen between pairs: they catch a build that stays changed, not a brief update
that comes and goes during a pair, so keep Agent OS updates off for the length of the run. If you pass `--wheel-sha <sha>` (64 hex),
it is recorded as you gave it, not verified.

Neither a fresh install of the latest release nor the live installer was tested by this package's test; the test uses stubs.

**What this means for comparing with us.** Your run measures the build it records. Our published numbers name the build they ran
on. The two are comparable only when the builds match.

**To run on one of our exact builds** (only while that wheel is still hosted), install it pinned and pass `--reproduce <build>` to
every invocation; the script then refuses unless arm B runs exactly that build. The settings go on `sh`, not on `curl`:

- **Run 1c-s ran Agent OS 18.2.3:** wheel `ekamyth-0.1.37rc5-py3-none-any.whl`, sha256
  `1094e39442acd52712cae6ed78835104c3c15d1412fc60a68b11f10295226a89`, build `f6d3e2900ae3`:

      curl -fsSL https://install.ekamyth.ai/install.sh | HERO_PROXY_PORT=8084 EKAMYTH_WHEEL_URL=https://install.ekamyth.ai/ekamyth-0.1.37rc5-py3-none-any.whl EKAMYTH_WHEEL_SHA256=1094e39442acd52712cae6ed78835104c3c15d1412fc60a68b11f10295226a89 sh

  then `bash ~/hero-archive/ml/deliverables/FOUNDER-run1c-100-20261202.sh --reproduce f6d3e2900ae3` (and the same flag with `--go`).
  Our own install used the installer of that build (sha256 `978fac674e3593e0a06aa301f614fa2c0489e7acaea68a4a9e733dcbd127514e`),
  which is not published separately; the public installer is a newer file, a different setup route.
- Our maintainers report that with `EKAMYTH_WHEEL_URL` set, the installer skips latest.json, and on a sha256 mismatch it installs
  nothing. They checked this by reading the installer's code; it has not been run end to end. The wheel URL worked on 2026-12-03, but
  we can't promise it stays hosted after the next release.
- The wheel and installer digests above are maintainer provenance: this folder does not carry those binaries, so they cannot be
  verified from here; the installer's own sha256 check is what protects a pinned install.
- **A fresh install of a pinned wheel has not been tested by us.** We installed 18.2.3 as an upgrade of an existing Agent OS in
  `yesaos`.

**`noaos` gets no Agent OS.** Its Claude Code must have no `ANTHROPIC_BASE_URL`.

### 5. The dataset and the grader, in your own account

- This recipe is maintainer-supplied: this folder carries no record of the download or conversion, so it is not verifiable from
  here. The JSONL hash check at the end of it is what binds the dataset, and it is mandatory.
- Download the SWE-bench Verified parquet from Hugging Face: the edition with the `image` and `eval_script` columns,
  revision `78f471bf655a`, file `test-00000-of-00001.parquet`, sha256
  `030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25`.
- Create a Python 3.11 venv at `~/hero-archive/ml/swebench-verified/venv`, and install `grader/requirements.txt` into it
  (swebench 5.0.2, pandas 3.1.1, pyarrow 26.0.1).
- Rebuild the dataset file with that venv:

  ```sh
  shasum -a 256 test-00000-of-00001.parquet    # must print 030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25
  mkdir -p ~/aob-run/swe/1c
  ~/hero-archive/ml/swebench-verified/venv/bin/python -I -c 'import pandas as pd, sys; open(sys.argv[2], "w").write(pd.read_parquet(sys.argv[1]).to_json(orient="records", lines=True))' test-00000-of-00001.parquet ~/aob-run/swe/verified.jsonl
  [ "$(shasum -a 256 ~/aob-run/swe/verified.jsonl | cut -d' ' -f1)" = 6c8493379cf6cb0b2effc0d6d0b977342f68d155dceaa7f9cd21d60ee02faa7d ] && echo DATASET OK || echo 'STOP: verified.jsonl is not the dataset we ran; do not continue'
  ```

  **Do not continue unless it prints `DATASET OK`.** The kit refuses any other dataset bytes, and the eligibility record is bound to this sha.

### 6. Put the files where the scripts expect them (our exact layout)

In your own account:

| From this folder | To |
|---|---|
| `scripts/FOUNDER-run1c-100-20261202.sh` | `~/hero-archive/ml/deliverables/` |
| every other file in `scripts/` | `~/hero-archive/ml/deliverables/studio/` |
| `data/swe/1c/*` | `~/aob-run/swe/1c/` |
| `data/swe/eligibility.json`, `next21-eligible.txt`, `elig-rolling.tsv` | `~/aob-run/swe/` |
| `data/RUN-SMALL-1821-PARTB-IDS-23-20261130.txt` | `~/aob-run/` |
| `kit/` (`agent-os-benchmark/`, `hero/` and `SHA256SUMS`) | `~/aob-run/proof-kit-8012101a/` |

The kit's `run_pair.py` reads the rate card at `../hero/efficiency/public_rates.json`, relative to `agent-os-benchmark/`,
so keep the two side by side. Copy with `cp -R` in Terminal; add nothing inside `agent-os-benchmark/` or `hero/` (an extra file there, except `__pycache__` contents and `.DS_Store`, stops the run).

Optional $0 checks:

- The kit's own tests run with `python3 -m pytest tests` inside `agent-os-benchmark/`. Run them from a folder whose parents
  are not world-writable (not under `/tmp`): one test in `tests/test_api_key_mode.py` refuses such a folder by design.

## Run

```sh
bash ~/hero-archive/ml/deliverables/FOUNDER-run1c-100-20261202.sh
```

**No arguments = the $0 check (3–5 h, no model call).** It does the following:

- Verifies every pinned file.
- Reads arm B's build (installed = running, or exactly the `--reproduce` build) and arm B's main-turn mode, and prints them.
- For each of the 120 ids, pulls the image, runs the provenance check and removes the image.
- Does the kit's own dry run.

It ends by printing the paid command (with any `--reproduce` / `--wheel-sha` you gave). If it prints `STOP`, it names the reason. Fix that, then run it again.

```sh
bash ~/hero-archive/ml/deliverables/FOUNDER-run1c-100-20261202.sh --go
```

**`--go` = the paid run.**

- It re-checks the file pins, arm B's installed and running build (and, before and after every pair and on --resume, that the running build has not changed), the main-turn mode and each pair's kit preflight. It does
  NOT repeat the 120-id provenance pass or the dry run, so run the no-argument check first.
- It then runs the pairs one at a time, inside a 24 h window.
- Each pair runs and grades A, then runs and grades B, with a 1.5 h cap per pair.
- No new pair starts in the last 20 minutes of the window, or when either running estimate is within $2 of its cap.
- At the end it prints the read-out and the scan. (A plain-language `REPORT.md` generator follows in v1.2.)
- `--go --resume` continues only a run that crashed or was interrupted. A run that wrote its END line is final.

Our pace ranged from about 4 to 10 minutes per pair, depending on the machine's load.

## What the ledger and the read-out mean

The ledger is `~/aob-run/swe/1c/RUN-LEDGER-1c-studio.tsv`, one line per pair. Its columns are:

- sequence
- task id
- stratum (E/M/H)
- role (primary, or a replacement)
- status
- run directory
- window start
- a note with both outcomes and both call counts

Lines starting with `#` are the start, the arm B build (`# build ekamyth <version> (build <commit>); mode latest|reproduce <build>; wheel sha256 …`), the machine-readable `# build-commit <commit>` line a resume must match, every STOP (including `STOP build changed …` and `STOP resume refused …`), and the END line.

The status is one of:

- `valid`: both arms graded PASS or FAIL. It counts.
- `holdout`: Agent OS's router held this task out of routing as its own control sample (a route row says
  `holdout_control`). The pair is replaced from the 20 certified reserves, and each one is counted and listed.
- `setup-invalid`: no result, or one arm INVALID before any model call. The pair is replaced, and at most 3 replacements
  happen this way.
- `incomplete`: an arm went INVALID after a model call, or another state the plan does not classify. The run STOPs for a
  person.

The END line reads `COMPLETE` (100 valid pairs) or `INCOMPLETE (descriptive only)`.

**The read-out:**

- The headline is the paired pass difference, B minus A, with the discordant counts. Per-stratum counts follow.
- The ONE confirmatory test is an exact McNemar on the discordant pairs, run once, only at 100 valid pairs and only with no
  STOP in the ledger.
- Anything smaller, or any run with a STOP, gets no test and no p-value.
- The read-out also prints the model mix and the kit's cost estimate.

**The scan** flags a pair when recorded tool arguments match NET-fetch, OUT (excluding allowed system/scratch paths), or HID-strong.
Package-only network commands and weak markers are counted separately; network activity inside scripts and some relative-path reads
are not detected (see scripts/run1c-stream-scan-v5.py). Flagged pairs stay in the count. For a complete STOP-free confirmatory run, the result is also recomputed without flagged
pairs, and a claim requires agreement. 1c-s S100 has a STOP and is descriptive only; it does not run that recomputation.

The plan in `plan/` has every rule in full.

## Caveats (from the publication amendment, printed on every snapshot; image-architecture wording corrected 2026-12-03)

- Preliminary: n of 100 planned; descriptive only below 100.
- Cost = kit estimate, NOT reconciled to the Console. No cost sentence is a result until reconciliation passes within 3%.
- Contamination scan runs after the run and is descriptive; flagged pairs are listed, not silently dropped.
- Graded by the official SWE-bench harness, run by us, on our Mac (Apple Silicon, x86_64 images under emulation); not independently run. Verified-set
  recall is a caveat.
- No verdict and no retry in the builds our published runs used; their results do not describe those features.
- Independent-review findings that change validity are disclosed; label-only corrections are noted.
- Your workload will differ; run it yourself. Codex not measured.

## Our results

Our results are in `results/1c-s-mac-studio/S100/`: the snapshot page `SNAPSHOT-S100.md`, its ledger, the per-pair
results in `runs/`, and `README-S100-runs.md`, which says how to re-run the read-out there. The Studio run
stopped once, at 74 valid pairs, under its own rule; it then continued in a second segment with its own ledger
(`RUN-LEDGER-1c-studio-seg2.tsv`), under `plan/AMENDMENT-run1c-s-continue-to-100-mlpm-20261203.md`. Because the run had a STOP,
the result is descriptive, with no p-value.

The ledger there is our run ledger (both segments, pair 75 ruled as in the amendment) with run directories shortened to their
names; its outcome notes let you check the pass counts. Pass counts, the paired difference, cost (kit estimate) and the
served-model mix can be recomputed from `runs/`. The contamination scan, the Opus share of Agent OS main replies and patch
similarity need the session streams and patches, which are not published, so they cannot be recomputed here (see
`README-S100-runs.md`). On the
Studio, a small helper typed the script's required Data residency line at its `geo>` prompt (maintainer-reported; the helper is
not published).

### Run 1e: the routing release, on the same 100 tasks

Run 1e (Mac Studio, 2026-12-04) re-ran the same 100 task ids with arm B on Agent OS **0.1.37rc6**, the routing release (maintainer-reported target release:
0.1.37rc6, wheel sha256 `013b0a740f449b9d540b98ee2e29757459cc8c75e28a042abeff2ca2a9335796`; the run used an internal build, and
equivalence to this release is not independently verifiable from this package; the maintainers' member comparison is
`results/1e-mac-studio/S100/MEMBER-COMPARISON-rc6-vs-run-wheel.md`). Arm A (plain Claude Code) was re-run the same day as its control. The ids ran in a
different order, the ones arm B had served on Sonnet in 1c-s first; the order is maintainer-reported as fixed before any 1e data, and the
set is unchanged. Its results are in `results/1e-mac-studio/S100/`: the snapshot page `SNAPSHOT-S100.md`, its ledger, the per-pair
results in `runs/`, the read-out run from them (`readout-from-folder.txt`, compared with the Studio read-out in
`readout-studio-vs-folder.txt`), and descriptive tables in `tables/`. Its bill reconciliation follows as its own page. 1e and 1c-s
are separate runs: they are shown side by side, never pooled.

## Developer notes

- `scripts/test-run1c-v5.sh` is our internal regression test. It is not an outsider check: it needs the v3/v4 driver, read-out
  and scan, which this folder does not ship, and its resume cases use a fixed start date (2026-12-02T07:00Z), so after that
  date's 12 h window they fail with the driver unchanged (a known time bomb). A v5-only test with a start date set relative to
  now is planned for v2.
