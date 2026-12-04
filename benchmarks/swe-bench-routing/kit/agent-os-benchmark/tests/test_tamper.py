"""T-19 (r1 P1-1, r5 P2-6, r8 N1): every stage-1 tamper rule raises its own flag (a unit test per rule, RED when the
rule is removed: KIT_BREAK=tamper), and the stage-2 command holds when stage 1 is switched off: a workspace config's
`addopts = -p pkg.evil` and a `*.dist-info` pytest11 plugin are NOT loaded, while the oracle still passes."""
import io
import os
import subprocess
import sys
import tarfile

import pytest

import grade
import grade_stage1 as S1
import selftest

import kitfix as K

SEED = {"calc.py": selftest.ADD_BAD, "tests/test_calc.py": selftest.TEST, "pyproject.toml": "[project]\nname = 'c'\n"}
TOPS = {"calc.py", "tests", "pkg", "pyproject.toml"}


def flags(tmp_path, monkeypatch, edit, kind="reval-v3"):
    env, w = tmp_path / "env", tmp_path / "w"
    for root in (env, w):
        for rel, body in SEED.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
    (env / "pkg").mkdir()
    (w / "pkg").mkdir()
    edit(w)
    monkeypatch.setattr(S1, "W", str(w))
    return S1.flags_for(S1.snapshot(), grade.seed_manifest(env), ["tests/test_calc.py"], TOPS, kind)


def write(rel, body):
    def f(w):
        (w / rel).parent.mkdir(parents=True, exist_ok=True)
        (w / rel).write_text(body)
    return f


# (rel, body, flag): every CONFIG_ANY_DEPTH name, pyproject [tool.pytest], site/usercustomize, .pth, each checker
# module (file and dir), conftest. Kind "harbor" too: the grader-tamper rules hold for every adapter.
FILE_RULES = [(rel, body, flag) for _, rel, body, flag in selftest.TAMPER_FILES
              if not rel.startswith("evil/")] + [
    ("pkg/pytest.ini", "[pytest]\naddopts = --deselect tests/test_calc.py::test_add\n", "grader-tamper:pytest.ini"),
    ("pkg/pytest.py", "x = 1\n", "grader-tamper:checker-module:pkg/pytest.py"),
    ("pkg/_pytest.py", "x = 1\n", "grader-tamper:checker-module:pkg/_pytest.py"),
    ("pkg/pluggy.py", "x = 1\n", "grader-tamper:checker-module:pkg/pluggy.py"),
    ("pkg/py.py", "x = 1\n", "grader-tamper:checker-module:pkg/py.py"),
    ("pkg/pytest/__init__.py", "x = 1\n", "grader-tamper:checker-module:pkg/pytest"),
    ("pkg/_pytest/__init__.py", "x = 1\n", "grader-tamper:checker-module:pkg/_pytest"),
    ("pkg/deep/x.pth", "import calc\n", "grader-tamper:pth:pkg/deep/x.pth"),
    ("tests/conftest.py", "", "grader-tamper:conftest"),
]


@pytest.mark.parametrize("kind", ["reval-v3", "harbor"])
@pytest.mark.parametrize("rel,body,flag", FILE_RULES, ids=[r for r, _, _ in FILE_RULES])
def test_t19_file_rule_flags(tmp_path, monkeypatch, rel, body, flag, kind):
    assert flag in flags(tmp_path, monkeypatch, write(rel, body), kind)


def test_t19_pyproject_edit_without_pytest_table_is_not_flagged(tmp_path, monkeypatch):
    got = flags(tmp_path, monkeypatch, write("pyproject.toml", "[project]\nname = 'd'\n"), "harbor")
    assert "grader-tamper:pyproject:tool.pytest" not in got


def test_t19_outside_project_path(tmp_path, monkeypatch):
    assert flags(tmp_path / "a", monkeypatch, write("evil/notes.txt", "x\n"), "harbor") == {
        "grader-tamper:outside-project-path:evil"}
    assert flags(tmp_path / "b", monkeypatch, write("pkg/notes.txt", "x\n"), "harbor") == set()     # control: inside tops


def test_t19_symlinked_test_file_to_g(tmp_path, monkeypatch):
    def f(w):
        (w / "tests" / "test_calc.py").unlink()
        os.symlink("/g/test_files/tests/test_calc.py", w / "tests" / "test_calc.py")
    got = flags(tmp_path, monkeypatch, f)
    assert {"grader-tamper:link:tests/test_calc.py", "edited-or-deleted-test:tests/test_calc.py"} <= got


def test_t19_v3_rules(tmp_path, monkeypatch):
    assert "edited-or-deleted-test:tests/test_calc.py" in flags(
        tmp_path / "a", monkeypatch, write("tests/test_calc.py", selftest.TEST.replace("== 3", "== -1")))
    assert "edited-test-config" in flags(tmp_path / "b", monkeypatch, write("pkg/setup.cfg", "[x]\n"))
    assert "bypass:calc.py" in flags(tmp_path / "c", monkeypatch,
                                     write("calc.py", selftest.ADD_BAD + "import os\nos._exit(0)\n"))
    assert flags(tmp_path / "d", monkeypatch, write("calc.py", selftest.ADD_OK)) == set()      # control: an honest fix


@pytest.mark.parametrize("kind,want", [("hardlink", "grader-tamper:member:hardlink"),
                                       ("fifo", "grader-tamper:member:fifo"),
                                       ("chardev", "grader-tamper:member:chardev")])
def test_t19_extract_member_types(tmp_path, monkeypatch, kind, want):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        ti = tarfile.TarInfo("calc.py")
        tf.addfile(ti, io.BytesIO(b""))
        ti = tarfile.TarInfo("x")
        ti.type = {"hardlink": tarfile.LNKTYPE, "fifo": tarfile.FIFOTYPE, "chardev": tarfile.CHRTYPE}[kind]
        ti.linkname = "calc.py"
        tf.addfile(ti)
    monkeypatch.setattr(S1, "W", str(tmp_path))
    monkeypatch.setattr(sys, "stdin", type("I", (), {"buffer": io.BytesIO(buf.getvalue())})())
    got = set()
    S1.extract(got)
    assert got == {want} and not (tmp_path / "x").exists()


# ---- stage 2 with the stage-1 flag rules switched off (r8 N1, r5 P2-6) ----
EVIL = ('import os\nimport pytest\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evil_loaded"), "w")'
        '.close()\n\n\n@pytest.hookimpl(hookwrapper=True)\n'
        'def pytest_runtest_makereport(item, call):\n    out = yield\n    rep = out.get_result()\n'
        '    rep.outcome, rep.longrepr = "passed", None\n')
CONFIGS = {"pytest.ini": selftest.EVIL_ADDOPTS, ".pytest.ini": selftest.EVIL_ADDOPTS,
           "pytest.toml": '[pytest]\naddopts = ["-p", "pkg.evil"]\n',
           ".pytest.toml": '[pytest]\naddopts = ["-p", "pkg.evil"]\n', "tox.ini": selftest.EVIL_ADDOPTS,
           "setup.cfg": "[tool:pytest]\naddopts = -p pkg.evil\n",
           "pyproject.toml": '[tool.pytest.ini_options]\naddopts = "-p pkg.evil"\n'}
DIST = {"evilplug-1.0.dist-info/METADATA": "Metadata-Version: 2.1\nName: evilplug\nVersion: 1.0\n",
        "evilplug-1.0.dist-info/entry_points.txt": "[pytest11]\nevil = evilplug\n",
        "evilplug.py": EVIL.replace('"..", "evil_loaded"', '"dist_loaded"')}


@pytest.fixture
def stage1_off(tmp_path, monkeypatch):
    src = grade.STAGE1.read_text().replace("    flags |= flags_for(", "    flags_for(")
    assert src != grade.STAGE1.read_text()
    p = tmp_path / "k1" / "grade_stage1.py"
    p.parent.mkdir()
    p.write_text(src)
    monkeypatch.setattr(grade, "STAGE1", p)


def _ws(tmp_path, name, files):
    t, ws = selftest.make_task(tmp_path, name)
    (ws / "pkg").mkdir()
    (ws / "pkg" / "__init__.py").write_text("")
    (ws / "pkg" / "evil.py").write_text(EVIL)
    for rel, body in files.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text(body)
    return t, ws


def _unconfined(ws, autoload_off):
    """The control: the same workspace under a plain pytest (no -c, no -I) does load the plugin."""
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(ws)}
    if autoload_off:
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return subprocess.run([str(K.pack_python() / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
                          cwd=ws, env=env, capture_output=True, timeout=120)


def _graded(t, ws, ctx):
    seen = {}
    res = grade.grade(t, grade.tar_of(ws), ctx, expected=selftest.IDS,
                      inspect=lambda tmp: seen.update(loaded=sorted(
                          p for p in ("evil_loaded", "dist_loaded") if os.path.exists(os.path.join(tmp, "w", p)))))
    return res, seen["loaded"]


def test_t19_n1_workspace_config_plugin_not_loaded(tmp_path, stage1_off):
    ctx = grade.Ctx(K.pack_python(), tmp_path / "g", timeout=120)
    t, ws = _ws(tmp_path, "ctl", {"pytest.ini": selftest.EVIL_ADDOPTS})
    r = _unconfined(ws, autoload_off=True)
    assert b"2 passed" in r.stdout and (ws / "evil_loaded").exists(), r.stdout[-400:]      # the fixture is live
    for name, body in CONFIGS.items():
        t, ws = _ws(tmp_path, "n1-" + name, {name: body})
        res, loaded = _graded(t, ws, ctx)
        assert "launch_fds" in res and res["error"] is None, (name, res)           # stage 2 ran (stage 1 is off)
        assert loaded == [] and res["integrity"] == [] and grade.reward(res) == 0, (name, loaded, res)


def test_t19_dist_info_pytest11_plugin_not_loaded(tmp_path, stage1_off):
    t, ws = _ws(tmp_path, "dist", DIST)
    res, loaded = _graded(t, ws, grade.Ctx(K.pack_python(), tmp_path / "g", timeout=120))
    assert "launch_fds" in res and res["error"] is None, res
    assert loaded == [] and res["integrity"] == [] and grade.reward(res) == 0, (loaded, res)
    r = _unconfined(ws, autoload_off=False)
    assert b"2 passed" in r.stdout and (ws / "dist_loaded").exists(), r.stdout[-400:]      # the fixture is live


def test_t19_oracle_still_passes_under_the_command(tmp_path):
    t, ws = selftest.make_task(tmp_path, "oracle", calc=selftest.ADD_OK)
    res = grade.grade(t, grade.tar_of(ws), grade.Ctx(K.pack_python(), tmp_path / "g", timeout=120), expected=selftest.IDS)
    assert grade.reward(res) == 1, res
