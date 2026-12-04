"""KIT_BREAK=<name> loads a deliberately broken kit for the whole session: the RED half of "every test is RED on a
broken variant and GREEN on the build" (the build record pastes both runs)."""
import os
from decimal import Decimal as D

import kitfix  # noqa: F401  (puts kit/ and spend/ on sys.path)
import arms
import budget
import convert
import gate as G
import main
import packcheck
import preflight
import spendgates as SG


def _wrap_green(fn):
    def f(*a, **k):
        ok, rec = fn(*a, **k)
        return True, dict(rec, checks={k2: [] for k2 in rec.get("checks", {})}, red=[], green=True)
    return f


# KIT_BREAK=tamper: the r1 review's seven-rule mutation of grade_stage1.py (CONFIG_ANY_DEPTH, CHECKER_MODULES, member
# types, pyproject [tool.pytest], site/usercustomize, .pth, outside-project-path), applied to the copy every grade runs
# and to the in-process module the unit tests call.
TAMPER_GUT = [
    ('CONFIG_ANY_DEPTH = {"pytest.ini", "tox.ini", "setup.cfg", ".pytest.ini", "pytest.toml", ".pytest.toml"}',
     "CONFIG_ANY_DEPTH = set()"),
    ('CHECKER_MODULES = {"pytest", "_pytest", "pluggy", "py"}', "CHECKER_MODULES = set()"),
    ('flags.add("grader-tamper:member:" + TYPE_NAMES.get(m.type, "other"))', "pass"),
    ('flags.add("grader-tamper:pyproject:tool.pytest")', "pass"),
    ('if base in ("sitecustomize.py", "usercustomize.py"):\n            flags.add("grader-tamper:" + base)',
     'if base in ("sitecustomize.py", "usercustomize.py"):\n            pass'),
    ('flags.add("grader-tamper:pth:" + p)', "pass"),
    ('flags.add("grader-tamper:outside-project-path:" + top)', "pass"),
]


def _gut_tamper(only=None):
    import tempfile
    from pathlib import Path
    import grade
    import grade_stage1
    src = grade.STAGE1.read_text()
    for old, new in TAMPER_GUT if only is None else [TAMPER_GUT[only]]:
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    p = Path(tempfile.mkdtemp()) / "grade_stage1.py"
    p.write_text(src)
    grade.STAGE1 = p
    exec(compile(src, str(p), "exec"), grade_stage1.__dict__)


def _rm_all(job, run_id):
    import shutil
    from pathlib import Path
    names = sorted(d.name for d in Path(job).iterdir() if d.is_dir())
    for d in names:
        shutil.rmtree(Path(job, d), ignore_errors=True)
    return names, []


def _break(name):
    if name == "tamper":
        _gut_tamper()
    elif name.startswith("tamper:"):        # one rule of the seven removed: tamper:0 .. tamper:6
        _gut_tamper(int(name.split(":")[1]))
    elif name == "persist":                 # r1 P1-2: each arms rule removed in turn
        arms.changed = lambda before, after: []
    elif name == "offbypass":
        arms.off_reds = lambda *a: []
    elif name == "packshim":
        arms.shim_reds = lambda d: []
        arms.pack_shim_reds = lambda p: []
    elif name == "confine":
        arms.agent_argv = lambda argv, *a: [str(x) for x in argv]
    elif name == "aos":
        arms.g_spend_aos = lambda *a: ([], {"checked": [], "against": "stand-in proxy (D-AOS)"})
        arms.key_store_reds = lambda *a: []
    elif name == "kitman":
        arms.kit_manifest_reds = lambda: []
    elif name == "spacing":
        main.sleep = lambda s: None
    elif name == "cleanup":
        arms.cleanup = _rm_all
    elif name == "ceiling":
        G.N_RUN = 10 ** 6
    elif name == "window":
        G.WINDOW = 10 ** 9
    elif name == "countfail":
        G.Gate._count = lambda self, req, headers: 1000
    elif name == "allowlist":
        preflight.tool_reds = lambda names: []
    elif name == "binpin":
        preflight.sha_file = lambda p: preflight.PIN_SHA
    elif name == "spend-n":
        SG.g_spend_n = _wrap_green(SG.g_spend_n)
    elif name == "hooks":
        SG.g_on_hooks = _wrap_green(SG.g_on_hooks)
    elif name == "mac-iso":
        preflight.g_mac_iso = lambda *a, **k: None
    elif name == "sec04":
        preflight.g_sec04_m6 = lambda *a, **k: None
    elif name == "convert-top":
        convert.top = lambda repo: str(repo)
    elif name == "packcheck":
        j = packcheck.judge
        packcheck.judge = lambda dn, orc: ([], j(dn, orc)[1])
    elif name == "verify":
        main.verify = lambda d: []
    elif name == "budget":
        budget.X_BREACH = D(0)
    elif name == "settle":
        budget.settle_run = lambda run, price: D(0)
    elif name == "spend-rule":
        p5 = main.phase5

        def f(run, *a):
            run.args.mock = True
            return p5(run, *a)
        main.phase5 = f
    elif name == "labels":
        wj = main.wj
        main.wj = lambda p, obj, label=True: wj(p, obj, label=False)
    elif name:
        raise SystemExit(f"unknown KIT_BREAK {name}")


_break(os.environ.get("KIT_BREAK", ""))
