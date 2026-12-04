# Run 4 readout

Built against API-key kit `d59d7bcadb8ed142bdd183e9415e94fc3d40c475`.
This is an offline reader; it starts no agent, provider, subprocess or network client.
It imports `proof_replay` and uses its `run_pair.Watch`, `parse_stream`, pricing
and Console cross-check unchanged.

From the kit checkout:

```sh
python3 agent-os-benchmark/mac_smoke/run4_readout.py OUT --console-usd-a A_USD --console-usd-b B_USD
```

`OUT` is one complete run directory. Console arguments are optional dollar figures
for each arm's workspace over that run's window. The Console figure is the bill;
the priced usage sum is the cross-check. No Console figure prints **not measured**,
never PASS. A difference of exactly 3% of the Console figure passes; more fails.
No result of this check changes a statistical line's verdict.

Required saved inputs:

- `run.json`: `order` (unique task IDs), `starting_model` (or `model`), and
  `ids_file_sha256` or `tasks_file_sha256`. When the base SWE runner recorded only
  `ids_file`, the reader hashes that exact file. Relative paths resolve under OUT.
  If the recorded file is available, its hash and task IDs must agree with the run
  metadata, allowing only recorded `pre_run_excluded` IDs. `n`, if present, must
  equal the order's length. Copied runs must retain the IDs file or its digest.
- One `results.jsonl` row per `(task_id, arm)`, with `pass` (Boolean), matching
  `outcome` (`PASS`/`FAIL`), and finite nonnegative `wall_s`. A timeout, turn cap,
  invalid outcome or nonempty reason is not a harness pass measurement.
- Both `<task>/stream-noaos.jsonl` and `<task>/stream-yesaos.jsonl` for **every**
  run ID. Missing tasks/arms/rows, duplicate results or extra task streams refuse
  the readout rather than selecting only complete pairs. The known 3-task SMOKE
  IDs digest `c1ef2b547fae1f8a16c218a7413b30f21d9e229e52842d3badfc2ef6bfb662a7`
  always refuses. SMOKE is never pooled.

No live home, meter journal or credential store is discovered or queried.

## Six lines and statistical convention

The unit is the **task**. ALL and each measured split report n, the plain and
Agent OS means, the comparison estimate, 95% CI and verdict for each line:

| Line | Task measurement |
|---|---|
| pass | Harness result, 0 or 1 |
| $/task | `Watch.account`'s whole-bill priced sum, including residual usage |
| cache $ | Cache read plus cache write dollars, including residual cache usage |
| turns | Deduped streamed calls whose call kind is `main` |
| wall | Harness row's wall seconds |
| prompt tokens per call | Mean uncached input over all deduped streamed calls within the task |

Background aggregate usage contributes dollars but has no observable call count;
it is excluded from turns and prompt tokens per call. Prompt averages include
main, sub-agent and compaction calls; tasks have equal weight regardless of their
call counts. Missing call-kind evidence makes turns INCOMPLETE.

For each line and split, start a fresh `random.Random(20261128)`, draw **10,000**
samples of n task indices with replacement, and use those same indices for both
arms. Compute the ratio of Agent OS / plain task means; for pass compute their
difference. CIs are the 2.5th/97.5th percentiles of sorted estimates, linearly
interpolated at `(B - 1) * p`. The CLI offers no bootstrap override; a smaller B
is available only as a Python parameter for tests.

- Ratio: WORSE if the entire CI is above 1.05; BETTER if entirely below .95;
  otherwise AT PAR.
- Pass: WORSE if the entire CI is below -.05; BETTER if entirely above +.05;
  otherwise AT PAR. Threshold equality is AT PAR.
- Missing/invalid fields produce `INCOMPLETE <what>`. A zero plain denominator
  in any bootstrap draw is INCOMPLETE; draws are never silently discarded.
  AT PAR is the specified label, not a proof of statistical equivalence.

Cache pricing reuses `Watch.account` with input/output **prices** zeroed while
keeping all token counts intact. This preserves threshold-dependent quotes,
5m/1h write rates, geography, requested-model folding and residual pricing.
Missing token classes are not silently interpreted as measured zeros. The
whole-bill estimate keeps proof_replay's conservative residual pricing; it is
not substituted with the optional served-model point estimate.

## KEPT / MOVED evidence

The base kit's reviewed meter helper does **not** export `shape_moved`. Without
that evidence, all twelve split lines say **NOT MEASURED shape_moved; not measured** (the decision of
2026-11-28: stated, and not a failure of the read-out).
Served model IDs do not establish that the shape rule moved a session.

When available, pass an already exported, content-free task-linked arm-B meter
projection as `--meter FILE` (default `OUT/meter.jsonl`), JSONL objects such as:

```json
{"task_id":"made-up-task-1","arm":"B","shape_moved":"n"}
{"task_id":"made-up-task-2","arm":"B","shape_moved":"y"}
```

The projection must cover every task. Multiple rows per task are allowed: any
`y` means MOVED; all `n` means KEPT. Duplicate rows never increase n. An absent or
invalid flag leaves the split not measured; partially observed groups are not
reported as complete. An empty measured group has n=0 and INCOMPLETE lines.
The exporter is outside this offline reader's scope; no synthetic evidence is
created for a real run.

Exit 2 means refused/incomplete measurement; exit 0 means all six ALL lines could be computed. The KEPT/MOVED
splits may be NOT MEASURED (no shape_moved export) and still exit 0; they are printed as such, never as a verdict. WORSE and a Console FAIL remain explicit report
results, not an execution failure. Missing Console figures stay not measured.

## Hermetic verification

`tests/test_run4_readout.py` uses made-up task/message/model IDs and token counts.
It covers all 18 line/verdict combinations with hand-computed CIs, nonconstant
paired examples and linear percentiles, fixed defaults, missing measurements,
the smoke and incomplete-run refusals, split coverage and Console boundaries.
The dedupe mutation changes Watch to retain every duplicate; the same cost/turn
oracle fails on that mutant and passes on the unmodified parser. New readout
tests prohibit socket creation and subprocess execution.

Use fresh temporary HOME, TMPDIR and HERO_HOME, with pytest plugin autoload off.
The mac-smoke/API-key regression files are `test_api_key_mode.py`,
`test_proof_replay_point.py`, `test_smoke_check.py`, `test_modeluse_fold.py`,
`test_starting_model_setting.py`, `test_fable_start.py`,
`test_mac_hidden_flag_probe.py` and `test_swebench.py` in the kit's `tests/`.

Validation on 2026-11-28, against an isolated extraction of the exact base:
233/234 existing tests passed; with this change, 335/336 passed (102/102 new
tests). Both runs have the same existing failure:
`test_swebench.py::test_mutant_kit_rule_goes_red[ws-any-head]` searches for
`if rc != 0 or head != base:` in unchanged `kit/swebench.py`, where that text no
longer exists. No new failure. No paid run or real Run 4 verdict was produced.

## Changes of 2026-11-28

- in `run4_readout.py`:
  - a timeout or turn-cap FAIL scores pass = 0;
  - the smoke is refused by its id set, and so is a run with fewer ids than RUN1;
  - without a shape_moved export, the KEPT/MOVED splits print NOT MEASURED;
- in `tests/test_pack_python_portability.py`: the Homebrew sitecustomize fix.

The validation and its limits are as stated above: no paid run or real Run 4 verdict was produced.
