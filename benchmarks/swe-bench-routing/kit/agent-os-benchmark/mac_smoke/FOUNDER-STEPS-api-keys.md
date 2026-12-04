# The A/B run on real API keys: the operator's steps (run_pair.py §1l, v1.11)

This procedure uses real API keys, not subscriptions, so the bill shows how much money each
arm spent. Each arm has its own key in its own Console workspace. Each arm's Claude Code gets its key through its
`apiKeyHelper` setting, which reads the key from that arm's own login keychain. Two consequences:

- **You type each key once, at `security`'s own prompt.** It never appears on a command line, in shell history or in a
  file.
- **The kit never reads a key.** It checks only that the `apiKeyHelper` setting is exactly the expected string, and it
  reads only the keychain item's two non-secret attributes: the label (the Console key NAME) and the comment (the
  WORKSPACE name). Those two go into `run.json`, so you know which workspace to read in the Console.

The arms are `noaos` (arm A) and `yesaos` (arm B). The steps are the same for both. Do every step for `noaos`, then
again for `yesaos`, replacing `noaos` with `yesaos` everywhere.

## 0. In the Console (once per arm)
1. Create one workspace per arm, for example `ab-noaos` and `ab-yesaos`. Each arm needs its OWN workspace: the kit
   refuses at $0 if both arms show the same workspace or the same key name.
2. In each workspace, create one API key with a name that is different from the other arm's key, for example
   `Ekamyth AB noaos`.
3. On each workspace, set a spend limit of **$25** (2026-11-27). This is the binding $ cap while the run is
   going. The run will not start without `--limits-set`.
4. In each workspace, open Data residency. The allowed geos must include **Global**, and the default must be
   **Global**. The run asks you to confirm this by typing a line.

## 1. Create the keychain item, in that arm's login keychain
Open a Terminal window and switch to the arm. `su` asks for the **arm's** macOS password:

```sh
su - noaos
security default-keychain
```

The second command must print noaos's own login keychain, `"<noaos's home>/Library/Keychains/login.keychain-db"`. If it prints anything else, or an
error, STOP (see "If the probe fails" below).

```sh
security unlock-keychain ~/Library/Keychains/login.keychain-db
security add-generic-password -a noaos -s ekamyth-ab-noaos -l "Ekamyth AB noaos" -j "ab-noaos" -T /usr/bin/security -w
```

- `unlock-keychain` asks for noaos's macOS password if the keychain is locked.
- In `add-generic-password`, replace `"Ekamyth AB noaos"` with the key's exact NAME in the Console and `"ab-noaos"` with
  its WORKSPACE name.
- `-w` comes LAST and has no value, so `security` asks `password data for new item:`. Paste the key there, then paste it
  again at `retype password for new item:`. It is not echoed.

## 2. Set apiKeyHelper in that arm's Claude Code settings (still as the arm)
This one-liner keeps every other key in `~/.claude/settings.json`. That matters on `yesaos`: its
`env.ANTHROPIC_BASE_URL` (the Agent OS proxy) must stay as it is.

```sh
/usr/bin/python3 -c 'import json, pathlib; p = pathlib.Path.home() / ".claude" / "settings.json"; d = json.loads(p.read_text()) if p.exists() else {}; d["apiKeyHelper"] = "/usr/bin/security find-generic-password -s ekamyth-ab-noaos -w"; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(d, indent=2) + "\n")'
/usr/bin/python3 -c 'import json, pathlib; print(json.loads((pathlib.Path.home() / ".claude" / "settings.json").read_text()).get("apiKeyHelper"))'
exit
```

The second command must print exactly `/usr/bin/security find-generic-password -s ekamyth-ab-noaos -w`, the string
the kit checks for. If you prefer to edit by hand, add only this key to the file's top-level object:
`"apiKeyHelper": "/usr/bin/security find-generic-password -s ekamyth-ab-noaos -w"`.

Leave the arm's subscription login in place. Claude Code's documentation puts `apiKeyHelper` ahead of a subscription
login, but the kit cannot check, before the run, which one Claude Code actually uses (`run_pair.py` §1l.2a). Each row
records the `apiKeySource` value from the stream's init event, if the stream has one. After the first task, check that
both arms' rows show the helper, and check that the Console shows usage in BOTH workspaces.

## 3. Probe: one command per arm, from YOUR account, through the kit's launcher
Run `sudo -v` first, so `sudo -n` has a ticket. Then run the probe. It never prints the key: the key goes to
`/dev/null`, and only OK or FAILED is printed.

```sh
sudo -n -u noaos /usr/bin/env -i HOME=$(echo ~noaos) PATH=/usr/bin:/bin:/usr/sbin:/sbin /usr/bin/security find-generic-password -s ekamyth-ab-noaos -w >/dev/null 2>&1 && echo "helper OK" || echo "helper FAILED (keychain locked or item missing)"
```

If the run uses `--launcher ssh` (as Run 2 and Run 3 did), also probe through the ssh launcher:

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes noaos@localhost '/usr/bin/env -i HOME=$HOME PATH=/usr/bin:/bin:/usr/sbin:/sbin /usr/bin/security find-generic-password -s ekamyth-ab-noaos -w >/dev/null 2>&1' && echo "helper OK" || echo "helper FAILED (keychain locked or item missing)"
```

### If the probe fails: STOP
If the probe prints `helper FAILED`, the most likely cause is that the arm's login keychain is locked or cannot be
reached under `sudo` / `env -i` (or under ssh). **STOP; resolve the keychain/launcher failure before continuing.** Do not work around it. There are two
fallbacks: a per-arm keychain unlocked only for the run window, or a 0600 key file read by the helper. Which one to
use is your decision, and the kit implements neither today.

## 4. The run
Dry run first. It prints the plan and which checks are ON and OFF under `--api-key`, and it spends $0. These are the
same 20 instances as Runs 2 and 3: `RUN1-IDS.txt`, sha256 `626a5231…`, used unchanged.

```sh
python3 agent-os-benchmark/mac_smoke/run_pair.py --swebench ~/aob-run/swe/verified.jsonl --elig ~/aob-run/swe/eligibility.json --ids ~/aob-run/swe/RUN1-IDS.txt --launcher ssh --api-key
```

Then the real run: the same command plus `--limits-set --go`. Before task 1, the kit asks you to type the Data
residency line. Its pre-flight then refuses at $0 if any of these holds:
- either arm's `apiKeyHelper` is not exactly the string from step 2;
- either keychain item is missing, or has no label or no comment;
- the two arms share a key name or a workspace.

`--api-key` cannot be combined with `--subscription` or `--no-subscription`.

### The 3-task SMOKE first (§1l.7, the gate before any paid Run 4; 2026-11-27)
Use a preselected three-task smoke set with one explicitly designated fix-scoped task (run the same command with
`--ids <a 3-id file>` instead of `RUN1-IDS.txt`), then check it at $0 (it reads the saved streams only):

```sh
python3 agent-os-benchmark/mac_smoke/smoke_check.py <smoke out dir> --fix-task <the fix-scoped task id>
```

It prints one status per cell for arm B (Agent OS). These are the cache cells, and the check reads mechanics only:
- **TASKS:** exactly 3 complete pairs.
- **SONNET-MOVE:** every main call of the fix-scoped task was served by `claude-sonnet-5-5`.
- **(a) BREAKS:** 0 mid-task breaks. For consecutive main calls on the same served model, the later call's cache read
  must be at least the earlier call's read plus its write; any shortfall is a break, with its call index.
- **(d) SONNET:** the same rule on Sonnet-served pairs, reported apart and not counted in (a).
- **(e) WARM:** call 1 of each task after the first read cache. A miss is KNOWN (first-turn race), not a failure,
  until the warm-pick lands.
- **(b) NO-BETA** and **(c) HOIST:** NOT MEASURED. The kit can't see the outbound system index or a hoist-retry reason.

It also reports model switches, the served model by call kind and the cache-write TTL split (5m / 1h, or
"ambiguous"). It exits 0 only when TASKS, SONNET-MOVE and (a) pass. **SMOKE FAIL = no Run 4.**

### Run 4: more checks (run_pair.py §1l.6, v1.12)
They print names, counts, times and opaque tokens only, never a value.
- **Arm B's proxy service env** ($0, before task 1). As yesaos, the kit reads the Agent OS proxy's LaunchAgent plist
  (`com.ekamyth.hero-proxy`) and prints only the names of its `EnvironmentVariables`. It refuses if:
  - a key matching `HERO_ROUTE_*FLOOR*` has a non-empty value. Empty means off, so the stock install's empty
    `HERO_ROUTE_CODEX_AGENTIC_FLOOR_TIER` passes. The arm returns only "empty" or "non-empty".
  - `HERO_ROUTE_MAIN_TURNS` or `HERO_MAIN_SHAPE_ACT` is not as you declared it. If you do not pass
    `--arm-b-main-turns` or `--arm-b-shape-act`, that key must be absent. If you do pass one, the arm compares the
    value with yours and returns only "equal" or "not equal".
  - nothing is listening on 127.0.0.1:8084 ("arm B proxy not running").
  - the :8084 proxy process started before the plist file last changed. The message is "restart the arm B proxy
    service first (its settings file changed after it started)". The kit prints both times (UTC) and nothing else
    about the process. Times are compared in whole seconds, so wait a second after you edit before you restart.
- **Exactly one upstream credential in arm B** ($0, before task 1). Arm B's proxy forwards the arm's own API key
  (its apiKeyHelper key from step 2) and must hold no credential of its own. As yesaos, the kit counts by kind,
  under the proxy's HERO_HOME (default `~yesaos/.hero`), and returns only the counts:
  - provider keys set in the proxy service env (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`);
  - provider keys in `keys.json`;
  - pooled credential profiles (`credential_profiles.db`);
  - subscription/OAuth sessions (`native_sessions.db`).

  It refuses unless the result is api_key 1 (the arm's own key, none stored), oauth 0 and pool 0. It also refuses if
  a store cannot be read or parsed, if a store is moved by its own override key, or if HERO_HOME is outside
  yesaos's home. To clear a subscription, run `hero subscriptions remove`, as yesaos.
- **MCP parity on the first task.** Both arms' first stream init event must list the same `mcp_servers`. Under
  `--expect-mcp none` (the default) both lists must be empty, because API keys bring no claude.ai connectors. If they
  differ, or the init event does not report the field, the run stops INVALID before task 2. The other tasks are
  recorded `not-run: mcp-parity`.
- **One served credential over the run** (after the last task). As yesaos, the kit reads arm B's proxy meter journal
  (`meter.jsonl` under its HERO_HOME) for the run window. For each dispatched call it keeps only an opaque 8-character
  token, a hash of the credential kind and its opaque profile or session id. If the run shows more than one distinct
  token, it is INVALID (`credential-rotated`). If the journal is missing, unreadable or moved (`HERO_METER_LOG`), or
  holds no dispatched call in the window, the kit prints and records "not measured", which is not a pass. The meter
  drops a row whose write failed. A call on the arm's own key names no key, so a change of that key itself would not
  show here; step 2 pins it.

`run.json` records `arm_b_proxy_env` (the key names, the equal/not-equal and empty/non-empty results, and the two
times), `arm_b_upstream_creds` (the counts), `served_cred_labels`, `mcp_parity` and, on a stop or a failed check,
`invalid`.

## 5. After the run: the Console figure, cross-checked
`run.json` records `window_utc_start` and `window_utc_end` (UTC, ISO-8601 with a Z) and, for each arm, `key_name` and
`workspace`. In the Console, read each workspace's cost over that window. Then:

```sh
python3 agent-os-benchmark/mac_smoke/proof_replay.py <out dir> --console-usd-a <arm A's Console $> --console-usd-b <arm B's Console $>
```

For each arm it prints PASS or FAIL: whether the kit's usage × list-rate sum (deduplicated per message id) is within 3%
of the Console figure. An arm with no Console figure prints "not measured", never PASS. The Console figure is the bill.
The kit's sum is only the cross-check.

## 6. Undo, per arm
As the arm (`su - noaos`):

```sh
security delete-generic-password -s ekamyth-ab-noaos -a noaos
/usr/bin/python3 -c 'import json, pathlib; p = pathlib.Path.home() / ".claude" / "settings.json"; d = json.loads(p.read_text()); d.pop("apiKeyHelper", None); p.write_text(json.dumps(d, indent=2) + "\n")'
exit
```

Then, in the Console, disable or delete the arm's key once the cost has been read.
