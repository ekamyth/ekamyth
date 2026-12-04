# Run 1e (Mac Studio), snapshot S100: Agent OS 0.1.37rc6 (routing release) vs plain Claude Code

**Run 1e, 100 valid pairs.** The read-out reports exact two-sided McNemar p = 0.0625 on 100 valid pairs. The maintainers report that the analysis and ordering were pre-registered; PLAN-run1e r3.1 and its r2 delta are not included, so this package alone does not establish preregistration or that the analysis ran only once. Cost lines are kit estimates until the bill reconciliation page.

| | |
|---|---|
| Snapshot | S100 |
| Valid pairs | 100 |
| Ledger lines | 100 pairs; start 2026-12-04T04:30:43Z; END: 100 valid pairs of 100; COMPLETE |
| Arm A | plain Claude Code |
| Arm B | Claude Code with Ekamyth Agent OS 0.1.37rc6, the routing release (wheel sha256 `013b0a740f449b9d540b98ee2e29757459cc8c75e28a042abeff2ca2a9335796`). Maintainer-reported target release; the run used an internal build (wheel db858fde…, build cd3d9bde39, reported as provenance only), and equivalence to this release is not independently verifiable from this package. The maintainers' member comparison is `MEMBER-COMPARISON-rc6-vs-run-wheel.md` |
| Task order | The same 100 ids as run 1c-s, Sonnet-routed ids first (order maintainer-reported as fixed before any 1e data; the set is unchanged) |
| Kit | commit `8012101ae4c3`, files pinned by `kit/SHA256SUMS` |
| Driver | run1c-driver v5.1 (patch not applied = FAIL for that arm, no STOP); see `CHANGES-vs-run.md` |
| Read-out | `scripts/run1c-readout-v5.py`, run from this folder on `RUN-LEDGER-1e-studio-S100.tsv` and the per-run results in `runs/`, it reproduces the pass counts, model mix and cost (`cd` here, then `python3 -I ../../../scripts/run1c-readout-v5.py RUN-LEDGER-1e-studio-S100.tsv --verified <your verified.jsonl>`). The contamination-scan and patch-similarity lines need the session streams and patches, which are not published, so they cannot be recomputed from this folder |

## The read-out, as printed

Cost lines are the kit's per-request estimates, NOT reconciled with the Console bill. The contamination line lists the
flagged pairs; they stay in the count. The confirmatory test uses all 100 valid pairs. The Studio sensitivity calculation excludes the 36 flagged pairs and uses the remaining 64 pairs; the published folder cannot regenerate the flags because session streams are absent.

```
ledger lines 100: valid 100
retained: 100 of the original 100 primary ids are valid pairs; replaced or not run: none
replacements 0: none
  holdout: none
  setup-invalid: none
  incomplete: none
valid pairs 100/100; estimated spend over ALL attempts (kit estimate, not the bill): plain $30.24, Agent OS $16.45
distinct-ids check (r7 N1): 100 distinct of 100 valid pairs: PASS
pass: plain 98/100 = 98.0% | Agent OS 93/100 = 93.0%
discordant: B-only 0, A-only 5; both pass 93, neither 2
difference B - A (unweighted) = -5.0 points, Newcombe paired 95% [-11.1, -0.6]
B-only share of discordant pairs 0/5 = 0.00, Clopper-Pearson 95% [0.00, 0.52]
contamination (r7; scan kinds NET-fetch/OUT/HID-strong in either arm): 36 flagged pair(s) of 100; flagged sessions plain 22, Agent OS 22; ids: sympy__sympy-23950, django__django-11603, django__django-14999, django__django-14725, django__django-14373, pylint-dev__pylint-4661, pydata__xarray-3993, sympy__sympy-12096, django__django-12741, django__django-12713, sympy__sympy-15017, django__django-16485, django__django-14007, psf__requests-5414, django__django-14752, django__django-13028, django__django-15104, astropy__astropy-14508, django__django-16256, sphinx-doc__sphinx-9711, django__django-15525, pydata__xarray-2905, django__django-16938, django__django-12965, django__django-16950, scikit-learn__scikit-learn-13496, django__django-16454, django__django-11138, django__django-11964, django__django-11551, scikit-learn__scikit-learn-13135, django__django-16136, sympy__sympy-20428, django__django-12663, astropy__astropy-14309, django__django-13933
  other scan kinds (not flagging, counted): plain {'NET-pkg': 29}, Agent OS {'NET-pkg': 37}
CONFIRMATORY TEST (one, r5 §2): exact two-sided McNemar p = 0.0625 (alpha 0.05) on 100 valid pairs
SENSITIVITY (r7), without the 36 flagged pair(s): 64 pairs, B-only 0, A-only 5; difference B - A = -7.8 points, Newcombe paired 95% [-17.0, -0.6]; exact McNemar p = 0.0625
claim condition (r7): primary and sensitivity agree in direction and in the p <= 0.05 decision: YES
  stratum E: 40 pairs, B-only 0, A-only 0, diff +0.0 points
  stratum H: 10 pairs, B-only 0, A-only 1, diff -10.0 points
  stratum M: 50 pairs, B-only 0, A-only 4, diff -8.0 points
strata-weighted difference (pool weights over strata present): -5.0 points
cost (sum of the kit's per-request estimates, NOT reconciled with the Console bill; valid pairs only): plain $30.24 ($0.302/task, $0.31/solved) | Agent OS $16.45 ($0.165/task, $0.18/solved)
  (cost = sum of the per-request estimates; 0 session(s) carry a kit cost note, e.g. output not attributable across served models)
served-model mix plain (call kind, model: calls): main/claude-fable-5-2 1085
served-model mix Agent OS (call kind, model: calls): main/claude-opus-5-5 960, main/claude-sonnet-5-5 346
Opus share, Agent OS main replies (unit: API replies, de-duplicated by message id; NOT assistant events, which are more): 901/1206 = 74.7%
patch similarity vs official fix, plain: mean 0.406, median 0.377 over 100 patches (description only; not recall)
patch similarity vs official fix, Agent OS: mean 0.340, median 0.264 over 100 patches (description only; not recall)
sessions that timed out (scored FAIL): 0 []

MIX TABLES (descriptive; the 1c valid pairs vs the full 500 Verified tasks)
repo mix, valid pairs (n=100) vs all 500:
  django/django                valid 50 (50.0%)     all 231 (46.2%)
  sympy/sympy                  valid 13 (13.0%)     all 75 (15.0%)
  sphinx-doc/sphinx            valid 8 (8.0%)       all 44 (8.8%)
  matplotlib/matplotlib        valid 4 (4.0%)       all 34 (6.8%)
  scikit-learn/scikit-learn    valid 6 (6.0%)       all 32 (6.4%)
  astropy/astropy              valid 8 (8.0%)       all 22 (4.4%)
  pydata/xarray                valid 7 (7.0%)       all 22 (4.4%)
  pytest-dev/pytest            valid 1 (1.0%)       all 19 (3.8%)
  pylint-dev/pylint            valid 1 (1.0%)       all 10 (2.0%)
  psf/requests                 valid 1 (1.0%)       all 8 (1.6%)
  mwaskom/seaborn              valid 1 (1.0%)       all 2 (0.4%)
  pallets/flask                valid 0 (0.0%)       all 1 (0.2%)
difficulty mix (dataset field), valid pairs vs all:
  15 min - 1 hour      valid 50 (50.0%)     all 261 (52.2%)
  <15 min fix          valid 40 (40.0%)     all 194 (38.8%)
  1-4 hours            valid 9 (9.0%)       all 42 (8.4%)
  >4 hours             valid 1 (1.0%)       all 3 (0.6%)
eligibility filter, FROM THE TASKS CHECKED SO FAR (165 decided of 500), NOT THE WHOLE SET: eligible 161, ineligible 4, unavailable (image) 0
  django/django                decided  85: eligible 84, ineligible 1, unavailable 0
  sympy/sympy                  decided  19: eligible 19, ineligible 0, unavailable 0
  sphinx-doc/sphinx            decided  13: eligible 13, ineligible 0, unavailable 0
  astropy/astropy              decided  11: eligible 11, ineligible 0, unavailable 0
  pydata/xarray                decided  11: eligible 11, ineligible 0, unavailable 0
  matplotlib/matplotlib        decided   9: eligible 9, ineligible 0, unavailable 0
  scikit-learn/scikit-learn    decided   8: eligible 8, ineligible 0, unavailable 0
  pylint-dev/pylint            decided   3: eligible 1, ineligible 2, unavailable 0
  pytest-dev/pytest            decided   3: eligible 3, ineligible 0, unavailable 0
  psf/requests                 decided   2: eligible 1, ineligible 1, unavailable 0
  mwaskom/seaborn              decided   1: eligible 1, ineligible 0, unavailable 0
The full stream scan listing (every flagged session and kind) is run1c-stream-scan-v5.py, run after this read-out; its totals go in the report.
```

## Caveats (printed on every snapshot)

- Cost = kit estimate, NOT reconciled to the Console. No cost sentence is a result until reconciliation passes within 3%.
- Contamination scan runs after the run and is descriptive; flagged pairs are listed, not silently dropped.
- Graded by the official SWE-bench harness, run by us, on our Mac (Apple Silicon, x86_64 images under emulation; wording corrected 2026-12-03); not independently run. Verified-set
  recall is a caveat.
- No verdict and no retry in this build (0.1.37rc6); results do not describe those features.
- Independent-review findings that change validity are disclosed; label-only corrections are noted.
- Your workload will differ; run it yourself. Codex not measured.
