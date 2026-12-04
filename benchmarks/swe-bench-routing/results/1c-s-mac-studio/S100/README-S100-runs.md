# S100: the per-pair results behind the snapshot, so its numbers can be re-derived from the published folder

Destination: `results/1c-s-mac-studio/S100/runs/` (this `runs/` directory, unchanged). The published S100 ledger's run-directory column
holds bare run-directory names, so the read-out is run with `runs/` as the working directory.

## What is here
`runs/<run directory>/results.jsonl` for all 100 valid pairs of run 1c-s (segment 1's 75, including pair 75, and segment 2's 25): both
arms' result rows, as the kit wrote them. Session streams, patches and transcripts are NOT published.

## Scrub
Every file was checked: no absolute home path and no account name other than `noaos` and `yesaos` (none needed rewriting; the result rows
carry no paths). API message ids are kept (they are needed to de-duplicate replies).

## Reproduce
From `results/1c-s-mac-studio/S100/`:

    cd runs
    python3 -I ../../../../scripts/run1c-readout-v5.py ../RUN-LEDGER-1c-studio-S100.tsv --verified <your verified.jsonl> --order ../../../../data/swe/1c/ORDER-1c-strata.tsv --n 100

Our run used the published run files, scripts and order/eligibility records plus the separately downloaded verified.jsonl described in the main README; its output is `readout-from-folder.txt`; `readout-studio-vs-folder.txt` compares it with the
same read-out run on the Studio with every file present.

## What reproduces, and what does not (checked)
The `runs/` tree and the published ledger (`RUN-LEDGER-1c-studio-S100.tsv`, sha256 6ca34aad…) were copied into an empty directory and the
shipped read-out run there with the external verified.jsonl and the shipped order/eligibility records; its output was compared with the same read-out run on the Studio with every file present: 54 lines
identical, including valid pairs; pass per arm; the discordant split; the difference
B − A and its Newcombe interval; the B-only share; the three tiers and the weighted difference; cost (kit estimate) per arm; the
served-model mix per arm; timeouts.

NOT reproducible from the published folder, because they need files that are not published:
- the contamination scan (needs the session streams): the folder run prints "0 flagged pair(s)";
- the Opus share of Agent OS main replies (needs the streams): the folder run prints "0/0";
- patch similarity (needs the patches): the folder run prints no such line.
**Those zeros mean "the file is not here", not a different result.**

Run 1c-s is DESCRIPTIVE (it stopped once at 74 valid pairs under its own rule and was continued under the published amendment): the
published ledger keeps that STOP line, and the read-out prints "NO CONFIRMATORY TEST: the ledger has 1 STOP line(s)" and no p-value.
