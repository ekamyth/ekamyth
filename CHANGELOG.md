# Changelog

Newest first. Each entry lists what changed for you, in plain words.

## 18.2.5 (0.1.37rc8) — 2026-12-14

548 changes were merged into our codebase between 18.2.4 and 18.2.5; about 50 of them change what you see and use.

**New models**
- Fable 5.2 is now supported.
- The cost meter now prices 16 more models: GPT-6.2 Astra and Sol, GPT-6.1 Sol and Terra, GPT-5.5, 5.4 and 5.2 Pro, GPT-5 Search, Gemini 4 Carbon, Neon, Hydrogen and Argon, Gemini 3.8 and 3.6 Flash, Omni 1.2 Flash and Gemini 3.1 Flash Lite. Cached input is priced too. Where a provider lists no price, it says "no price" instead of $0.00.

**Agents can't approve for themselves**
- Approving a held action, and changing or revoking an agent's autonomy, need a person. A request made by an agent is refused.
- The Brain no longer sends secret-shaped text from a saved run, or an internal machine identifier, to your model provider.
- With telemetry switched off, nothing starts that could send it.

**Safety checks: fewer false holds, nothing weakened**
- Fewer harmless commands are held for your approval.
- A commit message that contains `$`, a backtick or a lone `/` is no longer mistaken for a file path and refused.
- A relative path with `*` in it is no longer mistaken for a read of another program's environment.
- An ordinary Python edit that reads a file, changes the text with `.replace` on a later line and writes it back is no longer refused. A very long Python one-liner can no longer stall the check: past a fixed limit it is held for you.
- Writing quoted text to an ordinary file is no longer refused, unless that file could later be run, or the text contains an apostrophe (see Known issues). Shell comments such as `# it's` no longer cause false refusals.
- In Codex, a plain read of named, non-secret files in your Agent OS home is no longer held.
- When a check runs out of time after it has already found a reason to refuse, it keeps the refusal instead of reporting that it could not finish.
- When Agent OS refuses a call, it names your next step. `hero govern level` shows the posture you are really in.
- In Codex, text an agent types into a running command now goes through the same dangerous-command check as the command itself.
- On Linux, a command that names a process's environment file (`/proc/<pid>/environ`, where the keys a program started with can sit) is refused, including the agent's own.

**Cost you can trust**
- Calls paid for by your subscription show as a list-price estimate, not as money you spent.
- Demo rows never count toward your spend.
- `hero route census` gives an exact 24-hour call count, and explains an empty log when the proxy runs in the foreground.
- `hero route --classes` refuses a damaged meter instead of showing an empty mix. The usage report checks `--days` and `--source`, and its rate card covers the models you actually used.
- A local model call with no tokens is recorded at $0.

**Install and setup**
- The installer refuses to install in the Mac's Guest login, which erases everything at logout, and says so in one sentence. Install from your own Mac user account.
- When a Python package step fails, the installer shows the real error instead of hiding it.
- The installer never compiles packages from source on your machine.
- The installer stops with an error if it can't download its file list, instead of carrying on.
- `hero setup --proxy` accepts `localhost` and `[::1]` and points your agents at the address the proxy really listens on.
- When an agent's route points at a stopped proxy, `hero setup` prints the fix command with that route's own port.
- `hero setup` no longer says "proxy not running?" while the proxy is answering, and reports a route as written only when it really was.
- `hero setup --undo` can no longer hang on the system's service manager.
- Redeeming an Install id names the real error (403, 404 or a server error).
- `hero models setup` asks before it starts Ollama, not only before it downloads or installs anything, and refuses an unsupported model before installing anything.

**Brain, trace, attest and backup**
- `hero brain resume` prints readable lines (`--json` keeps the full bundle), and when Brain is not set up it says which default files load.
- A Hero block you edited by hand is kept, not overwritten.
- `hero trace show` shortens long step lists and points to `--json` for the full list. Trace and route reads no longer time out on a busy machine.
- `hero attest export` works on a machine where Codex hooks ran (it used to refuse with "sealed record contains private content"), and `--since` checks its date.
- `hero backup` prints the archive's sha256, restores into the right home when `HERO_HOME` is set, and states that credentials are not included.
- The MCP server enforces the JSON-RPC rules, caps an incoming request at 4 MiB, and has `hero mcp serve --help`.

**Your Agent OS home**
- `hero status` tells you, the person, when your Agent OS home has been moved with the `HERO_HOME` override: agent and person records are not kept apart there. Your agents' own status does not show this.

**Codex**
- When the model provider fails or cuts short a Codex response, Agent OS reports the provider's reason instead of a generic stream error.

**Smaller fixes**
- `--json` is honoured, or clearly refused, on `hero features` and `hero schedule run`. `hero schedule` refuses arguments it does not take.
- `hero record add` refuses an empty field or value.
- Views show "unknown" or "?" where a number isn't known, instead of a false 0.
- The `hero verdict` retry hint no longer shows a dollar amount.

**Known issues**
- The three known issues from 18.2.4 have no verified fix in this release: in some cases an agent can lift its own pause; `hero kill` can fail when `/usr/sbin` is not on your PATH; and `hero ps` can show a paused session as "open". Until a fix ships, use kill rather than pause, start Agent OS from a normal Terminal window, and treat "open" in `hero ps` as possibly paused.
- A process-environment read spelled indirectly (built at run time, or with unusual quoting) is not yet refused; a fix is in progress.
- Text with an apostrophe inside double quotes can still be refused in some commands (for example `echo` or `gh pr create`); a fix is in progress.

- **To update,** re-run the installer: `curl -fsSL https://install.ekamyth.ai/install.sh | sh`

## 18.2.4 (0.1.37rc7) — 2026-12-08

**Kill means kill: stop, pause and see your agents**
- `hero ps` lists the agent sessions running on your machine and shows each one's state: running, paused or ended.
- `hero pause <session>` holds a session: it can't take its next step until you resume it, and its conversation is kept. `hero resume <session>` lets it continue.
- `hero kill <session>` ends a session for good. Ekamyth first revokes the session, so its model calls are refused, then stops the agent's processes. A killed session cannot be resumed.
- These controls work for Claude Code and Codex sessions running through the Ekamyth Runtime.
- More: https://ekamyth.ai/blog/kill-means-kill

**Known issue**
- An agent that is running code on your machine can, in some cases, still lift a pause you placed on it and carry on working. This release closes most of those routes; some remain. Pausing also does not stop programs the agent has already started. This issue does not affect kill: a killed session cannot be resumed. A fix is planned for the next release. Until then, if you need an agent to stop, use kill rather than pause.

**Also in this release**
- Rules: a rule like "Never edit files under src/generated." now blocks as written; a trailing full stop used to stop it from matching.
- Rules: `hero init` and `hero codify` show each rule's status with clearer labels.
- Rules: checking your rules on each tool call is cheaper.
- `hero attest verify` re-checks every recorded step, so an edited record shows as altered instead of verified.
- `hero run` warns when your session shares a runtime it didn't start, and tells you how to keep your own running.
- `hero setup` asks Codex for its details once per run instead of up to five times.
- Monitor shows a plain next step instead of an error code when a panel can't load; its 30-day routing line stays correct across a daylight-saving change.
- The Portal's Agent view shows who made each call.
- The Claude Code stop-hook log is size-capped.
- The CLI and setup now call the runtime "Ekamyth Agent OS".
- **To update,** re-run the installer: `curl -fsSL https://install.ekamyth.ai/install.sh | sh`

## 18.2.3 (0.1.37rc6) — 2026-12-03 (routing update)

**Savings that hold through a fix**
- When a short fix session hits an error and recovers, Agent OS now keeps it on the model it chose for the fix, so the savings hold through the whole job.
- Small background calls, such as naming a session, now go to the lightest model that fits.
- **To update,** re-run the installer: `curl -fsSL https://install.ekamyth.ai/install.sh | sh`

## 18.2.3 (0.1.37rc5) — 2026-12-01

**More outcome for every dollar**
- Agent OS now routes more of your work to get the best outcome for each dollar you spend, starting with short fix sessions.
- Verdicts are clearer too.
- **To update,** re-run the installer: `curl -fsSL https://install.ekamyth.ai/install.sh | sh`

## 18.2.2 (0.1.37rc4) — 2026-11-30 (security update)

- **MCP security hotfix:** a customer reported MCP advisories on the SDK version we shipped, so we raised it.
- **MCP SDK updated:** Agent OS now requires the MCP SDK `mcp==1.30.0`, up from 1.28.1. Version 1.28.1 has five published security advisories, all fixed in 1.30.0.
- **What changed:** the MCP dependency moves to 1.30.0, the version that addresses the reported advisories. Upgrade to get it.
- **Nothing else changed.**
- **To update,** re-run the installer: `curl -fsSL https://install.ekamyth.ai/install.sh | sh`

## 18.2.1 (0.1.37rc3) — 2026-11-30

**Better model choice for Claude Code**
- Agent OS now picks the model for your Claude Code main conversation based on evidence, the same as for your other calls.
- Each receipt shows the model that served the call.

**Steadier main conversations**
- Once a main conversation settles on a model, it stays there by default, which protects your prompt cache.

**Faster commands on upgraded installs**
- `hero health`, `hero trace` and `hero route` no longer slow down or time out on installs with a long history.

**Hooks finish on time**
- Agent OS's rule and trace hooks now finish within their time budget, instead of waiting up to about two minutes.

**Clearer reports**
- When nothing moved in the window, the route report says so plainly.

**Monitor and Brain fixes**
- Recent receipts and their verdict come from one consistent read, and a deleted record is never shown as verified.
- Held rows use the final wording only when no decision is pending.
- Brain shows the same saved threads as `hero brain`.
- Traces points you to `hero trace list` when this build doesn't include Deliver.

**Intel Mac install**
- The installer now works on Intel Macs. It uses a plain virtual environment when pipx isn't available, and never compiles from source.
- It stops with a clear message when no ready-made package fits.
- When an install step fails, the installer hides credentials from the error lines it shows.

## 0.1.37rc2 — 2026-11-29

### What's new

**Your model, by default**
- Our aim is the most verified outcomes per dollar you spend. Agent OS works several levers toward it, such as choosing the model for each call based on evidence and protecting your prompt cache. It weighs the whole cost of a change, not just the price of a model, and how it uses these levers improves as our evidence grows.
- Each receipt shows the model that served the call.
- If your chosen model's usage limit is reached, you'll see your provider's usage-limit message, as you would without Agent OS.

**Prompt cache**
- When Claude Code adds a system message partway through a conversation, Agent OS keeps it where Claude Code put it, so your prompt cache is not lost.
- Prompt-cache writes through Agent OS use the same cache lifetime as they do without Agent OS.

### Safer

**What govern does by default**
- By default, Agent OS stops only a short list of catastrophic command shapes, such as `rm -rf` and force-push. Other destructive commands run and are recorded. Use a sandbox for unattended runs.
- In the default builder setup, no approval can release a credential read. The enterprise setup doesn't have this protection yet.
- A plain hex digest, such as a sha256 checksum, no longer causes a refusal by itself.
- Folders such as `~/hero-archive` or a project's `hero/` folder are no longer mistaken for Agent OS's own home folder.

**Proof of what ran**
- `hero attest verify` checks the runtime record.
- `hero attest verify`, the `hero attest` summary and the attest tool in the Agent OS MCP server now detect an edited stored decision in the record they check, and report it.
- When the runtime record is missing or edited, `hero health`, `hero status`, Ekamyth Monitor and Ekamyth Portal do not present it as VERIFIED.
- Only Agent OS proxy entries that the independent Ekamyth witness countersigned are anchored. Govern, hook and MCP entries are recorded locally and are not witnessed.

**Money figures**
- Savings and spend are estimates at public list prices unless you enter your own rates in Control.

### Known limits

**Proof and govern**
- A fully rewritten local record that the witness never countersigned can't prove its original contents.
- The `hero health` attest check covers the newest 15,000 runtime entries. Run `hero attest verify` to check all of them.
- A program running as your user can write the local enforcement-level grant file and set the matching switch to turn govern off.
- In an unattended run, an unanswered "ask once" acts as a block.
- A long program written inline in a command may be held as unreadable.
- Text inside quotes or a heredoc that only mentions a dangerous command may still be refused.
- An agent can start another agent with your promoted rules switched off for that agent. Built-in safety checks still apply. Use a sandbox for unattended runs.

**Performance and platforms**
- Installs upgraded from an earlier version with a long history can see `hero health`, `hero trace` and `hero route` take minutes or time out. Fixed in 0.1.37rc3.
- On Codex's non-streaming path, Agent OS doesn't yet pass along your provider's usage-limit headers; the streaming path does.
- For Codex, keeping a new conversation on an account with a warm prompt cache is not yet verified.
- On macOS, a routing history over 1 GB can't be listed yet.

**Other**
- Agent OS adds a small amount of session context, its memory and your registered rules, at the start of each session.
