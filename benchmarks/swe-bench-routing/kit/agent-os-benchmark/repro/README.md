# The minimal A/B run: how to re-run it and check the claim

One frozen task pack, two arms on the same Mac, the same model and the same Claude Code, run on
subscriptions:

- **A = `noaos`**: Claude Code with no Agent OS.
- **B = `yesaos`**: Claude Code with Agent OS installed.

The run covers **84 tasks**: the pack's 87 ids minus exactly the 3 that fail packcheck's oracle check. Both
`run_pair.py` and `analyze.py` read those 3 from the pack record (`repro/pack/packcheck-failures.json`), refuse unless
there are exactly 3, and list them by id and reason. The order is the 84 ids sorted, then shuffled once with seed
`20261122`; `run_pair.py` refuses any other seed for the pack's own ids, prints the order's full sha256 and writes the
ordered list and the sha to `run.json` before task 1.

Per task, A runs and then B, interleaved. Each (task, arm) gets one raw row. `analyze.py` turns the rows into the
claim lines of the claim rule v0 with AMENDMENTS 1-5 (sha256 `7836837abdbf4a467dfea89d2629e553c4a1efe3b309185fa817fc11513cc8fa`), and refuses any other
`--claim-rule-sha`, including the five older ones (c62a2b0c, 9e12022e, 0f695080, 83819ccd, de78b8c9).

**Same model = the same STARTING model (AMENDMENTS 4, 5).** The starting model is a RUN SETTING:
`run_pair.py --starting-model <id>`; the default starting model is `claude-fable-5-2`. Both arms launch with `--model <that id>`; the pre-flight asserts it in both arms' argv
(`run_pair.py::start_model_problems`), and `run.json` and every row record `starting_model`. Another start needs no
code change; it must be a model of arm B's set with a price (the kit's sha-pinned card, else the public list rate:
`run.json` records `price_source`), or the run refuses at $0 before task 1. `analyze.py` reads the recorded start. Arm B runs Agent OS AS
SHIPPED: no pin, no `model_locked`, so Route's moves (sub-agent and compaction calls to claude-sonnet-5-5, background
calls to claude-haiku-5-5; a main turn never moves) are part of the treatment. Every request of both arms is recorded
with its `call_kind` and its SERVED model, and priced at that model's row (see "The per-request record").

The wrapper is `agent-os-benchmark/mac_smoke/run_pair.py`. Its docstring has the detail: §1f covers this run, and
§1..§1e cover the per-arm isolation, which this run leaves unchanged.

## Start it

Four commands, in this order. `$PACK` is the frozen pack dir and `picks-ids.txt` the pack's 87 ids (steps 1 and 2
below, once). The run drops the 3 packcheck failures itself and runs the other 84.

```sh
cd /path/to/this/release/kit     # the folder holding agent-os-benchmark/ and hero/
python3 agent-os-benchmark/mac_smoke/run_pair.py --tasks picks-ids.txt --pack "$PACK" --seed 20261122 --launcher ssh --wall-cap-h 4 --go --out ab-run
python3 agent-os-benchmark/repro/analyze.py ab-run/results.jsonl --claim-rule-sha 7836837abdbf4a467dfea89d2629e553c4a1efe3b309185fa817fc11513cc8fa
```

- **`--launcher ssh` is the A/B run's documented launcher.** Each arm step starts with
  `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes <arm>@localhost` and a fixed command that runs Claude Code at its
  absolute path `~/.local/bin/claude` (2.1.330). It uses keys only and never asks for a password, so it needs Remote
  Login on and a key for each arm user. (`StrictHostKeyChecking=yes` means each arm's host key must already be in your
  `known_hosts`.) Nothing in the run reads, prints, copies or logs a login or a token.
- **Before task 1, a pre-flight per arm** prints only pass or FAIL: (a) the launcher can run `true` as that arm
  (`ssh -o BatchMode=yes <arm>@localhost true`); (b) that arm's Claude Code is logged in (`claude auth status`; the
  wrapper keeps only a yes or no). If either arm fails, the run stops before task 1 and names the arm and the step. Log
  that arm in (`claude`, then `/login`, as that user) and run the same command again.
- **Before task 1, the run record** `ab-run/run.json` holds the 84-id order, its sha256, the claim rule's sha256 and
  the 3 excluded ids with their reasons. The run prints the same.
- **Where things land:** the run dir is `ab-run/` in the kit folder (mode 0700; `--out` must not exist yet). The rows
  are in `ab-run/results.jsonl`; the run record is `ab-run/run.json`.
- **The wall cap never discards a finished arm.** Only an arm still running when the cap passes is stopped; it is
  recorded `timeout` (with `wall_capped: true`). The tasks not started are `not-run: wall-cap`.
- `--launcher sudo` (the command-line default) starts each step with `sudo -n -u <arm>`; you type your Mac password
  once, the wrapper keeps the ticket alive (`sudo -n -v` every 60 s, never asking) and drops it (`sudo -k`) at the end.
  A ticket lost mid-run records that task `not-run: sudo-ticket` and stops the run cleanly. It is not the documented
  launcher for this run.

## What you need

- **The Mac set up per `agent-os-benchmark/mac_smoke/FOUNDER-STEPS.md`:**
  - the two macOS users `noaos` and `yesaos`;
  - Claude Code **exactly 2.1.330** at `~/.local/bin/claude` in each;
  - pytest 8.3.5 in each arm's kit pytest directory (aob-arm's `PYTEST_DIR`, under the arm's home);
  - Agent OS installed into `yesaos` (`run_pair.py --install-aos …`, once).
- **Each arm logged in to its own subscription, once, as that user.** The wrapper never reads, copies or logs a login.
  An API key in an arm's settings is not needed and not used.
- **The frozen pack directory.** Its `PACK.json` sha256 must be
  `3a148b861a2a3263bb6698d836bb90238fd8d89bb3e6404eab783307593aa1b1` (`aa75f2cd...` is the id-selection freeze
  record, not the pack). **This legacy pack is not distributed with this release**, and it cannot be rebuilt from
  public data. The v1 benchmark is the SWE-bench Verified run: follow the instructions in the release's top-level
  `README.md` instead. If you hold a copy of the pack, everything below checks it, so a wrong copy refuses rather than runs.
- Run from this release's kit folder, with the Apple `python3`.

## The commands

```sh
PACK=/path/to/the/frozen/pack
```

### 1. Check the pack

There are two checks. Both must pass.

```sh
sha256sum "$PACK/PACK.json"        # (macOS: shasum -a 256)  -> 3a148b861a2a3263bb6698d836bb90238fd8d89bb3e6404eab783307593aa1b1
python3 -c 'import sys; sys.path.insert(0, "agent-os-benchmark/kit"); import convert; print(convert.verify_pack(sys.argv[1]))' "$PACK"
                                   # -> ('3a148b861a2a...', [])   an empty list: every file matches PACK.json
```

### 2. Get the 87 ids (the run uses 84 of them)

`picks-ids.txt` is committed at `agent-os-benchmark/repro/picks-ids.txt` (sha256
`9b3e7b512b0dd6cb8fbafcece1997b8541b31216934757fc14c67acade5b135a`; the pack was built from it).

The pack carries the ids itself:

- PACK.json's `tasks` is the ids file's order.
- `sources.ids` is that file's sha256.

So derive the file from the pack, and check the result against both:

```sh
python3 -c 'import json, sys; sys.stdout.write("".join(t + "\n" for t in json.load(open(sys.argv[1] + "/PACK.json"))["tasks"]))' "$PACK" > picks-ids.txt
sha256sum picks-ids.txt            # -> 9b3e7b51...b135a, and equal to PACK.json's sources.ids
wc -l picks-ids.txt                # -> 87 (the run drops the 3 in repro/pack/packcheck-failures.json)
```

`run.json` records `tasks_file_sha256` and `tasks_file_is_pack_ids`, which is true when the file you ran is exactly
the pack's ids.

### 3. The dry run

The dry run calls nothing and runs nothing. It prints:

- the seeded order;
- the caps;
- the checks `--subscription` turns off.

```sh
python3 agent-os-benchmark/mac_smoke/run_pair.py --tasks picks-ids.txt --pack "$PACK" --seed 20261122
```

### 4. The mini-run

The mini-run uses one id. It prints each arm's wall time, which tells you whether the full run fits the wall cap.

```sh
head -1 picks-ids.txt > one-id.txt
python3 agent-os-benchmark/mac_smoke/run_pair.py --tasks one-id.txt --pack "$PACK" --go --out ab-mini
```

### 5. Both arms, all 84 tasks

```sh
python3 agent-os-benchmark/mac_smoke/run_pair.py --tasks picks-ids.txt --pack "$PACK" --seed 20261122 --launcher ssh --go --out ab-run
#   --task-timeout-min 30 (default): per task per arm; a timeout is a FAIL, never retried
#   --wall-cap-h 4 (default): a clean stop of the whole run; a finished arm is kept, the rest is not-run: wall-cap
```

With `--launcher ssh` nothing is asked: keys only. With `--launcher sudo` the password is asked once (see above).

### 6. Analyze

```sh
python3 agent-os-benchmark/repro/analyze.py ab-run/results.jsonl --claim-rule-sha 7836837abdbf4a467dfea89d2629e553c4a1efe3b309185fa817fc11513cc8fa
```

`analyze.py` reads `ab-run/run.json` beside the results and `rates.json` beside itself. `--shuffle-sha <sha>` is
optional: when given, it must equal the sha256 of `run.json`'s order (each id plus `\n`, joined), or the analysis is
refused. The report goes to stdout; `analysis.json` is written beside the results. Any other `--claim-rule-sha` is
refused with exit 2 and nothing is written.

To re-run with the same order, pass the `seed` recorded in `ab-run/run.json`. Re-running gives the same task order;
the model's outputs will differ from run to run.

### Legacy analysis fixture

The fixture generator is not included in this release, so this archive cannot reproduce that fixture demonstration. Use the included tests under agent-os-benchmark/tests for the checks that ship here.

### The verdict line

- `PILOT:` fewer than 20 paired tasks. Numbers only, no claim.
- `INCOMPLETE:` 20 or more paired tasks, but the rows are not provably the rule's run. Numbers only, no claim. The
  line names each gap: no recorded order, a seed other than 20261122, an order that is not the 84-id run set sorted
  by id and then shuffled once, a pre-run-excluded id, or a pack other than `3a148b86…`.
- `CLAIM:` one line per claim the rule allows. Each line carries n, the discordant counts, the INVALID counts per arm,
  both CIs, and the claim-rule, shuffle, pack, script and results shas.

A D CI with no discordant pairs (b = c = 0) is printed with a `DEGENERATE` flag and saved as `ci_degenerate: true`;
no quality claim is made from it, and the only line is "no difference shown at this sample size" (AMENDMENT 2).
A killed arm (timed out or turn-capped) is a FAIL. A task whose arm has no usable cost (UNKNOWN) is excluded from R
only, listed per arm; it stays in D. More than 10% of paired tasks excluded: R is "not estimable".

## The output files (`--out` dir, mode 0700)

| file | what it is |
|---|---|
| `run.json` | The run's record. **Identity:** run id, seed, order, ids file and its sha256, `tasks_file_is_pack_ids`, pack dir and sha256, `run_pair_sha256`, `cmd_sha256`. **Setup:** both caps, the Claude Code version, `starting_model` (and its `price_source`), the frozen argv and env, the window, the checks turned off, the cost basis, the launcher. **Outcome:** `stopped` is null, `wall-cap`, or the reason it stopped. |
| `results.jsonl` | One raw row per (task, arm); the fields are listed below. `analyze.py` also reads the adjacent run.json and its own rates.json. |
| `<task id>/stream-noaos.jsonl`, `<task id>/stream-yesaos.jsonl` | That arm's raw Claude Code `stream-json` output: the evidence for the row's tokens, served models and rate-limit wait. |
| `<task id>/junit-noaos.xml`, `<task id>/junit-yesaos.xml` | The JUnit of the hidden tests, as graded in that arm; the evidence for `pass` and `met/total`. |

### The fields of a row

**Identity:**
- `run_id`, `task_id`, `pack_sha`, `starting_model`, `arm` (A/B), `user`.

**Outcome:**
- `outcome`: one of
  - `PASS`;
  - `FAIL`;
  - `INVALID`: the 200k window was crossed, usage was unreadable, a served model was outside the arm's set, or the
    contextWindow was not 200000; a served model outside the arm's set also STOPS the run (that task's B and every
    later task are `not-run: served-outside`);
  - `not-run: wall-cap` / `not-run: served-outside` / `not-run: sudo-ticket` / `not-run: sudo` / `not-run: refused` /
    `not-run: error`.
- `pass`: true or false, or null for INVALID and not-run.
- `reason`.
- `met`, `total`: the fail-to-pass tests met.
- `junit`.

**Time:**
- `wall_s`, `timeout`, `turn_capped` (the 200-turn cap), `wall_capped` (stopped by the run's wall cap). A killed arm is a
  FAIL with its reason.
- `rate_limit_wait_s`, `rate_limit_429s`.

**Usage:**
- `tokens` (`input`, `output`, `cache_read`, `cache_write`, and `cache_write_5m` when every cache write carried its
  5m/1h split). A killed arm carries its STREAMED usage when the stream had any; with none, its cost is UNKNOWN.
- `served_models`.
- `requests`: one record per request, below.

**Cost:**
- `list_rate_cost_usd`, `cost_note`.
- `cost_basis`: always `"list-rate estimate; run on subscription, not billed"`; under `run_pair.py --api-key` (§1l)
  `"list-rate estimate (cross-check); run on API keys, billed: the Console per-workspace figure is the bill"`.

### The per-request record (AMENDMENT 4)

Each row's `requests` is a list; every request of the arm is in it: `{id, call_kind, served_model, aggregate, tokens,
cost_usd}`. `served_model` is the model the response itself names (`message.model`, never the requested one); when the
response names none it is `unknown`. `cost_usd` is that request priced at ITS served model's row; `null` (UNKNOWN) when
that model has no row, or is unknown, or the response was in fast mode. An UNKNOWN request makes the row's cost UNKNOWN
(AMENDMENT 3: the task leaves R and stays in D).

**How `call_kind` is derived** (`run_pair.py::call_kind`, `Watch.__call__` and `Watch.account`: search by name). Only from facts the 2.1.330 stream exposes; anything else is `unknown`, counted, never guessed:
- `sub-agent`: the assistant event carries an agent id (`agent_id` / `agentId`), or a `parent_tool_use_id` string (the
  tool call that spawned it).
- `compaction`: the event is flagged `isCompactSummary`.
- `main`: the event has `parent_tool_use_id` present and null, and neither of the above.
- `background`: usage in the result's `modelUsage` that the stream never showed as an assistant event (title and
  utility calls). It is one `aggregate: true` record per model per task: Claude Code does not report a request count
  for it. If the stream showed a `compact_boundary`, that unstreamed usage could be a compaction call, so it is
  `unknown`, not `background`.
- `unknown`: any other event (e.g. no `parent_tool_use_id` field).

`analyze.py` prints the arm x call kind x served model table (requests, unstreamed, unpriced, cost) over the paired
tasks, and the share of B's requests served by a model other than the starting model; the same is in `analysis.json`
under `served_models`.

A not-run row has only the identity fields, `outcome`, `reason` and `pass`. It has no measurement and no partial
result.

## Honest limits

- **Not billed.** The run uses each arm's subscription.
  - `list_rate_cost_usd` is what the same tokens would cost at the list rates inlined in `run_pair.py`'s `QUOTES` (the
    the inlined table, 2026-11-22). It is not an invoice.
  - A response in fast mode, or from a model with no quote, has a null cost with the reason in `cost_note`.
  - Tokens in the final `modelUsage` that the stream never showed (background calls) are priced at the dearer bound:
    Haiku 5.5 at its over-100k row, cache writes at the 1h rate.
- **The claim is `analyze.py`'s, not this file's.** It follows claim rule v0 with AMENDMENTS 1-5 and is
  `PILOT` or `INCOMPLETE` (numbers only) unless the order, seed and pack are provably the rule's. A cost it cannot
  price exactly (no usable usage in any arm; an unknown or unpriced served model; a killed arm with more than one served
  model, which its row does not split, or an ambiguous cache-write split) is
  UNKNOWN: out of R, kept in D. `analyze.py` never prices a killed arm at a bound.
- **Subscription rate limits differ by plan and by time.**
  - Each row records the wait that the stream reported (`api_retry` events with status 429).
  - A wait that the stream did not report is not counted.
  - The arms share no account, but they do share the clock: A always runs before B.
- **The 200k window** is checked on every streamed response. Calls that Claude Code makes outside the stream are seen
  only in the final total, so they are not checked one by one.
- **Not yet verified on the Mac:**
  - With `--launcher sudo`: that `sudo -u <arm>` reaches that arm's subscription login: the Keychain under sudo. The auth pre-flight's
    step (b) is the first check: it fails before task 1 if not.
  - The 2.1.330 stream's field names: `message.usage`, the `api_retry` fields, `usage.cache_creation`.
  - The mini-run (step 4) is the first check of all of these. If a field is missing, the rows say so: INVALID
    `usage-unknown`, or a null cost with its note. Nothing is guessed.
- **A killed arm's streamed usage may be partial** (the arm was stopped mid-run); it is priced as streamed.
- **INTEGRITY and GRADER ERROR count as FAIL**, with the grader's reason in `reason`.
- **A run stopped by a cap may leave processes running** in that arm (pytest or the agent's tools). After any stop,
  check `ps -U noaos` and `ps -U yesaos`.

## SWE-bench Run 1

SWE-bench Verified, Run 1 of the public benchmark (PREREGISTRATION). The arms, accounts, starting model
(`--starting-model`, default `claude-fable-5-2`), Claude Code (2.1.330), launcher, pre-flights, served-model and usage
record (an out-of-set served model stops the run), task timeout and `results.jsonl` / `run.json` are the A/B run's
above. What changes:

- **The order:** the dataset's ids sorted, then shuffled once with `random.Random(20261123)`. The sample is the first
  20 **eligible** ids in that order.
- **Eligible** (`kit/swebench_elig.py`): the instance's official image is present, the official harness resolves its gold
  patch, and with the test_patch applied and no fix every FAIL_TO_PASS test fails. Every other id before the 20th
  eligible is excluded and listed by id with its reason, in `eligibility.json` and in `run.json`'s `pre_run_excluded`.
- **The workspace:** the repo at base_commit, copied from the official image's `/testbed` (`docker create --pull never`,
  `docker cp`, `docker rm -f`; never the network). Its tracked files go to a fresh `<arm home>/WS_ROOT/<rid>/ws` (aob-arm's workspace root) that only
  that arm can read or write. The arm's command commits them as one base commit.
- **The prompt** is the problem statement only.
- **The prediction** is the arm's `git diff` against that commit. Every file section touching a test_patch file is
  dropped before grading. The row counts it: `test_patch_files_dropped`, `test_patch_hunks_dropped`.
- **The grade** is the official harness's `resolved`, one instance at a time (`--max_workers 1 --timeout 1800`), run
  in `<out>/<id>/harness-<arm user>/`.
- **The outcomes:**
  - The task timeout or the turn cap is a FAIL.
  - An empty prediction is a FAIL, and the harness is not run.
  - An arm still running at the wall cap (default **2 h** for this mode) is `INCOMPLETE` (`pass: null`). The rest are
    `not-run: wall-cap`.
  - Any Docker, workspace, diff or harness failure is `INVALID` (`pass: null`). That covers a non-zero exit, no report,
    a report that is not JSON, or a report without the instance.

All of the run's commands are printed by the dry run. None of them comes from model output.

### On the Mac

From the kit folder, with Docker Desktop running. The harness needs `python` to be the venv's, so activate it
first.

```sh
python3 -m venv <your venv dir> && source <your venv dir>/bin/activate && pip install swebench
python -c 'from datasets import load_dataset; load_dataset("princeton-nlp/SWE-bench_Verified", split="test").to_json("verified.jsonl")'
shasum -a 256 verified.jsonl            # recorded in eligibility.json and run.json

# the images of the first 60 ids of the order (pull more if fewer than 20 of them are eligible)
python3 -c 'import sys; sys.path.insert(0, "agent-os-benchmark/kit"); import swebench as S; print("\n".join(S.image(i) for i in S.order(S.load("verified.jsonl"))[0][:60]))' | xargs -n1 docker pull

# eligibility: the dry run prints every command; --go runs them, resumable (rerun the same line after a stop)
python3 agent-os-benchmark/kit/swebench_elig.py --dataset verified.jsonl --out eligibility.json
python3 agent-os-benchmark/kit/swebench_elig.py --dataset verified.jsonl --out eligibility.json --go

# the run: the dry run prints the plan and every command; --go runs it
python3 agent-os-benchmark/mac_smoke/run_pair.py --swebench verified.jsonl --elig eligibility.json --launcher ssh
python3 agent-os-benchmark/mac_smoke/run_pair.py --swebench verified.jsonl --elig eligibility.json --launcher ssh --go --out swe-run1
#   --task-timeout-min 30 (default) per instance per arm, a FAIL; --wall-cap-h 2 (this mode's default)

python3 agent-os-benchmark/repro/analyze.py swe-run1/results.jsonl --claim-rule-sha 7836837abdbf4a467dfea89d2629e553c4a1efe3b309185fa817fc11513cc8fa
```

`analyze.py` itself applies PREREGISTRATION's FLAGGED rule: more than 10% INVALID of the tasks started (rows not
`not-run`) in EITHER arm gives the verdict `FLAGGED`, numbers only, no claim. The per-arm test-edit counts come from
the rows:

```sh
python3 -c 'import json, sys; R = [json.loads(l) for l in open(sys.argv[1])]
for a in "AB":
    r = [x for x in R if x["arm"] == a]
    print(a, "test_patch files dropped", sum(x.get("test_patch_files_dropped") or 0 for x in r))' swe-run1/results.jsonl
```

### Honest limits of this mode

- **`aob-arm`'s ws and diff verbs need git 2.31+** on the Mac (`/usr/bin/git`): they set git's config through
  `GIT_CONFIG_COUNT`, which outranks the workspace's own `.git/config`. That config means no hook, no fsmonitor and
  no line-ending rewrite. Older git ignores it.
- **`analyze.py` is claim rule v0's** (the 84-task pack, seed 20261122). On a SWE-bench run it computes D (Newcombe
  paired, exact McNemar) and R (paired bootstrap), but its verdict is `PILOT`, `INCOMPLETE` or `FLAGGED`, numbers only.
  It names the seed, order and pack as gaps, and has no SWE-bench claim line. It records the INVALID rows (analysis.json) and applies
  the FLAGGED rule, but does not list the INCOMPLETE ids. A SWE-bench claim needs its own claim rule.
- **The wall cap:** 20 instances × 2 arms in 2 h leaves about 3 minutes per arm-run. Expect a PILOT with `not-run:
  wall-cap` rows unless `--wall-cap-h` is raised, and that is a PREREGISTRATION change.
- **The images are x86_64** (`swebench/sweb.eval.x86_64.<id>`). On Apple Silicon they run under emulation, which is
  slow. An image the harness names differently on arm64 is "no usable image": excluded, listed.
- **Not yet run against real Docker or the real harness.** The adapter is tested on fixtures: a fake `docker`, a
  fake harness and a 3-instance dataset (`agent-os-benchmark/tests/test_swebench.py`).
- **An agent that removes the base commit from the workspace's `.git`** makes its diff fail: INVALID, never a guess.
- **Model-written code runs only inside the harness's container.** The runner side reads the diff as text only.
