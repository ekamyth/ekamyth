"""MEASURE-ONLY test-runner line: only for provisioned/partial tasks, only with the flag, identical text for both arms."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent


def _load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RP = _load("run_pair_swe_prompt", KIT / "mac_smoke" / "run_pair.py")


def mk(tmp_path, iid, status, with_py=True):
    d = tmp_path / iid
    (d / "venv" / "bin").mkdir(parents=True)
    (d / "RESULT.json").write_text(json.dumps({"status": status}))
    if with_py:
        (d / "venv" / "bin" / "python").write_text("")
    return d


def test_flag_off_is_the_statement_alone(tmp_path):
    mk(tmp_path, "django__django-1", "provisioned")
    RP.TEST_RUNNER["envs"] = None
    assert RP.swe_prompt("django__django-1", "S") == "S"


def test_provisioned_and_partial_get_one_identical_line(tmp_path):
    for st in ("provisioned", "provisioned-partial"):
        d = mk(tmp_path / st, "django__django-1", st) if (tmp_path / st).mkdir() is None else None
        RP.TEST_RUNNER["envs"] = str(tmp_path / st)
        a = RP.swe_prompt("django__django-1", "S")
        b = RP.swe_prompt("django__django-1", "S")
        assert a == b == f"S\n\nTo run tests, use {d}/venv/bin/python"


def test_not_provisioned_missing_python_or_missing_result_get_nothing(tmp_path):
    mk(tmp_path, "a__a-1", "check-failed")
    mk(tmp_path, "b__b-1", "provisioned", with_py=False)
    RP.TEST_RUNNER["envs"] = str(tmp_path)
    assert RP.swe_prompt("a__a-1", "S") == "S"
    assert RP.swe_prompt("b__b-1", "S") == "S"
    assert RP.swe_prompt("c__c-1", "S") == "S"


def test_sympy_names_its_runner(tmp_path):
    d = mk(tmp_path, "sympy__sympy-1", "provisioned")
    RP.TEST_RUNNER["envs"] = str(tmp_path)
    assert RP.swe_prompt("sympy__sympy-1", "S").endswith(f"use {d}/venv/bin/python bin/test <test file>")
