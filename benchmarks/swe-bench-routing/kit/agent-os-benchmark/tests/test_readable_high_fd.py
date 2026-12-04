"""r3: `_readable` (run_pair.py and aob-arm) replaces select.select, which raises "filedescriptor out of range"
for file numbers above FD_SETSIZE (1024) -- reached in a full test run. Deterministic: real pipes moved above 1023 with
os.dup2; covers readiness, timeout, EOF and two streams at once, that nothing leaks, and a control that select.select
itself refuses the same descriptor. $0, no subprocess, no network."""
import importlib.machinery
import importlib.util
import os
import resource
import select
import time
from pathlib import Path

import pytest

MAC = Path(__file__).resolve().parent.parent / "mac_smoke"
HIGH = 1100                                   # the search starts above FD_SETSIZE (1024) on macOS and Linux


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HELPERS = {"run_pair": _load("run_pair", MAC / "run_pair.py")._readable,
           "aob-arm": _load("aob_arm", MAC / "cmd" / "aob-arm")._readable}


@pytest.fixture(autouse=True)
def _room_for_high_fds():
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    want = HIGH + 512                     # room for the free-descriptor search; fits a 4,096 hard limit
    if soft < want:
        if hard != resource.RLIM_INFINITY and hard < want:
            pytest.skip(f"environment-bound: the open-file hard limit {hard} is below {want}")
        resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
    yield
    resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def _free_fd_above(lo):
    """-> the lowest file number >= lo that is NOT open (a full test run may hold many: never clobber one)."""
    used = _open_fds()
    n = lo
    while n in used:
        n += 1
    return n


def _high_pipe(lo=HIGH):
    """-> (read fd above 1023, write fd): a pipe whose read end is moved to a FREE file number >= lo."""
    r, w = os.pipe()
    at = _free_fd_above(lo)
    os.dup2(r, at)
    os.close(r)
    return at, w


def _open_fds():
    return {int(x) for x in os.listdir("/dev/fd")}


@pytest.mark.parametrize("which", sorted(HELPERS))
def test_ready_timeout_eof_two_streams_above_1023_and_no_leak(which):
    readable = HELPERS[which]
    before = _open_fds()
    r1, w1 = _high_pipe()
    r2, w2 = _high_pipe(r1 + 1)
    try:
        t0 = time.monotonic()
        assert readable([r1, r2], 0.2) == []                       # timeout: nothing ready, returns empty
        assert time.monotonic() - t0 >= 0.15
        os.write(w2, b"x\n")
        assert readable([r1, r2], 1.0) == [r2]                     # only the stream with data
        os.write(w1, b"y\n")
        assert sorted(readable([r1, r2], 1.0)) == [r1, r2]         # both streams
        os.read(r1, 16), os.read(r2, 16)
        os.close(w1)
        w1 = None
        assert readable([r1], 1.0) == [r1] and os.read(r1, 16) == b""   # EOF is readable, reads b""
    finally:
        for fd in (r1, r2, w1, w2):
            if fd is not None:
                os.close(fd)
    assert _open_fds() == before                                    # the helper's selector left nothing open


def test_control_select_select_refuses_the_same_descriptor():
    r, w = _high_pipe()
    try:
        with pytest.raises(ValueError, match="out of range"):
            select.select([r], [], [], 0)
    finally:
        os.close(r)
        os.close(w)
