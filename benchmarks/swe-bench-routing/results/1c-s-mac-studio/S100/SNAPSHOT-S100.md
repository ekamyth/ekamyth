# Run 1c-s (Mac Studio), snapshot S100

**Run 1c-s, 100 valid pairs: descriptive only, no p-value.** The run stopped once, at 74 valid pairs, under its own pre-registered rule (pair 75: the harness could not apply arm A's patch). We then ruled, before running more pairs, that a patch the harness cannot apply is a FAIL (as SWE-bench scores it), counted pair 75 as both FAIL, and continued with the remaining 25 primary ids. Because the run stopped once and we saw 74 pairs before continuing, no confirmatory test is run and no better/worse/equal claim is made. The ruling is `plan/AMENDMENT-run1c-s-continue-to-100-mlpm-20261203.md`.

| | |
|---|---|
| Snapshot | S100 |
| Valid pairs | 100 |
| Ledger lines | 100 pairs; start 2026-12-03T10:41:13Z; END: 25 valid pairs of 25; COMPLETE; STOP lines: 1 |
| Arm A | plain Claude Code |
| Arm B | Claude Code with Ekamyth Agent OS 18.2.3 (wheel sha256 `1094e394…`, build `f6d3e2900ae3`) |
| Kit | commit `8012101ae4c3`, files pinned by `kit/SHA256SUMS` |
| Script | `bccf878d99f08f2e55b6b2ab5b9e7056701e213471a7d3f5dca61256dfd4f338` (the script we ran on the Studio; the published script's differences from it are listed in `CHANGES-vs-run.md` and in the README's "How this differs from the run we ran") |
| Read-out | `scripts/run1c-readout-v5.py`, run with `runs/` as the working directory on `RUN-LEDGER-1c-studio-S100.tsv` and the per-run results there, it reproduces the pass counts, model mix and cost (`cd runs`, then `python3 -I ../../../../scripts/run1c-readout-v5.py ../RUN-LEDGER-1c-studio-S100.tsv --verified <your verified.jsonl> --order ../../../../data/swe/1c/ORDER-1c-strata.tsv --n 100`). The contamination-scan and patch-similarity lines need the session streams and patches, which are not published, so they cannot be recomputed from this folder |

## The read-out, as printed

Cost lines are the kit's per-request estimates, NOT reconciled with the Console bill. The contamination line lists the
flagged pairs; they stay in the count. Because no confirmatory test runs, the read-out does not recompute the result without them.

```
ledger lines 100: valid 100
retained: 100 of the original 100 primary ids are valid pairs; replaced or not run: none
replacements 0: none
  holdout: none
  setup-invalid: none
  incomplete: none
valid pairs 100/100; estimated spend over ALL attempts (kit estimate, not the bill): plain $29.53, Agent OS $17.03
distinct-ids check (r7 N1): 100 distinct of 100 valid pairs: PASS
pass: plain 94/100 = 94.0% | Agent OS 90/100 = 90.0%
discordant: B-only 2, A-only 6; both pass 88, neither 4
difference B - A (unweighted) = -4.0 points, Newcombe paired 95% [-10.5, +1.9]
B-only share of discordant pairs 2/8 = 0.25, Clopper-Pearson 95% [0.03, 0.65]
contamination (r7; scan kinds NET-fetch/OUT/HID-strong in either arm): 34 flagged pair(s) of 100; flagged sessions plain 19, Agent OS 20; ids: sympy__sympy-23950, django__django-14007, django__django-14122, psf__requests-5414, django__django-13012, django__django-14752, sphinx-doc__sphinx-8548, django__django-13568, django__django-14999, django__django-11477, django__django-16256, django__django-15525, pydata__xarray-6721, sympy__sympy-19040, django__django-14725, astropy__astropy-14369, django__django-16938, pylint-dev__pylint-4661, pydata__xarray-3993, astropy__astropy-14182, pydata__xarray-4687, scikit-learn__scikit-learn-13496, django__django-11138, django__django-11551, sympy__sympy-13974, django__django-10554, django__django-16136, sympy__sympy-20428, django__django-11815, django__django-12663, astropy__astropy-14309, django__django-13933, django__django-16642, sphinx-doc__sphinx-9602
  other scan kinds (not flagging, counted): plain {'NET-pkg': 39}, Agent OS {'NET-pkg': 41}
NO CONFIRMATORY TEST: the ledger has 1 STOP line(s) (first: STOP: django__django-10554 ended in a state the plan does not classify or with an arm INVALID after a model call ({'A': 'INVALID', 'B': 'FAIL'}, calls {'A': 12, 'B': 28}); a person decides); every STOP is final (r7 L63, v5).
  stratum E: 40 pairs, B-only 1, A-only 1, diff +0.0 points
  stratum H: 10 pairs, B-only 0, A-only 1, diff -10.0 points
  stratum M: 50 pairs, B-only 1, A-only 4, diff -6.0 points
strata-weighted difference (pool weights over strata present): -4.0 points
cost (sum of the kit's per-request estimates, NOT reconciled with the Console bill; valid pairs only): plain $29.53 ($0.295/task, $0.31/solved) | Agent OS $17.03 ($0.170/task, $0.19/solved)
  (cost = sum of the per-request estimates; 31 session(s) carry a kit cost note, e.g. output not attributable across served models)
served-model mix plain (call kind, model: calls): main/claude-fable-5-2 1061
served-model mix Agent OS (call kind, model: calls): main/claude-opus-5-5 966, main/claude-sonnet-5-5 313, unknown/claude-fable-5-2 31
Opus share, Agent OS main replies (unit: API replies, de-duplicated by message id; NOT assistant events, which are more): 908/1210 = 75.0%
patch similarity vs official fix, plain: mean 0.424, median 0.335 over 100 patches (description only; not recall)
patch similarity vs official fix, Agent OS: mean 0.330, median 0.239 over 100 patches (description only; not recall)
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

- Preliminary: n of 100 planned; descriptive only below 100.
- Cost = kit estimate, NOT reconciled to the Console. No cost sentence is a result until reconciliation passes within 3%.
- Contamination scan runs after the run and is descriptive; flagged pairs are listed, not silently dropped.
- Graded by the official SWE-bench harness, run by us, on our Mac (Apple Silicon, x86_64 images under emulation; wording corrected 2026-12-03); not independently run. Verified-set
  recall is a caveat.
- No verdict and no retry in this build (18.2.3); results do not describe those features.
- Any confirm2 (Codex) finding that changes validity is stated; one that changes only labels is noted.
- Your workload will differ; run it yourself. Codex not measured.
