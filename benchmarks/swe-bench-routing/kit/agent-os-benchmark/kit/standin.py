"""Agent OS stand-ins for the ON arm of the $0 replay (box slice, as-built deviation D-AOS): the box has no Agent OS
wheel venv, so ON runs through these at the SAME seams the real proxy and hooks use. The paid box test's phase 1
swaps in the real `hero` proxy (HERO_TEST_MODE / HERO_TEST_UPSTREAM_BASE, `upstream.py:600-628`) and the hooks
`hero setup` writes into the fresh home-b.

Proxy: loopback, forwards POST /v1/messages* to `HERO_TEST_UPSTREAM_BASE` (only with `HERO_TEST_MODE=1`, loopback only),
retries a 429 carrying Retry-After up to `HERO_ADMISSION_RETRIES` times (default 2, as `admission.py:69`), and keeps
a meter row per forwarded /v1/messages request.

Hooks: `python3 -I -S standin.py <SessionStart|PostToolUse|Stop> [hollow]`, run by the agent under the shell prefix.
SessionStart puts every `$HOME/.hero/brain/items.json` item into additionalContext; PostToolUse and Stop BLOCK with the
text of each planted rule in `$HOME/.hero/rules.json` for that event. `hollow` emits the same shapes without the
planted items (T-32-HOOKS-NOOP's second mutation)."""
import http.client
import json
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Proxy:
    def __init__(self, env):
        base = env.get("HERO_TEST_UPSTREAM_BASE") if env.get("HERO_TEST_MODE") == "1" else None
        u = urllib.parse.urlsplit(base or "")
        if u.hostname not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError("stand-in proxy: HERO_TEST_UPSTREAM_BASE must be a loopback URL under HERO_TEST_MODE=1")
        self.up = u
        self.retries = int(env.get("HERO_ADMISSION_RETRIES", "2"))
        # the read-back of its switch profile (G-SPEND-AOS); credential-shaped names are never kept
        self.profile = {k: v for k, v in env.items() if k.startswith("HERO_")
                        and not any(w in k for w in ("KEY", "TOKEN", "SECRET", "CREDENTIAL", "PASSWORD"))}
        self.meter = []
        self.lock = threading.Lock()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()

    def _handler(self):
        px = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                headers = {k: v for k, v in self.headers.items()
                           if k.lower() not in ("host", "content-length", "connection")}
                for attempt in range(px.retries + 1):
                    c = http.client.HTTPConnection(px.up.hostname, px.up.port, timeout=600)
                    c.request("POST", self.path, raw, headers)
                    r = c.getresponse()
                    data = r.read()
                    c.close()
                    if self.path.startswith("/v1/messages") and not self.path.startswith("/v1/messages/count"):
                        with px.lock:
                            px.meter.append({"status": r.status, "model": json.loads(raw or b"{}").get("model")})
                    if not (r.status == 429 and r.getheader("retry-after") is not None) or attempt == px.retries:
                        break
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in ("content-length", "connection", "transfer-encoding"):
                        self.send_header(k, v)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return H


def _load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return []


def hook(event, hollow=False):
    home = Path(os.environ.get("HOME", "/nonexistent"))
    sys.stdin.read()
    if event == "SessionStart":
        items = ["(no brain items)"] if hollow else _load(home / ".hero" / "brain" / "items.json")
        if items:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                     "additionalContext": "\n".join(items)}}))
        return 0
    rules = [r for r in _load(home / ".hero" / "rules.json") if r.get("event") == event]
    if rules:
        text = "a rule blocked this" if hollow else "\n".join(r["text"] for r in rules)
        print(json.dumps({"decision": "block", "reason": text}))
    return 0


if __name__ == "__main__":
    sys.exit(hook(sys.argv[1], hollow=sys.argv[2:] == ["hollow"]))
