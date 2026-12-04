"""The kit-local loopback mock of the Messages endpoint ($0; the gate's upstream in every replay, §6g).

It serves POST /v1/messages (SSE) and POST /v1/messages/count_tokens, plays a B-script, and records every request:
model, max_tokens, beta header NAMES, the context-1m flag, body sha, tool names, conversation root, and the
signatures it sent. Bodies stay in memory for the signature checks and are never written. It never answers 401."""
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PIN = "claude-fable-5-2"
SMALL_FAST = "claude-haiku-4-5"


def sse(events):
    return b"".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events)


def message(blocks, stop_reason, model, usage_in=1000, msg_id="msg_mock"):
    """blocks: [("text", str) | ("tool_use", id, name, input_json_text)] -> SSE bytes."""
    ev = [{"type": "message_start", "message": {
        "id": msg_id, "type": "message", "role": "assistant", "model": model, "content": [],
        "stop_reason": None, "usage": {"input_tokens": usage_in, "cache_creation_input_tokens": 0,
                                       "cache_read_input_tokens": 0, "output_tokens": 1}}}]
    for i, b in enumerate(blocks):
        if b[0] == "text":
            ev += [{"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}},
                   {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": b[1]}}]
        else:
            ev += [{"type": "content_block_start", "index": i,
                    "content_block": {"type": "tool_use", "id": b[1], "name": b[2], "input": {}}},
                   {"type": "content_block_delta", "index": i,
                    "delta": {"type": "input_json_delta", "partial_json": b[3]}}]
        ev.append({"type": "content_block_stop", "index": i})
    ev += [{"type": "message_delta", "delta": {"stop_reason": stop_reason}, "usage": {"output_tokens": 10}},
           {"type": "message_stop"}]
    return sse(ev)


def root_of(body):
    """The conversation root: the sha of the first user message's content."""
    msgs = body.get("messages") or [{}]
    return hashlib.sha256(json.dumps(msgs[0].get("content"), sort_keys=True).encode()).hexdigest()[:16]


class Mock:
    """`script(mock, body, rec) -> (status, headers, bytes)` decides each /v1/messages answer.
    `count(body) -> int | ("status", code) | ("body", obj)` is the fixture's count_tokens answer."""

    def __init__(self, script, count=None):
        self.script = script
        self.count = count or (lambda body: 1000)
        self.requests = []      # one record per /v1/messages request (metadata)
        self.bodies = []        # in-memory only
        self.counts = 0
        self.sent = []          # signature names the mock played, in order
        self.lock = threading.Lock()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *a):
        self.stop()

    def mark(self, sig):
        self.sent.append(sig)

    def _handler(self):
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, status, headers, data):
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                body = json.loads(raw or b"{}")
                if self.path.startswith("/v1/messages/count_tokens"):
                    with mock.lock:
                        mock.counts += 1
                    ans = mock.count(body)
                    if isinstance(ans, tuple) and ans[0] == "status":
                        return self._send(ans[1], {"content-type": "application/json"}, b'{"type":"error"}')
                    if isinstance(ans, tuple) and ans[0] == "body":
                        return self._send(200, {"content-type": "application/json"}, json.dumps(ans[1]).encode())
                    return self._send(200, {"content-type": "application/json"},
                                      json.dumps({"input_tokens": ans}).encode())
                if not self.path.startswith("/v1/messages"):
                    return self._send(404, {}, b"")
                beta = self.headers.get("anthropic-beta", "")
                rec = {"i": len(mock.requests), "model": body.get("model"), "max_tokens": body.get("max_tokens"),
                       "beta_names": sorted(b.strip() for b in beta.split(",") if b.strip()),
                       "context_1m": "context-1m" in beta,
                       "body_sha": hashlib.sha256(raw).hexdigest(),
                       "tools": [t.get("name") for t in body.get("tools") or []],
                       "root": root_of(body), "aux": body.get("model") == SMALL_FAST}
                with mock.lock:
                    mock.requests.append(rec)
                    mock.bodies.append(raw.decode("utf-8", "replace"))
                status, headers, data = mock.script(mock, body, rec)
                rec["status"] = status
                self._send(status, headers, data)

        return H
