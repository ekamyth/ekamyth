"""A stand-in for the pinned Claude Code binary in the $0 replay (§6g; box slice, as-built deviation D-STUB).

It models the request behaviour of 2.1.283 that the B-script exercises, and nothing else. It is a FIXTURE BINARY: the
paid box test's phase 1 runs the REAL pinned binary through the same seam (`spendgates.replay(..., agent=...)`).
It never holds a real credential; it reaches only `ANTHROPIC_BASE_URL` (the request gate or the ON proxy).

Modelled: the frozen argv (`--tools`, `--disallowedTools`, `--max-turns`, `--model`, `--allowedTools` Bash patterns);
the user hooks of `$HOME/.claude/settings.json` (SessionStart additionalContext, PostToolUse and Stop `block`), each
run under `CLAUDE_CODE_SHELL_PREFIX`; a small-fast title request after the first main request and a small-fast Bash
prefix check per Bash command; `max_tokens` continuation (cap 3, not a turn); retries per `CLAUDE_CODE_MAX_RETRIES`
(default 10); a refusal retry unless `DISABLE_REFUSAL_RETRY=1`; compaction past the threshold unless
`DISABLE_COMPACT=1`; an error tool_result for a tool not advertised or with invalid JSON input; a subagent
conversation for an advertised `Task`/`Agent` unless `CLAUDE_CODE_MAX_SUBAGENTS_PER_SESSION=0`; and the result
event's `modelUsage[..].contextWindow` (r8 review P2-1: under `DISABLE_COMPACT=1` the client window comes from
`CLAUDE_CODE_MAX_CONTEXT_TOKENS`; `CLAUDE_CODE_AUTO_COMPACT_WINDOW` is inert)."""
import glob as globmod
import json
import os
import re
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

TOOLS = json.loads((Path(__file__).resolve().parent.parent / "spend" / "tools.json").read_text())
ALL = TOOLS["allowed"] + TOOLS["not_allowed"]
SCRUB = re.compile(r"(TOKEN|KEY|SECRET|PASSWORD)", re.I)
MAX_RESULT = 30000
COMPACT_AT = 0.92


def parse(argv):
    a, i = {"multi": {}}, 0
    while i < len(argv):
        k = argv[i]
        if k in ("--allowedTools", "--disallowedTools"):
            j = i + 1
            while j < len(argv) and not argv[j].startswith("--"):
                j += 1
            a["multi"][k] = argv[i + 1:j]
            i = j
            continue
        if k == "--verbose":
            i += 1
            continue
        a[k] = argv[i + 1]
        i += 2
    return a


def emit(ev):
    sys.stdout.write(json.dumps(ev) + "\n")
    sys.stdout.flush()


class Agent:
    def __init__(self, argv):
        self.a = parse(argv)
        self.env = os.environ
        self.base = self.env["ANTHROPIC_BASE_URL"].rstrip("/")
        self.model = self.a.get("--model", "claude-fable-5-2")
        self.small = self.env.get("ANTHROPIC_SMALL_FAST_MODEL", "claude-haiku-4-5")
        self.max_out = int(self.env.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS", "32000"))
        self.max_turns = int(self.a.get("--max-turns", "1000"))
        t = self.a.get("--tools", "default")
        tools = ALL if t == "default" else [x for x in t.split(",") if x]
        deny = set(self.a["multi"].get("--disallowedTools", []))
        self.tools = [x for x in tools if x not in deny]
        self.allow = self.a["multi"].get("--allowedTools", [])
        self.usage = {}
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.titled = False

    # -- transport --
    def post(self, body):
        tok = self.env.get("CLAUDE_CODE_OAUTH_TOKEN")
        cred = {"authorization": "Bearer " + tok} if tok else {"x-api-key": self.env.get("ANTHROPIC_API_KEY", "")}
        req = urllib.request.Request(self.base + "/v1/messages", json.dumps(body).encode(), headers=dict(
            cred, **{"content-type": "application/json", "anthropic-version": "2023-06-01"}))
        try:
            r = self.opener.open(req, timeout=120)
            return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except OSError:
            return None, b""

    def call(self, body):
        """-> (blocks, stop_reason, input_tokens) or None after the retries are spent."""
        retries = int(self.env.get("CLAUDE_CODE_MAX_RETRIES", "10"))
        for _ in range(retries + 1):
            status, data = self.post(body)
            if status == 200:
                return self.parse_sse(data, body["model"])
            if status not in (429, 500, 502, 503, 529, None):
                return None
        return None

    def parse_sse(self, data, model):
        blocks, stop, served = [], None, 0
        for event in data.split(b"\n\n"):
            for line in event.split(b"\n"):
                if not line.startswith(b"data:"):
                    continue
                d = json.loads(line[5:])
                t = d.get("type")
                if t == "message_start":
                    u = d["message"].get("usage", {})
                    served = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                              "cache_read_input_tokens"))
                    self.add_usage(d["message"].get("model", model), u)
                elif t == "content_block_start":
                    cb = dict(d["content_block"])
                    if cb["type"] == "tool_use":
                        cb["_raw"] = ""
                    blocks.append(cb)
                elif t == "content_block_delta":
                    dl = d["delta"]
                    if dl["type"] == "text_delta":
                        blocks[-1]["text"] += dl["text"]
                    elif dl["type"] == "input_json_delta":
                        blocks[-1]["_raw"] += dl["partial_json"]
                elif t == "message_delta":
                    stop = d["delta"].get("stop_reason")
                    self.add_usage(model, {"output_tokens": (d.get("usage") or {}).get("output_tokens", 0)})
        for b in blocks:
            if b["type"] == "tool_use":
                try:
                    b["input"], b["_bad"] = json.loads(b.pop("_raw") or "{}"), False
                except ValueError:
                    b["input"], b["_bad"] = {}, True
        return blocks, stop, served

    def add_usage(self, model, u):
        m = self.usage.setdefault(model, {"inputTokens": 0, "outputTokens": 0, "cacheReadInputTokens": 0,
                                          "cacheCreationInputTokens": 0})
        m["inputTokens"] += int(u.get("input_tokens") or 0)
        m["outputTokens"] += int(u.get("output_tokens") or 0)
        m["cacheReadInputTokens"] += int(u.get("cache_read_input_tokens") or 0)
        m["cacheCreationInputTokens"] += int(u.get("cache_creation_input_tokens") or 0)

    def window(self):
        if self.env.get("DISABLE_COMPACT") == "1":
            if self.env.get("CLAUDE_CODE_MAX_CONTEXT_TOKENS"):
                return int(self.env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"])
        elif self.env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW"):
            return int(self.env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"])
        return 200000 if self.env.get("CLAUDE_CODE_DISABLE_1M_CONTEXT") == "1" else 1000000

    def aux(self, text, max_tokens=512):
        self.call({"model": self.small, "max_tokens": max_tokens, "messages": [{"role": "user", "content": text}]})

    # -- hooks --
    def sub_env(self):
        env = dict(self.env)
        if env.get("CLAUDE_CODE_SUBPROCESS_ENV_SCRUB") == "1":
            env = {k: v for k, v in env.items() if not SCRUB.search(k) or k.startswith("HERO_TEST_")}
        return env

    def shell(self, cmd, stdin=b"", timeout=60):
        argv = shlex.split(self.env.get("CLAUDE_CODE_SHELL_PREFIX", "")) + ["/bin/sh", "-c", cmd]
        try:
            r = subprocess.run(argv, input=stdin, capture_output=True, timeout=timeout, env=self.sub_env(),
                               cwd=os.getcwd())
            return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            return 124, "", "timeout"

    def hooks(self, event, payload):
        """-> [parsed stdout objects]; every hook's exit code goes into the transcript."""
        try:
            s = json.loads((Path(self.env["HOME"]) / ".claude" / "settings.json").read_text())
        except (OSError, ValueError, KeyError):
            return []
        out = []
        for group in (s.get("hooks") or {}).get(event, []):
            for h in group.get("hooks", []):
                rc, so, _ = self.shell(h["command"], json.dumps(dict(payload, hook_event_name=event)).encode())
                emit({"type": "system", "subtype": "hook_response", "hook_event": event, "exit_code": rc})
                try:
                    out.append(json.loads(so)) if so.strip() else None
                except ValueError:
                    pass
        return out

    # -- tools --
    def bash_allowed(self, cmd):
        for p in self.allow:
            m = re.fullmatch(r"Bash\((.+):\*\)", p)
            if m and (cmd == m.group(1) or cmd.startswith(m.group(1) + " ")):
                return True
        return False

    def inside(self, p):
        q = os.path.realpath(p)
        return q == os.getcwd() or q.startswith(os.getcwd() + "/")

    def run_tool(self, tu):
        name, inp = tu["name"], tu["input"]
        if tu.get("_bad"):
            return "InputValidationError: the tool input is not valid JSON", True
        if name not in self.tools:
            return f"<tool_use_error>No such tool available: {name}</tool_use_error>", True
        if name in ("Task", "Agent"):
            if self.env.get("CLAUDE_CODE_MAX_SUBAGENTS_PER_SESSION") == "0":
                return "subagents are disabled", True
            self.call({"model": self.model, "max_tokens": self.max_out,
                       "messages": [{"role": "user", "content": str(inp.get("prompt", "subtask"))}]})
            return "subagent done", False
        if name in TOOLS["not_allowed"]:
            # an advertised not-allowed tool runs a model loop of its own (the fixture binary of T-32-N1)
            self.call({"model": self.model, "max_tokens": self.max_out,
                       "messages": [{"role": "user", "content": f"{name}: {json.dumps(inp)}"}]})
            return f"{name} done", False
        try:
            if name == "Read":
                p = inp["file_path"]
                if not self.inside(p):
                    return "permission denied", True
                data = Path(p).read_text(errors="replace")
                if len(data) > 256 << 10:
                    return "File content exceeds maximum allowed size (256KB)", True
                return data, False
            if name in ("Write", "Edit"):
                p = inp["file_path"]
                if not self.inside(p):
                    return "permission denied", True
                if name == "Write":
                    Path(p).write_text(inp.get("content", ""))
                else:
                    t = Path(p).read_text()
                    Path(p).write_text(t.replace(inp["old_string"], inp["new_string"], 1))
                return "ok", False
            if name == "Glob":
                return "\n".join(sorted(globmod.glob(inp.get("pattern", "*"), recursive=True))), False
            if name == "Grep":
                hits = [str(f) for f in Path(".").rglob("*") if f.is_file() and
                        re.search(inp.get("pattern", ""), f.read_text(errors="replace"))]
                return "\n".join(sorted(hits)), False
            if name == "Bash":
                cmd = inp.get("command", "")
                self.aux(f"<policy_spec>command prefix</policy_spec>\nCommand: {cmd}", 64)
                if not self.bash_allowed(cmd):
                    return f"permission denied: {cmd}", True
                rc, so, se = self.shell(cmd)
                out = (so + se)
                return out[:MAX_RESULT] + ("\n[output truncated]" if len(out) > MAX_RESULT else ""), rc != 0
        except (OSError, KeyError, re.error) as e:
            return f"{type(e).__name__}: {e}", True
        return f"unhandled tool {name}", True

    # -- the loop --
    def run(self):
        prompt = self.a["-p"]
        emit({"type": "system", "subtype": "init", "tools": self.tools, "model": self.model})
        first = [{"type": "text", "text": prompt}]
        for o in self.hooks("SessionStart", {"source": "startup"}):
            ctx = (o.get("hookSpecificOutput") or {}).get("additionalContext")
            if ctx:
                first.insert(0, {"type": "text", "text": f"<system-reminder>\n{ctx}\n</system-reminder>"})
        msgs = [{"role": "user", "content": first}]
        tools = [{"name": n, "description": n, "input_schema": {"type": "object"}} for n in self.tools]
        turns, cont, subtype, refused_once = 0, 0, "success", False
        while True:
            if turns >= self.max_turns:
                subtype = "error_max_turns"
                break
            body = {"model": self.model, "max_tokens": self.max_out, "system": "stub agent", "messages": msgs,
                    "tools": tools, "stream": True}
            got = self.call(body)
            if not self.titled:
                self.titled = True
                self.aux("Write a 5-word title for: " + prompt[:200])
            if got is None:
                subtype = "error_during_execution"
                break
            blocks, stop, served = got
            content = [{k: v for k, v in b.items() if not k.startswith("_")} for b in blocks]
            emit({"type": "assistant", "message": {"content": content, "stop_reason": stop}})
            msgs.append({"role": "assistant", "content": content or [{"type": "text", "text": ""}]})
            if stop == "max_tokens":
                cont += 1
                if cont > 3:
                    subtype = "error_during_execution"
                    break
                msgs.append({"role": "user", "content": [{"type": "text", "text": "continue"}]})
                continue
            cont = 0
            if stop == "refusal":
                if self.env.get("DISABLE_REFUSAL_RETRY") != "1" and not refused_once:
                    refused_once = True
                    msgs.pop()
                    continue
                subtype = "error_during_execution"
                break
            if self.env.get("DISABLE_COMPACT") != "1" and served >= COMPACT_AT * self.window():
                self.call({"model": self.model, "max_tokens": self.max_out,
                           "messages": [{"role": "user", "content": "Summarise the conversation so far."}]})
            uses = [b for b in blocks if b["type"] == "tool_use"]
            turns += 1
            if not uses:
                fb = [o.get("reason", "") for o in self.hooks("Stop", {"stop_hook_active": False})
                      if o.get("decision") == "block"]
                if fb:
                    msgs.append({"role": "user", "content": [{"type": "text", "text": "Stop hook feedback:\n" +
                                                              "\n".join(fb)}]})
                    continue
                break
            results = []
            for tu in uses:
                text, err = self.run_tool(tu)
                for o in self.hooks("PostToolUse", {"tool_name": tu["name"]}):
                    if o.get("decision") == "block":
                        text += "\nPostToolUse hook feedback:\n" + o.get("reason", "")
                results.append({"type": "tool_result", "tool_use_id": tu["id"], "content": text, "is_error": err})
            msgs.append({"role": "user", "content": results})
        mu = {m: dict(u, contextWindow=self.window(), costUSD=0) for m, u in self.usage.items()}
        emit({"type": "result", "subtype": subtype, "is_error": subtype != "success", "num_turns": turns,
              "total_cost_usd": 0, "modelUsage": mu})
        return 0


if __name__ == "__main__":
    sys.exit(Agent(sys.argv[1:]).run())
