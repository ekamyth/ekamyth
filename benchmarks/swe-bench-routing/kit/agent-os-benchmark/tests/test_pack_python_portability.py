"""The shared test setup must collect even when the pack interpreter is absent."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import kitfix as K


ROOT = Path(__file__).resolve().parent.parent
REASON = "pack python unavailable on this host (needs /usr/bin/python3.12 or KIT_PACKPY)"


def test_nonexistent_pack_interpreter_skips(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "PACKPY", tmp_path / "pack")
    monkeypatch.setattr(K, "PACK_INTERPRETER", str(tmp_path / "missing-python"))
    with pytest.raises(pytest.skip.Exception) as skipped:
        K.pack_python()
    assert str(skipped.value) == REASON


def test_missing_pack_python_collects_and_skips_only_pack_tests(tmp_path):
    # Make only the builder's interpreter path unavailable, leaving host pytest usable.
    (tmp_path / "sitecustomize.py").write_text('''import socket
import subprocess
original = subprocess.run
def missing_pack_python(argv, *args, **kwargs):
    if isinstance(argv, (list, tuple)) and argv and argv[0] == "/usr/bin/python3.12":
        raise FileNotFoundError(2, "No such file or directory", argv[0])
    return original(argv, *args, **kwargs)
subprocess.run = missing_pack_python
def no_socket(*args, **kwargs):
    raise AssertionError("network use forbidden")
socket.socket.connect = no_socket
socket.socket.connect_ex = no_socket
# 2026-11-28 (P2): this file shadows the interpreter's own sitecustomize (Homebrew's adds its
# site-packages, where pytest lives), so run that one too after the patch.
import importlib.util as _iu, os as _os, sys as _sys
_here = _os.path.dirname(_os.path.abspath(__file__))
for _d in list(_sys.path):
    _f = _os.path.join(_d, "sitecustomize.py")
    if _d and _os.path.isfile(_f) and _os.path.realpath(_f) != _os.path.realpath(__file__):   # read P2: symlinks
        _spec = _iu.spec_from_file_location("_interpreter_sitecustomize", _f)
        _spec.loader.exec_module(_iu.module_from_spec(_spec))
        break
''')
    env = dict(os.environ, HOME=str(tmp_path / "home"), TMPDIR=str(tmp_path / "tmp"),
               HERO_HOME=str(tmp_path / "hero"), PYTHONPATH=str(tmp_path))
    for name in ("home", "tmp", "hero"):
        (tmp_path / name).mkdir()
    env.pop("KIT_PACKPY", None)
    collected = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"],
                               cwd=ROOT, env=env, capture_output=True, text=True)
    assert collected.returncode == 0, collected.stdout + collected.stderr
    assert "test_selftest.py" in collected.stdout
    assert "test_smoke_check.py" in collected.stdout

    selected = subprocess.run([sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-rs", "tests/test_selftest.py",
                               "tests/test_smoke_check.py"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert selected.returncode == 0, selected.stdout + selected.stderr
    assert "passed, 2 skipped" in selected.stdout
    assert REASON in selected.stdout
