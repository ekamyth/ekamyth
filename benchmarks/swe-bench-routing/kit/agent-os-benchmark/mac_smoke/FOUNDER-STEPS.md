# Mac A/B $30 smoke: the operator's steps, in order (v1.5)

You run everything below from YOUR own macOS admin account, in Terminal, from the repo checkout. The two arms are the
standard users `noaos` (arm A, no Agent OS) and `yesaos` (arm B, Agent OS). Nothing here changes the system: no sudoers
file, no root-owned install, Remote Login stays off. sudo asks for YOUR password at its own prompt. NEVER change sudo's
timeout for this (no sudoers file, no `timestamp_timeout`): the wrapper re-validates its ticket before every step
instead, and sudo asks you again only when its own 5-minute ticket has expired.

Use a FRESH Terminal window for each wrapper command (no sudo ticket from earlier work), and close it afterwards. The
wrapper drops its sudo ticket (`sudo -k`) on every way out: done, refused, an error, Ctrl-C, or the window closing. If
it ever prints `WARNING: sudo -k failed`, run `sudo -k` yourself, then close the window.

Everything an arm wrote is DATA: `stream-*.jsonl`, `junit-*.xml`, the report's tables and anything under
`/Users/<arm>/`. Never run, `source` or `eval` it, never paste it into a shell, and open it with `less` (which shows
control characters), not `cat`. The wrapper prints arm output with control characters escaped.

## 1. Console spend limits FIRST
Both arms START on `claude-fable-5-2` (2026-11-23). At that start this $30 metered smoke does not fit: at
`--n-run-pub 1` arm A's reserve is $16.32768 and arm B's $20.40960, $36.73728 together, over $30.00000, so the wrapper
refuses at $0 for every `--n-run-pub` (no limits you can type pass step 3). The subscription A/B run
(`repro/README.md`) has no reserve and is not affected. The steps below document this blocked legacy smoke; do not run it with the current cap.
1. Set each org's Console spend limit (org A: noaos's key; org B: yesaos's key).
2. Note each org's month-to-date usage. Their sum is `--spent` below (`0.00` for fresh orgs).
3. The wrapper refuses unless arm A's reserve ($16.32768 at N = 1) ≤ org A's limit, arm B's reserve ($20.40960 at
   N = 1) ≤ org B's limit, and the two limits sum to ≤ $30.00000 − spent. During a run, these provider-enforced
   limits are the binding spend guarantee.

## 1b. Data residency: Global, in BOTH arm workspaces
In each arm's workspace (org A's and org B's: Console → Data residency), check that the allowed inference geos include
**Global** and that the default inference geo is **Global**. An org that once opted out of global processing was set
to allowed `["us"]` with default `us`: change it, or stop and report it. Every request the wrapper's gate sends to a
4.6+ model says `inference_geo: "global"` itself (none to Haiku 4.5, which refuses the field); the workspace default
is the fallback. `us` costs 1.1x, so the gate refuses it before it is sent and stops the smoke (INVALID) if a response
shows any geo other than global. After the spend line, the paid run asks you to type, at `geo> `, exactly:

    I checked Data residency in both arm workspaces: the allowed inference geos include Global and the default inference geo is Global

Anything else refuses at $0. The line you typed is recorded in `smoke-results.json` and the report.

## 2. Each arm, once ($0)
For yesaos, do §3 (the Agent OS install) FIRST, on a fresh yesaos, then this section: the install refuses unless every
startup file and the settings file is absent or empty.
1. Claude Code 2.1.330 installed by the native installer as that arm, so it is at `/Users/<arm>/.local/bin/claude`,
   and the arm's key in `/Users/<arm>/.claude/settings.json` (mode 0600, owned by the arm). The wrapper never reads it;
   the arm's own command only hashes it for the snapshot.
2. The pinned pytest, one command per arm (Command Line Tools python, a target dir in the arm's home):

       sudo -u noaos /usr/bin/env -i HOME=$(echo ~noaos) PATH=/usr/bin:/bin /usr/bin/python3 -I -m pip install --isolated --only-binary=:all: --disable-pip-version-check --target ~noaos/aob-pytest pytest==8.3.5
       sudo -u yesaos /usr/bin/env -i HOME=$(echo ~yesaos) PATH=/usr/bin:/bin /usr/bin/python3 -I -m pip install --isolated --only-binary=:all: --disable-pip-version-check --target ~yesaos/aob-pytest pytest==8.3.5

   Then run `sudo -k`. The pre-flight refuses if pytest is missing there or is not exactly 8.3.5. `--isolated` makes
   pip ignore environment variables and your/the arm's pip config; `--only-binary=:all:` installs wheels only, so no
   package's build script runs. It is not `--require-hashes`: that needs a requirements file pinning pytest AND every
   dependency it pulls in for this Mac's Python, by wheel hash, and the kit has none (none can be measured offline).
3. The checkout must be readable and traversable by both arms but writable only by you: your home, the checkout and
   `agent-os-benchmark/mac_smoke/cmd/` not group- or other-writable, no ACL granting an arm write, and nothing in
   `cmd/` but `aob-arm`. Before EVERY step the wrapper walks the whole path (the command, every parent up to /,
   `/usr/bin/python3` and the file it resolves to) and the command itself checks, as the arm, that the arm can write
   none of it: the command, its directory, every parent, the interpreter and every module it has loaded. Anything
   writable, or anything that cannot be checked, refuses with the path named.

4. The $0 proof that no arm process keeps your terminal, once per arm, from the checkout (`noaos` shown; then the
   same two commands with `yesaos`):

       sudo -u noaos /usr/bin/env -i HOME=$(echo ~noaos) PATH=/usr/bin:/bin:/usr/sbin:/sbin /usr/bin/python3 -IS -c 'import os; os.open("/dev/tty", 2)'
       sudo -u noaos /usr/bin/env -i HOME=$(echo ~noaos) PATH=/usr/bin:/bin:/usr/sbin:/sbin /usr/bin/python3 -IS -c 'import os, sys; g = {"__name__": "aob"}; exec(open(sys.argv[1]).read(), g); g["detach"](); os.open("/dev/tty", 2)' "$PWD/agent-os-benchmark/mac_smoke/cmd/aob-arm"

   The first is the control: sudo alone leaves the arm your terminal, so it opens `/dev/tty` and prints nothing. The
   second runs the command's own detach() first, as every check and run step does: it MUST fail with
   `OSError: [Errno 6] Device not configured: '/dev/tty'`. Anything else (no error, or `aob-arm refused`): STOP, do
   not run the smoke, and report it. Then run `sudo -k`.

## 3. Install Agent OS into yesaos FIRST, on a fresh yesaos ($0)
1. Stage the kit in a directory YOU own and only you can write (not a shared directory that every user can write), holding
   exactly the kit's `install.sh` and its one `ekamyth-*.whl`, e.g. `/Users/<you>/aob-kit/`.
2. Run, before Claude Code, the key, the settings file or pytest exist for yesaos:

       python3 agent-os-benchmark/mac_smoke/run_pair.py --install-aos /Users/<you>/aob-kit/install.sh

   It checks the kit (no link, yours, not writable by others, nothing else in it), asks for your password, checks as
   yesaos that every startup file and `~/.claude/settings.json` is absent or empty, then runs exactly:

       sudo -n -u yesaos /usr/bin/env -i HOME=$(echo ~yesaos) SHELL=/usr/bin/false PATH=/usr/bin:/bin:/usr/sbin:/sbin /Users/<you>/aob-kit/install.sh

   No model call. `SHELL=/usr/bin/false` means the installer's new-terminal check (which
   starts `$SHELL -l -i`) starts no shell and reads no startup file of yesaos: it prints `available NOT YET` on
   purpose. The wrapper prints the installer's output when it ends. If the installer stops at `proceed? [y/N]` (it asks
   only before installing a Python or a package manager), its question is in that output: answer `N`, read it, and
   decide before re-running.
3. The $0 proof that the installer took its uv path, not pipx: in the output the wrapper prints, there must be an
   `installed (uv)` line and no line naming pipx (`installed (pipx)`, `pipx present`, `pipx installed`). On the uv
   path install.sh fetches uv itself (`curl … | sh`, into ~yesaos/.local/bin); the pipx path would
   run `pipx ensurepath`, which edits yesaos's startup files. If pipx shows: STOP, reset yesaos (§7) and
   report it.
4. Delete the kit directory afterwards.
5. v1.4: before the dry run, yesaos's `~/.claude/settings.json` must set `env.ANTHROPIC_BASE_URL` to Agent OS's
   loopback proxy (`http://127.0.0.1:<port>`), and its `~/.claude.json` must name no MCP server. The pre-flight
   refuses otherwise; it refuses noaos if its settings set a base URL or its `~/.claude.json` names an MCP server.

## 4. The dry run ($0)

    python3 agent-os-benchmark/mac_smoke/run_pair.py --task <kit task dir> --limit-a 5.00 --limit-b 25.00 --spent 0.00

It prints the plan, the reserves, the per-org check and every step's command line, and runs nothing.

## 5. The paid run

    python3 agent-os-benchmark/mac_smoke/run_pair.py --task <kit task dir> --limit-a 5.00 --limit-b 25.00 --spent 0.00 --limits-set --go

1. Type the printed line exactly (it carries your typed limits), then the step 1b line at `geo> `.
2. sudo asks for your password at the start. Before every later step the wrapper re-validates the ticket: if it
   has expired (sudo's own 5 minutes), sudo asks again. The wrapper drops the ticket (`sudo -k`) right after each arm
   run starts, so sudo asks once more after each run (stay at the keyboard); nothing keeps the ticket alive. If you
   do not type it, or sudo still says a password is required, that step is NOT RUN, nothing after it runs or is
   billed, and the wrapper names the step. The pre-flight ($0) then checks, per arm: the command's digest and
   ownership, Claude Code exactly 2.1.330, every flag the wrapper uses in `claude --help` (or, for a value flag
   2.1.330 hides there, like `--max-turns`, its no-value parse probe: $0, no model call), pytest 8.3.5, nothing
   writable, and the startup-file snapshot. Any refusal is named and costs $0. The per-org limit check has already refused before this
   if a limit is too low: no arm step runs.
3. Keep the terminal open: A runs, is graded, then B. The 200-turn and 3600 s caps are kept by the wrapper. Both
   arms' startup files and settings are re-checked before every run (including between A's run and B's) and every
   grading; any change stops the smoke there.
4. NEVER log in interactively into an arm after a run (it would run that arm's startup files as that arm).
5. v1.5: each run goes through the wrapper's own loopback request gate (Claude Code's `--settings`): one request at
   a time; a request over 180,000 tokens, outside the arm's models, asking for the 1M context, fast mode (`speed`) or
   a geo other than global, or a Haiku 5.5 request over 100,000 tokens is refused unsent; a response not billed at
   standard speed and global geo, a served model outside the arm's set, a billed 1M-window or over-100k Haiku 5.5 row,
   a missing or cut-off usage, or a request that skipped the gate stops the smoke and marks it **INVALID** (exit 3;
   the report says so under its heading). An INVALID smoke is not a result: preserve its report and resolve the failure before continuing.
6. After any cap stop, or a Ctrl-C: `ps -U noaos` and `ps -U yesaos`; anything still running is reported, then ended
   by you.

## 6. At least 30 minutes after the run
Download each org's usage export, per key, unfiltered, for the run window, and do the cross-check at the end of
`smoke-report.md` (2%).

## 7. Before the published run
Reset yesaos to a fresh user (the install in §3 refuses a yesaos whose startup files or settings file are not absent
or empty), and remove the kit's workspace and pytest directories (aob-arm's `WS_ROOT` and `PYTEST_DIR`, under the arm's home) from noaos.
