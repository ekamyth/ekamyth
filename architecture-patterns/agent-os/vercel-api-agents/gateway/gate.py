"""Front door for an Agent OS gateway that your app reaches over the internet.

Agent OS listens on loopback only. This small door sits between the public HTTPS
address (Caddy) and Agent OS and does two things:
  1. lets ONLY model calls through: POST /v1/messages and /v1/messages/count_tokens
     (every other path, including Agent OS's own control paths, gets 403);
  2. checks a shared secret the app sends in the `x-gate-secret` header.

One secret per app: the main secret comes from GATE_SECRET; add more apps by
putting one file per app in GATE_CALLERS_DIR (file name = app name, content =
its secret). Delete the file to cut that app off. The log line names which app
called; it never logs headers (they carry the caller's provider key), secrets
or content.

Python standard library only.
"""
import hmac
import http.client
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = ("127.0.0.1", int(os.environ.get("GATE_UPSTREAM_PORT", "8090")))  # the Agent OS proxy port
SECRET = os.environ.get("GATE_SECRET", "")
CALLERS_DIR = os.environ.get("GATE_CALLERS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "callers"))
ALLOWED = {"/v1/messages", "/v1/messages/count_tokens"}
DROP = {"x-gate-secret", "host", "connection", "content-length", "transfer-encoding"}


def _who(given):
    """Returns the caller's name ("app" or a file name in CALLERS_DIR), or "" if refused."""
    if not given:
        return ""
    callers = [("app", SECRET)] if SECRET else []
    if os.path.isdir(CALLERS_DIR):
        for n in sorted(os.listdir(CALLERS_DIR)):
            p = os.path.join(CALLERS_DIR, n)
            if not os.path.isfile(p):
                continue
            with open(p) as f:
                callers.append((n, f.read().strip()))
    return next((n for n, s in callers if s and hmac.compare_digest(given, s)), "")


class Gate(BaseHTTPRequestHandler):
    def _deny(self):
        self.send_response(403)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"error":"front door: only POST /v1/messages with a valid x-gate-secret is open"}')

    do_GET = do_PUT = do_DELETE = do_PATCH = _deny

    def do_POST(self):
        if self.path.split("?", 1)[0] not in ALLOWED:
            return self._deny()
        who = _who(self.headers.get("x-gate-secret", ""))
        if not who:
            return self._deny()
        body = self.rfile.read(int(self.headers.get("content-length", "0") or 0))
        headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP}
        conn = http.client.HTTPConnection(*UPSTREAM, timeout=120)
        conn.request("POST", self.path, body=body, headers=headers)
        r = conn.getresponse()
        data = r.read()  # buffered: a streamed answer arrives in one piece
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in DROP:
                self.send_header(k, v)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        print(f"gate: {time.strftime('%Y-%m-%dT%H:%M:%S')} who={who} POST {self.path} -> {r.status}", flush=True)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("GATE_PORT", "8095"))), Gate).serve_forever()
