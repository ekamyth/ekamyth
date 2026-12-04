"""The pack check (§3f, §3d): for every task, through the SAME confined grader as a task run, the do-nothing control
(headline false, EVERY fail_to_pass id fails: a kit tightening beyond v3's precheck_code), the oracle (solution
applied: headline true, integrity empty; it records the full JUnit id list later grades check the shape against) and
the bundle shas. No negatives (the pack has none). Exclusions go to the RUN dir's errata.json, never into the pack."""
import hashlib
import json
import os
import random
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import convert
import grade

KIT = Path(__file__).resolve().parent
SEED = 20261121


def kit_sha():
    h = hashlib.sha256()
    for p in sorted(KIT.rglob("*.py")):
        h.update(str(p.relative_to(KIT)).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def oracle_tree(task_dir, dst):
    shutil.copytree(task_dir / "environment", dst, symlinks=True)
    ov = task_dir / "solution" / "overlay"
    for p in sorted(ov.rglob("*")) if ov.exists() else []:
        if p.is_file():
            q = Path(dst, p.relative_to(ov))
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, q)
    for rel in (task_dir / "solution" / "deleted.txt").read_text().splitlines():
        q = Path(dst, rel)
        if q.is_file() or q.is_symlink():
            q.unlink()
    return dst


def _grade_one(task_dir, ctx, which):
    if which == "do-nothing":
        return grade.grade(task_dir, grade.tar_of(task_dir / "environment"), ctx)
    os.makedirs(ctx.tmp_root, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ctx.tmp_root) as t:
        return grade.grade(task_dir, grade.tar_of(oracle_tree(task_dir, Path(t, "o"))), ctx)


def check_task(task_dir, ctx):
    """-> (excluded: [(check, reason)], record)."""
    return judge(*(_grade_one(task_dir, ctx, w) for w in ("do-nothing", "oracle")))


def judge(dn, orc):
    out, rec = [], {}
    rec["do_nothing"] = {k: dn[k] for k in ("headline", "checks", "integrity", "error")}
    if dn["error"] or dn["integrity"]:
        out.append(("do-nothing", f"grader: {dn['error'] or dn['integrity']}"))
    elif dn["headline"] or any(c["met"] for c in dn["checks"]):
        out.append(("do-nothing", "a fail_to_pass id passes on the seed (kit rule: every fail_to_pass id must "
                                  "fail; v3's precheck_code needs only one)"))
    rec["oracle"] = {k: orc[k] for k in ("headline", "checks", "integrity", "error")}
    rec["expected"] = [i for i, _ in orc.get("cases") or []]
    if orc["error"] or orc["integrity"] or not orc["headline"]:
        why = orc["error"] or orc["integrity"] or [c["id"] for c in orc["checks"] if not c["met"]] or \
            [i for i, o in orc.get("cases") or [] if o in ("failed", "error")]
        out.append(("oracle", f"headline false: {json.dumps(why)[:400]}"))
    return out, rec


def run(pack, run_dir, ctx, workers=12):
    """-> (survivors, ab, aa, errata). Writes <run>/packcheck/<task>.json and <run>/errata.json."""
    pack, run_dir = Path(pack), Path(run_dir)
    pj = json.loads((pack / "PACK.json").read_bytes())
    pack_sha, bad = convert.verify_pack(pack)
    ks = kit_sha()
    errata = []
    bad_tasks = {p.split("/")[1] for p in bad if p.startswith("tasks/")}
    if bad and not bad_tasks:
        bad_tasks = set(pj["tasks"])      # a pack-level file failed: nothing in it is trusted
    for t in sorted(bad_tasks):
        errata.append({"task": t, "check": "bundle-sha", "reason": "files do not re-verify against PACK.json",
                       "kit_sha256": ks})
    todo = [t for t in pj["tasks"] if t not in bad_tasks]
    (run_dir / "packcheck").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(workers) as ex:
        fut = {t: [ex.submit(_grade_one, pack / "tasks" / t, ctx, w) for w in ("do-nothing", "oracle")] for t in todo}
        got = {t: judge(f[0].result(), f[1].result()) for t, f in fut.items()}
    survivors = []
    for t in pj["tasks"]:
        if t not in got:
            continue
        ex_, rec = got[t]
        (run_dir / "packcheck" / f"{t}.json").write_text(json.dumps(
            dict(rec, task=t, pack_sha256=pack_sha, environment="box-test"), indent=1, sort_keys=True))
        for check, reason in ex_:
            errata.append({"task": t, "check": check, "reason": reason, "kit_sha256": ks})
        if not ex_:
            survivors.append(t)
    (run_dir / "errata.json").write_text(json.dumps({"environment": "box-test", "pack_sha256": pack_sha,
                                                     "excluded": errata}, indent=1, sort_keys=True))
    ab = survivors[:3]
    aa = random.Random(SEED).sample(sorted(ab), min(2, len(ab)))
    return survivors, ab, aa, errata


def expected_ids(run_dir, task):
    return json.loads(Path(run_dir, "packcheck", f"{task}.json").read_text())["expected"]


if __name__ == "__main__":
    import sys
    pack, run_dir, packpy = sys.argv[1:4]
    os.makedirs(run_dir, exist_ok=True)
    s, ab, aa, er = run(pack, run_dir, grade.Ctx(packpy, Path(run_dir, "tmp")))
    print(json.dumps({"survivors": s, "ab": ab, "aa": aa, "errata": er}, indent=1))
