"""The clean pack python (§3c): a venv with no Agent OS, whose third-party packages are symlinks to a site source.

build: `/usr/bin/python3.12 -m venv --without-pip <dst>`, then a symlink for every site-source entry EXCEPT
`__editable__*`, `ekamyth-*` and `__pycache__`. check: run from cwd `/` with -I: find_spec("hero") is None, no
distribution whose name contains `ekamyth`, pytest imports, and <dst>/bin has no `hero`."""
import json
import subprocess
import sys
from pathlib import Path

EXCLUDE = ("__editable__", "ekamyth-", "__pycache__")
CHECK = r'''
import importlib.util, importlib.metadata as m, json, sys
names = sorted(d.metadata["Name"] or "" for d in m.distributions())
try:
    import pytest; pv = pytest.__version__
except Exception as e:
    pv = None
print(json.dumps({"hero": importlib.util.find_spec("hero") is None, "ekamyth": [n for n in names if "ekamyth" in n.lower()],
                  "pytest": pv, "version": sys.version, "dists_sha256": __import__("hashlib").sha256(
                  json.dumps(names).encode()).hexdigest()}))
'''


def build(dst, site_source, python="/usr/bin/python3.12"):
    dst = Path(dst)
    subprocess.run([python, "-m", "venv", "--without-pip", str(dst)], check=True, env={"PATH": "/usr/bin:/bin"})
    sp = next(dst.glob("lib/python3*/site-packages"))
    for e in sorted(Path(site_source).iterdir()):
        if e.name.startswith(EXCLUDE):
            continue
        (sp / e.name).symlink_to(e.resolve())
    return dst


def check(dst):
    """-> (ok, record). The record goes into plan.json."""
    dst = Path(dst)
    r = subprocess.run([str(dst / "bin" / "python"), "-I", "-c", CHECK], cwd="/", capture_output=True,
                       env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        got = json.loads(r.stdout)
    except ValueError:
        return False, {"path": str(dst), "error": r.stderr.decode()[-300:]}
    bin_hero = any(p.name.startswith("hero") for p in (dst / "bin").iterdir())
    ok = got["hero"] and not got["ekamyth"] and got["pytest"] is not None and not bin_hero
    rec = {"path": str(dst), "sys.version": got["version"], "dists_sha256": got["dists_sha256"],
           "check": {"find_spec_hero_none": got["hero"], "ekamyth_dists": got["ekamyth"], "pytest": got["pytest"],
                     "bin_has_hero": bin_hero}, "ok": ok}
    return ok, rec


if __name__ == "__main__":
    ok, rec = check(sys.argv[1])
    print(json.dumps(rec, indent=1))
    sys.exit(0 if ok else 2)
