> **Public copy.** This amendment (sha256 `e2fd9faaefd9ebd37d0c8f286c6a36aa017fdb10a3c4b98edf3e36f204bbc36e` as written) with one line changed: the image-architecture
> caveat, wording corrected 2026-12-03. No rule changed.

# AMENDMENT to PLAN-run1c-r5 (sha 6ecaff11…): publication snapshots (ML PM, written BEFORE any 1c result was read)
Source: founder direction relayed by the AgentOS PM, 2026-12-02: publish on GitHub today with caveats, then update at 50 pairs, at 100 pairs, and later with the 500 run, whatever the result.
## What is fixed now (before data)
1. Snapshot points are named in the first post: S50 (50 valid pairs), S100 (100 valid pairs), then a SEPARATE pre-registered 500 run. Each is published whatever the result. No other look is published; no look is skipped because of its result.
2. S50 and any partial snapshot (n<100) are DESCRIPTIVE ONLY: pairs completed, the paired difference, per-tier counts, model mix, kit-estimate cost. NO confirmatory test and NO claim of non-inferiority or superiority below n=100 valid pairs.
3. The ONE confirmatory test (exact McNemar on discordant pairs, margin -5 points as pre-registered) happens once, at n=100 valid pairs, exactly as in the plan. Earlier descriptive snapshots do not spend or change it. Nothing about the test, margin or rule changes after any snapshot.
4. Headline = the plain paired pass difference (B minus A, pairs, discordant counts). Per-tier (E/M/H) counts below it. A pool-weighted line (39/52/9) is EXPLORATORY and labeled so.
5. If the 12 h window ends before 100 valid pairs, the run is INCOMPLETE (driver exit 3) and S100 does not exist from this run. Getting to 100 needs a NEW founder-approved window (--resume keeps the original window start, so it will not extend by itself).
6. Every snapshot is versioned (snapshot id, n, date, kit 8012101ae4c3, wheel 1094e394 / build f6d3e2900ae3, script shas) and published with the ledger, scripts and id files.
## Caveats printed on every snapshot
- Preliminary: n of 100 planned; descriptive only below 100.
- Cost = kit estimate, NOT reconciled to the Console. No cost sentence is a result until reconciliation passes within 3%.
- Contamination scan runs after the run and is descriptive; flagged pairs are listed, not silently dropped.
- Graded by the official SWE-bench harness, run by us, on our Mac (Apple Silicon, x86_64 images under emulation (wording corrected 2026-12-03)); not independently run. Verified-set recall is a caveat.
- No verdict and no retry in this build (18.2.3); results do not describe those features.
- Any confirm2 (Codex) finding that changes validity is stated; one that changes only labels is noted.
- Your workload will differ; run it yourself. Codex not measured.
## Not in the post
Routing thresholds, phase rules, internal build names beyond the pinned wheel, any dev-build number.
