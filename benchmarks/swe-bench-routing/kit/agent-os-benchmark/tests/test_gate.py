"""r1 P2-4: the request gate's door. `localhost` is not loopback; the live tool-name check (G-SPEND-REQ, r8 N1); the
`forwarded` line is on disk before the upstream sees the request; a breach stops the run at message_start, while
its own stream is still open. $0: the upstream is a loopback fixture."""
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import gate as G

import kitfix  # noqa: F401


class Up:
    """A loopback upstream: count_tokens answers 10; /v1/messages sends message_start (served `served`), then holds
    the stream open until `release` (5 s at most). `seen_log` holds the gate log's lines as each request arrived."""

    def __init__(self, log, served=1000):
        self.release, self.started, self.seen_log = threading.Event(), threading.Event(), []
        up = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("content-length") or 0))
                if self.path.endswith("count_tokens"):
                    b = b'{"input_tokens": 10}'
                    self.send_response(200)
                    self.send_header("content-length", str(len(b)))
                    self.end_headers()
                    return self.wfile.write(b)
                up.seen_log.append(G.read_log(log) or [])
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                ms = {"type": "message_start", "message": {"usage": {"input_tokens": served}}}
                self.wfile.write(b"event: message_start\ndata: " + json.dumps(ms).encode() + b"\n\n")
                self.wfile.flush()
                up.started.set()
                up.release.wait(5)
                self.wfile.write(b'event: message_stop\ndata: {"type": "message_stop"}\n\n')

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.release.set()
        self.srv.shutdown()
        self.srv.server_close()


def _post(url, tools=("Bash", "Read")):
    body = {"model": G.PIN, "max_tokens": G.PIN_MAX_TOKENS, "messages": [{"role": "user", "content": "x"}],
            "tools": [{"name": n} for n in tools]}
    req = urllib.request.Request(url + "/v1/messages", json.dumps(body).encode(), {"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture
def up(tmp_path):
    u = Up(str(tmp_path / "gate.jsonl"))
    yield u
    u.close()


def test_localhost_is_not_loopback(tmp_path):
    with pytest.raises(ValueError):
        G.Gate(str(tmp_path / "g.jsonl"), upstream="http://localhost:9")
    with pytest.raises(ValueError):
        G.Gate(str(tmp_path / "g.jsonl"), check_tools=False)          # the vendor upstream: the tool check stays on


@pytest.mark.parametrize("tools, why", [(("Bash", "FooLoop"), "shape: unclassified tool: FooLoop"),
                                        (("Read", "Workflow"), "shape: not-allowed tool advertised: Workflow")])
def test_live_tool_check_refuses_unsent(tmp_path, up, tools, why):
    up.release.set()
    log = str(tmp_path / "gate.jsonl")
    with G.Gate(log, upstream=up.url) as g:
        status, body = _post(g.url, tools)
    assert status == 400 and json.loads(body)["error"]["message"] == why
    assert up.seen_log == [] and [x["decision"] for x in G.read_log(log)] == ["refused"]


def test_forwarded_line_is_logged_before_the_upstream_byte(tmp_path, up):
    up.release.set()
    log = str(tmp_path / "gate.jsonl")
    with G.Gate(log, upstream=up.url) as g:
        assert _post(g.url)[0] == 200
    (before,) = up.seen_log
    assert [x["decision"] for x in before] == ["forwarded"]
    assert [x["decision"] for x in G.read_log(log)] == ["forwarded", "served"]


def test_breach_stops_the_run_at_message_start(tmp_path):
    log = str(tmp_path / "gate.jsonl")
    u = Up(log, served=G.WINDOW + 1)
    try:
        with G.Gate(log, upstream=u.url) as g:
            first = {}
            t = threading.Thread(target=lambda: first.update(r=_post(g.url)))
            t.start()
            assert u.started.wait(10)
            for _ in range(100):                     # the gate reads message_start a moment after the upstream sends it
                if g.stopped:
                    break
                time.sleep(0.05)
            second = _post(g.url)                    # the first stream is still open
            u.release.set()
            t.join(20)
    finally:
        u.close()
    assert second[0] == 400 and json.loads(second[1])["error"]["message"] == "after stop (breach)"
    assert first["r"][0] == 200 and b"message_stop" in first["r"][1]           # the breaching stream was not cut
    gl = G.read_log(log)
    assert [x.get("breach") for x in gl if x["decision"] == "served"] == ["200k pin did not hold"]
