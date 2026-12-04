> **Public copy** of the amendment (internal tracking ids and staff roles removed; no rule changed).

# AMENDMENT: run 1c-s continues to 100 valid pairs (ML PM, 2026-12-03 ~10:05 PST).
Founder decision: publish only at 100 valid pairs, as soon as possible.
State: run 1c-s ended INCOMPLETE at 74 valid pairs (ledger END at 17:14Z). Pair 75 (django__django-10554): arm A INVALID after 12 model
calls ("the harness did not apply the patch"), arm B FAIL ("empty prediction after the test_patch strip"). The r5 taxonomy STOP fired as written.

## Rules, fixed now, before any new pair runs
1. **Patch-not-applied = FAIL.** From now on, an arm whose patch the official harness does not apply is scored FAIL for that arm, as
   SWE-bench's own scoring does. This applies to pair 75 too: it counts as a valid pair, A FAIL, B FAIL. It is a both-fail pair, so
   it cannot change the B−A difference or the discordant counts. Every other INVALID-after-a-model-call still STOPs for a person.
2. **Segment 2** runs the remaining primary ids in the frozen order (positions 76–100 of IDS-1c-100, 25 ids), with the same files,
   wheel, kit, caps (whatever remains of $100/$100) and replacement rules (certified reserves only, at most 3 setup-invalid in total
   across both segments). It writes its own ledger, RUN-LEDGER-1c-studio-seg2.tsv. Segment 1's ledger is not edited; pair 75's ruling is recorded here.
3. **The result is DESCRIPTIVE, with NO p-value.** The run had a STOP (r7: a ledger with any STOP line gets no confirmatory test), and
   we saw 74 pairs before deciding to continue. The S100 page reports the 100 valid pairs exactly as the read-out prints them, says the
   run stopped once at 74 under its own rule and was continued under this amendment, and makes no better/worse/equal claim.
4. If segment 2 STOPs again, the operator records it, the ML PM rules by rule 1 only, and the published page names every stop.
5. S500 is unchanged: the definitive, pre-registered run with its own confirmatory test.
Signed: ML PM.
