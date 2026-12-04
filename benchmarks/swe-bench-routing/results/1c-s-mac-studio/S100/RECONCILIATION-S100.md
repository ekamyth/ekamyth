# Run 1c-s: reported provider bills and incomplete kit reconciliation

**Bill totals** (Anthropic Console, cost by API key, one dedicated key and workspace per arm; read at "data as of 2026-12-03 21:01 UTC",
after the run's last pair finished at about 19:45 UTC). Each workspace was used only by its arm on that day.

| Arm | Bill | By model |
|---|---|---|
| A, plain Claude Code | $29.53 | Fable 5.2 $29.53 |
| B, Claude Code + Agent OS 18.2.3 | $18.34 | Opus 5.5 $15.70, Sonnet 5.5 $2.64 |

The reported bills cover all 100 pairs, including the stopped pair 75 later ruled valid. Arm B does not pass the raw kit-vs-bill 3% check; no validated cost-saving result is claimed under the publication rule.

**Kit-vs-bill check** (pre-registered: cost figures count only if the kit estimate is within 3% of the bill). Arm A has no unattributed
output, so it tests the kit's prices: kit $29.53 vs bill $29.53, ratio 1.000, **PASS**. Arm B: kit $17.031630 vs bill $18.34, ratio
0.92866, 7.13% below the bill, **FAIL**.

**Unattributed output.** In arm B the kit could not attribute 98,735 output tokens to a model (its cost estimate counts them as $0).
Bill minus the kit's attributed estimate ($17.03) = **$1.31**, about $13 per million tokens, between the Sonnet and Opus output rates.
All of these tokens are in tasks where Agent OS used Sonnet. The split below allocates the $1.308370 residual to those tasks in proportion to
their tokens: that allocation is exploratory and assumed, not evidence of passing the check.

**Exploratory split using an assumed allocation of the reported bill residual; not a validated cost result** (the router chose these
groups, so they are not random subsets; valid pairs only):

| Agent OS used | Tasks | Plain solved | Agent OS solved | Plain $/task | Agent OS $/task |
|---|---|---|---|---|---|
| Opus only | 58 | 53 | 52 | $0.317 | $0.233 |
| Sonnet (any share) | 42 | 41 | 38 | $0.265 | $0.115 |
| All | 100 | 94 | 90 | $0.295 | $0.183 |

Earlier interim figures (from Console readings taken before the bill had caught up with the last pairs) are superseded by this page.
