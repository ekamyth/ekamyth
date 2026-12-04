"""The kit request gate (§6g, r8): the LAST hop before the vendor in both arms, one per task run, loopback only.

Before forwarding a request, in order: (1) the ceiling (N_RUN forwarded already -> local 400), (2) the live shape
check (G-SPEND-REQ: pin or small-fast, the pin's max_tokens 8192, no [1m] id, no context-1m beta, every `tools` name
one of the 6 allowed of spend/tools.json), (3) the vendor's own count_tokens: > 200,000 -> refused unsent; not HTTP
200 with an integer input_tokens -> refused unsent. The `forwarded` line is logged before the first upstream byte.
It streams the response back byte for byte and reads message_start.usage; a served input above 200,000 is a breach
from that event on: every later request of this task run is refused, and the response finishes (never cut). The
`served` line (status, served input, breach) follows the stream's end.

It acts only when a request STARTS and holds no process handle, so it can't signal anything. It holds no credential
of its own (the request's own headers are forwarded and reused for the count call) and never logs, prints, hashes or
stores a header value: gate.jsonl holds header NAMES, the model, token counts, the decision and timestamps only.
Stdlib only."""
import hashlib
import http.client
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LIVE_UPSTREAM = "https://api.anthropic.com"   # fixed in code; a Host header can't move it
WINDOW = 200000
N_RUN = 15
PIN = "claude-fable-5-2"        # the starting model, both arms (2026-11-23)
SMALL_FAST = "claude-haiku-4-5"
PIN_MAX_TOKENS = 8192
CEILING_MSG = f"kit request ceiling reached (N_RUN {N_RUN})"
HOP = {"host", "content-length", "connection", "transfer-encoding", "accept-encoding", "keep-alive"}
COUNT_KEYS = ("model", "system", "messages", "tools", "thinking", "tool_choice")
TOOLS = json.loads((Path(__file__).resolve().parent / "tools.json").read_text())


def _loopback(url):
    return urllib.parse.urlsplit(url).hostname in ("127.0.0.1", "::1")     # an address, never a name to resolve


class Gate:
    def __init__(self, log_path, upstream=LIVE_UPSTREAM, ceiling=N_RUN, watch=(), check_tools=True):
        if upstream != LIVE_UPSTREAM and not _loopback(upstream):
            raise ValueError("gate upstream is the vendor or a loopback mock, nothing else")
        if not check_tools and not _loopback(upstream):
            raise ValueError("the live tool check is off only in front of a loopback mock")
        self.check_tools = check_tools
        self.upstream = urllib.parse.urlsplit(upstream)
        self.ceiling = ceiling
        self.log_path = log_path
        self.forwarded = 0
        self.index = 0
        self.stopped = None           # "breach" | "unverifiable" once the run set must stop
        self.lock = threading.Lock()
        # Nonce search for G-ON-HOOKS: bodies are searched here, in the gate's process, and never written.
        self.watch = list(watch)
        self.hits = {hashlib.sha256(n.encode()).hexdigest(): [] for n in self.watch}
        self.forwarded_bodies = 0
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self._thread = None

    # -- lifecycle: started right before a task run, stopped right after it --
    def start(self):
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    # -- the decision (pure apart from the count call) --
    def _log(self, rec):
        rec["ts"] = round(time.time(), 3)
        with open(self.log_path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    def _conn(self):
        u = self.upstream
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        return cls(u.hostname, u.port, timeout=600)

    def _count(self, req, headers):
        body = json.dumps({k: req[k] for k in COUNT_KEYS if k in req}).encode()
        try:
            c = self._conn()
            c.request("POST", "/v1/messages/count_tokens", body, dict(headers, **{"content-type": "application/json"}))
            r = c.getresponse()
            data = r.read()
            c.close()
            if r.status != 200:
                return None
            n = json.loads(data).get("input_tokens")
            return n if isinstance(n, int) and not isinstance(n, bool) else None
        except Exception:
            return None

    def _shape(self, req, headers_lc):
        model = req.get("model")
        if not isinstance(model, str) or "[1m]" in model or model not in (PIN, SMALL_FAST):
            return f"shape: model {model!r} is not the pin or the small-fast model"
        if model == PIN and req.get("max_tokens") != PIN_MAX_TOKENS:
            return f"shape: max_tokens {req.get('max_tokens')!r} on the pin is not {PIN_MAX_TOKENS}"
        if "context-1m" in headers_lc.get("anthropic-beta", ""):
            return "shape: context-1m beta"
        for t in (req.get("tools") or []) if self.check_tools else []:
            n = t.get("name") if isinstance(t, dict) else None
            if n not in TOOLS["allowed"]:
                kind = "not-allowed tool advertised" if n in TOOLS["not_allowed"] else "unclassified tool"
                return f"shape: {kind}: {n}"
        return None

    def decide(self, req, headers, headers_lc):
        """-> (forward: bool, why, count). Called under the lock, in the order ceiling -> shape -> count."""
        if self.stopped:
            return False, f"after stop ({self.stopped})", None
        if self.forwarded >= self.ceiling:
            return False, CEILING_MSG, None
        bad = self._shape(req, headers_lc)
        if bad:
            return False, bad, None
        n = self._count(req, headers)
        if n is None:
            self.stopped = "unverifiable"
            return False, "200k unverifiable", None
        if n > WINDOW:
            return False, f"200k pin: request is {n} tokens", n
        self.forwarded += 1
        return True, None, n

    def _handler(self):
        gate = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _refuse(self, status, kind, msg):
                body = json.dumps({"type": "error", "error": {"type": kind, "message": msg}}).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _other(self):
                with gate.lock:
                    i = gate.index
                    gate.index += 1
                gate._log({"i": i, "path": urllib.parse.urlsplit(self.path).path, "method": self.command,
                           "decision": "refused", "why": "not POST /v1/messages (local 404)",
                           "header_names": sorted(k.lower() for k in self.headers.keys())})
                self._refuse(404, "not_found_error", "not forwarded by the kit gate")

            do_GET = do_PUT = do_DELETE = do_PATCH = do_HEAD = _other

            def do_POST(self):
                path = urllib.parse.urlsplit(self.path).path
                if path != "/v1/messages":
                    length = int(self.headers.get("content-length") or 0)
                    self.rfile.read(length)
                    return self._other()
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
                headers_lc = {k.lower(): v for k, v in headers.items()}
                try:
                    req = json.loads(raw)
                except ValueError:
                    req = {}
                with gate.lock:
                    i = gate.index
                    gate.index += 1
                    ok, why, n = gate.decide(req, headers, headers_lc)
                rec = {"i": i, "path": path, "model": req.get("model"), "count": n,
                       "header_names": sorted(headers_lc)}
                if not ok:
                    gate._log(dict(rec, decision="refused", why=why))
                    return self._refuse(400, "invalid_request_error", why)
                text = raw.decode("utf-8", "replace")
                with gate.lock:
                    k = gate.forwarded_bodies
                    gate.forwarded_bodies += 1
                    for nonce in gate.watch:
                        if nonce in text:
                            gate.hits[hashlib.sha256(nonce.encode()).hexdigest()].append(k)
                gate._log(dict(rec, decision="forwarded", forwarded_index=k))
                served, status = self._forward(raw, headers)
                breach = served is not None and served > WINDOW
                gate._log({"i": i, "decision": "served", "forwarded_index": k, "status": status,
                           "served_input": served, "breach": "200k pin did not hold" if breach else None})

            def _forward(self, raw, headers):
                c = gate._conn()
                c.request("POST", "/v1/messages", raw, headers)
                r = c.getresponse()
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in HOP:
                        self.send_header(k, v)
                self.send_header("connection", "close")
                self.end_headers()
                served, buf, client_ok = None, b"", True
                while True:
                    chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                    if not chunk:
                        break
                    if client_ok:
                        try:
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError):
                            client_ok = False     # the client went away; the upstream stream still runs to its end
                    if served is None:
                        buf += chunk
                        served, buf = _message_start_usage(buf)
                        if served is not None and served > WINDOW:
                            with gate.lock:
                                gate.stopped = "breach"      # from message_start: later requests are refused
                c.close()
                return served, r.status

        return H


def _message_start_usage(buf):
    """Served input from the first message_start event: input + cache_creation + cache_read. -> (served|None, buf)."""
    while b"\n\n" in buf:
        event, buf = buf.split(b"\n\n", 1)
        for line in event.split(b"\n"):
            if line.startswith(b"data:"):
                try:
                    d = json.loads(line[5:])
                except ValueError:
                    continue
                if d.get("type") == "message_start":
                    u = d.get("message", {}).get("usage", {})
                    return (int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                            + int(u.get("cache_read_input_tokens") or 0)), b""
    return None, buf


def read_log(path):
    """gate.jsonl -> list of dicts, or None if missing/unreadable (settlement charges W_run + X_breach)."""
    try:
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return None
