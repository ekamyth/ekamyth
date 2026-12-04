# Run 1e, S100: the per-pair results behind the snapshot, so its numbers can be re-derived from the published folder

## What is here
`runs/<run directory>/results.jsonl` for all 100 valid pairs of run 1e: both arms' result rows, as the kit wrote them. The ledger
`RUN-LEDGER-1e-studio-S100.tsv` is the run's ledger with each run directory written as `runs/<name>`. Session streams, patches and
transcripts are NOT published.

## Scrub
Every file was checked: no absolute home path and no account name other than `noaos` and `yesaos` (none needed rewriting; the result
rows carry no paths). API message ids are kept (they are needed to de-duplicate replies).

## Reproduce
From `results/1e-mac-studio/S100/`:

    python3 -I ../../../scripts/run1c-readout-v5.py RUN-LEDGER-1e-studio-S100.tsv --verified <your verified.jsonl> --order ../../../data/swe/1c/ORDER-1c-strata.tsv --n 100

Our run of exactly that, in an empty directory holding only `runs/` and this ledger plus the shipped order/eligibility records and the
separately downloaded verified.jsonl, is `readout-from-folder.txt`; `readout-studio-vs-folder.txt` compares it, line by line, with the
read-out on the snapshot page (run on the Studio with every file present).

## What reproduces, and what does not (checked)
56 lines are identical, including: valid pairs; pass per arm; the discordant split; the difference B − A and its Newcombe interval;
the B-only share; **the one confirmatory test (exact McNemar p)**; the tiers and the weighted difference; cost (kit estimate) per arm;
the served-model mix per arm; timeouts.

NOT reproducible from the published folder, because they need files that are not published:
- the contamination scan (needs the session streams): the folder run prints "0 flagged pair(s)";
- **the sensitivity line that drops the flagged pairs**: because the folder run flags none, its "SENSITIVITY … without the 0 flagged
  pair(s)" line merely repeats the full result. The real sensitivity line is the Studio's, on the snapshot page (without the 36 flagged
  pairs);
- the Opus share of Agent OS main replies (needs the streams): the folder run prints "0/0";
- patch similarity (needs the patches): the folder run prints no such line.
**Those zeros mean "the file is not here", not a different result.**

The folder run also prints a first line, `arm B build: not recorded in this ledger`: run 1e predates the build record that v1.1 of the
scripts writes. Its build is named on the snapshot page.
