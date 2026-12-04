r"""Mac A/B $30 SMOKE thin wrapper v1 (Option 1): sudo -n -u <arm> one fixed command, no ssh, per-org limits.

BUILT (v1): the r1 design as amended on 2026-11-22. v1.1 builds
in the security conditions on this no-sudoers design: §1a. v1.2
builds in the sudo ticket re-validated before
every step, and the kit-side yesaos install: §1b. v1.3
closes the v1.2 code review and second read: §1c. v1.4
builds in the request gate, the MCP-section snapshot and the run's start marker: §1d. v1.5
drops the keepalive and builds in the real premium routes
and the global inference-geography rule: §1e. The superseded v0, r1 and v1.1-install text is in Appendix Z.

§0 WHAT IT IS
The operator runs it by hand on the Mac, from their own macOS (admin) account. For one kit task it runs Claude Code
headless as each arm's own macOS user, in a fresh workspace under that user's home: A = `noaos` (no Agent OS), then
B = `yesaos` (Agent OS installed). It grades each arm as that same user. The operator's account only orchestrates and
scores the returned JUnit with the reference grader's own parsers (grade_child.read_junit, grade_child.shape,
grade.junit_id). It never runs model-written code and never reads a key. NO SYSTEM CHANGE: no sudoers file, no
LaunchDaemon, no root-owned install, Remote Login not needed. The operator types their own password at sudo's own prompt
(`sudo -v`); the wrapper re-validates that ticket before every step (§1b), drops it (`sudo -k`) right after each arm
run starts (§1e.1), and drops it on every way out (§1a).

§1 HOW EACH ARM STEP RUNS
  - Every arm step (check, snap, run, grade) is exactly
        /usr/bin/sudo -n -u <arm> /usr/bin/env -i HOME=/Users/<arm> PATH=/usr/bin:/bin:/usr/sbin:/sbin <CMD>
    spawned with a list argv (never shell=True). No shell, no login shell, no `-c`, no -s/-i/-E/-H; the argv is the
    same constant for every step of an arm, and nothing in it comes from the task or from model output. The step's
    data (the verb, the run id, the instruction, the files) goes in as ONE JSON object on stdin.
  - CMD is `mac_smoke/cmd/aob-arm` in the operator's own checkout: a OPERATOR-OWNED directory the arms cannot write.
    Its first line is `#!/usr/bin/python3 -IS` (one shebang argument: isolated + no site). It is stdlib-only and
    self-contained, refuses (exit 97, named reason) unless isolated/no_site are set, it got no argument, its pwd user
    is an arm, euid == uid, and the environment is exactly the reset one; and it takes the arm's home from pwd.
  - Before EVERY use the wrapper re-checks CMD: its sha256 equals CMD_SHA256 (pinned below); an lstat walk from CMD
    up to / finds no symlink, every entry owned by the operator or root and none group- or other-writable; CMD is
    alone in its directory; and the same walk covers the interpreter's directory and the file /usr/bin/python3
    resolves to. At EVERY start, before reading its input, CMD itself checks the arm's own view (os.access W_OK, ACLs
    included) of CMD, every entry of its directory, the interpreter and the file it resolves to, every module loaded
    so far, and every parent of each, up to /; it refuses (exit 97) naming anything the arm can write. Anything that
    cannot be checked refuses too, on either side.
  - Verbs (cmd/aob-arm's docstrings are the detail):
    - check: who it runs as, the flags, the writable paths, the settings file's lstat (regular, 0600, owner, size;
      its content is only hashed, in the arm, for the snapshot), `~/.local/bin/claude --version` and `--help`, the
      pytest versions installed under the arm's PYTEST_DIR (read from dist-info names, never imported), the rc snapshot, and
      the settings file's env.ANTHROPIC_BASE_URL as a loopback URL, None, or a fixed label (§1d.5).
    - snap: the rc snapshot only.
    - run: a fresh <home>/WS_ROOT/<rid>/{ws,tmp} (umask 077; an existing run dir refuses), the environment/ files written
      O_EXCL|O_NOFOLLOW, then execve of the arm's own claude with frozen_argv(instr, 200) and a literal env (HOME,
      USER, LOGNAME, SHELL from pwd; PATH; TMPDIR; LANG; FROZEN_ENV minus CLAUDE_CODE_SHELL_PREFIX), stdin /dev/null.
      Just before the execve it prints the fixed start line START (§1d.6).
    - grade: copy the project tops from ws/ into grade/, write the hidden tests + decoys over, run the pinned pytest
      in a forked child (own session, PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, 900 s, killpg), print `AOB-RC <rc>` and the
      JUnit (O_NOFOLLOW, 1 MiB cap). Scored operator-side as in v0.
  - The one step that is not CMD is the operator's one-time yesaos Agent OS install (§1b.5).
  - What runs AFTER the pins, as the arm, with only the arm's reach, is the arm under test: claude loads the arm's
    own ~/.claude (settings with the key, hooks, B's Agent OS); the agent's Bash tool starts the arm's shell; the
    task's code and copied tops run under pytest (SEC-03, disclosed).

§1a THE SECURITY CONDITIONS (v1.1)
  1. The operator's sudo ticket: every path that asks for their password (the paid run, --install-aos) runs inside
     guarded(): `sudo -k` on return, on error, and on SIGINT/SIGTERM/SIGHUP (handlers raise Interrupted; while the
     ticket is dropped the signals are ignored). Arm output is DATA only: JSON parsed, the JUnit parsed by
     grade_child.read_junit, never sourced, executed or used as a path, and every line printed or written to the report
     goes through inert() (control and format characters escaped). FOUNDER-STEPS: a FRESH terminal.
  2. Every arm step is exactly `sudo -n -u <arm> env -i HOME=… PATH=… <CMD>`: never -i/-s/--login, never a shell
     string. (The install step is §1b.5's one fixed argv, the same shape plus SHELL=/usr/bin/false.)
  3. The whole-path write check (above), before every use, fail-closed.
  4. env -i passes HOME and PATH only (fixed system paths); no provider key name. -IS stays.
  5. The per-org limits refuse in code before any arm step (§3).
  6. The rc + settings snapshot is re-taken before EVERY run, including between A's run and B's (§2.4). Grading
     runs as the arm; the operator reads the returned JUnit as data; CMD opens the JUnit O_NOFOLLOW, so a symlink the
     arm plants there is not followed.
  7. SUPERSEDED by §1b.5 (the kit-side form). Its intent stands, now proven on install.sh
     itself: the install reads no yesaos startup file.

§1b SUDO TICKET REVALIDATION (v1.2): the sudo ticket over a run of up to 3600 s
  1. The wrapper runs `sudo -v` at the start, at the operator's keyboard (the paid run and --install-aos).
  2. Before EACH sudo step (every arm step, the run's spawn, the install) ticket() runs `sudo -v` (sudo asks for the
     password again, at its own prompt, only if its ticket expired; its own passwd_timeout bounds the wait) and then
     `sudo -n -v`. Either failing raises NotRun: the step does not start, nothing after it runs, nothing is billed
     for it (a run's reserve is released at $0, and B does not start), and the operator is told the step and why. If
     a step's own `sudo -n` still says "a password is required" (exit 1, no output: sudo ran nothing), that is NotRun
     too.
  3. Sudo's timeout is never extended by any system setting: no sudoers file, no `timestamp_timeout`, nothing is
     written outside the run dir. The only sudo invocations are `-v`, `-n -v`, `-k` and the steps.
  4. It composes with §1a.1: every path that runs ticket() runs inside guarded(), so `sudo -k` still ends it on every
     way out, a NotRun included.
  5. The yesaos install is `--install-aos <kit dir>/install.sh`, run as exactly
        /usr/bin/sudo -n -u yesaos /usr/bin/env -i HOME=<yesaos's home> SHELL=/usr/bin/false PATH=<ARM_PATH> <install.sh>
     the installer's new-terminal check takes _sh="${SHELL:-/bin/zsh}" and runs
     "$_sh" -l -i -c 'command -v hero'; it has no skip flag. /usr/bin/false is executable, so _sh stays
     false, no startup file is read, and the install prints the honest "NOT YET". Before the step: the kit dir holds
     only install.sh and one ekamyth-*.whl (install.sh installs the wheel beside it), both walked like CMD; and
     yesaos's rc + settings snapshot shows every protected file absent or empty (else refused, by name).

§1c THE v1.2 REVIEW + SECOND READ (v1.3)
  1. No arm process keeps the operator's controlling terminal. For check and run, CMD's detach() (before anything
     arm-controlled starts) forks if sudo made it a process-group leader (the parent only waits and relays
     SIGINT/SIGTERM/SIGHUP), calls setsid, and refuses (exit 97) unless opening /dev/tty then fails with ENXIO.
     check's claude calls also start in a new session. If the wrapper's run loop ends any way but its own (Ctrl-C, an
     error), agent() sends the run SIGTERM, then SIGKILL after KILL_GRACE_S, with the stop signals ignored meanwhile.
  2. Settlement fails CLOSED (budget.settle_run's rules): §3.
  3. The run's stream is bounded: MAX_LINE per line, MAX_STREAM in total, an absolute WALL_S deadline that a stream
     with no newline cannot defeat, and JSON too deep to parse is skipped (ValueError, RecursionError). Settlement's
     every step is inside its one try.
  4. Arm-supplied single-line fields in the report (models, turns, grade, the stop line) and the arm_json stderr tail
     go through one_line(): `\n` and `|` escaped, so they cannot add a report line or a table cell.
  5. FOUNDER-STEPS' pytest pip line is `--isolated --only-binary=:all:` (why not --require-hashes: there).
  6. Before every use the operator side also walks every repo file it imports (kit/, kit/confine/, spend/, mac_smoke/,
     and every loaded module under the repo), like CMD; run_pair puts only kit/ and kit/confine/ on sys.path.
  7. SUPERSEDED by §1d.6: "not started" is now decided only by the start line's absence.
  8. An unexpected error in the paid loop still writes the report (the row charged its reserve if it was admitted),
     names the error, returns 3 and prints the `ps -U` hint; guarded() still drops the ticket.

§1d THE REQUEST GATE, THE MCP SNAPSHOT AND THE START MARKER (v1.4)
  1. The request gate (SmokeGate, one per arm run, loopback, in the operator's process, outside the arm). The run's
     argv adds `--settings {"env": {"ANTHROPIC_BASE_URL": <gate>}}`; the gate's upstream is the vendor for A and B's
     checked loopback Agent OS proxy for B. It reuses spend/gate.py's Gate (lifecycle, the vendor count call with the
     request's own headers, the log; no header value is logged) and lets ONE request be in flight: the next is not
     released until this one's billed usage is validated.
  2. Pre-send: a model outside the arm's ALLOWED set, a [1m] id or the context-1m beta is refused unsent; a request
     the vendor counts above PRESEND (180,000) is refused unsent (smoke-180k); no count refuses unsent and stops.
     (v1.5: the [1m] refusal is the 1m-window exclusion's belt-and-braces, not a premium: §1e.2; the further routes are §1e.3.)
  3. After each response (billed()): a [1m] row or billed input above 200,000, or a served model outside the set (by
     canonical id) stops the smoke before the next request, counted at request_cost (v1.5: at the standard row, §1e.2);
     a served model with no rate, or usage that is missing, malformed or from an interrupted stream (no message_stop,
     an error event, the connection lost, short of its content-length) stops it with the reserve kept as unresolved
     liability. A vendor error body (not 200) is not billed.
  4. A gate stop kills the run (agent(), as a cap) and makes the smoke INVALID: exit 3, `smoke_valid: false`, an
     **INVALID:** line under the report heading, charged max(the reserve, the gate's counted rows). An assistant
     message on the stream that the gate never forwarded is a bypass: INVALID the same way. Settlement is
     max(§3's settle, the gate's counted rows). An out-of-set served model or a contextWindow other than 200000 found
     at settlement is INVALID too.
  5. The MCP section of ~/.claude.json (MCP: the top mcpServers and each project's mcpServers /
     enabledMcpjsonServers / enableAllProjectMcpServers, canonical JSON, sha256 in the arm) is a protected entry: in
     the install freshness check (it must be absent or none), in pre-flight (an MCP server entry refuses: the kit
     installs none) and in the before-every-step re-snap. Pre-flight also refuses B unless its settings
     ANTHROPIC_BASE_URL is a loopback URL, and A if it sets one.
  6. CMD's run prints START just before the execve; agent() requires it as the first stream line.
     "Not started" (NotStarted, $0, the reserve released) is decided ONLY by its absence; a start line followed by
     sudo's "a password is required" is a started run, charged. (A missing start line with a request through the gate
     is charged and INVALID.)
  7. Dated ids: ALIAS maps claude-haiku-4-5-20251001 to claude-haiku-4-5 (settled at its card rate); ALIAS_PIN pins
     it WITH the card (load_card refuses if either changes alone); any other dated id stops the smoke.
  8. SUPERSEDED by §1e.1: the keepalive is gone (under --subscription --launcher sudo it is back: §1g.1).
  9. The per-org pair check is v1's (§3): refused if L_A + L_B > $30.00 - spent, or either limit < N·C + X.

§1e THE KEEPALIVE DROP, THE REAL PREMIUM ROUTES AND GLOBAL INFERENCE GEOGRAPHY (v1.5)
  1. No keepalive (no ticket is held through a run): nothing re-validates the ticket during a run. agent() runs `sudo -k`
     right after it reads the run's start line, so the operator's ticket lives only from a step's ticket() to the
     start of the run; the next step's ticket() asks for the password again (one more prompt per arm, accepted). An
     expired ticket is still NOT RUN, nothing billed, the reserve released (§1b). The loop wakes every POLL_S to see a
     gate stop. (--no-subscription only; --subscription --launcher sudo holds one ticket for the run: §1g.1.)
  2. [1m] is NOT a premium: on 4.6+ models other than Haiku 5.5 the 1M window bills at standard rates (the docs). The
     [1m] id and the context-1m beta stay refused pre-send (the 1m-window exclusion); a [1m] or over-200k billed row still stops the
     smoke INVALID (the 200k pin did not hold), counted at the standard row: 1M + 8,192 on claude-fable-5 is
     (1,000,000 x $20 + 8,192 x $50) / 1M = $20.40960 (v1.4's 2x/1.5x premium and its $40.61440 are retired).
  3. The real premium routes, each refused pre-send on the request as it leaves AND a STOP (INVALID) if a billed row
     shows it: (a) fast mode: any `speed` key or the fast-mode beta refused; usage.speed not "standard" stops (the
     multiplier is not quoted: the reserve stays charged); (b) inference_geo other than "global" refused; a billed
     "us" stops, counted at 1.1x; (c) Haiku 5.5 over 100,000 prompt tokens: BOTH a count above 100,000 is refused
     unsent AND Haiku 5.5 is always priced at its over-100k row ($1 1h write, $2.50 out, $/MTok): (200,000 x $1 +
     8,192 x $2.50) / 1M = $0.22048 per request < claude-fable-5's $4.40960, so B's reserve stays $24.81920; a billed
     Haiku 5.5 row
     over 100,000 input stops; (d) a served model outside the arm's set stops (v1.4, unchanged; Haiku 5.5 is outside
     A's set).
  4. Global inference geography: outgoing() sets inference_geo "global" on every request to a 4.6+ model, sends none to a
     pre-4.6 model (PRE_46: Haiku 4.5 and its dated id, Sonnet 4.5, Opus 4.5: a 400) and never sends `speed`; the
     bytes sent are asserted. After every response: usage.speed must be "standard" (missing stops) and
     usage.inference_geo "global" (missing stops on 4.6+; on a pre-4.6 model it may be absent).
  5. Reserve rows: DOCS holds the docs' quoted rows; row() takes a quoted model's row from it, an unquoted model's
     (claude-fable-5-2, A's pin and the starting model, among them) from the sha-pinned card, never from
     hero/efficiency/billing.py.
  6. FOUNDER-STEPS step 1b: before the paid run, both arm workspaces' Data residency allows Global and defaults to
     Global. The wrapper refuses ($0) until GEO_LINE is typed at its own prompt; smoke-results.json and the report
     record it.

§1f THE MINIMAL A/B RUN ON SUBSCRIPTIONS (v1.6, 2026-11)
  The bar is correctness + reproducibility (agent-os-benchmark/repro/README.md: the outsider's commands). Nothing in
  §1..§1e's isolation is changed: sudo per arm, aob-arm (CMD_SHA256 unchanged), the rc snapshots before every step,
  inert output, the tty detach, the ticket before every step and `sudo -k` after each run starts. (v1.7 §1g changes
  the ticket, adds --launcher and the auth pre-flight; aob-arm gains the auth verb, so CMD_SHA256 changes.)
  1. --subscription, default ON (--no-subscription is the v1.5 metered --task smoke, unchanged). Each arm's claude
     uses that macOS user's own subscription login; the wrapper never reads, copies or logs it. ONE flag turns off
     exactly SUBSCRIPTION_OFF (printed by the dry run, recorded in run.json): the typed spend line and the per-org
     limits; the GEO_LINE; the reserves and the ledger; settle(); the request gate (SmokeGate: it would carry the
     login's auth header, and its pre-send count/premium/billed-usage checks are metered-key checks); the settings
     file as a non-empty 0600 key file; the report's per-key export cross-check. Each is skipped, not deleted.
  2. Kept: the pin (budget.PIN, `--model` in the argv), exactly Claude Code 2.1.330, the same frozen argv and env in
     both arms (no --settings), every flag listed by --help, the arm's set of served models, contextWindow 200000,
     and the 200k window: after every response (Watch, fed each stream line), input + cache reads + cache writes >
     200,000, or a response with no readable usage, kills that arm's run and the row is INVALID (pass null).
  3. Time: --task-timeout-min (30) per task per arm, the run's wall deadline: a FAIL, timeout true, reason
     "task-timeout: <s> s", never retried. --wall-cap-h (4) for the whole run: a clean stop; rows written so far stand;
     the task in flight (both arms) and every later task get rows "not-run: wall-cap" with no measurement.
  4. --tasks <ids file> --pack <dir>: every id must be a task of PACK.json; before EVERY task load_task re-verifies the
     whole pack (convert.verify_pack: every file against PACK.json) and PACK.json's sha256 against PACK_SHA (3a148b86),
     and refuses on any mismatch. The order is random.Random(--seed).shuffle of the ids file (the seed is drawn if not
     given); seed, order, the ids file's sha256 and whether it is PACK.json's sources.ids are in run.json.
  5. Per task, A then B, both with the same fresh run id. Each row records the rate-limit wait the stream reported
     (system/api_retry events with error_status 429: the count and the sum of retry_delay_ms).
  6. <out>/results.jsonl: one raw row per (task, arm), written as each task ends (repro/README.md lists the fields).
     list_rate_cost_usd is a LIST-RATE ESTIMATE from QUOTES only, cost_basis says "run on subscription, not billed":
     each streamed response priced on its own (cache writes split 5m/1h when usage.cache_creation says so, the rest at
     1h; Haiku 5.5 at its >100k row when that request's input side is over 100,000; inference_geo "us" x1.1); the
     modelUsage beyond the stream (background calls) at the dearer bound; fast mode or an unquoted model: null with
     cost_note. analyze.py (repro/) reads only results.jsonl.

§1g ONE PASSWORD PROMPT, THE LAUNCHER, THE AUTH PRE-FLIGHT (v1.7; --subscription only)
  1. --launcher sudo (default): `sudo -v` ONCE at the start (the operator's one password prompt), then Keepalive runs
     `sudo -n -v` (never asks) every KEEPALIVE_S (60) on a background thread for the whole run. ticket() then runs only
     `sudo -n -v`; agent() does NOT `sudo -k` after a run starts. ab_loop stops the keepalive (joined) on every way
     out, then guarded()'s `sudo -k` drops the ticket once (return, error, Ctrl-C). A lost ticket (a refresh or a
     step's `sudo -n` needs a password) is TicketLost: that task's rows are not-run: sudo-ticket, every later task
     too, the run stops (exit 3); nothing asks again or retries. No sudo setting is read or written (§1b.3 holds).
     This mode retains a sudo ticket for the duration of the run; guarded() drops it on exit.
  2. --launcher ssh (NOT the default): every arm step is `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes
     <arm>@localhost` + the identical command and argv (env -i HOME PATH CMD, shlex-quoted as one string). Keys only:
     BatchMode never asks for a password. No sudo ticket is taken. Residual (why sudo stays the default, Appendix Z
     v0): sshd runs the arm's login shell with -c, which reads the arm's ~/.zshenv before the command; the rc snapshot
     detects a change between steps, not a file already there. --no-subscription and --install-aos stay sudo.
  3. The auth pre-flight, per arm, before task 1 (and before the check): (a) the launcher runs /usr/bin/true as the
     arm (`sudo -n -u <arm> /usr/bin/true`, or the ssh prefix + /usr/bin/true); (b) aob-arm's auth verb runs the
     arm's pinned claude as `claude auth status --json` (Claude Code's --help, 2.1.283 here: `auth  Manage
     authentication`; `claude auth --help`: `status [options]  Show authentication status`; logged out it exits 1
     with "loggedIn": false) and returns only a bool: pass = exit 0 AND "loggedIn": true. 2.1.330 is not on this box:
     if it lacks the subcommand, (b) fails closed and the run stops before task 1. No `claude -p` probe (no model
     call). Only pass/fail is printed; any failure names the arm and the step and stops the run before task 1.

§1h A VALUE FLAG --help HIDES: THE PARSE PROBE (v1.8)
  Claude Code 2.1.330 does not list --max-turns in --help (the Mac pilot, 2026-11-23, refused at the §2.3 check),
  though it parses it. A flag of VALUE_FLAGS that --help does not list passes only if aob-arm's probe verb (as the
  arm, the same launcher and env -i as every step) runs `claude -p <flag>` with no value and stdin /dev/null, and the
  whole output is exactly `error: option '<flag> <...>' argument missing` with a non-zero exit: a parse error, so
  Claude Code exits before anything runs (no model call). Anything else (`unknown option`, other output, exit 0, no
  answer in PROBE_S = 10 s) refuses, as before. A boolean flag (-p, --verbose) has no model-free probe: one --help
  does not list still refuses. aob-arm gains the probe verb, so CMD_SHA256 changes.

§1i BOTH ARMS START ON FABLE (v1.9)
  STARTING_MODEL (§1j: now --starting-model's default), budget.PIN and the frozen argv's default --model
  (spend/gate.py PIN) are claude-fable-5-2 (tier 4, card row
  in 8 / 5m write 10 / 1h write 16 / cache hit 0.20 / out 40 $/MTok). Arm A = plain Claude Code started on Fable;
  arm B = Agent OS as shipped (no pin; Route's moves are the treatment), started on Fable. The claude-sonnet-5 start
  was the old arm-A pin, carried over. ALLOWED A = {claude-fable-5-2, SMALL_FAST}; DEAREST A = claude-fable-5-2. B's
  set and DEAREST (claude-fable-5, 10 / 50) are unchanged. The reserves change (§3): no N_RUN_PUB fits the $30 pair
  cap, so the metered --no-subscription smoke refuses at $0 at every N. The --subscription A/B run has no reserve
  (SUBSCRIPTION_OFF) and is unaffected. (CLAIM_RULE_SHA: §1j, AMENDMENT 5.)

§1j THE STARTING MODEL IS A RUN SETTING (v1.10, 2026-11-23)
  --starting-model <id> (default STARTING_MODEL = claude-fable-5-2) is the `--model` of BOTH arms' frozen argv
  (run_argv; arm B still carries no pin), recorded in run.json (`starting_model`, `price_source`,
  `starting_model_row`, `allowed_a`) and in every results.jsonl row. Another start is a flag, not a code change.
  run_setting checks it before task 1, at $0: it must have a price (start_row: the sha-pinned card's row, else
  PUBLIC, the public page's list rate with cache rates at the card's Fable ratio; `price_source` card|public-page;
  an estimate that caps nothing) and be a model of arm B's set; arm A's set is derived, {the start, SMALL_FAST}.
  No $ cap is on this path: --subscription takes no reserve (SUBSCRIPTION_OFF), so no reserve row is recomputed.
  The pre-flight (start_model_problems) asserts both arms' argv start on the setting; Watch checks every response's
  served model against the arm's set, and an out-of-set one STOPS the run: that row is INVALID naming the model, the
  task's arm B and every later task are `not-run: served-outside`, exit 3. The metered --no-subscription smoke keeps
  budget.PIN (its reserves are priced there) and refuses another --starting-model. Claim rule AMENDMENT 5 (the ML
  rule, dated in the rule) makes the rule's starting model the recorded setting: CLAIM_RULE_SHA 7836837a….
  aob-arm's probe now reads its WHOLE output, bounded (§1h): over PROBE_OUT bytes is a FAIL, so CMD_SHA256 changes.

§1k SWE-BENCH VERIFIED RUN 1 (--swebench <dataset.jsonl> --elig <eligibility.json>;
    PREREGISTRATION). The same run as §1f/§1g (launcher, auth pre-flight, the
    check, the rc snapshot before every run, per-call served model and usage, --task-timeout-min, results.jsonl,
    run.json), on the instances kit/swebench_elig.py decided: the dataset's ids sorted, shuffled once with
    random.Random(20261123), the first 20 ELIGIBLE (refused unless every id before the 20th is decided). Per instance:
    kit/swebench.py takes the repo at base_commit from its official image (`docker create --pull never`, `docker cp
    <c>:/testbed`, `docker rm -f`; never the network) as a tar.gz of its tracked files, built once for both arms. Per
    arm: aob-arm's ws verb unpacks it into a fresh <home>/WS_ROOT/<rid>/ws and commits it (the base); the run verb with
    "prepared" starts Claude Code there on the problem statement ONLY; aob-arm's diff verb returns `git diff` against
    the base (the prediction). Runner-side: every file section touching a test_patch file is dropped and counted
    (test_patch_files_dropped, test_patch_hunks_dropped); the rest goes to the official harness (`python -m
    swebench.harness.run_evaluation ... --max_workers 1`) as a predictions JSONL in a new dir; `resolved` is its
    verdict. Outcomes: resolved -> PASS; not resolved, or an empty prediction (eligibility proved the tests fail with
    no fix) -> FAIL; the task's own timeout or turn cap -> FAIL; still running at the wall cap (default 2 h here) ->
    INCOMPLETE (pass null, excluded); a Docker, workspace, diff or harness error, no report or an unparseable one ->
    INVALID (pass null, excluded). Model-written code runs only inside the harness's containers. run.json records the
    sample, the excluded ids with their reasons, and the dataset, eligibility and kit file sha256s. No --go: the plan
    and every command, nothing run. The start is the run's --starting-model exactly as in §1j (run_setting, the same
    run.json/row fields, the pre-flight, the out-of-set stop).

§1l THE A/B RUN ON REAL API KEYS (v1.11, --api-key)
  1. --api-key: the same A/B run as §1f/§1g/§1j/§1k (the --tasks/--pack run, or --swebench with --ids: Run 2/3's
     RUN1-IDS.txt, order sha 626a5231..., is accepted unchanged), but each arm's claude authenticates with a metered
     API key through Claude Code's apiKeyHelper. Exclusive: --api-key with --subscription or --no-subscription refuses
     ($0). The operator places, per arm, a login-keychain item (service ekamyth-ab-<arm>, label = the Console key NAME,
     comment = the WORKSPACE) and, in that arm's settings file (.claude/settings.json), apiKeyHelper exactly HELPER
     (`/usr/bin/security find-generic-password -s ekamyth-ab-<arm> -w`), so it works under the launcher's env -i (no
     env key). FOUNDER-STEPS-api-keys.md is the procedure. The kit NEVER reads the key value: nothing it runs passes -w.
  2. The pre-flight ($0, per arm, before task 1; api_key_preflight replaces §1g.3's subscription-login check):
     (a) the launcher runs /usr/bin/true as the arm (as §1g.3 (a)); then aob-arm's check reports the settings file's
         apiKeyHelper only as HELPER for that arm, None, or a fixed label, and preflight refuses anything but HELPER
         (absent = the arm would fall back to its subscription login: refused). What the run's claude then ACTUALLY
         authenticated with is NOT decided here: §1g.3's auth verb returns only `loggedIn` and the stream parser reads
         no init event, so the kit has no deterministic, already-parsed auth-source signal. The run records the init
         event's `apiKeySource`, if the stream carries one, verbatim per row (api_key_source): observed, not gated.
     (b) the same launcher and env -i run `/usr/bin/security find-generic-password -s ekamyth-ab-<arm>` WITHOUT -w (the
         secret is not printed); only the "labl" (key name) and "icmt" (workspace) attributes are parsed, nothing else
         is kept. Refused if either is missing in either arm, or the two arms share a key name or a workspace.
  3. run.json records auth "api-key", api_keys {arm: {user, key_name, workspace}} and the run window
     window_utc_start (after the pre-flight, before task 1's first request) / window_utc_end (when the run ends, on
     every way out of ab_loop), ISO-8601 Z: the operator reads each workspace's cost in the Console over that window.
  4. Cost: every row's list_rate_cost_usd stays the usage x list-rate sum deduped per message id (unchanged pricing),
     now a CROSS-CHECK with cost_basis COST_BASIS_API; the bill is the Console's. proof_replay.py --console-usd-a/-b
     takes the operator's Console figure per arm and prints PASS/FAIL within 3%; no figure = "not measured", never PASS.
  5. Of SUBSCRIPTION_OFF, ON again under --api-key (API_KEY_ON): the Console spend limit per workspace (--limits-set
     required with --go: the provider-enforced cap is the binding $ bound during a run, §4), the typed Data residency
     line (GEO_LINE), and the per-key usage cross-check (4.). Still OFF (API_KEY_OFF, each with its reason): the $30
     reserves, ledger and settle (the single-task smoke's; no N fits at the Fable start, §1i: on, every run refuses at
     $0), the request gate (SmokeGate is the --task smoke's; it would hold the key header in memory, §7), the typed
     $30 spend line, and the settings file as a 0600 key file (the key is not in the file; 2(a)'s exact-helper check
     replaces it). aob-arm's check gains api_key_helper, so CMD_SHA256 changes.
  6. Run 4 (its asserts, v1.12), both under --api-key only:
     (a) ARM B PROXY ENV ($0, after 2, before task 1): aob-arm's proxy_env verb, as yesaos, reads the Agent OS proxy's
         LaunchAgent (label com.ekamyth.hero-proxy, its plist in the arm's own LaunchAgents dir) and returns its
         EnvironmentVariables key NAMES only, plus, for HERO_ROUTE_MAIN_TURNS and HERO_MAIN_SHAPE_ACT alone, whether
         the value equals the run's declaration (--arm-b-main-turns / --arm-b-shape-act; undeclared = the key must be
         ABSENT), a bool; per key matching HERO_ROUTE_*FLOOR*, whether its value is non-empty (a bool; empty = off); and DISK = RUNNING: the start of the one process listening on TCP 8084 (lsof, then ps
         lstart, as the arm) and the plist's mtime, ISO-8601 UTC, and whether the start is strictly later (whole
         seconds). Refused: the plist unreadable; a floor key with a NON-EMPTY value; either EXACT key not as
         declared; no proxy listening on :8084 ("arm B proxy not running"), or not exactly one; or the start not
         later than the mtime ("restart the arm B proxy service first"). Only names, bools and the two timestamps
         are printed; run.json records arm_b_proxy_env {plist, keys, declared, equals, floor, running}.
     (c) ONE UPSTREAM CREDENTIAL ($0, after (a)): Hero's proxy forwards the caller's own x-api-key (here: the arm's
         apiKeyHelper key, checked by 2) and can instead dispatch on credentials it holds itself: provider-key env
         (ANTHROPIC/OPENAI/GEMINI_API_KEY in the LaunchAgent), HERO_HOME/keys.json, the credential-profile pool
         (credential_profiles.db) and the native-session subscription/OAuth pool (native_sessions.db). aob-arm's
         upstream_creds returns COUNTS by kind only. Required: api_key exactly 1 (the arm's own key, 0 stored),
         oauth 0, pool 0. Refused also: a store unreadable or malformed, a store relocated by its own override key,
         or HERO_HOME outside the arm's home (fail closed). run.json records arm_b_upstream_creds.
     (d) ONE SERVED CREDENTIAL over the run (after the last task, window_utc_start..end): aob-arm's served_creds
         streams arm B's proxy meter journal (HERO_HOME/meter.jsonl) AS THE ARM and returns, per DISPATCHED call
         (dispatch_count >= 1) in the window, an opaque token: sha256[:8] of the row's credential_mode,
         credential_profile_id and native_session_id (opaque ids / a closed enum; hero/proxy/meter.py), nothing
         else. run.json records served_cred_labels {state, calls, distinct, tokens, modes, measured, note}. More
         than one distinct token: the run is INVALID (credential-rotated). No journal, a relocated or unreadable
         one, or no dispatched row in the window: "not measured", recorded and printed, never a pass. Limits:
         the meter is fail-open (a row whose write failed is missing), and a caller-key (byo_key) row names no
         key, so a change of the CALLER's own key is not visible here (§1l.2 pins it to the arm's helper).
     (b) INIT-EVENT MCP PARITY: Watch records the stream init event's mcp_servers (name + status only) per arm; each
         row carries it (mcp_servers). After BOTH arms finish the FIRST task: under --expect-mcp none (default; API
         keys carry no claude.ai connectors) each arm's list must be exactly empty, under any the two must be equal;
         an init event without the field, or no init event, is unverified, and unverified fails. A failure stops
         the run INVALID before task 2 (the rest not-run: mcp-parity); run.json records mcp_parity and invalid.
     aob-arm gains proxy_env, so CMD_SHA256 changes.
  §1m Run 4 ON SUBSCRIPTIONS (2026-11-28; the API-key run becomes
     Run 5 and keeps every §1l check under --api-key). With --run4-asserts, a --subscription A/B run ALSO runs:
     (a) the arm-B proxy env pre-flight (§1l.6a, unchanged);
     (b) init-event MCP parity after task 1 (§1l.6b): --expect-mcp none (default) = both arms' mcp_servers empty, so
         no claude.ai account connector on either arm; any = the two equal;
     (c) the upstream credential pre-flight with the subscription rule: ONE subscription account per arm and no
         pool rotation: arm B's proxy holds NO stored provider API key, NO pooled credential profile, and AT MOST
         ONE subscription/OAuth session; an unreadable count refuses (fail closed);
     (d) one served credential over the run window (§1l.6d): more than one distinct token = INVALID
         (credential-rotated); window_utc_start/end are recorded in both modes.
     Kept from §1f: exactly Claude Code 2.1.330 on both arms and the same frozen argv/env. Cost stays COST_BASIS (a
     list-rate estimate: tokens x public list rates, run on subscription, not billed). NOT checked by the kit: the
     two arms' plan tier. It is not visible without reading the arm's login or credential files, which the wrapper
     never does; the operator declares it, and run.json records it as declared, not verified.

§2 PRE-FLIGHT ($0, both arms, before any spend; every refusal names its reason)
  1. CMD's digest + ownership walk (§1).
  2. `sudo -v`: the operator's password (re-validated before every later step, §1b).
  3. check, per arm: user; isolated/no_site; nothing writable; settings a non-empty regular 0600 file owned by the
     arm; `claude --version` exactly 2.1.330; `claude --help` lists every flag the wrapper passes (FLAGS: -p,
     --output-format, --verbose, --model, --max-turns, --permission-mode, --tools, --allowedTools, --disallowedTools,
     --setting-sources, and v1.4's --settings), or, for a value flag it hides, the §1h parse probe; pytest installed
     at exactly PYTEST_VERSION (FOUNDER-STEPS gives the one install command); B's settings ANTHROPIC_BASE_URL a
     loopback URL, A's unset (§1d.5).
  4. The rc snapshot: sha256 of .zshenv .zprofile .zshrc .zlogin .zlogout .bashrc .bash_profile .bash_login
     .bash_logout .profile and .claude/settings.json in BOTH arms (absent / empty / not-a-regular-file recorded as
     such), and the MCP section of ~/.claude.json (§1d.5; an MCP server entry refuses). Before every later step
     both arms are re-snapped; any change refuses that step, names the arm and file, and stops the smoke (B does not
     start).

§3 SPEND
  - Reserves (Mac kit r3 §7 at 200k): reserve(arm) = N_RUN_PUB x C_arm + X(arm); A: C_A $3.52768
    (claude-fable-5-2, the pin), X(A) $12.80; B: C_B $4.40960 (claude-fable-5), X(B) $16.00. At N = 1: A $16.32768,
    B $20.40960, pair $36.73728 > $30.00000; at N = 2 (the default): pair $44.67456. No N fits: the metered smoke
    refuses at $0 (§1i; at the retired claude-sonnet-5 pin N = 2 fit at $29.78304).
  - The per-org check. The operator types --limit-a and --limit-b (each org's Console spend limit, as set) and --spent
    (the two orgs' month-to-date usage summed, $0.00 for fresh orgs). Each matches ^[0-9]{1,2}(\.[0-9]{1,2})?$ and
    is <= 30; all three are REQUIRED with --go (no default). Before the typed line it refuses unless
        reserve(A) <= L_A  and  reserve(B) <= L_B  and  L_A + L_B <= $30.00000 - spent.
    No L_A + L_B <= $30 holds both reserves at the Fable start (§1i). The ledger's budget is $30.00000 - spent; admission is the pair first, then each
    arm right before its run, against spent_settled + sum(outstanding) + reserve.
  - Each arm's reserve is priced at the dearest model its ALLOWED set admits (DEAREST): A {the pin, SMALL_FAST}; B
    the Anthropic models in hero/route/models.py that the pinned card rates.
  - Settlement, FAIL CLOSED: max(total_cost_usd, modelUsage priced by price.cost). It stops the smoke:
    - a modelUsage key or an assistant message's model outside the arm's ALLOWED set (served != requested): charged
      max(that usage priced, or the reserve if it has no rate; the reserve; total_cost_usd);
    - an empty or missing modelUsage, a model with no rate, a missing, unreadable, non-numeric, NaN or negative cost,
      zero or two result events, anything else unreadable: the reserve charged;
    - a cost over the reserve: that cost; a contextWindow other than 200000: the cost.
    A cap stop charges the reserve. B never starts after a stop. The request gate (§1d) acts before and after every
    request; its stops are INVALID; the settled cost is max(this, the gate's counted rows).

§4 IN-RUN BOUNDS: enforced operator-side, outside the arm
  - The 3600 s wall clock: a monotonic deadline from the spawn; at it, SIGTERM to sudo (which relays it to claude),
    SIGKILL after 10 s.
  - The 200-turn cap: --max-turns 200 in the argv, AND the wrapper counts distinct assistant message ids on the
    stream as it reads it and kills (as above) at the 201st.
  - The stream: MAX_LINE (16 MiB) per line, MAX_STREAM (256 MiB) in total; past either, the kill above, the reserve
    charged. The wall deadline is absolute per read: a stream with no newline is still killed at WALL_S.
  - Grading: the command's own 900 s, plus the wrapper's GRADE_S + 60 s runner timeout.
  - During a run the binding spend guarantee is each org's provider-enforced Console spend limit (the report header
    says so). It is the only bound on arm processes that escape a kill or call the API outside Claude Code.

§5 FLAGS AND THE TYPED LINE
  v1.6: --subscription (default) takes --tasks, --pack, --seed, --wall-cap-h (4), --task-timeout-min (30), --out, --go
  and no typed line (§1f); the rest of this section is --no-subscription.
  --task, --n-run-pub (2), --out, --limits-set, --go, --limit-a, --limit-b, --spent; and, alone, --install-aos
  <kit dir>/install.sh. The dry run is the default: it prints the plan, the reserves, the per-org check and
  every step's argv, calls nothing and spends $0. A paid run needs --limits-set + --go + the typed line, rendered
  from the typed values: "I set Console spend limits of $5.00 in org A (noaos) and $25.00 in org B (yesaos), $0.00
  is already spent, and I accept up to $30.00000 for this smoke". Anything else refuses at $0.

§6 THE REPORT. smoke-report.md's first lines: the NON-PUBLISHABLE heading, the SEC-04b line, the SEC-03 line, then the
spend-bound line (§4); then the per-arm table and the per-org export cross-check, per key, within 2%.

§7 OPEN ITEMS (not decided here)
  - v1.1: a SIGTERM sent to the wrapper alone (not its process group) drops the ticket but does not signal a running
    arm; Ctrl-C reaches the whole foreground group, sudo included. The operator runs `ps -U <arm>` after any stop.
  - CLAUDE_CODE_SHELL_PREFIX is dropped (macOS has no unshare). Also, an arm
    process that escapes a cap kill (SIGKILL to sudo is not relayed): the operator runs `ps -U <arm>`.
  - The claude path is the native installer's ~/.local/bin/claude in each arm; the check refuses if it is absent.
  - sudo's ticket is per tty (macOS default); `sudo -v` then `sudo -n` from the same terminal is the assumption. The
    first `--go` pre-flight is the $0 proof on the Mac.
  - turns as distinct assistant message ids vs 2.1.330's num_turns: to confirm on a recorded stream.
  - v1.3: TIOCSTI and sudo's use_pty cannot be verified offline (no Mac, no sudo here). detach()'s setsid closes
    the terminal-injection path regardless: with no controlling terminal, /dev/tty fails ENXIO (checked, else exit 97)
    and the arm holds no tty fd (sudo's stdin/stdout/stderr are pipes). FOUNDER-STEPS §2.4 is the $0 Mac proof.
  - v1.3: install.sh residuals, as yesaos, read from the installer: it bootstraps uv with `curl … | sh` when
    uv is absent; it runs `pipx ensurepath` on the pipx path. FOUNDER-STEPS §3 is the $0 Mac proof that the uv path
    (not pipx) is taken. SHELL=/usr/bin/false stays. TODO: EKAMYTH_INSTALL_NO_SHELL_PROBE=1 (not used here).
  - v1.3: the install step (install_argv) keeps the operator's terminal: install.sh's prompts need it (above), so it
    is not detached; it runs only on a fresh yesaos, before any agent run.
  - v1.3: the CLT interpreter the /usr/bin/python3 xcrun stub resolves to is not walked (only the stub and its
    realpath are).
  - v1.4, Mac-unverifiable here (no Mac, no Claude Code, $0): (a) that 2.1.330 gives `--settings`' env precedence
    over ~/.claude/settings.json's ANTHROPIC_BASE_URL (if not, B's requests skip the gate: the bypass check makes the
    smoke INVALID, fail-closed); (b) that B's Agent OS proxy answers /v1/messages/count_tokens (if not: refused unsent
    and stopped); (c) the Agent OS proxy's OWN outbound calls (if any) do not pass the gate; the Console limit bounds
    them. The gate holds the request's key header in memory to forward it (never logged or stored): a trust area for
    security review of in-memory credential handling.
  - v1.2: the install's output is captured and shown (inert) when the step ends; install.sh's own questions read
    and write /dev/tty, so its `proceed? [y/N]` and `hero setup`'s prompts reach the operator live.
  - PYTEST_VERSION is pinned to 8.3.5 (supports the CLT Python 3.9).
  - v1.5, Mac-unverifiable here (no Mac, no vendor, $0), each fail-closed: (a) whether the vendor's streamed usage
    carries `speed` and `inference_geo` (read from message_delta, else message_start; if absent, every request stops
    the smoke INVALID: the first paid request is the proof); (b) whether Haiku 4.5 rows carry usage.speed (the same
    rule applies to them); (c) whether B's Agent OS proxy forwards the injected inference_geo (if it drops it, the
    workspace default, Global per step 1b, applies, and a billed non-global geo stops); (d) the fast-mode beta's
    header name (any anthropic-beta containing "fast-mode" is refused; the `speed` key is refused regardless).
  - v1.5 CARD-DRIFT (known limits of public_rates.json): it carries only Haiku 5.5's
    <=100k row (the over-100k row is DOCS'); its no_list_price entries claude-opus-4-8[1m] and claude-fable-5[1m] say
    the 1M tier is "priced ABOVE base", stale against the docs. Neither is read here: row() never consults
    no_list_price, and a [1m] id is priced at its standard row.

APPENDIX Z, CONSIDERED & REJECTED (superseded; NOT current)
  - v0: every step over `ssh <arm>@localhost /bin/sh -c '<script>'`, the wall kill a `perl alarm` inside the arm's
    session, claude/python3/pytest from the arm's PATH, $15 + $15 limits with no per-org check. Rejected: sshd starts
    the arm's own shell, which reads arm-writable startup files before the script runs; Remote Login had to be ON;
    B's reserve can never fit $15.
  - r1: six root-owned commands under /Library/AOBSmoke, a sudoers drop-in, install-smoke.sh, a `sudo -l -U`
    pre-flight, vendored root-owned claude + pytest. Rejected: NO system change, no
    sudoers file; the operator types their password at sudo's own prompt instead.
  - `sudo -i`, `sudo -s`, `su -l`, `sudo -u <arm> /bin/sh -c ...`: each starts a shell.
  - v1.1 install-aos: a CMD verb (venv + pip install <wheel> from a shared writable directory + `hero setup`, --aos-python) that
    bypassed the installer. Replaced by §1b.5: the kit's own installer, SHELL=/usr/bin/false.
  - v1.1's one password prompt for the whole run: sudo's timestamp (default 5 min) can expire within a 3600 s run,
    so later `sudo -n` steps would fail. Extending the timestamp in sudoers is a system change: rejected (§1b.3).
    (v1.7 §1g.1 gets one prompt without a system change: a `sudo -n -v` keepalive, --subscription only.)
"""
import argparse
import base64
import fnmatch
import hashlib
import json
import os
import random
import re
import secrets
import selectors
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# What the operator's process imports from the repo: these dirs (spendgates puts kit/../spend on sys.path itself).
IMPORT_DIRS = (ROOT / "kit", ROOT / "kit" / "confine", ROOT / "spend", Path(__file__).resolve().parent)
sys.path[:0] = [str(ROOT / "kit"), str(ROOT / "kit" / "confine")]
import budget  # noqa: E402
import convert  # noqa: E402
import grade  # noqa: E402
import grade_child  # noqa: E402
import price  # noqa: E402
import spendgates as SG  # noqa: E402
import swebench as SW  # noqa: E402
import swebench_elig as SE  # noqa: E402

RATES = ROOT.parent / "hero" / "efficiency" / "public_rates.json"
BUDGET = D("30.00000")
ARMS = (("A", "noaos"), ("B", "yesaos"))
# The models each arm may be served (budget.settle_run's rule): A = the pin and the small-fast model (the metered
# smoke's; the A/B run derives A from its --starting-model, run_setting, §1j); B = every
# claude-* row of the route registry (hero/route/models.py ANTHROPIC_V0) on the pinned card. Anything else, a provider
# premium substitution included (claude-opus-4-1 is on the card, not in the registry), stops the smoke.
ALLOWED = {"A": frozenset({budget.PIN, budget.SMALL_FAST}),
           "B": frozenset({"claude-haiku-4-5", "claude-haiku-4-5-20251001", "claude-haiku-5-5", "claude-sonnet-5",
                           "claude-sonnet-5-5", "claude-sonnet-4-6", "claude-opus-4-7", "claude-opus-4-8",
                           "claude-opus-5", "claude-opus-5-5", "claude-fable-5", "claude-fable-5-1",
                           "claude-fable-5-2"})}
# The dearest model each arm's allowed set admits (r3 §7's table), at its row (row()): the reserve is taken at it.
DEAREST = {"A": budget.PIN, "B": "claude-fable-5"}
# v1.5: the docs' quoted price rows, $/MTok (in, 5m write, 1h write, cache hit, out), as inlined from the provider's pricing page
# them (2026-11-22). A quoted model's reserve and request bound take its row from HERE; an unquoted allowed model's
# from the sha-pinned card (public_rates.json); never from hero/efficiency/billing.py. claude-haiku-5-5 is always
# priced at its over-100k row (a prompt over 100,000 tokens pays it on the WHOLE request): the dearer bound.
# v1.6: QUOTES is the full inlined table (2026-11-22); DOCS is v1.5's subset of it, unchanged in value.
QUOTES = {"claude-fable-5": ("10", "12.50", "20", "1", "50"), "claude-fable-5-2": ("8", "10", "16", "0.20", "40"),
          "claude-fable-5-1": ("10", "12.50", "20", "0.25", "50"), "claude-opus-5-5": ("4", "5", "8", "0.20", "20"),
          "claude-opus-5": ("5", "6.25", "10", "0.50", "25"), "claude-opus-4-8": ("5", "6.25", "10", "0.50", "25"),
          "claude-opus-4-7": ("5", "6.25", "10", "0.50", "25"), "claude-sonnet-5-5": ("2", "2.50", "4", "0.10", "10"),
          "claude-sonnet-5": ("2", "2.50", "4", "0.20", "10"), "claude-sonnet-4-6": ("3", "3.75", "6", "0.30", "15"),
          "claude-haiku-5-5": ("0.10", "0.125", "0.20", "0.01", "0.50"),
          "claude-haiku-5-5 >100k": ("0.50", "0.625", "1", "0.05", "2.50"),
          "claude-haiku-4-5": ("1", "1.25", "2", "0.10", "5")}
DOCS = {m: QUOTES[m] for m in ("claude-fable-5", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5",
                               "claude-haiku-5-5 >100k", "claude-haiku-4-5")}
HAIKU55, HAIKU55_OVER = "claude-haiku-5-5", 100000
# v1.5 (global inference geography): every request to a 4.6+ model carries inference_geo "global", sent explicitly; a pre-4.6 model (by
# canonical id) answers any inference_geo with a 400, so it gets none. `speed` is never sent. After every response
# usage.speed must be "standard" and usage.inference_geo "global" (absent only on a pre-4.6 model).
GEO, SPEED = "global", "standard"
PRE_46 = frozenset({"claude-haiku-4-5", "claude-sonnet-4-5", "claude-opus-4-5"})
US_GEO = D("1.1")                                # inference_geo "us" on 4.6+: 1.1x on every category (docs)
# The dated ids a provider may report for an allowed model, each settled at its bare id's card rate. Pinned
# WITH the card: ALIAS_PIN is sha256(price.RATES_SHA + ALIAS's canonical JSON), so neither changes alone. A dated id
# not in ALIAS stops the smoke.
ALIAS = {"claude-haiku-4-5-20251001": "claude-haiku-4-5"}
ALIAS_PIN = "547269820806775e615e3ed5e0221e4cb035bede30dce537be41572097662b8e"
DATED = re.compile(r"-[0-9]{8}$")
PRESEND = 180000          # a request the vendor counts above this is refused unsent (10% under 200k)
MAX_TURNS, WALL_S, GRADE_S = 200, 3600, 900
# POLL_S: how often a silent run's loop wakes to see the request gate's stop (v1.5: no keepalive wakes it any more).
KILL_GRACE_S, POLL_S = 10, 1
MAX_LINE, MAX_STREAM, ERR_HEAD = 16 << 20, 256 << 20, 4096   # the stream's caps (bytes); the run's stderr kept
TOKENS = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")  # priced: ints
CC_VERSION = "2.1.330"
PYTEST_VERSION = "8.3.5"
# What `claude --help` must list: the frozen flags, and --settings (the request gate's ANTHROPIC_BASE_URL).
FLAGS = [a for a in SG.frozen_argv("x", MAX_TURNS) if a.startswith("-")] + ["--settings"]
# v1.8 (§1h): the flags of FLAGS that take a value. One --help does not list passes only on the parse probe (PROBE_OK);
# a flag not named here (-p, --verbose: boolean) has no model-free probe, so one --help does not list still refuses.
VALUE_FLAGS = ("--output-format", "--model", "--max-turns", "--permission-mode", "--tools", "--allowedTools",
               "--disallowedTools", "--setting-sources", "--settings")
PROBE_S = 10                                     # aob-arm's per-flag probe timeout (its PROBE_S)
PROBE_OK = "error: option '%s <[^<>'\n]+>' argument missing\n?"   # %s: the flag, re.escape'd; the whole output
# CLAUDE_CODE_SHELL_PREFIX is the box's Linux `unshare` prefix; macOS has no unshare, so it is dropped here.
ENV = {k: v for k, v in SG.FROZEN_ENV.items() if k != "CLAUDE_CODE_SHELL_PREFIX"}
SUDO, ENV_BIN, HOME_ROOT = "/usr/bin/sudo", "/usr/bin/env", "/Users"
ARM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
# v1.7 (§1g): --subscription's launcher, and the one sudo ticket it holds for the run.
LAUNCHERS = ("sudo", "ssh")
SSH, SSH_OPTS, TRUE = "/usr/bin/ssh", ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes"], "/usr/bin/true"
KEEPALIVE_S = 60
MODE = {"launcher": "sudo", "held": None}         # set by ab_loop for one --subscription run, reset when it ends
CMD = Path(__file__).resolve().parent / "cmd" / "aob-arm"
CMD_SHA256 = "7fd632d403f16ad7fe212ad0e03d0243d9331c10f6ffbe01f7ed9dd1e66a2879"
CMD_TOP = "/"                                   # where the ownership walk stops (the tests point it at their tmp dir)
INTERP = "/usr/bin/python3"                     # what CMD's pinned shebang execs
SYSTEM_UIDS = (0,)                              # root
STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
MCP = ".claude.json#mcp"                         # the MCP section of ~/.claude.json (cmd/aob-arm mcp_digest)
PROTECTED = (".zshenv", ".zprofile", ".zshrc", ".zlogin", ".zlogout", ".bashrc", ".bash_profile", ".bash_login",
             ".bash_logout", ".profile", ".claude/settings.json", MCP)
NO_MCP = ("absent", "none")                      # the kit installs no MCP server (hero setup writes none)
LOOPBACK = re.compile(r"http://127\.0\.0\.1:[0-9]{1,5}")
NEEDS_PASSWORD = b"a password is required"      # what `sudo -n` says, exit 1, when it would have to ask
START = '{"aob": "exec", "rid": "%s"}\n'       # CMD's run prints this just before Claude Code's execve
SHELL_OFF = "/usr/bin/false"                    # the installer's new-terminal probe runs "$SHELL" -l -i -c: no shell
KIT_WHEEL = re.compile(r"^ekamyth-[A-Za-z0-9._+-]+\.whl$")
LIMIT =re.compile(r"^[0-9]{1,2}(\.[0-9]{1,2})?$")
# v1.5 (FOUNDER-STEPS step 1b): typed after the spend line, at its own prompt; anything else refuses at $0.
GEO_PROMPT = "geo> "
GEO_LINE = ("I checked Data residency in both arm workspaces: the allowed inference geos include Global and the "
            "default inference geo is Global")
HEAD = ["# SMOKE — NOT THE PUBLISHED RUN; NON-PUBLISHABLE",
        "",
        "- **SEC-04b:** A using B's loopback proxy (cross-account use) is NOT prevented. It is DETECTED only by the "
        "per-key provider usage export cross-check at the end of this report.",
        "- **SEC-03:** a candidate can forge its own PASS. Grading runs unconfined in the candidate's own macOS user, "
        "so every grade below carries that qualifier.",
        "- **Spend bound during a run:** while an arm is running, the binding spend guarantee is each org's "
        "provider-enforced Console spend limit. The wrapper's own checks act before a run starts and after it ends; "
        "its turn and wall-clock caps stop the run from outside the arm."]
# v1.6 (§1f): the minimal A/B run on subscriptions.
PACK_SHA = "3a148b861a2a3263bb6698d836bb90238fd8d89bb3e6404eab783307593aa1b1"   # the 87-task pack's PACK.json
# (the legacy pack is not distributed with this kit). aa75f2cd... is the id-selection freeze record, not a pack.
PICKS_SHA = ("9b3e7b51", "b135a")      # picks-ids.txt's sha256 as cited (head, tail): the full sha is PACK.json's
WALL_CAP_H, TASK_TIMEOUT_MIN = 4, 30
SWE_WALL_CAP_H = 2                       # §1k: PREREGISTRATION's run limit; an arm still running then is INCOMPLETE
WS_S, DIFF_S = 4 * 600 + 120, 2 * 600 + 60   # aob-arm's ws and diff verbs: up to 4 and 2 git calls of 600 s each
# The A/B run set (claim rule AMENDMENTS 1-5). The rule's own sha is what `analyze.py --claim-rule-sha` must be given.
CLAIM_RULE_SHA = "7836837abdbf4a467dfea89d2629e553c4a1efe3b309185fa817fc11513cc8fa"   # v0 + AMENDMENTS 1-5
STARTING_MODEL = "claude-fable-5-2"     # §1j: --starting-model's DEFAULT only; the run's start is that setting
# §1j: a start the pinned card has no row for is priced at the public pricing page's list rates (in, out) $/MTok; its
# cache rates at the card's own ratio to input over its Fable rows (the dearest ratio per class: the dearer bound).
PUBLIC = {"claude-fable-5-2": ("8.00", "40.00")}
CARD_KEYS = ("in_per_mtok", "cache_creation_per_mtok", "cache_creation_1h_per_mtok", "cache_read_per_mtok", "out_per_mtok")
CALL_KINDS = ("main", "sub-agent", "compaction", "background", "unknown")
ORDER_SEED, EXCLUDED_COUNT = 20261122, 3
PACKCHECK_RECORD = Path(__file__).resolve().parent.parent / "repro" / "pack" / "packcheck-failures.json"
COST_BASIS = "list-rate estimate; run on subscription, not billed"
TASK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# The checks that assume a metered API key, turned OFF by --subscription (one flag; the code stays for --task).
SUBSCRIPTION_OFF = ("the typed Console spend line and --limit-a/--limit-b/--spent (per-org limits)",
                    "the typed Data residency line (GEO_LINE)", "the pair reserve and the ledger's admission",
                    "settlement against the reserve (settle)", "the request gate (SmokeGate: pre-send count, premium "
                    "refusals, billed-usage validation, bypass check)",
                    "the settings file as a non-empty 0600 key file", "the report's per-key usage-export cross-check")
# v1.11 (§1l): --api-key, the A/B run on real API keys. HELPER is what the operator puts in each arm's apiKeyHelper; the
# kit never runs it (only claude does, as the arm) and never passes -w itself.
KEYCHAIN = "/usr/bin/security"
KEY_SERVICE = "ekamyth-ab-%s"
HELPER = KEYCHAIN + " find-generic-password -s " + KEY_SERVICE + " -w"      # % the arm user (aob-arm's HELPER)
KEY_FILE = "/Users/%s/.config/ekamyth-ab/key"            # the key-file form; the kit lstats it, never reads it
KEY_META = "/Users/%s/.config/ekamyth-ab/meta.json"      # its key_name + workspace (aob-arm's key_meta verb)
FILE_HELPER = "/bin/cat " + KEY_FILE                     # % the arm user (aob-arm's FILE_HELPER)
KEY_ATTRS = {"labl": "key_name", "0x00000007": "key_name", "icmt": "workspace"}   # the ONLY attributes read: label = Console key name (macOS prints it as 0x00000007), comment
KEY_ATTR = re.compile(r'^\s*(?:"(labl|icmt)"|(0x00000007) )<blob>=(?:"(.*)"|0x[0-9A-Fa-f]+\s+"(.*)")\s*$')
COST_BASIS_API = "list-rate estimate (cross-check); run on API keys, billed: the Console per-workspace figure is the bill"
API_KEY_ON = ("each workspace's Console spend limit (--limits-set, required with --go)",
              "the typed Data residency line (GEO_LINE)",
              "the per-key usage cross-check (proof_replay.py --console-usd-a/-b, within 3%)")
API_KEY_OFF = ("the pair reserve, the ledger's admission and settlement against the reserve (the $30 single-task "
               "smoke's; no N fits at the Fable start, §1i)",
               "the request gate (SmokeGate: the --task smoke's; it would hold the key header in memory)",
               "the typed $30 Console spend line and --limit-a/--limit-b/--spent",
               "the settings file as a non-empty 0600 key file (the key is not in it; the exact apiKeyHelper is checked)")
# v1.12 (§1l.6, Run 4): arm B's proxy LaunchAgent env, by key NAME (aob-arm proxy_env), and the init event's MCP parity.
PROXY_LABEL = "com.ekamyth.hero-proxy"
PROXY_FLOOR = "HERO_ROUTE_*FLOOR*"                 # fnmatch: such a key with a NON-EMPTY value refuses (empty = off)
PROXY_RESTART = "restart the arm B proxy service first (its settings file changed after it started)"
PROXY_EXACT = {"HERO_ROUTE_MAIN_TURNS": "arm_b_main_turns", "HERO_MAIN_SHAPE_ACT": "arm_b_shape_act"}  # key: a.<attr>
EXPECT_MCP = ("none", "any")
# §1l.6c: the kinds of credential arm B's proxy may hold itself (aob-arm upstream_creds), each required to be 0
CRED_OK_STATES = ("ok", "absent")
SERVED_TOKEN = re.compile(r"[0-9a-f]{8}")          # §1l.6d: aob-arm served_creds' per-call opaque token
# aob-arm hashes json.dumps([credential_mode, credential_profile_id, native_session_id]) with missing = "": a row with
# NONE of the three hashes to this one fixed token, which is not evidence of any credential (read P1-3).
IDENTITY_FREE_TOKEN = hashlib.sha256(json.dumps(["", "", ""]).encode()).hexdigest()[:8]
# §1m Run 4 addendum 2 (2026-11-28): on a subscription run arm B's proxy forwards the arm's OWN Claude Code
# login, which the gateway records as credential_mode native_session with NO profile or session id
# (the gateway's native-session meter row). Every dispatched row must hash to exactly this token; the account is then not
# identified, and "one account" is a STATED BOUND (one macOS user, one login; the pre-flight's <= 1 stored session),
# never a measurement. Any pool id, a second mode, or a missing mode = INVALID.
FORWARDED_LOGIN_TOKEN = hashlib.sha256(json.dumps(["native_session", "", ""]).encode()).hexdigest()[:8]
ACCOUNT_BOUND_LABEL = "account: not identified (forwarded login), bound: one"
PROXY_PORT = 8084
ISO_Z = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")



def _readable(fds, timeout):
    """The read half of select.select WITHOUT its FD_SETSIZE (1024) limit: a long run (or test suite) can hold file
    numbers above 1024, where select() raises "filedescriptor out of range". -> the ready members of fds."""
    with selectors.DefaultSelector() as sel:
        for f in fds:
            sel.register(f, selectors.EVENT_READ)
        return [k.fileobj for k, _ in sel.select(timeout)]

class Refused(Exception):
    """A $0 refusal with a named reason."""


class NotRun(Refused):
    """A sudo step that did not start: the operator's sudo ticket could not be re-validated. Nothing ran in it, nothing
    after it runs, and it costs $0."""


class NotStarted(NotRun):
    """The run step's own `sudo -n` said "a password is required": the run never started, so its reserve is released
    ($0) and the row says "not started"."""


class TicketLost(NotRun):
    """§1g: the run's one sudo ticket is gone mid-run (`sudo -n` needs a password). That task is not-run: sudo-ticket
    and the run stops; nothing asks for the password again."""


class Interrupted(BaseException):
    """SIGINT / SIGTERM / SIGHUP to the wrapper: it unwinds through guarded()'s finally, which drops the sudo ticket."""


class Invalid(budget.Stop):
    """A stop that makes the smoke INVALID (smoke_valid false): a premium route or an out-of-set served model, billed
    usage the request gate could not validate, or a request that bypassed the gate."""


class Overflow(Exception):
    """The run's stream passed MAX_LINE or MAX_STREAM: a cap, like the wall clock."""


def inert(text):
    """Text that may carry arm output, made inert for the operator's terminal and the report: every control or format
    character (an escape sequence, a bell, a bidi override) is shown escaped, never sent through."""
    return "".join(c if c == "\n" or c.isprintable() else f"\\u{ord(c):04x}" for c in str(text))


def one_line(text):
    """An arm-supplied single-line field (a model name, a turn count, a stderr tail): inert, and a newline or a `|`
    escaped too, so it cannot start a report line or a table cell."""
    return inert(str(text).replace("\\", "\\\\").replace("\n", "\\n").replace("|", "\\|"))


def guarded(runner, say, body):
    """body() with the operator's sudo ticket dropped (`sudo -k`) on EVERY way out: a return, an error, SIGINT
    (Ctrl-C), SIGTERM, SIGHUP. While the ticket is dropped the signals are ignored, so a second Ctrl-C cannot skip
    it."""
    def stop(sig, frame):
        raise Interrupted(sig)
    old = {s: signal.signal(s, stop) for s in STOP_SIGNALS}
    try:
        return body()
    except Interrupted as e:
        say(f"STOPPED by signal {e.args[0]}: nothing more runs. Check `ps -U noaos` and `ps -U yesaos`.")
        return 130
    finally:
        for s in STOP_SIGNALS:
            signal.signal(s, signal.SIG_IGN)
        try:
            rc = runner([SUDO, "-k"], b"", 30)[0]
        except Exception:
            rc = None
        if rc != 0:
            say("WARNING: `sudo -k` failed: run `sudo -k` yourself now, then close this terminal.")
        for s, h in old.items():
            signal.signal(s, h)


def run(argv, stdin=b"", timeout=None):
    """The one real runner: -> (rc, stdout, stderr); rc None on a local timeout (the process is killed)."""
    try:
        p = subprocess.run(argv, input=stdin, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        return None, e.stdout or b"", e.stderr or b""
    return p.returncode, p.stdout, p.stderr


class Proc:
    """The real agent child (sudo -> the command -> claude), its stdout read line by line under a timeout so the caps
    are kept by this process. Its stderr is drained alongside (the first ERR_HEAD bytes kept, the rest dropped)."""

    def __init__(self, argv, stdin, **popen):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **popen)
        try:
            self.p.stdin.write(stdin)
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        self.fd, self.efd, self.buf, self.size, self.err = self.p.stdout.fileno(), self.p.stderr.fileno(), b"", 0, b""

    def readline(self, timeout):
        """-> one line, b"" at EOF, or None if nothing complete arrived within timeout: ONE deadline across every read,
        so a stream with no newline cannot hold it. Overflow past MAX_LINE in a line or MAX_STREAM in all."""
        end = time.monotonic() + max(timeout, 0)
        while b"\n" not in self.buf:
            if len(self.buf) > MAX_LINE:
                raise Overflow(f"the {MAX_LINE}-byte stream line cap")
            fds = [self.fd] + ([self.efd] if self.efd is not None else [])
            ready = _readable(fds, max(end - time.monotonic(), 0))
            if not ready:
                return None
            if self.efd in ready:
                chunk = os.read(self.efd, 1 << 16)
                self.err = (self.err + chunk)[:ERR_HEAD]
                self.efd = self.efd if chunk else None
            if self.fd in ready:
                chunk = os.read(self.fd, 1 << 16)
                if not chunk:
                    line, self.buf = self.buf, b""
                    return line
                self.size += len(chunk)
                if self.size > MAX_STREAM:
                    raise Overflow(f"the {MAX_STREAM}-byte stream cap")
                self.buf += chunk
        line, _, self.buf = self.buf.partition(b"\n")
        if len(line) > MAX_LINE:
            raise Overflow(f"the {MAX_LINE}-byte stream line cap")
        return line + b"\n"

    def signal(self, sig):
        try:
            self.p.send_signal(sig)
        except OSError:                               # gone already, or not ours to signal: the wait says which
            pass

    def wait(self, timeout):
        try:
            return self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            return None


def launch(user):
    """The launcher's part of an arm's argv: `sudo -n -u <arm>`, or (§1g, --launcher ssh) key-only ssh to
    <arm>@localhost, which can never ask for a password (BatchMode)."""
    return [SSH, *SSH_OPTS, f"{user}@localhost"] if MODE["launcher"] == "ssh" else [SUDO, "-n", "-u", user]


def arm_argv(user):
    """The WHOLE argv of every step of an arm: the launcher, the reset env (HOME and PATH only), the one fixed command.
    No shell, no login, no argument. Over ssh the same command and argv travel as one quoted string."""
    cmd = [ENV_BIN, "-i", f"HOME={HOME_ROOT}/{user}", f"PATH={ARM_PATH}", str(CMD)]
    return launch(user) + ([shlex.join(cmd)] if MODE["launcher"] == "ssh" else cmd)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def walk(path, top, bad):
    """An lstat walk from path up to top (or /): no link, owned by the operator or root, not group- or other-writable.
    Anything that cannot be checked is a problem too."""
    me = os.getuid()
    for p in [path, *path.parents]:
        try:
            s = os.lstat(p)
        except OSError as e:
            bad.append(f"{p} cannot be checked ({e.strerror})")
            return
        if stat.S_ISLNK(s.st_mode):
            bad.append(f"{p} is a symlink")
        if s.st_uid not in (me, *SYSTEM_UIDS):
            bad.append(f"{p} is owned by uid {s.st_uid}, not the operator ({me}) or root")
        if s.st_mode & 0o022:
            bad.append(f"{p} is group- or other-writable (mode {stat.S_IMODE(s.st_mode):04o})")
        if str(p) == top:
            return


def cmd_problems():
    """Before EVERY use: CMD's pinned digest; the walk from CMD up to CMD_TOP; CMD alone in its directory (under -IS it
    imports only the interpreter's stdlib, never from its own directory); the interpreter's directory and the file the
    interpreter resolves to, each walked up to /. -> list of named problems. (The arm's own view of the same, ACLs
    included, is aob-arm's path_problems, also at every use.)"""
    bad = []
    try:
        got = sha256(CMD)
        if got != CMD_SHA256:
            bad.append(f"{CMD}: sha256 {got} is not the pinned {CMD_SHA256}")
    except OSError as e:
        bad.append(f"{CMD} cannot be read ({e.strerror})")
    walk(CMD, CMD_TOP, bad)
    try:
        extra = sorted(set(os.listdir(CMD.parent)) - {CMD.name})
        if extra:
            bad.append(f"{CMD.parent} holds more than the command: {', '.join(extra)}")
    except OSError as e:
        bad.append(f"{CMD.parent} cannot be listed ({e.strerror})")
    walk(Path(INTERP).parent, "/", bad)
    walk(Path(os.path.realpath(INTERP)), "/", bad)
    return bad + import_problems()


def import_problems():
    """The operator's own process, before every use: every file it has imported from the repo and every entry of each
    IMPORT_DIRS dir (what a later import would load), walked like CMD up to CMD_TOP. -> list of named problems."""
    bad = []
    paths = [Path(os.path.abspath(f)) for m in list(sys.modules.values()) for f in [getattr(m, "__file__", None)]
             if isinstance(f, str) and Path(f).resolve().is_relative_to(ROOT)]
    for d in IMPORT_DIRS:
        try:
            paths += [d / n for n in sorted(os.listdir(d))]
        except OSError as e:
            bad.append(f"{d} cannot be listed ({e.strerror})")
    for p in dict.fromkeys(paths):
        walk(p, CMD_TOP, bad)
    return list(dict.fromkeys(bad))


def ensure_cmd():
    bad = cmd_problems()
    if bad:
        raise Refused("the fixed command failed its check: " + "; ".join(bad))


def ticket(runner, what):
    """Before EVERY sudo step: `sudo -v` re-validates the operator's ticket (if it has expired, sudo asks for their
    password again, at its own prompt), then `sudo -n -v` proves the step's own `sudo -n` will not need one. Sudo's
    timeout is never changed: no sudo setting is read or written. Either failing -> NotRun, before the step starts.
    §1g: over ssh there is no ticket; with the run's one ticket held, only `sudo -n -v` (it never asks), and a lost
    ticket stays lost: TicketLost."""
    held = MODE["held"]
    if MODE["launcher"] == "ssh":
        return
    if held is not None:
        if held.lost or runner([SUDO, "-n", "-v"], b"", 30)[0] != 0:
            held.lost = True
            raise TicketLost(f"NOT RUN: {what}: the run's sudo ticket is gone (`sudo -n -v` needs a password). That "
                             "step did not start; the run stops here and does not ask again")
        return
    if runner([SUDO, "-v"], b"", None)[0] != 0:
        raise NotRun(f"NOT RUN: {what}: `sudo -v` could not re-validate your sudo ticket (the password was not typed "
                     "or not accepted). That step did not start; nothing after it runs or is billed")
    if runner([SUDO, "-n", "-v"], b"", 30)[0] != 0:
        raise NotRun(f"NOT RUN: {what}: `sudo -n` still needs a password right after `sudo -v`. That step did not "
                     "start; nothing after it runs or is billed")


def sudo_step(runner, argv, stdin, timeout, what):
    """One sudo step through the runner, after ticket(). If its `sudo -n` asked for a password all the same (the ticket
    expired as the step started), sudo ran nothing: NotRun."""
    ticket(runner, what)
    rc, o, e = runner(argv, stdin, timeout)
    if MODE["launcher"] == "sudo" and rc == 1 and not o and NEEDS_PASSWORD in e:
        if MODE["held"] is not None:
            MODE["held"].lost = True
            raise TicketLost(f"NOT RUN: {what}: sudo said `a password is required` (the run's sudo ticket is gone), "
                             "so it ran nothing. The run stops here and does not ask again")
        raise NotRun(f"NOT RUN: {what}: sudo said `a password is required` (your sudo ticket expired as the step "
                     "started), so it ran nothing. Nothing after it runs or is billed")
    return rc, o, e


class Keepalive:
    """§1g.1: after the run's one `sudo -v`, `sudo -n -v` (never asks) every KEEPALIVE_S on a background thread holds
    the ticket for the whole run; stop() ends it (joined) before guarded()'s `sudo -k`. A failed refresh marks the
    ticket lost: the next step is TicketLost, never retried."""

    def __init__(self, runner):
        self.runner, self.lost, self.done = runner, False, threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self.done.wait(KEEPALIVE_S):
            try:
                ok = self.runner([SUDO, "-n", "-v"], b"", 30)[0] == 0
            except Exception:
                ok = False
            if not ok:
                self.lost = True
                return

    def start(self):
        MODE["held"] = self
        self.thread.start()
        return self

    def stop(self):
        self.done.set()
        self.thread.join(60)
        MODE["held"] = None


def auth_preflight(runner, say):
    """§1g.3, per arm, before task 1: (a) the launcher runs `true` as the arm; (b) the arm's Claude Code is logged in
    (aob-arm's `auth` verb runs `claude auth status --json` and returns only a bool: nothing it prints leaves the
    arm). -> the list of plain failures, each naming the arm and the step; only pass/fail is printed."""
    bad = []
    for arm, user in ARMS:
        ticket(runner, f"the launcher check as {user}")
        if runner(launch(user) + [TRUE], b"", 60)[0] != 0:
            bad.append(f"arm {arm} ({user}), step (a): `{shlex.join(launch(user) + [TRUE])}` failed: the "
                       f"{MODE['launcher']} launcher cannot run a command as {user}")
            say(f"auth pre-flight arm {arm} ({user}): (a) {MODE['launcher']} launcher FAIL")
            continue
        try:
            ok = arm_json(runner, user, {"verb": "auth"}, 120).get("auth") is True
        except NotRun:
            raise
        except Refused:
            ok = False
        say(f"auth pre-flight arm {arm} ({user}): (a) {MODE['launcher']} launcher pass; (b) claude auth status "
            + ("pass" if ok else "FAIL"))
        if not ok:
            bad.append(f"arm {arm} ({user}), step (b): Claude Code is not logged in as {user} (`claude auth status` "
                       f"did not say logged in). Log in as {user} (run `claude`, then /login), then start again")
    return bad


def keychain_argv(user):
    """§1l.2b: the launcher + env -i + `security find-generic-password -s ekamyth-ab-<arm>` WITHOUT -w (the secret is
    never printed), one fixed argv like arm_argv's."""
    cmd = [ENV_BIN, "-i", f"HOME={HOME_ROOT}/{user}", f"PATH={ARM_PATH}", KEYCHAIN, "find-generic-password", "-s",
           KEY_SERVICE % user]
    return launch(user) + ([shlex.join(cmd)] if MODE["launcher"] == "ssh" else cmd)


def key_attrs(out):
    """security's attribute dump -> {key_name, workspace}: ONLY the label (labl or 0x00000007) and comment (icmt)
    lines are parsed; every other line is dropped unread. A missing or empty attribute is None."""
    got = {v: None for v in KEY_ATTRS.values()}
    for line in out.decode("utf-8", "replace").splitlines():
        m = KEY_ATTR.match(line)
        if m:
            got[KEY_ATTRS[m[1] or m[2]]] = one_line((m[3] if m[3] is not None else m[4]).strip()) or None
    return got


def api_key_preflight(runner, say):
    """§1l.2, per arm, before task 1: (a) the launcher runs `true` as the arm; (b) the two non-secret facts (key name,
    workspace) of the key source the arm's apiKeyHelper names: its keychain item's attributes, or (FILE_HELPER)
    its key file's lstat (the key is never read) + meta.json's two fields. -> (failures, {arm: {user, key_name,
    workspace}}). Refused: either missing, a key file that is not a non-empty regular 0600 file the arm owns, or the arms
    sharing a key name or a workspace."""
    bad, keys = [], {}
    for arm, user in ARMS:
        ticket(runner, f"the launcher check as {user}")
        if runner(launch(user) + [TRUE], b"", 60)[0] != 0:
            bad.append(f"arm {arm} ({user}), step (a): `{shlex.join(launch(user) + [TRUE])}` failed: the "
                       f"{MODE['launcher']} launcher cannot run a command as {user}")
            say(f"api-key pre-flight arm {arm} ({user}): (a) {MODE['launcher']} launcher FAIL")
            continue
        kf = arm_json(runner, user, {"verb": "check"}, 300).get("api_key_helper") == FILE_HELPER % user
        if kf:                                  # the key-file form, by lstat + meta.json (never the key)
            r = arm_json(runner, user, {"verb": "key_meta"}, 60)
            f, m = r.get("key_file") or {}, r.get("meta") or {}
            rc = 0 if (f.get("present"), f.get("regular"), f.get("mode"), f.get("owner_ok"), f.get("nonempty")) == (
                True, True, "0600", True, True) else 1
            k = {n: (one_line(m[n].strip()) or None) if isinstance(m.get(n), str) else None
                 for n in ("key_name", "workspace")}
        else:
            rc, o, _ = sudo_step(runner, keychain_argv(user), b"", 60, f"the keychain attribute read as {user}")
            k = key_attrs(o) if rc == 0 else {v: None for v in KEY_ATTRS.values()}
        keys[arm] = dict(user=user, **k)
        missing = [n for n, v in k.items() if v is None]
        say(f"api-key pre-flight arm {arm} ({user}): (a) {MODE['launcher']} launcher pass; (b) key source: "
            + (f"file {KEY_FILE % user}: " if kf else f"keychain item {KEY_SERVICE % user}: ")
            + ("FAIL" if rc != 0 or missing else f"key name {k['key_name']!r}, workspace {k['workspace']!r}"))
        if kf and rc != 0:
            bad.append(f"arm {arm} ({user}), step (b): the key file {KEY_FILE % user} is not a non-empty regular 0600 "
                       f"file owned by {user} (lstat {f}; FOUNDER-STEPS-api-keys.md)")
        elif kf and missing:
            bad.append(f"arm {arm} ({user}), step (b): {KEY_META % user} has no " + " and no ".join(missing)
                       + " (a regular JSON object of <= 4 KiB; each a one-line string of <= 128 chars; "
                       "FOUNDER-STEPS-api-keys.md)")
        elif rc != 0:
            bad.append(f"arm {arm} ({user}), step (b): no keychain item {KEY_SERVICE % user} readable as {user} "
                       f"(security exit {rc}; FOUNDER-STEPS-api-keys.md)")
        elif missing:
            bad.append(f"arm {arm} ({user}), step (b): the keychain item {KEY_SERVICE % user} has no "
                       + " and no ".join({"key_name": "label (-l, the Console key name)",
                                          "workspace": "comment (-j, the workspace)"}[n] for n in missing))
    if len(keys) == 2 and not bad:
        a, b = keys["A"], keys["B"]
        for n, what in (("key_name", "key name"), ("workspace", "workspace")):
            if a[n].casefold() == b[n].casefold():
                bad.append(f"both arms show the same {what} ({a[n]!r}): each arm needs its own key in its own "
                           "workspace, or the Console cannot split the cost")
    return bad, keys


def proxy_env_preflight(a, runner, say):
    """§1l.6a, $0, before task 1: arm B's proxy LaunchAgent env by key NAME (aob-arm proxy_env). -> (failures, record).
    The two EXACT keys' values are compared inside the arm against the run's declaration; only a bool comes back."""
    user = ARMS[1][1]
    declared = {k: getattr(a, attr, None) for k, attr in PROXY_EXACT.items()}
    got = arm_json(runner, user, {"verb": "proxy_env", "expect": declared}, 60).get("proxy_env")
    got = got if isinstance(got, dict) else {}
    keys = [one_line(k) for k in got.get("keys") or [] if isinstance(k, str)]
    equals = got.get("equals") if isinstance(got.get("equals"), dict) else {}
    fl = got.get("floor") if isinstance(got.get("floor"), dict) else {}
    run_ = got.get("running") if isinstance(got.get("running"), dict) else {}
    stamp = lambda v: v if isinstance(v, str) and ISO_Z.fullmatch(v) else None          # noqa: E731
    rec = {"plist": one_line(got.get("plist")), "keys": keys, "declared": {k: v is not None for k, v in declared.items()},
           "equals": {k: equals.get(k) if isinstance(equals.get(k), bool) else None for k in PROXY_EXACT},
           # a floor key the arm reports no bool for counts as non-empty (fail closed)
           "floor": {k: fl.get(k) if isinstance(fl.get(k), bool) else True
                     for k in keys if fnmatch.fnmatchcase(k, PROXY_FLOOR)},
           "running": {"state": one_line(run_.get("state")), "started_utc": stamp(run_.get("started_utc")),
                       "plist_mtime_utc": stamp(run_.get("plist_mtime_utc")),
                       "started_after_plist": run_.get("started_after_plist")
                       if isinstance(run_.get("started_after_plist"), bool) else None}}
    bad = []
    if rec["plist"] != "ok":
        bad.append(f"arm B ({user}): the proxy LaunchAgent {PROXY_LABEL}.plist is {rec['plist']}: its env cannot be "
                   "checked")
    floor = [k for k, nonempty in rec["floor"].items() if nonempty]
    if floor:
        bad.append(f"arm B ({user}): the proxy service env sets {', '.join(floor)} ({PROXY_FLOOR}) to a non-empty "
                   "value: a routing floor changes arm B's treatment; empty it (empty = off) and restart the service")
    for k, attr in PROXY_EXACT.items():
        flag, present, eq = "--" + attr.replace("_", "-"), k in keys, rec["equals"][k]
        if declared[k] is None and present:
            bad.append(f"arm B ({user}): the proxy service env has {k}, and the run declares none ({flag} not given): "
                       "it must be ABSENT")
        elif declared[k] is not None and not present:
            bad.append(f"arm B ({user}): {flag} is declared but the proxy service env has no {k}")
        elif declared[k] is not None and eq is not True:
            bad.append(f"arm B ({user}): the proxy service env's {k} is not the value {flag} declares")
    r = rec["running"]
    if rec["plist"] == "ok" and r["state"] == "not running":
        bad.append(f"arm B ({user}): arm B proxy not running (nothing listens on 127.0.0.1:{PROXY_PORT})")
    elif rec["plist"] == "ok" and r["state"] != "ok":
        bad.append(f"arm B ({user}): the :{PROXY_PORT} listener's start time is {r['state']}: disk = running unchecked")
    elif rec["plist"] == "ok" and r["started_after_plist"] is not True:
        bad.append(f"arm B ({user}): {PROXY_RESTART}: the :{PROXY_PORT} proxy started {r['started_utc']}, the plist "
                   f"changed {r['plist_mtime_utc']}")
    say(f"arm-B proxy env pre-flight ({user}, {PROXY_LABEL}): plist {rec['plist']}; key names: "
        + (", ".join(keys) or "none") + "; " + "; ".join(
            f"{k} " + ("absent" if k not in keys else "equals the declared value" if rec["equals"][k] else
                       "present, NOT as declared") for k in PROXY_EXACT)
        + "".join(f"; {k} " + ("non-empty" if v else "empty (off)") for k, v in rec["floor"].items())
        + f"; :{PROXY_PORT} proxy {r['state']}, started {r['started_utc']}, plist changed {r['plist_mtime_utc']}"
        + ("; FAIL" if bad else "; pass"))
    return bad, rec


def upstream_creds_preflight(runner, say, subscription=False):
    """§1l.6c, $0, before task 1: arm B's proxy has EXACTLY ONE upstream credential, the arm's own API key (its
    apiKeyHelper, forwarded by the proxy; §1l.2 checked it), and holds none itself: no stored provider key, no pooled
    API-key profile, no subscription/OAuth session. -> (failures, record): COUNTS and states only.
    §1m (subscription=True, Run 4 on subscriptions): ONE subscription account and no pool rotation. The arm's own
    Claude Code login is forwarded; the proxy may hold AT MOST ONE subscription/OAuth session (native_sessions.db),
    and NO stored provider API key and NO pooled credential profile."""
    user = ARMS[1][1]
    got = arm_json(runner, user, {"verb": "upstream_creds"}, 60).get("upstream_creds")
    got = got if isinstance(got, dict) else {}
    num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None      # noqa: E731
    part = lambda k: got.get(k) if isinstance(got.get(k), dict) else {}                         # noqa: E731
    kj, pool, oauth = part("keys_json"), part("pool"), part("oauth")
    stored = [num(got.get("api_key_env")), num(kj.get("count"))]
    rec = {"plist": one_line(got.get("plist")), "hero_home": one_line(got.get("hero_home")),
           "relocated": [one_line(k) for k in got.get("relocated") or [] if isinstance(k, str)],
           "api_key_source": ("none: the arm's own Claude Code subscription login is forwarded" if subscription
                              else "the arm's apiKeyHelper key, forwarded by the proxy"),
           "api_key_stored": {"env": stored[0], "keys_json": stored[1]},
           "api_key": None if None in stored else (0 if subscription else 1) + sum(stored),
           "mode": "subscription" if subscription else "api-key",
           "oauth": num(oauth.get("count")), "pool": num(pool.get("count")),
           "states": {"keys_json": one_line(kj.get("state")), "pool": one_line(pool.get("state")),
                      "oauth": one_line(oauth.get("state"))}}
    bad, who = [], f"arm B ({user})"
    if rec["plist"] != "ok":
        bad.append(f"{who}: the proxy LaunchAgent is {rec['plist']}: its upstream credentials cannot be counted")
    elif rec["hero_home"] not in ("default", "in home"):
        bad.append(f"{who}: the proxy's HERO_HOME is {rec['hero_home']}: its credential stores cannot be counted")
    else:
        if rec["relocated"]:
            bad.append(f"{who}: the proxy service env sets {', '.join(rec['relocated'])}: a credential store is "
                       "relocated, so it cannot be counted; remove the override")
        unread = [f"{k} {v}" for k, v in rec["states"].items() if v not in CRED_OK_STATES]
        if unread:
            bad.append(f"{who}: the proxy's credential store(s) cannot be counted: {', '.join(unread)}")
        want_key = 0 if subscription else 1
        if rec["api_key"] is not None and rec["api_key"] != want_key:
            bad.append(f"{who}: the proxy has {rec['api_key']} upstream API keys, not exactly {want_key} "
                       + ("(a subscription run uses no API key)" if subscription else "(the arm's own apiKeyHelper key)")
                       + f": {stored[0]} provider key(s) in its service env, {stored[1]} in HERO_HOME/keys.json; "
                       "remove them")
        max_oauth = 1 if subscription else 0
        if rec["oauth"] is None and subscription:
            bad.append(f"{who}: the proxy's subscription/OAuth session count is unreadable: one account per arm "
                       "cannot be proven")
        elif rec["oauth"] and rec["oauth"] > max_oauth:
            bad.append(f"{who}: the proxy holds {rec['oauth']} subscription/OAuth session(s) (native_sessions.db), "
                       f"more than {max_oauth}: pool switching across subscriptions breaks the cache; remove "
                       "them (`hero subscriptions remove`)")
        if rec["pool"]:
            bad.append(f"{who}: the proxy holds {rec['pool']} pooled credential profile(s) (credential_profiles.db); "
                       "remove them")
    say(f"arm-B upstream credential pre-flight ({user}, {rec['mode']}): api_key {rec['api_key']} (required "
        f"{0 if subscription else 1}; stored: env "
        f"{stored[0]}, keys.json {stored[1]}), oauth {rec['oauth']}, pool {rec['pool']}; stores "
        + ", ".join(f"{k} {v}" for k, v in rec["states"].items()) + ("; FAIL" if bad else "; pass"))
    return bad, rec


def served_creds_check(runner, say, record, subscription=False):
    """§1l.6d, after the last task: arm B's served-credential tokens over the run window. -> (None or the INVALID
    reason, the record). Not measured is recorded, never a pass and never INVALID."""
    user = ARMS[1][1]
    try:
        got = arm_json(runner, user, {"verb": "served_creds", "start": record["window_utc_start"],
                                      "end": record["window_utc_end"]}, 600).get("served_creds")
    except Refused as e:
        got = {"state": f"the step failed ({one_line(str(e))[:200]})"}
    got = got if isinstance(got, dict) else {}
    raw = got.get("tokens") if isinstance(got.get("tokens"), list) else []
    tokens = [t for t in raw if isinstance(t, str) and SERVED_TOKEN.fullmatch(t)]
    state = one_line(got.get("state")) if len(tokens) == len(raw) else "malformed tokens"
    if state == "ok" and IDENTITY_FREE_TOKEN in tokens:       # read P1-3: no mode and no ids = no identity at all
        state = (f"identity-free: {tokens.count(IDENTITY_FREE_TOKEN)} dispatched row(s) carry no credential_mode, "
                 "profile or session id, so one account cannot be proven")
    measured = state == "ok" and bool(tokens)
    rec = {"state": state, "calls": len(tokens), "distinct": len(set(tokens)) if measured else None,
           "tokens": tokens if measured else [], "measured": measured,
           "modes": [one_line(m) for m in got.get("modes") or [] if isinstance(m, str)],
           "note": None if measured else "not measured: " + ("no dispatched call in the run window" if state == "ok"
                                                             else f"the meter journal is {state}")}
    why = None
    if subscription and state.split(":")[0] in ("ok", "identity-free") and tokens:
        # Run 4 addendum 2: the stated bound, never a measurement (see FORWARDED_LOGIN_TOKEN)
        other = sorted(set(t for t in tokens if t != FORWARDED_LOGIN_TOKEN))
        rec.update(measured=False, distinct=None, bound=None, account=None,
                   basis="Run 4 addendum 2: a stated bound for subscription mode, not a measurement")
        if other:
            why = (f"subscription served-credential rule: {len(other)} dispatched row token(s) are not the forwarded "
                   "login (a pool/profile id, a second mode, or no mode): INVALID")
            rec["note"] = why
        else:
            rec.update(bound="one", account="not identified (forwarded login)", note=ACCOUNT_BOUND_LABEL)
    elif rec["distinct"] is not None and rec["distinct"] > 1:
        why = (f"credential-rotated: arm B was served by {rec['distinct']} distinct credentials over the run "
               f"({', '.join(sorted(set(tokens)))}; opaque tokens)")
    say(f"arm-B served credentials ({user}): " + (f"{rec['calls']} dispatched call(s), {rec['distinct']} distinct "
        f"({', '.join(sorted(set(tokens)))}), modes {', '.join(rec['modes']) or 'none'}" if measured else rec["note"])
        + ("; INVALID" if why else ""))
    return why, rec


def mcp_parity(rows, expect):
    """§1l.6b: the first task's two rows -> (None or the INVALID reason, the record). --expect-mcp none: each arm's
    init-event mcp_servers exactly []; any: the two equal. No init event / no field = unverified = a failure."""
    got = {r["arm"]: r.get("mcp_servers") for r in rows}
    rec = {"task": rows[0].get("task_id") if rows else None, "expect": expect, **{arm: got.get(arm) for arm, _ in ARMS}}
    unverified = [arm for arm, _ in ARMS if not isinstance(got.get(arm), list)]
    names = lambda arm: ", ".join(x["name"] for x in got[arm]) or "none"        # noqa: E731
    if unverified:
        why = "MCP parity unverified on the first task (" + "; ".join(
            f"arm {arm}'s init event " + ("was not seen" if got.get(arm) is None else "did not report mcp_servers")
            for arm in unverified) + ")"
    elif expect == "none" and any(got[arm] for arm, _ in ARMS):
        why = ("MCP servers present on the first task while --expect-mcp none ("
               + "; ".join(f"arm {arm}: {names(arm)}" for arm, _ in ARMS if got[arm]) + ")")
    elif got["A"] != got["B"]:
        why = f"the arms' init-event mcp_servers differ on the first task (A: {names('A')}; B: {names('B')})"
    else:
        why = None
    return why, dict(rec, ok=why is None, reason=why)


def utc_now():
    """The run window's clock (§1l.3): ISO-8601 UTC, Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def arm_call(runner, user, payload, timeout):
    """One arm step through the runner, after CMD's check (before EVERY use) and the ticket's."""
    ensure_cmd()
    return sudo_step(runner, arm_argv(user), json.dumps(payload).encode(), timeout,
                     f"the {payload['verb']} step as {user}")


def arm_json(runner, user, payload, timeout):
    rc, o, e = arm_call(runner, user, payload, timeout)
    try:
        out = json.loads(o.strip().rsplit(b"\n", 1)[-1])          # the command's JSON is its last line
        if rc != 0 or not isinstance(out, dict) or out.get("user") != user:
            raise ValueError
    except ValueError:
        raise Refused(f"{user}: the {payload['verb']} step failed (rc {rc}): "
                      f"{one_line(e.decode('utf-8', 'replace').strip()[-300:]) or 'no output'}")
    return out


def preflight(runner, user, subscription=False, api_key=False):
    """$0, by name, mode and digest only. -> (list of failures, the arm's rc snapshot). --subscription: the settings
    file is not checked as a key file (the arm's login is its own; §1f). api_key (§1l.2a): its apiKeyHelper must be
    exactly HELPER or FILE_HELPER for this arm."""
    c = arm_json(runner, user, {"verb": "check"}, 300)
    bad = []
    if c.get("isolated") != 1 or c.get("no_site") != 1:
        bad.append(f"{user}: the command did not run isolated + no site")
    s = c.get("settings") or {}
    if not subscription and not (s.get("regular") is True and s.get("mode") == "0600" and s.get("owner_ok") is True
            and isinstance(s.get("size"), int) and s["size"] > 0):
        bad.append(f"{user}: ~/.claude's settings file is not a non-empty regular 0600 file owned by {user}")
    h = c.get("api_key_helper")
    if subscription and not api_key and h is not None:     # §1m read P1-3: a subscription arm uses its own login
        bad.append(f"{user}: the settings file sets an apiKeyHelper ({one_line(h)}) on a SUBSCRIPTION run: the arm "
                   "would bill an API key, not its subscription login; remove it for Run 4")
    if api_key and h not in (HELPER % user, FILE_HELPER % user):
        bad.append(f"{user}: the settings file's apiKeyHelper must be exactly `{FILE_HELPER % user}` (the key file) "
                   "or the keychain form; it is "
                   + ("unset (the arm would use its subscription login)" if h is None else one_line(h))
                   + f", not exactly `{HELPER % user}` (FOUNDER-STEPS-api-keys.md)")
    v = str(c.get("version") or "").split()
    if v[:1] != [CC_VERSION]:
        bad.append(f"{user}: `claude --version` is {' '.join(v) or 'missing'}, not exactly {CC_VERSION}")
    helptext = str(c.get("help") or "")
    missing = [f for f in FLAGS if not re.search(r"(?<![\w-])" + re.escape(f) + r"(?![\w-])", helptext)]
    bad += [f"{user}: `claude --help` does not list {f} (a boolean flag: no model-free probe can show it)"
            for f in missing if f not in VALUE_FLAGS]
    hidden = [f for f in missing if f in VALUE_FLAGS]
    if hidden:                                   # §1h: as the arm, through the same launcher and env -i as the check
        got = arm_json(runner, user, {"verb": "probe", "flags": hidden}, 60 + PROBE_S * len(hidden)).get("probe")
        got = got if isinstance(got, dict) else {}
        for f in hidden:
            r = got.get(f) if isinstance(got.get(f), dict) else {}
            out = r.get("out") if isinstance(r.get("out"), str) else ""
            if not (r.get("rc") not in (0, None) and re.fullmatch(PROBE_OK % re.escape(f), out)):
                bad.append(f"{user}: `claude --help` does not list {f}, and its parse probe `claude -p {f}` did not "
                           f"say the option's argument is missing (rc {one_line(r.get('rc'))}: "
                           f"{one_line(out[:200]) or 'no output'})")
    if c.get("pytest") != [PYTEST_VERSION]:
        bad.append(f"{user}: pytest under the arm's PYTEST_DIR is {c.get('pytest') or 'missing'}, not exactly "
                   f"[{PYTEST_VERSION}] (FOUNDER-STEPS §2)")
    snap = c.get("snap")
    if not isinstance(snap, dict) or sorted(snap) != sorted(PROTECTED):
        bad.append(f"{user}: no rc snapshot")
    elif snap[MCP] not in NO_MCP:
        bad.append(f"{user}: ~/.claude.json has an MCP server entry ({one_line(snap[MCP])}); the kit installs none")
    url = c.get("base_url")
    if user == "yesaos" and not (isinstance(url, str) and LOOPBACK.fullmatch(url)):
        bad.append(f"{user}: the settings file's ANTHROPIC_BASE_URL is {one_line(url)}, not Agent OS's loopback proxy")
    if user == "noaos" and url is not None:
        bad.append(f"{user}: the settings file sets ANTHROPIC_BASE_URL ({one_line(url)}); arm A has no proxy")
    return bad, snap, (url if user == "yesaos" else SG.G.LIVE_UPSTREAM)


def run_argv(instr, model):
    """The frozen argv every arm runs (arm_task) and the pre-flight checks: the same in both arms, started on model."""
    return SG.frozen_argv(instr, MAX_TURNS, model)


def start_model_problems(model=STARTING_MODEL):
    """AMENDMENTS 4, 5: BOTH arms' frozen argv START on the run's --starting-model (`--model`), and arm B carries no pin:
    no model-lock or pin header in the frozen argv or env, so Route's moves are part of the treatment. -> the failures."""
    bad = []
    for arm, _ in ARMS:
        argv = run_argv("<instruction.md>", model)
        got = argv[argv.index("--model") + 1] if "--model" in argv else None
        if got != model:
            bad.append(f"arm {arm}: the frozen argv starts on --model {got!r}, not the run's --starting-model {model}")
        for where, text in (("argv", " ".join(argv)), ("env", json.dumps(ENV))):
            if re.search(r"x-hero-pin|model_locked|HERO_PIN|MODEL_LOCK", text, re.I):
                bad.append(f"arm {arm}: the frozen {where} pins a model: arm B runs as shipped, with no pin "
                           "(AMENDMENT 4)")
    return list(dict.fromkeys(bad))


def start_row(rates, model):
    """§1j: -> ((in, 5m write, 1h write, cache hit, out) Decimals $/MTok, "card" | "public-page"), or (None, None) if
    neither the pinned card nor PUBLIC rates it. An estimate only: it prices the list-rate cost, it caps nothing."""
    r = rates.get(model)
    if isinstance(r, dict) and all(isinstance(r.get(k), (int, float)) for k in CARD_KEYS):
        return tuple(D(str(r[k])) for k in CARD_KEYS), "card"
    fable = [x for m, x in rates.items() if m.startswith("claude-fable-") and isinstance(x, dict)
             and all(isinstance(x.get(k), (int, float)) for k in CARD_KEYS) and x["in_per_mtok"] > 0]
    if model not in PUBLIC or not fable:
        return None, None
    i, o = (D(v) for v in PUBLIC[model])
    ratio = {k: max(D(str(x[k])) / D(str(x["in_per_mtok"])) for x in fable) for k in CARD_KEYS[1:4]}
    return (i, *(i * ratio[k] for k in CARD_KEYS[1:4]), o), "public-page"


def run_setting(model, rates):
    """§1j: the run's --starting-model -> {model, allowed (per arm), quotes, row, price_source}. Refuses ($0, before task
    1) a start with no price (start_row) or outside arm B's set (the route registry's claude-* ids): arm A's set is
    {the start, SMALL_FAST}, derived here, never a constant."""
    row_, src = start_row(rates, model)
    if row_ is None:
        raise Refused(f"--starting-model {one_line(model)} has no price: no row on the pinned card "
                      f"({price.RATES_SHA[:8]}) and no public list rate in the kit")
    if model not in ALLOWED["B"]:
        raise Refused(f"--starting-model {one_line(model)} is not a model of arm B's set "
                      f"({', '.join(sorted(ALLOWED['B']))})")
    return {"model": model, "allowed": {"A": frozenset({model, budget.SMALL_FAST}), "B": ALLOWED["B"]},
            "quotes": dict(QUOTES, **{model: row_}), "row": [str(x) for x in row_], "price_source": src}


def snap_changes(runner, start):
    """Re-snap BOTH arms; -> the named changes since the start snapshot."""
    bad = []
    for _, user in ARMS:
        now = arm_json(runner, user, {"verb": "snap"}, 120).get("snap") or {}
        bad += [f"arm {user}: ~/{n} changed since the start snapshot ({start[user].get(n)} -> {now.get(n)})"
                for n in PROTECTED if now.get(n) != start[user].get(n)]
    return bad


def load_card(path):
    """The pinned card, and the alias table pinned with it: either changed alone refuses."""
    rates = price.load(path)
    if hashlib.sha256((price.RATES_SHA + json.dumps(ALIAS, sort_keys=True)).encode()).hexdigest() != ALIAS_PIN:
        raise SystemExit("refused: the dated-id alias table is not the one pinned with the card")
    return rates


def canonical(model):
    return ALIAS.get(model, model)


def outside(models, arm, allowed=None):
    """-> the served ids outside the arm's allowed set (by their canonical id), a dated id not in ALIAS named so.
    allowed: the run's sets (run_setting; default ALLOWED, the metered smoke's)."""
    ok = (allowed or ALLOWED)[arm]
    return [m + (" (a dated id not in the pinned alias table)" if DATED.search(m) and m not in ALIAS else "")
            for m in sorted(models) if canonical(m) not in ok or (DATED.search(m) and m not in ALIAS)]


def row(rates, model):
    """-> (1h cache-write rate, output rate) $/MTok for a served or reserved id: the docs' quoted row (DOCS; Haiku 5.5
    at its over-100k row), else the pinned card's; None if neither rates it. A [1m] id at its standard row: on 4.6+ the
    1M window bills at standard rates (the docs)."""
    m = canonical(model.replace("[1m]", ""))
    if m in DOCS:
        d = DOCS[m + " >100k" if m == HAIKU55 else m]
        return D(d[2]), D(d[4])
    r = rates.get(m)
    return None if r is None else (D(str(r["cache_creation_1h_per_mtok"])), D(str(r["out_per_mtok"])))


def request_cost(rates, model, inp, out):
    """One request's bound: every input-side token at the 1h cache-write rate (no input class is dearer; the reserve's
    own basis), the output at the output rate, at row(). None if the model has no rate."""
    r = row(rates, model)
    return None if r is None else (D(inp) * r[0] + D(out) * r[1]) / budget.M


def billed(status, body):
    """One response's billed usage -> {id, model, input (input + cache write + cache read), output}; None for a vendor
    error response (HTTP status not 200, an error body: not billed); ValueError naming why it is unknown (missing,
    malformed, or an interrupted stream: no message_stop, an error event, the upstream connection lost)."""
    if status is None:
        raise ValueError("the upstream stream was interrupted")
    if status != 200:
        try:
            e = json.loads(body)
        except (ValueError, RecursionError):
            e = None
        if isinstance(e, dict) and e.get("type") == "error":
            return None
        raise ValueError(f"HTTP {status} without a vendor error body")
    start, delta, stop = None, None, False
    for line in body.split(b"\n"):
        if not line.startswith(b"data:"):
            continue
        try:
            d = json.loads(line[5:])
        except (ValueError, RecursionError):
            raise ValueError("a malformed stream event")
        t = d.get("type") if isinstance(d, dict) else None
        if t == "message_start":
            start = d.get("message")
        elif t == "message_delta":
            delta = d.get("usage")
        elif t == "message_stop":
            stop = True
        elif t == "error":
            raise ValueError("an error event inside the stream (interrupted)")
    if not isinstance(start, dict) or not isinstance(start.get("usage"), dict) or not isinstance(delta, dict):
        raise ValueError("no usage on message_start or message_delta (missing)")
    if not stop:
        raise ValueError("no message_stop: the stream was interrupted")

    def n(u, k, need):
        v = u.get(k)
        if v is None and not need:
            return 0
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"usage {k} is {v!r} (malformed)")
        return v
    u = start["usage"]
    inp = sum(max(n(u, k, k == "input_tokens"), n(delta, k, False))
              for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    i, m = start.get("id"), start.get("model")
    if not isinstance(i, str) or not isinstance(m, str):
        raise ValueError("no message id or model on message_start (malformed)")
    return {"id": i, "model": m, "input": inp, "output": max(n(delta, "output_tokens", True),
                                                             n(u, "output_tokens", False)),
            "speed": delta.get("speed", u.get("speed")), "geo": delta.get("inference_geo", u.get("inference_geo"))}


class SmokeGate(SG.G.Gate):
    """The operator-side request gate (v1.4), one per arm run: claude's ANTHROPIC_BASE_URL (--settings),
    loopback, in THIS process, outside the arm. It reuses spend/gate.py's Gate (server lifecycle, the vendor count
    call with the request's own headers, the log, HOP) and, like it, never logs, prints or stores a header value.
    ONE request in flight: the next is not released until this one's billed usage is validated. Before a request:
    stopped -> refused; a [1m] id or the context-1m beta (the 1m-window exclusion), any `speed` or the fast-mode beta, an inference_geo
    other than "global", a model outside the arm's allowed set, any inference_geo to a pre-4.6 model -> refused unsent;
    no vendor count -> refused unsent and stopped; a count above PRESEND, or a Haiku 5.5 count above 100,000 ->
    refused unsent. What leaves is outgoing(): inference_geo "global" on 4.6+, none on pre-4.6, never speed. After it
    (billed()): unknown usage -> stopped, the reserve kept as unresolved liability; a served model outside the set,
    usage.speed not "standard" (missing included), usage.inference_geo not "global" (missing included, except on a
    pre-4.6 model), a [1m] id or billed input > 200k, a Haiku 5.5 row over 100,000 input, or no rate -> stopped,
    counted at request_cost. Every stop makes the smoke INVALID. (spend/gate.py itself is box-pinned to the
    pin/small-fast shape and forwards concurrently; it is extended here, not edited.)"""

    def __init__(self, arm, log_path, upstream, rates):
        super().__init__(log_path, upstream=upstream)
        self.arm, self.rates, self.flight = arm, rates, threading.Lock()
        self.ids, self.rows, self.refused, self.liability = set(), [], 0, False

    def known(self):
        """The validated rows' cost (None for a row with no rate)."""
        return sum((r["cost"] or D(0) for r in self.rows), D(0))

    def _halt(self, why, liability=False):
        with self.lock:
            self.stopped = self.stopped or why
            self.liability = self.liability or liability

    def decide(self, req, headers, headers_lc):
        if self.stopped:
            return False, f"after stop ({self.stopped})", None
        model, beta = req.get("model"), headers_lc.get("anthropic-beta", "")
        if not isinstance(model, str) or "[1m]" in model or "context-1m" in beta:
            return False, f"1m-window excluded pre-send: model {model!r} (arm {self.arm})", None
        if "speed" in req or "fast-mode" in beta:
            return False, f"fast-mode excluded pre-send: speed {req.get('speed')!r} (arm {self.arm})", None
        if "inference_geo" in req and req["inference_geo"] != GEO:
            return False, f"geo excluded pre-send: inference_geo {req['inference_geo']!r} (arm {self.arm})", None
        if outside([model], self.arm):
            return False, f"out-of-set excluded pre-send: model {model!r} (arm {self.arm})", None
        if canonical(model) in PRE_46 and "inference_geo" in req:
            return False, f"geo excluded pre-send: inference_geo to the pre-4.6 model {model!r} (a 400)", None
        n = self._count(req, headers)
        if n is None:
            self._halt("unverifiable: the vendor's count was not available; refused unsent")
            return False, "unverifiable: no count", None
        if n > PRESEND:
            return False, f"smoke-180k: the request counts {n} tokens > {PRESEND}; refused unsent", n
        if canonical(model) == HAIKU55 and n > HAIKU55_OVER:
            return False, f"haiku-5-5-over-100k excluded pre-send: the request counts {n} tokens > {HAIKU55_OVER}", n
        self.forwarded += 1
        return True, None, n

    @staticmethod
    def outgoing(req):
        """The request as it leaves: inference_geo "global" set on a 4.6+ model, none on a pre-4.6 one, never `speed`
        (decide() refused any other). Asserted here, on the bytes sent."""
        out = dict(req)
        if canonical(out["model"]) not in PRE_46:
            out["inference_geo"] = GEO
        if "speed" in out or out.get("inference_geo", GEO) != GEO or (
                canonical(out["model"]) in PRE_46 and "inference_geo" in out):
            raise ValueError("the outgoing request violates the global-inference requirement")
        return json.dumps(out).encode()

    def account(self, status, body):
        """After a forwarded request: its billed usage validated, or the gate stopped."""
        try:
            row = billed(status, body)
        except ValueError as e:
            return self._halt(f"usage unknown ({e}); the reserve stays charged as unresolved liability", True)
        if row is None:
            return None
        row["cost"] = request_cost(self.rates, row["model"], row["input"], row["output"])
        if row["geo"] == "us" and row["cost"] is not None:
            row["cost"] *= US_GEO
        self.rows.append(row)
        self.ids.add(row["id"])
        m, pre46 = row["model"], canonical(row["model"].replace("[1m]", "")) in PRE_46
        if outside([m.replace("[1m]", "")], self.arm):
            self._halt(f"served-outside-reserve: {', '.join(outside([m.replace('[1m]', '')], self.arm))}")
        elif row["speed"] != SPEED:
            self._halt(f"served-speed: {m} usage.speed is {row['speed']!r}, not {SPEED!r} (the fast-mode "
                       "multiplier is not quoted; the reserve stays charged)", True)
        elif row["geo"] != GEO and not (pre46 and row["geo"] is None):
            self._halt(f"served-geo: {m} usage.inference_geo is {row['geo']!r}, not {GEO!r}"
                       + ("" if row["geo"] == "us" else " (the reserve stays charged)"), row["geo"] != "us")
        elif "[1m]" in m or row["input"] > budget.WINDOW:
            self._halt(f"served-1m-window: {m} billed {row['input']} input tokens (the 200k window pin did not "
                       "hold; at the standard rate, not a premium)")
        elif canonical(m) == HAIKU55 and row["input"] > HAIKU55_OVER:
            self._halt(f"served-haiku-5-5-over-100k: {m} billed {row['input']} input tokens > {HAIKU55_OVER}")
        elif row["cost"] is None:
            self._halt(f"served model {m} has no rate on the pinned card", True)

    def _handler(self):
        gate, Base = self, super()._handler()

        class H(Base):
            def do_POST(self):
                path = urllib.parse.urlsplit(self.path).path
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                if path != "/v1/messages":
                    return self._other()
                headers = {k: v for k, v in self.headers.items() if k.lower() not in SG.G.HOP}
                lc = {k.lower(): v for k, v in headers.items()}
                try:
                    req = json.loads(raw)
                except (ValueError, RecursionError):
                    req = None
                req = req if isinstance(req, dict) else {}
                with gate.flight:
                    with gate.lock:
                        i = gate.index
                        gate.index += 1
                    ok, why, n = gate.decide(req, headers, lc)
                    rec = {"i": i, "model": req.get("model"), "count": n, "header_names": sorted(lc)}
                    if not ok:
                        gate.refused += 1
                        gate._log(dict(rec, decision="refused", why=why))
                        return self._refuse(400, "invalid_request_error", why)
                    sent = gate.outgoing(req)
                    gate._log(dict(rec, decision="forwarded", inference_geo=json.loads(sent).get("inference_geo")))
                    status, body = self._relay(sent, headers)
                    gate.account(status, body)
                    gate._log({"i": i, "decision": "served", "status": status, "stopped": gate.stopped,
                               "row": {k: str(v) for k, v in (gate.rows[-1] if gate.rows else {}).items()}})

            def _relay(self, raw, headers):
                """Stream the response back byte for byte; -> (status or None if interrupted, the whole body)."""
                body, sent, c = b"", False, gate._conn()
                try:
                    c.request("POST", "/v1/messages", raw, headers)
                    r = c.getresponse()
                    self.send_response(r.status)
                    for k, v in r.getheaders():
                        if k.lower() not in SG.G.HOP:
                            self.send_header(k, v)
                    self.send_header("connection", "close")
                    self.end_headers()
                    sent, ok = True, True
                    while True:
                        chunk = r.read1(65536)
                        if not chunk:
                            return (None if r.length else r.status), body     # short of its content-length: cut
                        body = (body + chunk)[:MAX_LINE]
                        if ok:
                            try:
                                self.wfile.write(chunk)
                                self.wfile.flush()
                            except (BrokenPipeError, ConnectionResetError):
                                ok = False
                except Exception:
                    if not sent:
                        self._refuse(502, "api_error", "the kit gate lost the upstream")
                    return None, body
                finally:
                    c.close()

        return H


GATE = SmokeGate                                 # the request gate each arm run gets (tests swap in a fake)


def per_request(rates, model):
    """-> (C, X): one request's ceiling at the 200k window, and its breach margin up to 1M (r3 §7), at row()."""
    w, o = row(rates, model)
    return (D(budget.WINDOW) * w + D(budget.MAX_OUT) * o) / budget.M, (D(1000000) - D(budget.WINDOW)) * w / budget.M


def reserve(rates, arm, n):
    c, x = per_request(rates, DEAREST[arm])
    return n * c + x


def typed_limits(a):
    """-> ({limit_a, limit_b, spent}: Decimal, problems): the operator's typed values, well-formed or named."""
    vals, bad = {}, []
    for name in ("limit_a", "limit_b", "spent"):
        v, flag = getattr(a, name), "--" + name.replace("_", "-")
        if v is None:
            bad.append(f"{flag} is missing")
        elif not LIMIT.match(v) or D(v) > 30:
            bad.append(f"{flag} {v!r} is not a dollar amount <= 30 with at most 2 decimals")
        else:
            vals[name] = D(v).quantize(D("0.01"))
    return vals, bad


def per_org(rates, n, vals):
    """Per-organization spend rule: each arm's reserve <= its org's limit, and L_A + L_B <= $30 - already spent."""
    bad = []
    for arm, user in ARMS:
        res, lim = reserve(rates, arm, n), vals[f"limit_{arm.lower()}"]
        if res > lim:
            bad.append(f"arm {arm}'s reserve ${res:.5f} > org {arm}'s typed Console limit ${lim}")
    s = vals["limit_a"] + vals["limit_b"]
    if s > BUDGET - vals["spent"]:
        bad.append(f"L_A + L_B = ${s} > ${BUDGET} - ${vals['spent']} already spent")
    return bad


def confirm_line(vals):
    return (f"I set Console spend limits of ${vals['limit_a']} in org A (noaos) and ${vals['limit_b']} in org B "
            f"(yesaos), ${vals['spent']} is already spent, and I accept up to ${BUDGET} for this smoke")


class Ledger:
    """One ledger for both keys: settled spend plus every outstanding reserve, against one budget."""

    def __init__(self, limit=BUDGET):
        self.limit, self.spent, self.out = D(limit), D(0), {}

    def admit(self, arm, res):
        need = self.spent + sum(self.out.values(), D(0)) + res
        if need > self.limit:
            raise budget.Stop(f"admission refused before arm {arm}: {self.spent} settled + "
                              f"{sum(self.out.values(), D(0))} outstanding + {res} reserve = {need} > {self.limit}", 0)
        self.out[arm] = res

    def close(self, arm, charged):
        self.out.pop(arm)
        self.spent += D(charged)


def parse_stream(raw):
    """Claude Code stream-json -> (the result events, the models named on assistant messages)."""
    results, models = [], []
    for line in raw.decode("utf-8", "replace").splitlines():
        try:
            ev = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "result":
            results.append(ev)
        elif ev.get("type") == "assistant" and isinstance(ev.get("message"), dict):
            m = ev["message"].get("model")
            if isinstance(m, str) and m not in models:
                models.append(m)
    return results, models


def message_id(line):
    try:
        ev = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if isinstance(ev, dict) and ev.get("type") == "assistant" and isinstance(ev.get("message"), dict):
        i = ev["message"].get("id")
        return i if isinstance(i, str) else None
    return None


def agent(spawn, runner, user, payload, clock, gate=None, wall_s=None, watch=None):
    """The run step, with the caps kept HERE (outside the arm): the wall-clock deadline and the distinct assistant
    message id count, and the stream's size caps; SIGTERM to sudo at any, SIGKILL after KILL_GRACE_S. The operator's
    sudo ticket is dropped (`sudo -k`) right after the run STARTS (its start line): nothing keeps it alive during the
    run, so the next step's ticket() asks for the password again. On ANY other way out (Ctrl-C, an error) the child
    gets SIGTERM, then SIGKILL, with the stop signals ignored meanwhile. A request gate stop kills the run the same way
    (seen within POLL_S). "Not started" is decided ONLY by the absence of CMD's start line (its first line, printed
    just before Claude Code's execve): NotStarted. v1.6: wall_s overrides WALL_S; watch(line) -> a stop reason or None
    is a cap too (§1f's 200k window). -> (the stream after the start line, the cap or None, wall s)."""
    wall_s = WALL_S if wall_s is None else wall_s
    ensure_cmd()
    ticket(runner, f"the run step as {user}")
    p = spawn(arm_argv(user), json.dumps(payload).encode())
    t0 = clock()
    deadline, begun = t0 + wall_s, (START % payload["rid"]).encode()
    out, ids, cap, ended = [], set(), None, False
    try:
        while True:
            now = clock()
            if now >= deadline:
                cap = f"the {wall_s} s wall-clock cap"
                break
            if gate is not None and gate.stopped:
                cap = f"the request gate's stop ({gate.stopped})"
                break
            try:
                line = p.readline(min(deadline - now, POLL_S))
            except Overflow as e:
                cap = str(e)
                break
            if line is None:
                continue
            if not line:
                break
            out.append(line)
            if out == [begun] and MODE["launcher"] == "sudo" and MODE["held"] is None:
                runner([SUDO, "-k"], b"", 30)                     # started: the ticket goes now, not at the end
            i = message_id(line)
            if i:
                ids.add(i)
                if len(ids) > MAX_TURNS:
                    cap = f"the {MAX_TURNS}-turn cap (assistant message {len(ids)})"
                    break
            if watch is not None and out[1:]:
                cap = watch(line)
                if cap:
                    break
        if cap:
            p.signal(signal.SIGTERM)
        rc = p.wait(KILL_GRACE_S if cap else 60)
        if rc is None:
            p.signal(signal.SIGKILL)
            p.wait(None)
        ended = True
    finally:
        if not ended:
            old = {s: signal.signal(s, signal.SIG_IGN) for s in STOP_SIGNALS}
            try:
                p.signal(signal.SIGTERM)
                if p.wait(KILL_GRACE_S) is None:
                    p.signal(signal.SIGKILL)
                    p.wait(KILL_GRACE_S)
            finally:
                for s, h in old.items():
                    signal.signal(s, h)
    if out[:1] != [begun]:
        lost = MODE["launcher"] == "sudo" and NEEDS_PASSWORD in p.err
        if lost and MODE["held"] is not None:
            MODE["held"].lost = True
            raise TicketLost(f"NOT RUN: the run step as {user}: sudo said `a password is required` (the run's sudo "
                             "ticket is gone), so Claude Code never started. The run stops here and does not ask again")
        why = " (sudo said `a password is required`: your sudo ticket expired as the run started)" if lost else ""
        raise NotStarted(f"NOT RUN: the run step as {user}: no start line, so Claude Code never started{why}. Nothing "
                         "after it runs or is billed")
    return b"".join(out[1:]), cap, round(clock() - t0)


def settle(results, res, rates, arm, models=()):
    """The run's cost from its own result, by budget.settle_run's rules, FAIL CLOSED: max(total_cost_usd, modelUsage at
    the pinned card). A model in modelUsage or on an assistant message outside the arm's ALLOWED set stops the smoke
    charged at max(its priced usage or the reserve, the reserve, the reported cost); an empty or missing modelUsage,
    an unpriced model, or anything missing, unreadable or ambiguous stops it with the reserve charged; a cost over the
    reserve stops it at that cost."""
    incomplete = "usage incomplete: no readable cost in the run's result; the reserve stays charged"
    try:
        if len(results) != 1:
            raise budget.Stop(f"usage incomplete: {len(results)} result events (want 1); the reserve stays charged", res)
        r = results[0]
        v, usage = r.get("total_cost_usd"), r.get("modelUsage")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not isinstance(usage, dict) or \
                not all(isinstance(u, dict) for u in usage.values()) or \
                any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for u in usage.values()
                    for k, n in u.items() if k in TOKENS):
            raise budget.Stop(incomplete, res)
        if not usage:
            raise budget.Stop("usage incomplete: the result has no modelUsage; the reserve stays charged", res)
        reported = D(str(v))
        if not reported.is_finite() or reported < 0:
            raise budget.Stop(incomplete, res)
        card = {m: rates[canonical(m)] for m in usage if canonical(m) in rates}      # a dated id at its bare rate
        off = outside(set(usage) | set(models), arm)
        if off:
            served = price.cost({m: usage[m] for m in usage if m in " ".join(off)}, card)
            raise Invalid(f"served model ≠ requested model: {', '.join(off)} is outside arm {arm}'s allowed set",
                          max(served or res, res, reported))
        priced = price.cost(usage, card)
        if priced is None or not priced.is_finite():
            raise budget.Stop("served model ≠ requested model: a served model has no rate on the pinned card", res)
        cost = max(reported, priced)
        if any(u.get("contextWindow") not in (None, budget.WINDOW) for u in usage.values()):
            raise Invalid("200k setting not honoured", cost)
        if cost > res:
            raise budget.Stop(f"the spend bound did not hold: run cost {cost} > reserve {res}", cost)
        return cost
    except budget.Stop:
        raise
    except Exception:
        raise budget.Stop(incomplete, res)


def load_task(task_dir, pack=None):
    """The kit's task pack layout (instruction.md, environment/, tests/{test_files,fail_to_pass.json,project_tops.json}).
    v1.6: with `pack`, the whole pack is first re-verified by convert.verify_pack: PACK.json's sha must be PACK_SHA,
    every file must match it, and the task must be one of its tasks; else Refused, by name."""
    t = Path(task_dir)
    if pack is not None:
        got, bad = convert.verify_pack(pack)
        if got != PACK_SHA:
            raise Refused(f"{pack}/PACK.json sha256 {got} is not the frozen {PACK_SHA}")
        if bad:
            raise Refused(f"{pack}: {len(bad)} file(s) do not match PACK.json: {', '.join(bad[:5])}")
        if t.name not in json.loads((Path(pack) / "PACK.json").read_bytes())["tasks"] or t.parent != Path(pack) / "tasks":
            raise Refused(f"{t} is not a task of the pack {pack}")
    tf = t / "tests" / "test_files"
    test_files = sorted(str(p.relative_to(tf)) for p in tf.rglob("*") if p.is_file())
    if not (t / "instruction.md").is_file() or not (t / "environment").is_dir() or not test_files:
        raise SystemExit(f"refused: {t} is not a kit task (instruction.md, environment/, tests/test_files/)")
    return {"dir": t, "id": t.name, "instr": (t / "instruction.md").read_text(), "test_files": test_files,
            "f2p": json.loads((t / "tests" / "fail_to_pass.json").read_text()),
            "tops": json.loads((t / "tests" / "project_tops.json").read_text())}


def b64(data):
    return base64.b64encode(data).decode()


def env_files(task):
    """environment/ as {relpath: [mode, base64]}: regular files only (a link refuses, named)."""
    env, files = task["dir"] / "environment", {}
    for p in sorted(env.rglob("*")):
        if p.is_symlink():
            raise Refused(f"{p} is a symlink; the workspace takes regular files only")
        if p.is_file():
            files[str(p.relative_to(env))] = [0o755 if p.stat().st_mode & 0o100 else 0o644, b64(p.read_bytes())]
    return files


def score(task, rc, junit_path, dec_ids):
    """The reference grader's scoring (kit/grade.py) on the JUnit the arm user produced."""
    cases, why = grade_child.read_junit(junit_path)
    if cases is None:
        return "GRADER ERROR", why
    shape = grade_child.shape(cases, rc, {"decoy_ids": dec_ids, "expected": None})
    if shape:
        return "INTEGRITY", "; ".join(shape)
    real = {i: o for i, o in cases if i not in dec_ids.values()}
    met = [real.get(grade.junit_id(i)) == "passed" for i in task["f2p"]]
    ok = all(met) and len(real) >= 1 and not any(o in ("failed", "error") for o in real.values())
    return ("PASS" if ok else "FAIL"), f"{sum(met)}/{len(met)} fail-to-pass met"


def grade_arm(runner, user, rid, task, out_dir, timeout=GRADE_S + 60):
    """Grading AS THE ARM USER: the hidden tests + two decoys go in on stdin; only the JUnit comes back."""
    dec, dec_ids = grade.decoys(task["dir"], task["test_files"], task["tops"])
    tf = task["dir"] / "tests" / "test_files"
    tests = {f: b64((tf / f).read_bytes()) for f in task["test_files"]}
    tests.update({rel: b64(data) for rel, data in dec})
    hidden_roots = {f.split("/")[0] for f in task["test_files"]}
    payload = {"verb": "grade", "rid": rid, "tests": tests, "test_rels": task["test_files"] + [r for r, _ in dec],
               "tops": [t for t in task["tops"] if t not in hidden_roots],
               "pytest_ini": b64((ROOT / "grader" / "kc" / "pytest.ini").read_bytes())}
    rc, o, _ = arm_call(runner, user, payload, timeout)
    first, _, rest = o.partition(b"\n")
    head = first.decode("utf-8", "replace").split()
    if rc != 0 or len(head) != 2 or head[0] != "AOB-RC" or not head[1].isdigit():
        return "GRADER ERROR", f"the grade step failed (rc {rc})"
    p = out_dir / f"junit-{user}.xml"
    p.write_bytes(rest)
    return score(task, int(head[1]), str(p), dec_ids)


def plan_text(task, n, rates, rid, org):
    lines = [f"Mac A/B smoke plan — task {task['id']}, run id {rid}",
             f"caps (kept by this process, outside the arm): --max-turns {MAX_TURNS} + a kill at the "
             f"{MAX_TURNS + 1}st distinct assistant message; wall-clock kill {WALL_S} s; grading {GRADE_S} s; "
             f"window {budget.WINDOW} (FROZEN_ENV pins)",
             f"budget {BUDGET} minus --spent; N_RUN_PUB {n}"]
    for arm, user in ARMS:
        c, x = per_request(rates, DEAREST[arm])
        lines.append(f"arm {arm} ({user}): reserve {n} x {c:.5f} + {x:.5f} = {reserve(rates, arm, n):.5f} "
                     f"(priced at {DEAREST[arm]})")
    lines.append(f"pair reserve: {sum((reserve(rates, a, n) for a, _ in ARMS), D(0)):.5f}")
    lines.append("per-org check: " + ("; ".join(org) if org else "ok"))
    lines.append(f"the fixed command: {CMD} (sha256 {CMD_SHA256}, re-checked before every use)")
    lines.append(f"pre-flight per arm: Claude Code exactly {CC_VERSION}; --help lists {' '.join(FLAGS)} (a hidden "
                 f"value flag: the §1h parse probe); pytest {PYTEST_VERSION}; nothing writable; the rc snapshot")
    lines.append("sudo asks for YOUR password (`sudo -v`); before every step it is re-validated (`sudo -v`, then "
                 "`sudo -n -v`), so sudo asks again only if its ticket expired or was dropped: it is dropped "
                 "(`sudo -k`) right after each arm run starts, so expect one more password prompt per arm. Every step "
                 "is, with its data as one JSON on stdin:")
    for _, user in ARMS:
        lines.append(f"  {shlex.join(arm_argv(user))}")
    lines.append("  steps: check A, check B, then per arm: snap, run, snap, grade")
    return "\n".join(lines)


def report_text(task, rid, n, rows, ledger, stop, vals, invalid=None):
    lines = HEAD + ([f"**INVALID:** {one_line(invalid)}. This smoke is not a result; cite it nowhere as one."]
                    if invalid else []) + ["", f"Task `{task['id']}`, run id `{rid}`, N_RUN_PUB {n}, budget ${ledger.limit} "
                        f"(${BUDGET} - ${vals['spent']} already spent); typed Console limits: org A "
                        f"${vals['limit_a']}, org B ${vals['limit_b']}. Data residency (step 1b), typed: "
                        f"\"{GEO_LINE}\".",
                    f"Settled spend (one ledger, both keys): ${ledger.spent}. Stopped: {one_line(stop) if stop else 'no'}.", "",
                    "| arm | user | turns | wall s | cost $ | grade | model(s) served |",
                    "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['arm']} | {r['user']} | {one_line(r.get('turns', '—'))} | {r.get('wall_s', '—')} | "
                     f"{r.get('cost', '—')} | {one_line(r.get('grade', 'not graded'))} | "
                     f"{', '.join(one_line(m) for m in r.get('models') or []) or '—'} |")
    lines += ["", "## Cross-check (the operator, at least 30 minutes after the run)",
              "1. In EACH org's Console, download the usage export for the run window, unfiltered, per API key.",
              "2. Org A's export must show usage only on A's dedicated key; org B's only on B's dedicated key.",
              "3. Each org's total must match that arm's cost above to within 2%.",
              "4. Usage on a key with no arm run above, or one arm's spend showing on the other's key beyond 2%, means "
              "cross-account use (SEC-04b): the smoke is contaminated; say so wherever it is cited."]
    return "\n".join(lines) + "\n"


def install_argv(installer):
    """The yesaos Agent OS install, exactly as specified: the kit's own installer as yesaos, the env
    reset to HOME, SHELL=/usr/bin/false and the fixed system PATH. The installer's new-terminal check probes a new terminal
    with "$SHELL" -l -i -c; with SHELL=/usr/bin/false that probe reads no startup file and reports NOT YET."""
    return [SUDO, "-n", "-u", "yesaos", ENV_BIN, "-i", f"HOME={HOME_ROOT}/yesaos", f"SHELL={SHELL_OFF}",
            f"PATH={ARM_PATH}", str(installer)]


def kit_problems(installer):
    """Before the install step: the installer is an absolute `install.sh`, walked like CMD (no link, the operator's or
    root's, not group- or other-writable) up to CMD_TOP, in a directory holding only it and one ekamyth-*.whl (the
    wheel the installer installs from beside itself), that wheel walked too. -> list of named problems."""
    bad = []
    if not installer.is_absolute() or installer.name != "install.sh":
        return [f"{installer} is not an absolute path to the kit's install.sh"]
    walk(installer, CMD_TOP, bad)
    try:
        rest = sorted(set(os.listdir(installer.parent)) - {installer.name})
    except OSError as e:
        return bad + [f"{installer.parent} cannot be listed ({e.strerror})"]
    if len(rest) != 1 or not KIT_WHEEL.match(rest[0]):
        bad.append(f"{installer.parent} must hold only install.sh and one ekamyth-*.whl, not: {', '.join(rest) or '—'}")
    else:
        walk(installer.parent / rest[0], str(installer.parent), bad)
    return bad


def install_aos(a, runner, say):
    """The operator's one-time Agent OS install into yesaos, by the kit's own installer ($0: no model call). Refused
    unless yesaos is fresh: every protected file absent or empty."""
    installer = Path(a.install_aos)
    try:
        ensure_cmd()                                  # the freshness snap is an arm step
        bad = kit_problems(installer)
        if bad:
            raise Refused("the installer failed its check: " + "; ".join(bad))
        digests = f"install.sh sha256 {sha256(installer)}"
    except (Refused, OSError) as e:
        say(f"REFUSED: {e}")
        return 2

    def body():
        try:
            say(f"Installing Agent OS into yesaos with {installer} ({digests}). sudo will now ask for YOUR macOS "
                "password (sudo's own prompt).")
            if runner([SUDO, "-v"], b"", None)[0] != 0:
                raise Refused("sudo -v failed: your password was not accepted")
            snap = arm_json(runner, "yesaos", {"verb": "snap"}, 120).get("snap") or {}
            dirty = [f"~/{n} ({snap.get(n, 'not reported')})" for n in PROTECTED
                     if snap.get(n) not in (NO_MCP if n == MCP else ("absent", "empty"))]
            if dirty:
                raise Refused("yesaos is not fresh: these must be absent or empty before the install: "
                              + ", ".join(dirty))
            bad = kit_problems(installer)
            if bad:
                raise Refused("the installer failed its check: " + "; ".join(bad))
            rc, o, e = sudo_step(runner, install_argv(installer), b"", 3600, "the install step as yesaos")
        except Refused as e:
            say(f"REFUSED: {e}")
            return 2
        say((o + e).decode("utf-8", "replace"))
        if rc != 0:
            say(f"REFUSED: the install step as yesaos failed (rc {rc}).")
            return 2
        say(f"Agent OS installed into yesaos. Its new-terminal check says NOT YET on purpose (SHELL={SHELL_OFF}: no "
            f"startup file was read). Now delete {installer.parent} (FOUNDER-STEPS §3).")
        return 0
    return guarded(runner, say, body)


# ---------- v1.6 (§1f): the minimal A/B run on subscriptions ----------
REQ_TOKENS = ("input", "output", "cache_read", "cache_write")
CLASSES = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
USAGE_KEYS = dict(zip(TOKENS, ("input_tokens", "output_tokens", "cache_read_input_tokens",
                               "cache_creation_input_tokens")))


class WallCap(Exception):
    """--wall-cap-h reached: the run stops cleanly; the task in flight is recorded not-run: wall-cap."""


def quote(model, prompt, quotes=None):
    """-> the inlined quote row (Decimals) for a served id, or None. Haiku 5.5 takes its >100k row when THIS request's
    prompt (input + cache reads + cache writes) is over 100,000. quotes: the run's (run_setting; default QUOTES)."""
    m = canonical(model)
    if m == HAIKU55 and prompt > HAIKU55_OVER:
        m += " >100k"
    q = (quotes or QUOTES).get(m)
    return None if q is None else tuple(D(x) for x in q)


def list_rate(model, u, geo=None, speed=None, dear=False, quotes=None):
    """One request at the inlined quotes, $: -> (Decimal or None, why). u: the usage classes, plus cache_5m when the
    response split its cache writes (the rest of the writes at the dearer 1h row). Fast mode: None (its multiplier is
    not quoted). inference_geo "us": x1.1. dear: Haiku 5.5 at its >100k row whatever the prompt (tokens summed over
    unseen requests)."""
    if speed not in (None, SPEED):
        return None, f"{model}: usage.speed {speed!r}: the fast-mode multiplier is not quoted"
    prompt = u["input_tokens"] + u["cache_read_input_tokens"] + u["cache_creation_input_tokens"]
    q = quote(model, HAIKU55_OVER + 1 if dear else prompt, quotes)
    if q is None:
        return None, f"{model} has no inlined quote"
    w5 = u.get("cache_5m", 0)
    w1 = u["cache_creation_input_tokens"] - w5
    c = (u["input_tokens"] * q[0] + w5 * q[1] + w1 * q[2] + u["cache_read_input_tokens"] * q[3]
         + u["output_tokens"] * q[4]) / budget.M
    return (c * US_GEO if geo == "us" else c), None


def call_kind(ev):
    """The call kind of one streamed assistant event, from the facts Claude Code's stream exposes; never guessed.
    sub-agent: the event carries an agent id (`agent_id` / `agentId`) or a `parent_tool_use_id` string (the Task tool
    call that spawned it). compaction: the event is flagged `isCompactSummary`. main: the event says it has no parent
    (`parent_tool_use_id` present and null) and nothing above applies. Anything else (no such fact) is "unknown".
    Background calls never appear as an assistant event: Watch.account labels the usage the stream never showed."""
    m = ev.get("message") if isinstance(ev.get("message"), dict) else {}
    for src in (ev, m):
        for key in ("agent_id", "agentId"):
            if isinstance(src.get(key), str) and src[key]:
                return "sub-agent"
    parent = ev.get("parent_tool_use_id")
    if isinstance(parent, str) and parent:
        return "sub-agent"
    if ev.get("isCompactSummary") is True or m.get("isCompactSummary") is True:
        return "compaction"
    return "main" if "parent_tool_use_id" in ev and parent is None else "unknown"


OUT_OF_SET = "served-outside"     # §1j: Watch's stop for an out-of-set served model; the run stops (ab_run)
OUT_OF_SET_WHY = "served model outside arm"     # the INVALID row's reason starts so (arm_task), naming the model


class Watch:
    """--subscription's per-response check, fed every stream line as it arrives (agent()'s watch): each assistant
    message's usage (deduplicated by message id, the max per class), and the API retries the stream reports. A
    response whose input + cache reads + cache writes is over 200,000 (budget.WINDOW), or that carries no readable
    usage, is a stop: the arm's task is INVALID. §1j: so is a response whose served model off(models) names (outside
    the arm's set); quotes prices the requests (the run's, run_setting)."""

    def __init__(self, off=None, quotes=None):
        self.msgs, self.n_429, self.wait_s, self.no_split = {}, 0, 0.0, False
        self.compacted, self.records = False, []
        self.off, self.quotes = off, quotes
        self.key_source = None          # §1l.2a: the init event's apiKeySource, verbatim if present; observed, not gated
        self.mcp = None                 # §1l.6b: init's mcp_servers [{name, status}], or "not reported"; None: no init

    def __call__(self, line):
        try:
            ev = json.loads(line)
        except (ValueError, RecursionError):
            return None
        if not isinstance(ev, dict):
            return None
        if ev.get("type") == "system" and ev.get("subtype") == "api_retry":
            if ev.get("error_status") == 429 or "rate_limit" in str(ev.get("error")):
                self.n_429 += 1
                d = ev.get("retry_delay_ms")
                self.wait_s += d / 1000 if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0 else 0
            return None
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            v = ev.get("apiKeySource")
            self.key_source = one_line(v) if isinstance(v, str) else None
            m = ev.get("mcp_servers")
            self.mcp = sorted(({"name": one_line(x.get("name")), "status": one_line(x.get("status"))}
                               if isinstance(x, dict) else {"name": one_line(x), "status": None} for x in m),
                              key=lambda x: (x["name"], str(x["status"]))) if isinstance(m, list) else "not reported"
            return None
        if ev.get("type") == "system" and ev.get("subtype") == "compact_boundary":
            self.compacted = True
            return None
        if ev.get("type") != "assistant" or not isinstance(ev.get("message"), dict):
            return None
        m = ev["message"]
        i, u = m.get("id"), m.get("usage")
        if not isinstance(i, str) or not isinstance(u, dict):
            return f"usage-unknown: an assistant message ({one_line(i)}) has no id or usage; the 200k window is unchecked"
        rec = {}
        for k in CLASSES:
            v = u.get(k, 0)
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                return f"usage-unknown: message {one_line(i)} usage {k} is {one_line(repr(v))}"
            rec[k] = v
        split = u.get("cache_creation")
        w5 = split.get("ephemeral_5m_input_tokens") if isinstance(split, dict) else None
        prev = self.msgs.get(i, {})
        for k in CLASSES:
            rec[k] = max(rec[k], prev.get(k, 0))
        rec["cache_5m"] = min(w5, rec["cache_creation_input_tokens"]) if isinstance(w5, int) and w5 >= 0 else 0
        if rec["cache_creation_input_tokens"] and not (isinstance(w5, int) and w5 >= 0):
            self.no_split = True
        served = m.get("model")
        rec.update(model=served if isinstance(served, str) and served else "unknown", kind=call_kind(ev),
                   geo=u.get("inference_geo"), speed=u.get("speed"))
        self.msgs[i] = rec
        total = rec["input_tokens"] + rec["cache_read_input_tokens"] + rec["cache_creation_input_tokens"]
        if total > budget.WINDOW:
            return (f"window-200k: message {one_line(i)} used {total} input + cache-read + cache-write tokens > "
                    f"{budget.WINDOW}")
        off = self.off([rec["model"]]) if self.off and rec["model"] != "unknown" else []
        if off:
            return f"{OUT_OF_SET}: message {one_line(i)} was served by {one_line(off[0])}"
        return None

    def split(self):
        """-> {"cache_write_5m": n} when every cache write the stream showed carried its 5m/1h split, else {}: the
        TTL is then AMBIGUOUS and analyze.py prices a killed arm UNKNOWN (AMENDMENT 3), never at a bound."""
        return {} if self.no_split else {"cache_write_5m": sum(r["cache_5m"] for r in self.msgs.values())}

    def account(self, results, requested=None, residual_as=None):
        """-> (tokens by class, list-rate $ or None, why): every streamed response priced on its own at ITS SERVED model's
        row (the model the response names, never the requested one), plus the result's modelUsage beyond what the stream
        showed at that model's row (Haiku 5.5 at its >100k row, cache writes at 1h: the dearer bound). Also fills
        self.records, one per request: call_kind, served_model, its cost (None = UNKNOWN: an unpriced or unknown served
        model). The remainder of the requested (or a served) model's entry is unstreamed MAIN-turn output (the
        streamed output counts are start-of-message placeholders): with ONE served model in the stream it is a "main"
        aggregate record at THAT model's row; across two or more it is not attributable (UNKNOWN, never a bound); with no
        stream (or for a third model's entry) it keeps its key's row. An explicit residual_as still wins."""
        tok = {k: 0 for k in CLASSES}
        cost, why, seen = D(0), [], {}
        self.records = []
        for i, r in self.msgs.items():
            for k in CLASSES:
                tok[k] += r[k]
                seen.setdefault(canonical(r["model"]), {}).setdefault(k, 0)
                seen[canonical(r["model"])][k] += r[k]
            c, w = list_rate(r["model"], r, r["geo"], r["speed"], quotes=self.quotes)
            cost, why = (cost + c, why) if c is not None else (cost, why + [w])
            self.records.append({"id": i, "call_kind": r["kind"], "served_model": r["model"], "aggregate": False,
                                 "tokens": {n: r[k] for n, k in zip(REQ_TOKENS, CLASSES)},
                                 "cost_usd": None if c is None else float(round(c, 6))})
        usage = results[0].get("modelUsage") if len(results) == 1 else None
        if not isinstance(usage, dict):
            return tok, None, f"{len(results)} result events with modelUsage (want 1): residual usage unknown"
        # PROOF KIT fix: Claude Code lists modelUsage under the REQUESTED model only, including calls the proxy served
        # with another model. Streamed usage of a served model modelUsage does not list is therefore already inside the
        # requested model's entry: subtract it there, once, or it returns below as a second (Fable-priced) record.
        listed = {canonical(m) for m in usage}
        folded = {k: sum(c.get(k, 0) for m, c in seen.items() if m not in listed) for k in CLASSES}
        for model, mu in usage.items():
            if not isinstance(mu, dict):
                return tok, None, "a modelUsage entry is unreadable"
            rest = {}
            for t, k in USAGE_KEYS.items():
                v = mu.get(t, 0)
                if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                    return tok, None, f"modelUsage {one_line(model)} {t} is {one_line(repr(v))}"
                extra = folded[k] if requested and canonical(model) == canonical(requested) else 0
                rest[k] = max(v - seen.get(canonical(model), {}).get(k, 0) - extra, 0)
                tok[k] += rest[k]
            if any(rest.values()):
                kind, at = ("unknown" if self.compacted else "background"), model
                main = canonical(model) in seen or bool(requested) and canonical(model) == canonical(requested)
                # r5 (review P1): only an OUTPUT-ONLY remainder is unstreamed main-turn output. Leftover prompt-side
                # tokens mean a request the stream never showed: keep today's record (its key's row), never relabel it.
                main = main and not any(v for k, v in rest.items() if k != "output_tokens")
                if residual_as or not seen or not main:
                    c, w = list_rate(residual_as or model, rest, dear=True, quotes=self.quotes)  # residual_as: POINT estimate (served model's rate)
                elif len(seen) == 1:  # the one served model's unstreamed main-turn output, at ITS row
                    kind, at = "main", next(iter(seen))
                    c, w = list_rate(at, rest, dear=True, quotes=self.quotes)
                else:
                    kind, c, w = "unknown", None, f"unstreamed output across {len(seen)} served models: not attributable"
                cost, why = (cost + c, why) if c is not None else (cost, why + [w])
                self.records.append({"id": None, "call_kind": kind,
                                     "served_model": at, "aggregate": True,
                                     "tokens": {n: rest[k] for n, k in zip(REQ_TOKENS, CLASSES)},
                                     "cost_usd": None if c is None else float(round(c, 6))})
        return tok, (None if why else cost), "; ".join(why) or None


def pre_run_excluded(path=None):
    """AMENDMENT 1's pre-run exclusion, READ from the pack record (analyze.py reads the same file; this wrapper must
    not import it): -> {id: reason}. Refuses unless the record holds exactly EXCLUDED_COUNT ids."""
    path = Path(path or PACKCHECK_RECORD)
    try:
        ex = json.loads(path.read_text()).get("excluded")
    except (OSError, ValueError, AttributeError) as e:
        raise Refused(f"the pack record {path} cannot be read ({e})")
    if not (isinstance(ex, dict) and len(ex) == EXCLUDED_COUNT
            and all(isinstance(k, str) and isinstance(v, str) for k, v in ex.items())):
        raise Refused(f"the pack record {path} must list exactly {EXCLUDED_COUNT} excluded ids with a reason each "
                      f"(AMENDMENT 1); it lists {len(ex) if isinstance(ex, dict) else 'none'}")
    return ex


def run_order(ids, seed):
    """The rule's order (AMENDMENT 1): the ids SORTED by id, then shuffled ONCE with the seed. -> (order, sha256 of
    each id + newline, joined)."""
    order = sorted(ids)
    random.Random(seed).shuffle(order)
    return order, hashlib.sha256("".join(i + "\n" for i in order).encode()).hexdigest()


def read_ids(path):
    """--tasks: one task id per line (blank lines skipped); a malformed or repeated id refuses."""
    ids = [x.strip() for x in Path(path).read_text().splitlines() if x.strip()]
    bad = [i for i in ids if not TASK_ID.match(i)]
    if bad or not ids or len(set(ids)) != len(ids):
        raise Refused(f"{path}: want distinct task ids, one per line "
                      f"({'malformed: ' + one_line(bad[0]) if bad else 'empty or repeated'})")
    return ids


def new_rid():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(3)


def auth_setting(a, record, cfg):
    """§1l: the run's auth, recorded. --api-key: run.json and every row carry COST_BASIS_API, run.json the checks back ON
    (API_KEY_ON) and still OFF (API_KEY_OFF). -> the plan's auth line."""
    if not a.api_key:
        record["auth"] = "subscription"
        return "OFF under --subscription: " + "; ".join(SUBSCRIPTION_OFF)
    cfg.update(auth="api-key", cost_basis=COST_BASIS_API)
    record.update(auth="api-key", cost_basis=COST_BASIS_API, checks_off=list(API_KEY_OFF), checks_on=list(API_KEY_ON),
                  api_key_helper=HELPER, expect_mcp=a.expect_mcp)
    return ("auth --api-key: each arm's apiKeyHelper (" + HELPER % "<arm>" + "); the kit never reads the key; ON: "
            + "; ".join(API_KEY_ON) + "\nOFF under --api-key: " + "; ".join(API_KEY_OFF)
            + f"\nRun 4 pre-flight: arm B's proxy LaunchAgent env by key name ({PROXY_FLOOR} non-empty refuses; "
            + f"the :{PROXY_PORT} proxy must have started after the plist last changed; exactly one upstream "
            + "credential (the arm's own API key; no stored key, no OAuth session, no pooled profile); "
            + ", ".join(f"{k} " + ("declared" if getattr(a, attr, None) is not None else "must be absent")
                        for k, attr in PROXY_EXACT.items())
            + f"); the first task's init-event mcp_servers: --expect-mcp {a.expect_mcp}")


def api_key_confirm(a, record, ask, say):
    """§1l.5, --api-key --go: the Console spend limits set (--limits-set) and the Data residency line typed. -> 0, or 2
    (refused, $0)."""
    if not a.limits_set:
        say("REFUSED: --api-key bills each arm's workspace: set a Console spend limit on BOTH workspaces first, then pass "
            "--limits-set. $0.")
        return 2
    say("In BOTH arm workspaces (Console, Data residency) the allowed geos must include Global and the default must be "
        f"Global. When you have checked, type this line exactly:\n{GEO_LINE}")
    if ask(GEO_PROMPT) != GEO_LINE:
        say("REFUSED: the data-residency line did not match. Nothing was run; $0.")
        return 2
    record.update(limits_set=True, geo_confirmed=GEO_LINE)
    return 0


def minimal(a, runner, say, spawn, clock, ask=input):
    """--subscription (default): the minimal A/B run. Every --tasks id is a task of the frozen pack (PACK_SHA,
    re-verified before each task), run in a seeded order recorded in run.json; per task A then B, each a fresh run
    dir; one raw row per (task, arm) in results.jsonl."""
    if a.task:
        say("REFUSED: --task is the v1.5 metered single smoke; it needs --no-subscription. $0.")
        return 2
    if not a.tasks or not a.pack:
        say("REFUSED: --subscription needs --tasks <ids file> and --pack <the frozen pack dir>. $0.")
        return 2
    if a.wall_cap_h <= 0 or a.task_timeout_min <= 0:
        say("REFUSED: --wall-cap-h and --task-timeout-min must be > 0. $0.")
        return 2
    try:
        cfg = run_setting(a.starting_model, load_card(RATES))
    except (Refused, SystemExit) as e:
        say(f"REFUSED ($0, before task 1): {e}")
        return 2
    pack = Path(a.pack)
    try:
        ids = read_ids(a.tasks)
        load_task(pack / "tasks" / ids[0], pack)
        pj = json.loads((pack / "PACK.json").read_bytes())
        missing = [i for i in ids if i not in pj["tasks"]]
        if missing:
            raise Refused(f"{len(missing)} id(s) are not tasks of the pack: {', '.join(missing[:5])}")
    except (Refused, OSError, SystemExit) as e:
        say(f"REFUSED ($0): {e}")
        return 2
    ids_sha = sha256(a.tasks)
    publishable = ids_sha == (pj.get("sources") or {}).get("ids")      # the pack's own 87 ids: the rule's run
    excluded = {}
    if publishable:
        try:
            excluded = pre_run_excluded()
            absent = [i for i in excluded if i not in ids]
            if absent:
                raise Refused(f"the pack record's excluded ids are not all in the pack: {', '.join(absent)}")
        except Refused as e:
            say(f"REFUSED ($0): {e}")
            return 2
        if a.seed not in (None, ORDER_SEED):
            say(f"REFUSED: the A/B run's seed is {ORDER_SEED} (claim rule AMENDMENT 1); a publishable run takes no "
                f"other (got {a.seed}). $0.")
            return 2
        ids = [i for i in ids if i not in excluded]
    seed = a.seed if a.seed is not None else (ORDER_SEED if publishable else secrets.randbelow(2 ** 31))
    order, order_sha = run_order(ids, seed)
    run_id = new_rid()
    record = {"run_id": run_id, "mode": "subscription", "seed": seed, "order": order, "order_sha256": order_sha,
              "claim_rule_sha256": CLAIM_RULE_SHA, "pre_run_excluded": excluded,
              "tasks_file": str(a.tasks), "tasks_file_sha256": ids_sha,
              "tasks_file_is_pack_ids": publishable,
              "pack": str(pack), "pack_sha256": PACK_SHA, "wall_cap_h": a.wall_cap_h,
              "task_timeout_min": a.task_timeout_min, "claude_code": CC_VERSION, "model": cfg["model"],
              "starting_model": cfg["model"], "price_source": cfg["price_source"], "starting_model_row": cfg["row"],
              "allowed_a": sorted(cfg["allowed"]["A"]), "arm_b_pin": None,
              "argv": run_argv("<instruction.md>", cfg["model"]), "env": ENV, "window": budget.WINDOW,
              "checks_off": list(SUBSCRIPTION_OFF), "cost_basis": COST_BASIS, "launcher": a.launcher,
              "run_pair_sha256": sha256(__file__), "cmd_sha256": CMD_SHA256}
    auth_line = auth_setting(a, record, cfg)
    say(f"Minimal A/B run {run_id} on {'API keys' if a.api_key else 'subscriptions'}: {len(order)} task(s) of pack {PACK_SHA[:12]}, seed {seed}, "
        f"order {' '.join(order[:5])}{' ...' if len(order) > 5 else ''}\norder sha256 {order_sha}\n"
        f"claim rule sha256 {CLAIM_RULE_SHA}\n"
        + (f"pre-run excluded ({len(excluded)}, from the pack record): "
           + "; ".join(f"{i} ({why})" for i, why in excluded.items()) + "\n" if excluded else "")
        + f"per task: A ({ARMS[0][1]}) then B ({ARMS[1][1]}); starting model {cfg['model']} in both arms "
        f"(--starting-model; list rates from the {cfg['price_source']}, an estimate) "
        f"(arm B as shipped, no pin: Route's moves are the treatment); Claude Code {CC_VERSION}; the same "
        f"argv in both arms; per-task timeout {a.task_timeout_min} min (a FAIL); wall cap {a.wall_cap_h} h (a clean "
        f"stop); a response over {budget.WINDOW} input-side tokens stops that arm's task INVALID\n"
        f"launcher {a.launcher}: " + ("sudo asks for YOUR macOS password ONCE" if a.launcher == "sudo" else
                                      "key-only ssh, no password") + "; an auth pre-flight per arm before task 1\n"
        + auth_line)
    if not a.go:
        say("DRY RUN: nothing was run. Add --go to run it.")
        return 0
    if a.api_key and api_key_confirm(a, record, ask, say):
        return 2
    out_dir = Path(a.out or f"aob-ab-{run_id}")
    try:
        ensure_cmd()
        out_dir.mkdir(mode=0o700)
    except (Refused, OSError) as e:
        say(f"REFUSED at pre-flight: {e}")
        return 2
    (out_dir / "run.json").write_text(json.dumps(record, indent=1))
    return guarded(runner, say, lambda: ab_loop(a, record, pack_steps(pack, runner, spawn, clock, cfg), order,
                                                out_dir, runner, say, spawn, clock, cfg))


def pack_steps(pack, runner, spawn, clock, cfg):
    """-> prepare(tid) for ab_run: load the pack task, then -> its per-arm step (arm_task)."""
    def prepare(tid):
        task = load_task(pack / "tasks" / tid, pack)
        files = env_files(task)
        return lambda arm, user, base, rid, tdir, start, cap_at, task_s: arm_task(
            arm, user, base, task, rid, files, tdir, start, runner, spawn, clock, cap_at, task_s, cfg)
    return prepare


def ab_loop(a, record, prepare, order, out_dir, runner, say, spawn, clock, cfg):
    """The run under a.launcher (§1g); the keepalive, if any, is stopped on every way out, before guarded()'s
    `sudo -k`."""
    MODE["launcher"] = a.launcher
    try:
        return ab_run(a, record, prepare, order, out_dir, runner, say, spawn, clock, cfg)
    finally:
        if MODE["held"] is not None:
            MODE["held"].stop()
        MODE["launcher"] = "sudo"
        if record.get("window_utc_start") and not record.get("window_utc_end"):     # §1l.3: an error or Ctrl-C too
            record["window_utc_end"] = utc_now()
            (out_dir / "run.json").write_text(json.dumps(record, indent=1))


def ab_run(a, record, prepare, order, out_dir, runner, say, spawn, clock, cfg):
    """Pre-flight, then per task in the order: prepare(tid) -> the task's step, run for A then B, one row each."""
    t0, cap_s, task_s = clock(), a.wall_cap_h * 3600, a.task_timeout_min * 60
    try:
        if a.launcher == "sudo":
            say("sudo will now ask for YOUR macOS password ONCE (sudo's own prompt). The wrapper keeps that ticket "
                f"alive (`sudo -n -v` every {KEEPALIVE_S} s) and drops it (`sudo -k`) when the run ends.")
            if runner([SUDO, "-v"], b"", None)[0] != 0:
                raise Refused("sudo -v failed: your password was not accepted")
            Keepalive(runner).start()
        bad = start_model_problems(cfg["model"])
        if bad:
            raise Refused("starting-model pre-flight failed, nothing was run:\n  " + "\n  ".join(bad))
        api = record.get("auth") == "api-key"
        run4 = api or bool(getattr(a, "run4_asserts", False))           # §1m: the Run 4 checks, either auth
        record["run4_asserts"] = run4
        cfg["run4_asserts"] = run4
        record["plan_tier"] = {"declared": getattr(a, "plan_tier", None) or "not declared", "verified": False,
                               "why": "not visible without reading the arm's login, which the wrapper never does"}
        if api:
            bad, record["api_keys"] = api_key_preflight(runner, say)          # §1l.2
            if not bad:
                bad, record["arm_b_proxy_env"] = proxy_env_preflight(a, runner, say)   # §1l.6a
            if not bad:
                bad, record["arm_b_upstream_creds"] = upstream_creds_preflight(runner, say)   # §1l.6c
        else:
            bad = auth_preflight(runner, say)
            if not bad and run4:                                               # §1m: Run 4 on subscriptions
                bad, record["arm_b_proxy_env"] = proxy_env_preflight(a, runner, say)
            if not bad and run4:
                bad, record["arm_b_upstream_creds"] = upstream_creds_preflight(runner, say, subscription=True)
        if bad:
            raise Refused(("api-key" if api else "auth") + " pre-flight failed, nothing was run:\n  "
                          + "\n  ".join(bad))
        bad, start = [], {}
        for _, user in ARMS:
            b, start[user], _ = preflight(runner, user, subscription=True, **({"api_key": True} if api else {}))
            bad += b
        if bad:
            raise Refused("\n  ".join(bad))
    except Refused as e:
        say(f"REFUSED at pre-flight:\n  {e}")
        record["stopped"] = f"pre-flight: {e}"
        (out_dir / "run.json").write_text(json.dumps(record, indent=1))
        return 2
    if run4:                    # §1l.3: the Console window opens before task 1; §1m: the served-credential window
        record["window_utc_start"] = utc_now()
        (out_dir / "run.json").write_text(json.dumps(record, indent=1))
    base = {"run_id": record["run_id"], "pack_sha": record["pack_sha256"], "starting_model": cfg["model"]}
    stop, rc = None, 0
    with open(out_dir / "results.jsonl", "a") as res:
        def emit(rows):
            for r in rows:
                res.write(json.dumps(r, sort_keys=True) + "\n")
            res.flush()

        for k, tid in enumerate(order):
            if stop is None and clock() - t0 >= cap_s:
                stop = "wall-cap"
            if stop is not None:
                emit(not_run(base, tid, stop))
                continue
            done, first = set(), []
            try:
                step = prepare(tid)
                rid, tdir = new_rid(), out_dir / tid
                tdir.mkdir(mode=0o700)
                for arm, user in ARMS:
                    if clock() - t0 >= cap_s:
                        raise WallCap()
                    r = step(arm, user, dict(base, task_id=tid), rid, tdir, start, t0 + cap_s, task_s)
                    emit([r])                  # a FINISHED arm's row stands, whatever happens to the other arm
                    done.add(arm)
                    first.append(r)
                    say(f"task {tid} arm {r['arm']} ({r['user']}): {r['outcome']}"
                        + (f" ({one_line(r['reason'])})" if r["reason"] else "") + f", wall {r['wall_s']} s")
                    if r.get("wall_capped"):
                        stop = "wall-cap"      # only a STILL-RUNNING arm is stopped by the cap; it is marked timeout
                        break
                    if r["outcome"] == "INVALID" and r["reason"].startswith(OUT_OF_SET_WHY):
                        stop, rc = f"{OUT_OF_SET} ({r['reason']})", 3   # §1j: nothing more runs on an unknown model
                        break
                if run4 and k == 0 and stop is None and len(done) == len(ARMS):   # §1l.6b / §1m, before task 2
                    why, record["mcp_parity"] = mcp_parity(first, a.expect_mcp)
                    if why:
                        record["invalid"] = why
                        say(f"INVALID: {why}")
                        stop, rc = f"mcp-parity ({why})", 3
            except WallCap:
                stop = "wall-cap"
            except TicketLost as e:
                stop, rc = f"sudo-ticket ({e})", 3
            except NotRun as e:
                stop, rc = f"sudo ({e})", 3
            except (Refused, SystemExit, OSError) as e:
                stop, rc = f"refused ({e})", 3
            except Exception as e:
                stop, rc = f"error ({type(e).__name__}: {e})", 3
            todo = [x for x in ARMS if x[0] not in done]
            if stop is not None and todo:
                say(f"task {tid}: not-run: {one_line(stop)}")
                emit(not_run(base, tid, stop, todo))
    record["stopped"] = stop
    if run4:                                       # §1l.6d / §1m: one served credential
        record["window_utc_end"] = utc_now()
        why, record["served_cred_labels"] = served_creds_check(runner, say, record, subscription=not api)
        if why:
            record["invalid"] = f"{record['invalid']}; {why}" if record.get("invalid") else why
            say(f"INVALID: {why}")
            rc = rc or 3
    (out_dir / "run.json").write_text(json.dumps(record, indent=1))
    say(("WALL CAP reached: results so far stand; the rest are not-run: wall-cap. " if stop == "wall-cap" else
         f"STOPPED: {one_line(stop)}. Check `ps -U noaos` and `ps -U yesaos`. " if stop else "DONE. ")
        + f"Rows: {out_dir / 'results.jsonl'}; then: python3 agent-os-benchmark/repro/analyze.py "
        f"{out_dir / 'results.jsonl'} --claim-rule-sha {CLAIM_RULE_SHA}"
        + (" (claim rule v0: for this run, numbers only, see repro/README.md \"SWE-bench Run 1\")"
           if record.get("mode") == "swebench" else "")
        + (f"\nConsole window (UTC): {record['window_utc_start']} .. {record['window_utc_end']}; per arm: "
           + "; ".join(f"{k}: key {v['key_name']!r}, workspace {v['workspace']!r}" for k, v in record["api_keys"].items())
           + f"; then: python3 agent-os-benchmark/mac_smoke/proof_replay.py {out_dir} --console-usd-a <$> "
           "--console-usd-b <$>" if api else ""))
    return rc


def swebench_run(a, runner, say, spawn, clock, ask=input):
    """§1k: SWE-bench Verified Run 1 on the first N eligible instances of the rule's order."""
    if a.task or a.tasks or a.pack:
        say("REFUSED: --swebench takes its instances from --elig; no --task, --tasks or --pack. $0.")
        return 2
    if not a.elig:
        say("REFUSED: --swebench needs --elig <eligibility.json> (kit/swebench_elig.py --go writes it). $0.")
        return 2
    if a.seed not in (None, SW.SEED):
        say(f"REFUSED: the SWE-bench order's seed is {SW.SEED} (PREREGISTRATION); got {a.seed}. $0.")
        return 2
    if a.wall_cap_h <= 0 or a.task_timeout_min <= 0:
        say("REFUSED: --wall-cap-h and --task-timeout-min must be > 0. $0.")
        return 2
    try:
        data = SW.load(a.swebench)
        ds_sha = SW.sha256(a.swebench)
        full, order_sha = SW.order(data)
        decided = SE.read(a.elig, ds_sha, order_sha)
        order, excluded = (None, {}) if a.ids else SE.sample(full, decided, SW.N_RUN1)
        if a.ids:  # PROOF KIT (not Run 1): run exactly these ids, in this order; each must be decided eligible
            order = [x.strip() for x in Path(a.ids).read_text().splitlines() if x.strip()]
            bad = [i for i in order if decided.get(i) != SE.ELIGIBLE]
            if not order or len(set(order)) != len(order) or bad:
                raise ValueError(f"--ids {a.ids}: want a non-empty list of distinct ids all decided eligible; "
                                 f"not eligible/undecided: {bad}")
            excluded = {}
    except (OSError, ValueError) as e:
        say(f"REFUSED ($0): {e}")
        return 2
    try:
        cfg = run_setting(a.starting_model, load_card(RATES))
    except (Refused, SystemExit) as e:
        say(f"REFUSED ($0, before task 1): {e}")
        return 2
    dataset = Path(a.swebench).resolve()
    run_id = new_rid()
    record = {"run_id": run_id, "mode": "swebench", "seed": SW.SEED, "order": order,
              "order_sha256": hashlib.sha256("".join(i + "\n" for i in order).encode()).hexdigest(),
              "full_order_sha256": order_sha, "pre_run_excluded": excluded, "dataset": str(dataset),
              "dataset_sha256": ds_sha, "pack_sha256": ds_sha, "elig": str(a.elig), "elig_sha256": sha256(a.elig),
              "n": len(order), "ids_file": a.ids, "image": SW.IMAGE, "harness": shlex.join(SW.harness_argv(
                  dataset, "<predictions>", "<instance>", "<run_id>-<arm>")),
              "kit_sha256": {f: sha256(ROOT / "kit" / f) for f in ("swebench.py", "swebench_elig.py")},
              "wall_cap_h": a.wall_cap_h, "task_timeout_min": a.task_timeout_min, "claude_code": CC_VERSION,
              "model": cfg["model"], "starting_model": cfg["model"], "price_source": cfg["price_source"],
              "starting_model_row": cfg["row"], "allowed_a": sorted(cfg["allowed"]["A"]), "arm_b_pin": None,
              "argv": run_argv("<problem_statement>", cfg["model"]), "env": ENV, "window": budget.WINDOW,
              "checks_off": list(SUBSCRIPTION_OFF), "cost_basis": COST_BASIS, "launcher": a.launcher,
              "run_pair_sha256": sha256(__file__), "cmd_sha256": CMD_SHA256,
              "test_runner_envs": a.test_runner_envs,
              "prompt_deviation": ("MEASURE-ONLY: prompt = problem statement + one identical test-runner line "
                                   "(provisioned/partial tasks only, both arms); local env best effort; grading = official "
                                   "harness") if a.test_runner_envs else None}
    auth_line = auth_setting(a, record, cfg)
    out_dir = Path(a.out or f"aob-swebench-{run_id}")
    say(f"SWE-bench Verified Run 1 {run_id} on {'API keys' if a.api_key else 'subscriptions'}: the first {len(order)} eligible of {len(full)} ids "
        f"(seed {SW.SEED}; dataset sha256 {ds_sha}; eligibility {a.elig})\norder {' '.join(order)}\n"
        f"order sha256 {record['order_sha256']}\n"
        + (f"excluded before the sample ({len(excluded)}): " + "; ".join(f"{i} ({why})" for i, why in excluded.items())
           + "\n" if excluded else "")
        + f"per instance: A ({ARMS[0][1]}) then B ({ARMS[1][1]}); starting model {cfg['model']} in both arms "
        f"(--starting-model; list rates from the {cfg['price_source']}, an estimate); "
        f"Claude Code {CC_VERSION}; the prompt is the problem statement only; per-task timeout "
        f"{a.task_timeout_min} min (a FAIL); wall cap {a.wall_cap_h} h (a still-running arm is INCOMPLETE)\n"
        f"launcher {a.launcher}; an auth pre-flight and the check per arm before the first instance\n" + auth_line)
    MODE["launcher"] = a.launcher
    try:
        say("commands (nothing in them comes from model output):\n  pre-flight, per arm: "
            + " | ".join(f"{shlex.join(arm_argv(u))} <<< {{verb: auth}}, {{verb: check}}" for _, u in ARMS))
        for iid in order:
            tdir = out_dir / iid
            say(f"{iid}:\n" + "\n".join("  " + shlex.join(c) for c in SW.docker_argvs(iid, dst="<tmp>/testbed"))
                + "".join(f"\n  arm {arm}: {shlex.join(arm_argv(u))} <<< {{verb: snap}}, {{verb: ws, rid, tar}}, "
                          f"{{verb: snap}}, {{verb: run, prepared}}, {{verb: snap}}, {{verb: diff, rid, base}}"
                          f"\n  arm {arm} grade (in {tdir / ('harness-' + u)}): " + shlex.join(SW.harness_argv(
                              dataset, "predictions.jsonl", iid, f"{run_id}-{arm}")) for arm, u in ARMS))
    finally:
        MODE["launcher"] = "sudo"
    if not a.go:
        say("DRY RUN: nothing was run. Add --go to run it.")
        return 0
    if a.api_key and api_key_confirm(a, record, ask, say):
        return 2
    try:
        ensure_cmd()
        out_dir.mkdir(mode=0o700)
    except (Refused, OSError) as e:
        say(f"REFUSED at pre-flight: {e}")
        return 2
    (out_dir / "run.json").write_text(json.dumps(record, indent=1))
    return guarded(runner, say, lambda: ab_loop(a, record, swe_steps(dataset, data, runner, spawn, clock, cfg),
                                                order, out_dir, runner, say, spawn, clock, cfg))


def swe_steps(dataset, data, runner, spawn, clock, cfg):
    """-> prepare(iid) for ab_run: the instance's per-arm step (swe_arm); its workspace is taken once, for both arms."""
    def prepare(iid):
        ws = {}
        return lambda arm, user, base, rid, tdir, start, cap_at, task_s: swe_arm(
            arm, user, base, data[iid], dataset, ws, rid, tdir, start, runner, spawn, clock, cap_at, task_s, cfg)
    return prepare


def swe_workspace(inst, tdir):
    """-> {"tar": b64 of the workspace tar.gz} or {"error": why}; the copy of /testbed is removed either way."""
    try:
        tmp = tempfile.mkdtemp(prefix="testbed-", dir=tdir)
    except OSError as e:
        return {"error": f"workspace: temp dir: {e.strerror or e}"}
    try:
        return {"tar": b64(SW.workspace(inst, tmp)[0])}
    except (SW.EnvError, OSError) as e:
        return {"error": f"workspace: {e}"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def swe_step(runner, user, payload, timeout):
    """One workspace verb (ws, diff) of aob-arm: -> (its JSON, None), or (None, why) when the step failed (a non-zero
    exit, e.g. a full disk, or no JSON). That is this (task, arm)'s INVALID row, not a stop of the run."""
    try:
        return arm_json(runner, user, payload, timeout), None
    except Refused as e:
        return None, str(e)


TEST_RUNNER = {"envs": None}      # --test-runner-envs: MEASURE-ONLY deviation (one identical line in both arms' prompt)


def swe_prompt(iid, statement):
    """The problem statement, plus (only with --test-runner-envs, only for a task whose venv is provisioned or partial)
    ONE identical line naming the task's venv python; the same text for both arms. Anything else: the statement alone."""
    envs = TEST_RUNNER["envs"]
    if not envs:
        return statement
    try:
        res = json.loads((Path(envs) / iid / "RESULT.json").read_text())
    except (OSError, ValueError):
        return statement
    py = Path(envs) / iid / "venv" / "bin" / "python"
    if res.get("status") not in ("provisioned", "provisioned-partial") or not py.is_file():
        return statement
    runner = f"{py} bin/test <test file>" if iid.startswith("sympy__") else str(py)
    return statement + f"\n\nTo run tests, use {runner}"


def swe_arm(arm, user, base, inst, dataset, ws, rid, tdir, start, runner, spawn, clock, cap_at, task_s, cfg):
    """§1k: one (instance, arm): the workspace, the arm's run on the problem statement, its diff, the strip, the
    official harness."""
    invalid = dict(base, arm=arm, user=user, outcome="INVALID", wall_s=0, **{"pass": None})   # no agent ran
    if not ws:
        ws.update(swe_workspace(inst, tdir))
    if "error" in ws:
        return dict(invalid, reason=ws["error"])
    changed = snap_changes(runner, start)
    if changed:
        raise Refused("; ".join(changed))
    got, why = swe_step(runner, user, {"verb": "ws", "rid": rid, "tar": ws["tar"]}, WS_S)
    if why:
        return dict(invalid, reason=f"workspace: {why}")
    if not isinstance(got.get("base"), str) or not SW.SHA1.match(got["base"]):
        return dict(invalid, reason=f"workspace: {got.get('ws_error') or 'no base commit'}")
    row, finished = arm_run(arm, user, base, swe_prompt(inst["instance_id"], inst["problem_statement"]), rid,
                            {"files": {}, "prepared": True}, tdir,
                            start, runner, spawn, clock, cap_at, task_s, cfg)
    if row.get("wall_capped"):
        return dict(row, outcome="INCOMPLETE", reason=f"still running at the wall cap ({row['reason']})",
                    **{"pass": None})
    if not finished:
        return row
    changed = snap_changes(runner, start)
    if changed:
        raise Refused("; ".join(changed))
    got, why = swe_step(runner, user, {"verb": "diff", "rid": rid, "base": got["base"]}, DIFF_S)
    if why:
        return dict(row, outcome="INVALID", reason=f"diff: {why}", **{"pass": None})
    if not isinstance(got.get("diff"), str):
        return dict(row, outcome="INVALID", reason=f"diff: {got.get('diff_error') or 'no diff'}", **{"pass": None})
    raw = base64.b64decode(got["diff"])
    (tdir / f"prediction-{user}.diff").write_bytes(raw)
    kept, files, hunks = SW.strip(raw.decode("utf-8", "surrogateescape"), inst["test_patch"])
    row.update(test_patch_files_dropped=files, test_patch_hunks_dropped=hunks)
    if not kept.strip():
        return dict(row, outcome="FAIL", reason="empty prediction" + (" after the test_patch strip" if files else ""),
                    **{"pass": False})
    try:
        ok, rep = SW.evaluate(dataset, inst["instance_id"], f"aob-{arm}", kept, f"{base['run_id']}-{arm}",
                              tdir / f"harness-{user}")
    except SW.EnvError as e:
        return dict(row, outcome="INVALID", reason=f"harness: {e}", **{"pass": None})
    met, total = SW.f2p(rep)
    return dict(row, met=met, total=total, outcome="PASS" if ok else "FAIL", **{"pass": ok})


def not_run(base, tid, why, arms=ARMS):
    """The recorded not-run of a task's arms (default both): outcome only, no measurement (no partial row)."""
    return [dict(base, task_id=tid, arm=arm, user=user, outcome=f"not-run: {why.split(' ', 1)[0]}", reason=why,
                 **{"pass": None}) for arm, user in arms]


def arm_task(arm, user, base, task, rid, files, tdir, start, runner, spawn, clock, cap_at, task_s, cfg):
    """One (task, arm): snap, run (the per-task timeout or the wall cap, whichever is nearer), the checks, grade.
    cfg: the run's setting (run_setting): the start, the arm's allowed set, the quotes."""
    row, finished = arm_run(arm, user, base, task["instr"], rid, {"files": files}, tdir, start, runner, spawn, clock,
                            cap_at, task_s, cfg)
    if not finished:
        return row
    changed = snap_changes(runner, start)
    if changed:
        raise Refused("; ".join(changed))
    g, gwhy = grade_arm(runner, user, rid, task, tdir)       # a finished arm is graded, past the wall cap or not
    m = re.match(r"^([0-9]+)/([0-9]+) fail-to-pass met$", gwhy)
    row.update(junit=f"{tdir.name}/junit-{user}.xml" if (tdir / f"junit-{user}.xml").exists() else None,
               met=int(m[1]) if m else None, total=int(m[2]) if m else None)
    return dict(row, outcome="PASS" if g == "PASS" else "FAIL", reason=None if g in ("PASS", "FAIL") else
                f"{g}: {gwhy}", **{"pass": g == "PASS"})


def arm_run(arm, user, base, instr, rid, extra, tdir, start, runner, spawn, clock, cap_at, task_s, cfg):
    """Snap, then the arm's Claude Code on instr (the per-task timeout or the wall cap, whichever is nearer) and the
    run's checks. -> (row, finished): finished False when the row is already decided (INVALID, or a FAIL on a cap)."""
    changed = snap_changes(runner, start)
    if changed:
        raise Refused("; ".join(changed))
    left = cap_at - clock()
    if left <= 0:
        raise WallCap()
    limit, walled = min(task_s, left), left < task_s
    w = Watch(lambda ms: outside(ms, arm, cfg["allowed"]), cfg["quotes"])
    argv = run_argv(instr, cfg["model"])
    o, cap, wall = agent(spawn, runner, user, dict({"verb": "run", "rid": rid, "argv": argv, "env": ENV}, **extra),
                         clock, wall_s=limit, watch=w)
    (tdir / f"stream-{user}.jsonl").write_bytes(o)
    results, models = parse_stream(o)
    tok, cost, why = w.account(results, cfg["model"])
    usage = results[-1].get("modelUsage") if results else None
    served = list(dict.fromkeys(models + [m for m in (usage if isinstance(usage, dict) else {})]))
    row = dict(base, arm=arm, user=user, met=None, total=None, junit=None, wall_s=wall, timeout=False,
               rate_limit_wait_s=round(w.wait_s, 3), rate_limit_429s=w.n_429,
               turn_capped=False,
               tokens=dict({"input": tok["input_tokens"], "output": tok["output_tokens"],
                            "cache_read": tok["cache_read_input_tokens"],
                            "cache_write": tok["cache_creation_input_tokens"]}, **w.split()),
               served_models=served, requests=w.records, list_rate_cost_usd=None if cost is None else float(round(cost, 6)),
               cost_note=why, cost_basis=cfg.get("cost_basis", COST_BASIS), reason=None)
    if cfg.get("auth") == "api-key":
        row["api_key_source"], row["mcp_servers"] = w.key_source, w.mcp
    elif cfg.get("run4_asserts"):                 # §1m: subscription Run 4 needs the same MCP evidence (read P1-1)
        row["mcp_servers"] = w.mcp
    off = outside(set(served), arm, cfg["allowed"])
    ctx = [m for m, u in (usage if isinstance(usage, dict) else {}).items()
           if isinstance(u, dict) and u.get("contextWindow") not in (None, budget.WINDOW)]
    if cap and cap.startswith(("window-200k", "usage-unknown")):
        return dict(row, outcome="INVALID", reason=cap, **{"pass": None}), False
    if off or cap and cap.startswith(OUT_OF_SET):
        return dict(row, outcome="INVALID", reason=f"{OUT_OF_SET_WHY} {arm}'s set: {', '.join(off) or cap}",
                    **{"pass": None}), False
    if ctx:
        return dict(row, outcome="INVALID", reason=f"contextWindow not {budget.WINDOW}: {', '.join(ctx)}",
                    **{"pass": None}), False
    capped = bool(cap and cap.startswith(f"the {MAX_TURNS}-turn cap")
                  or results and results[-1].get("subtype") == "error_max_turns")
    if cap or capped:
        timed = bool(cap and cap.endswith("wall-clock cap"))
        why = (f"task-timeout: {limit:g} s" + (" (the run's wall cap came first)" if walled else "") if timed else
               f"turn-capped: {cap or 'Claude Code reported error_max_turns'}" if capped else f"stopped at {cap}")
        return dict(row, outcome="FAIL", timeout=timed, turn_capped=capped, wall_capped=timed and walled,
                    reason=why, **{"pass": False}), False
    return row, True


def main(argv=None, runner=run, ask=input, say=print, spawn=Proc, clock=time.monotonic):
    shown = say
    say = lambda text: shown(inert(text))                     # noqa: E731  (arm output reaches the terminal inert)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", help="one kit task dir (instruction.md, environment/, tests/)")
    ap.add_argument("--n-run-pub", type=int, default=2)
    ap.add_argument("--out", help="results dir (default ./aob-smoke-<run id>); must not exist")
    ap.add_argument("--limit-a", help="org A's Console spend limit, as you set it (e.g. 5.00)")
    ap.add_argument("--limit-b", help="org B's Console spend limit, as you set it (e.g. 25.00)")
    ap.add_argument("--spent", help="both orgs' month-to-date usage, summed (0.00 for fresh orgs)")
    ap.add_argument("--limits-set", action="store_true", help="I set both orgs' Console spend limits")
    ap.add_argument("--go", action="store_true", help="the paid run (default: dry run, $0)")
    ap.add_argument("--install-aos", metavar="INSTALL_SH",
                    help="one time: install Agent OS into a fresh yesaos with the kit's install.sh (absolute path)")
    ap.add_argument("--subscription", action=argparse.BooleanOptionalAction, default=None,
                    help="each arm on its own subscription login (default); --no-subscription: the v1.5 metered "
                         "--task smoke")
    ap.add_argument("--api-key", action="store_true",
                    help="§1l: the A/B run on real API keys: each arm's claude through its apiKeyHelper (FOUNDER-STEPS-"
                         "api-keys.md); exclusive with --subscription/--no-subscription")
    ap.add_argument("--tasks", help="--subscription: a file of pack task ids, one per line")
    ap.add_argument("--pack", help="--subscription: the frozen pack dir (PACK.json sha256 3a148b86...)")
    ap.add_argument("--seed", type=int, help="the task order's seed (default: drawn, and recorded)")
    ap.add_argument("--swebench", metavar="DATASET_JSONL", help="§1k: SWE-bench Verified Run 1 on this dataset")
    ap.add_argument("--elig", metavar="ELIGIBILITY_JSON", help="--swebench: kit/swebench_elig.py's record")
    ap.add_argument("--ids", metavar="FILE", help="--swebench (proof kit): run exactly the ids in FILE, in order")
    ap.add_argument("--wall-cap-h", type=float, help=f"hard stop for the whole run (hours; default {WALL_CAP_H}, "
                                                     f"--swebench {SWE_WALL_CAP_H})")
    ap.add_argument("--task-timeout-min", type=float, default=TASK_TIMEOUT_MIN,
                    help="per task per arm (minutes); a timeout is a FAIL")
    ap.add_argument("--starting-model", default=STARTING_MODEL,
                    help=f"--subscription: the model BOTH arms start on (--model; default {STARTING_MODEL}); a model of "
                         "arm B's set with a price, recorded in run.json and every row")
    ap.add_argument("--test-runner-envs", default=None,
                    help="--swebench MEASURE-ONLY: a dir of per-task venvs (<id>/RESULT.json, <id>/venv); for a task marked "
                         "provisioned or provisioned-partial, ONE identical line 'To run tests, use <venv python>' is "
                         "appended to the problem statement in BOTH arms (a deviation from the frozen design; recorded)")
    ap.add_argument("--launcher", choices=LAUNCHERS, default="sudo",
                    help="--subscription: how each arm step starts: sudo (the code default; your macOS password once) or "
                         "ssh (the A/B run's documented launcher: key-only, BatchMode, to <arm>@localhost, never a "
                         "password prompt)")
    ap.add_argument("--arm-b-main-turns", help="--api-key (§1l.6a): the value arm B's proxy service env must carry for "
                    "HERO_ROUTE_MAIN_TURNS (default: the key must be ABSENT); compared inside the arm, never printed")
    ap.add_argument("--arm-b-shape-act", help="--api-key (§1l.6a): the value arm B's proxy service env must carry for "
                    "HERO_MAIN_SHAPE_ACT (default: the key must be ABSENT); compared inside the arm, never printed")
    ap.add_argument("--run4-asserts", action="store_true",
                    help="§1m: Run 4 on subscriptions: run the arm-B proxy env, upstream-credential (one subscription "
                         "account, no pool), MCP parity and served-credential checks (always on under --api-key)")
    ap.add_argument("--plan-tier", default=None,
                    help="§1m: the plan tier both arms' subscriptions are on, as the operator declares it (e.g. "
                         "max-20x); recorded in run.json as DECLARED, never verified (the kit reads no login)")
    ap.add_argument("--expect-mcp", choices=EXPECT_MCP, default=None,
                    help="--api-key (§1l.6b): the first task's init-event mcp_servers: none (default: both arms "
                         "empty) or any (the two arms equal)")
    a = ap.parse_args(argv)
    if a.subscription is False and (a.arm_b_main_turns is not None or a.arm_b_shape_act is not None or a.expect_mcp
                                    or a.plan_tier or a.run4_asserts):
        ap.error("--arm-b-main-turns, --arm-b-shape-act and --expect-mcp go with the A/B run (--api-key or "
                 "--subscription, §1l.6/§1m), not the --no-subscription --task smoke")
    a.expect_mcp = a.expect_mcp or "none"
    if a.api_key and a.subscription is not None:
        ap.error("--api-key and --subscription/--no-subscription are exclusive: pick one auth (§1l). $0.")
    if a.api_key and a.install_aos:
        ap.error("--api-key is the A/B run's auth, not an --install-aos option")
    a.subscription = True if a.subscription is None else a.subscription   # the A/B run path (§1f); --api-key: on keys
    TEST_RUNNER["envs"] = a.test_runner_envs
    if a.wall_cap_h is None:
        a.wall_cap_h = SWE_WALL_CAP_H if a.swebench else WALL_CAP_H
    if a.elig and not a.swebench:
        ap.error("--elig goes with --swebench")
    if a.swebench and (a.install_aos or not a.subscription):
        ap.error("--swebench runs on subscriptions only (not with --install-aos or --no-subscription)")
    if a.launcher != "sudo" and (a.install_aos or not a.subscription):
        ap.error("--launcher ssh runs on subscriptions only (not with --install-aos or --no-subscription)")
    if a.starting_model != STARTING_MODEL and (a.install_aos or not a.subscription):
        ap.error("--starting-model is the --subscription A/B run's setting (the metered smoke's reserves are priced "
                 f"at its pin {budget.PIN})")
    if a.install_aos:
        return install_aos(a, runner, say)
    if a.swebench:
        return swebench_run(a, runner, say, spawn, clock, ask)
    if a.subscription:
        return minimal(a, runner, say, spawn, clock, ask)
    if a.tasks:
        ap.error("--tasks runs on subscriptions only (drop --no-subscription)")
    if not a.task:
        ap.error("--task is required")
    if a.n_run_pub < 1:
        ap.error("--n-run-pub must be >= 1")
    task = load_task(a.task)
    rates = load_card(RATES)
    rid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(3)
    vals, typed_bad = typed_limits(a)
    org = typed_bad or per_org(rates, a.n_run_pub, vals)
    say(plan_text(task, a.n_run_pub, rates, rid, org))
    pair = sum((reserve(rates, arm, a.n_run_pub) for arm, _ in ARMS), D(0))
    if pair > BUDGET:
        say(f"REFUSED: the pair reserve {pair} > {BUDGET}. Nothing was run; $0 spent.")
        return 2
    if not a.go:
        say("DRY RUN: nothing was run; $0 spent. Add --limit-a --limit-b --spent --limits-set --go for the paid run.")
        return 0
    if not a.limits_set:
        say("REFUSED: set both orgs' Console spend limits first, then pass --limits-set. $0 spent.")
        return 2
    if org:
        say("REFUSED at the per-org check ($0):\n  " + "\n  ".join(org))
        return 2
    confirm = confirm_line(vals)
    say(f"Type this line exactly to start the paid run:\n{confirm}")
    if ask("> ") != confirm:
        say("REFUSED: the typed line did not match. Nothing was run; $0 spent.")
        return 2
    say("FOUNDER-STEPS step 1b: in BOTH arm workspaces (Console, Data residency) the allowed geos must include Global "
        f"and the default must be Global. When you have checked, type this line exactly:\n{GEO_LINE}")
    if ask(GEO_PROMPT) != GEO_LINE:
        say("REFUSED: the data-residency line did not match (step 1b not confirmed). Nothing was run; $0 spent.")
        return 2
    try:
        files = env_files(task)
        ensure_cmd()
    except Refused as e:
        say(f"REFUSED at pre-flight ($0):\n  {e}")
        return 2
    return guarded(runner, say, lambda: paid(a, task, rates, rid, vals, files, runner, say, spawn, clock))


def paid(a, task, rates, rid, vals, files, runner, say, spawn, clock):
    """The paid run, from the operator's password on. Always inside guarded(): the sudo ticket is dropped on any exit."""
    try:
        say("sudo will now ask for YOUR macOS password (sudo's own prompt). It asks again before a later step only if "
            "its ticket has expired, and once after each arm run starts (the wrapper drops the ticket then).")
        if runner([SUDO, "-v"], b"", None)[0] != 0:
            raise Refused("sudo -v failed: your password was not accepted")
        bad, start, upstream = [], {}, {}
        for _, user in ARMS:
            b, start[user], upstream[user] = preflight(runner, user)
            bad += b
        if bad:
            raise Refused("\n  ".join(bad))
    except Refused as e:
        say(f"REFUSED at pre-flight ($0):\n  {e}")
        return 2
    out_dir = Path(a.out or f"aob-smoke-{rid}")
    out_dir.mkdir(mode=0o700)
    ledger, rows, stop, invalid = Ledger(BUDGET - vals["spent"]), [], None, None
    for arm, user in ARMS:
        row = {"arm": arm, "user": user}
        rows.append(row)
        res = reserve(rates, arm, a.n_run_pub)
        try:
            ledger.admit(arm, res)
        except budget.Stop as s:
            row["grade"], stop = "not run (admission refused)", s.reason
            break
        gate = None
        try:
            changed = snap_changes(runner, start)
            if changed:
                raise Refused("; ".join(changed))
            gate = GATE(arm, str(out_dir / f"gate-{user}.jsonl"), upstream[user], rates).start()
            argv = SG.frozen_argv(task["instr"], MAX_TURNS) + [
                "--settings", json.dumps({"env": {"ANTHROPIC_BASE_URL": gate.url}})]
            try:
                o, cap, row["wall_s"] = agent(spawn, runner, user, {"verb": "run", "rid": rid, "argv": argv,
                                                                    "env": ENV, "files": files}, clock, gate)
            finally:
                gate.stop()
        except NotStarted as e:
            if gate is not None and gate.forwarded:             # a request left through the gate: it did start
                ledger.close(arm, max(res, gate.known()))
                row["grade"], row["cost"] = "not graded", f"{max(res, gate.known())} (charged)"
                stop = invalid = f"arm {arm}: no start line, yet the request gate forwarded a request; charged"
                break
            ledger.close(arm, 0)
            row["grade"], row["cost"] = "not started", "0 (reserve released)"
            stop = f"arm {arm}: not started ($0, the reserve released): {e}"
            break
        except Refused as e:
            ledger.close(arm, 0)
            row["grade"], stop = "not run", f"arm {arm}: refused before the run ($0): {e}"
            break
        except Exception as e:
            ledger.close(arm, res)                                  # it may have started: the reserve stays charged
            row["grade"], row["cost"] = "not graded", f"{res} (charged)"
            stop = f"arm {arm}: unexpected error {type(e).__name__}: {e}"
            invalid = stop if gate is not None else None
            break
        try:
            (out_dir / f"stream-{user}.jsonl").write_bytes(o)
            results, models = parse_stream(o)
            usage = (results[-1].get("modelUsage") if results else None) or {}
            row["models"] = models + [m for m in (usage if isinstance(usage, dict) else {}) if m not in models]
            row["turns"] = results[-1].get("num_turns") if results else None
            row["gate"] = {"forwarded": gate.forwarded, "refused": gate.refused, "known": str(gate.known())}
            try:
                if gate.stopped:
                    raise Invalid(f"the request gate stopped the run: {gate.stopped}", max(res, gate.known()))
                unseen = sorted({i for i in map(message_id, o.splitlines()) if i and i not in gate.ids})
                if unseen:
                    raise Invalid(f"a request bypassed the request gate: assistant message(s) {', '.join(unseen[:3])} "
                                  "were never forwarded by it", max(res, gate.known()))
                if cap:
                    raise budget.Stop(f"stopped at {cap}; the reserve stays charged", res)
                cost = max(settle(results, res, rates, arm, models), gate.known())
            except budget.Stop as s:
                ledger.close(arm, s.charged)
                row["cost"] = f"{s.charged} (charged)"
                stop = f"arm {arm}: {s.reason}"
                invalid = stop if isinstance(s, Invalid) else None
                break
            ledger.close(arm, cost)
            row["cost"] = str(cost)
            try:
                changed = snap_changes(runner, start)
                if changed:
                    raise Refused("; ".join(changed))
                g, why = grade_arm(runner, user, rid, task, out_dir)
            except Refused as e:
                row["grade"], stop = "not graded", f"arm {arm}: grading refused: {e}"
                break
            row["grade"] = f"{g} ({why})" + (" — SEC-03: self-graded in the arm's user" if g == "PASS" else "")
        except Exception as e:                                      # P2-4: the report is still written, with the hint
            if arm in ledger.out:
                ledger.close(arm, res)
                row["cost"] = f"{res} (charged)"
            row.setdefault("grade", "not graded")
            stop = f"arm {arm}: unexpected error {type(e).__name__}: {e}"
            break
    rows += [{"arm": arm, "user": user, "grade": "not run"} for arm, user in ARMS[len(rows):]]
    (out_dir / "smoke-report.md").write_text(inert(report_text(task, rid, a.n_run_pub, rows, ledger, stop, vals,
                                                               invalid)))
    (out_dir / "smoke-results.json").write_text(json.dumps(
        {"run_id": rid, "task": task["id"], "n_run_pub": a.n_run_pub, "spent_settled": str(ledger.spent),
         "limits": {k: str(v) for k, v in vals.items()}, "geo_confirmed": GEO_LINE, "stopped": stop,
         "smoke_valid": invalid is None,
         "invalid": invalid, "arms": rows}, indent=1, default=str))
    say(("INVALID: " if invalid else "") + f"{'STOPPED: ' + stop if stop else 'DONE'}. Settled ${ledger.spent}. "
        f"Report: {out_dir / 'smoke-report.md'}" + (". Check `ps -U noaos` and `ps -U yesaos`." if stop else ""))
    return 3 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
