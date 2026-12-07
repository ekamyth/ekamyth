# Changelog

Newest first. Each entry lists what changed for you, in plain words.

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
