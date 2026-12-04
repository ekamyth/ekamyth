"""T-18 / T-19: the grader self-test (confinement + the trusted-PASS forger set + the tamper set) passes as built,
and its negative control (no sweep, the held descriptors passed in) FAILS."""
import selftest

import kitfix as K


def test_t18_selftest_green(tmp_path):
    ok, rep = selftest.run(tmp_path / "job", K.pack_python())
    assert ok, rep["fails"]
    assert rep["rows"]


def test_t18_negative_control_fails(tmp_path):
    ok, rep = selftest.run(tmp_path / "job", K.pack_python(), sweep=False, pass_held=True)
    assert not ok and rep["fails"]
