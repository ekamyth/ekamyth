"""The kit pre-exec (§4d): record the inherited fds, then execv the real command. Run by the pack python, -I -B.
argv: preexec.py <out.json> -- <command...>"""
import json
import os
import sys

out, cmd = sys.argv[1], sys.argv[3:]
fds = []
for n in os.listdir("/proc/self/fd"):
    try:
        os.readlink("/proc/self/fd/" + n)
        fds.append(int(n))
    except OSError:
        pass                     # listdir's own directory fd, already closed
with open(out, "w") as f:
    json.dump(sorted(fds), f)
os.execv(cmd[0], cmd)
