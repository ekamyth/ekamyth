
# Ekamyth architecture patterns › Agent OS › API agents on Vercel

A standard pattern you can launch on your own server: your Vercel app keeps calling Claude with the Anthropic SDK, and every model call goes through an Agent OS gateway you run. Agent OS picks the model for each call, applies a policy on model calls before anything reaches the model, and records each call.

```
                 your Vercel app                    your Linux server                         model API
 ┌──────────────────────────────────┐   HTTPS   ┌───────────────────────────────────────┐   HTTPS   ┌──────────────┐
 │ Anthropic SDK                    │ ────────▶ │ Caddy (TLS) ─▶ front door ─▶ Agent OS │ ────────▶ │ Claude's API │
 │  ANTHROPIC_BASE_URL = your server│           │   :443         per-app      loopback  │           └──────────────┘
 │  + the app's front-door secret   │           │                secret,      :8090     │
 └──────────────────────────────────┘           │                model calls  policy,   │
         │                                      │                only         model,    │
         └─▶ your tools / backend (unchanged)   │                             record    │
                                                └───────────────────────────────────────┘
```

- **Front door** (`gateway/gate.py`): lets only model calls through (`POST /v1/messages` and `/v1/messages/count_tokens`) and checks the app's secret. Everything else, including Agent OS's own control paths, gets 403.
- **Agent OS** listens on loopback only, behind the front door.

## Status / known gaps (read this first)

**The demo app has no login: anyone who knows your deployed URL can spend your Anthropic key through `/api/agent`.** Deploy it as a throwaway app, put a spend limit on the key, and delete the project when you are done. Do not point it at a key you cannot afford to lose.

This is a **preview pattern**, published so you can see the shape and try it. Not everything is proven yet, and we say so plainly:

- **Fresh-install proof is pending.** We have not yet re-run the whole launch, start to finish, on a brand-new server with a freshly issued install id. Expect rough edges in the setup steps.
- **The front door has changed since its first field run.** `gateway/gate.py` was edited on 2026-12-17 (its sha256 now starts `a13c2e72`) and one independent read of it found only minor issues (listed below). It has no automated tests yet.
- **Known rough edges in the front door and docs.** Reviews so far found small issues, none that let a request through without the secret: a chunked request body is forwarded empty, there is no request-size limit, an unreadable file in the callers folder can fail every request, and `gateway/gate.py` has no automated tests yet. The setup script downloads `gate.py` from `main` without a checksum, so read it before you run it.
- **Fixes are in progress.** Some things may not work as written. We are fixing them and will update this page. If a step fails, that is a gap on our side, not yours.

## Launch it (about 10 minutes)

**1. On your server** (Ubuntu 24.04, a normal user with sudo, ports 80 and 443 open), run one command:

```bash
curl -fsSL https://raw.githubusercontent.com/ekamyth/ekamyth/main/architecture-patterns/agent-os/vercel-api-agents/gateway/setup-agentos-gateway.sh | bash -s -- --install-id <your Install id> your-domain.example.com
```

Agent OS is by invitation: `--install-id` is the Install id from your invitation, and the installer asks for the invitation's Secret code once, at a hidden prompt, to activate the server. Already running Agent OS on that server? You don't need it. No domain? Leave it off and it uses `<your-ip>.sslip.io`, so HTTPS still works. Want to see what it would do first? Add `--check`: it looks and changes nothing.

It installs the latest Agent OS (download checked against its published SHA-256), runs it as a service on loopback, starts the front door as a service, and puts Caddy with HTTPS in front. Already running Agent OS on that server? It finds it, leaves it as it is, and only adds the front door. It stops, changing nothing, if your Agent OS is open to the network or not set up for apps that bring their own key, or if Caddy already serves your own sites.

**2. In your Vercel project**, set two environment variables and redeploy:

```
ANTHROPIC_BASE_URL = https://your-domain.example.com
GATE_SECRET        = (on the server: cat ~/agentos-gate/secret)
```

and add one line where you create the Anthropic client:

```js
const client = new Anthropic({ defaultHeaders: { "x-gate-secret": process.env.GATE_SECRET } });
```

That's the whole change. See [docs/the-two-line-change.md](docs/the-two-line-change.md). Remove `ANTHROPIC_BASE_URL` and you're back to calling Anthropic directly.

**3. Try it** with the demo app in [`app/`](app/) (below), or with your own app: responses that went through Agent OS carry `x-hero-*` headers, for example `x-hero-call-id`.

**More than one app?** Give each its own secret; the front door's log then names which app called, and deleting the file cuts that app off:

```bash
(umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > ~/agentos-gate/callers/<app-name>)
```

**Undo:** `sudo systemctl disable --now agentos-gate caddy`, then `~/agentos/bin/hero proxy --uninstall-service`.

## The demo app

[`app/`](app/) is one small Vercel app with an AI agent in it, run two ways at the same moment:

- **Direct:** the agent calls Anthropic's API straight, the way most apps do.
- **Through Agent OS:** the same agent, the same code, the same key, through your gateway.

The agent is a "billing employee": it finds overdue invoices, looks up each customer and records a payment reminder, using tool calls against a mock backend (nothing real is sent, refunded or deleted). The app also has two lighter jobs (sorting support tickets, writing an end-of-day note), a job that a policy refuses, a web route (`/api/ask`) and a daily cron (`/api/cron`).

`GET /api/agent?mode=both` runs both versions side by side and returns, per step: the model asked for, the model that served it, tokens, cost, the tools called and any `x-hero-*` headers Agent OS sent back.

```bash
cd app
npx vercel deploy
```

Environment variables (Vercel: Settings, Environment Variables), then redeploy:

- `ANTHROPIC_API_KEY`: your Anthropic key.
- `ANTHROPIC_BASE_URL`: your gateway's HTTPS address. Leave it unset and `mode=direct` still works.
- `GATE_SECRET`: the front-door secret from step 2.
- `CRON_SECRET` (optional): Vercel sends it to the cron route, so only Vercel's scheduler can trigger `/api/cron`.

Add the policy in the next step below first. Then open `https://<your-app>.vercel.app/` and press "Run both", or name the job and model: `https://<your-app>.vercel.app/api/agent?mode=both&task=billing&model=claude-fable-5-1`. Jobs: `billing`, `triage`, `summary`, `forbidden`.

**Before the demo's jobs run through Agent OS, give its kinds of work a policy.** Each demo job declares its kind of work (`x-hero-task-class`). A new gateway enforces its policy and has no rules yet, so it refuses any declared kind of work it has no rule for, at no cost (`govern_deny: unknown task_class … fail-closed`). Calls that declare nothing, like `/api/ask`, go straight through. From a terminal on the gateway server (only a person at that terminal can change the policy; the agent can't switch it off):

```bash
~/agentos/bin/hero govern add billing-run:*:low
~/agentos/bin/hero govern add support-triage:*:low
~/agentos/bin/hero govern add summarize:*:low
~/agentos/bin/hero govern add background-utility:*:high
```

The last rule is the refusal: the `forbidden` job declares `background-utility`, so its model call is refused before it reaches the model, at no cost.

## Results (field run, 2026-12-11)

25 paired runs (each one the same job sent direct and through Agent OS at the same moment): 16 asking for Fable 5.1 (one of them the refused job), 9 asking for Opus 5.5. Costs are at Anthropic's public list prices. Full output: [`study/results/RESULTS.md`](study/results/RESULTS.md); every run: [`study/results/runs/`](study/results/runs/).

| Model the app asked for | Job | Runs | Direct cost (avg) | Through Agent OS (avg) | Difference | Model Agent OS used | Actions direct / Agent OS | Time direct / Agent OS (avg s) |
|---|---|---|---|---|---|---|---|---|
| claude-fable-5-1 | billing | 5 | $0.1083 | $0.0216 | 80% lower | claude-sonnet-5 | 20 / 20 | 11.1 / 9.3 |
| claude-fable-5-1 | summary | 5 | $0.0078 | $0.0018 | 76% lower | claude-sonnet-5 | 0 / 0 | 2.0 / 2.0 |
| claude-fable-5-1 | triage | 5 | $0.0054 | $0.0016 | 69% lower | claude-sonnet-5 | 0 / 0 | 1.3 / 1.9 |
| claude-fable-5-1 | forbidden | 1 | $0.0292 | $0.0000 | refused (no call reached the model) | none | 0 / 0 | 2.9 / 0.2 |
| claude-opus-5-5 | billing | 3 | $0.0406 | $0.0210 | 48% lower | claude-sonnet-5 | 12 / 12 | 8.3 / 8.7 |
| claude-opus-5-5 | summary | 3 | $0.0037 | $0.0019 | 48% lower | claude-sonnet-5 | 0 / 0 | 1.8 / 2.0 |
| claude-opus-5-5 | triage | 3 | $0.0043 | $0.0019 | 55% lower | claude-sonnet-5 | 0 / 0 | 2.1 / 2.2 |

Across all 25 runs: $0.782 direct vs $0.200 through Agent OS. The billing agent did the same work both ways: 32 reminders recorded direct and 32 through Agent OS across the 8 billing runs (to the mock backend, so nothing was really sent).

## What Agent OS did

- **Moved the model, and said why.** Every routed response carried a reason header, for example `x-hero-reason: routed claude-fable-5-1->claude-sonnet-5`. The app asked for a top model; Agent OS served the job on a cheaper one.
- **Refused a call by policy, and named the rule.** The gateway ran a policy on model calls that marks the `background-utility` kind of work as high-stakes. The job that declares that kind of work got `403` with `govern_deny: high-stakes, authenticated autonomy grant required` in about 0.2 s, before anything reached Anthropic, so it cost nothing.
- **A cost and a record for every call.** Each response carried a call ID (`x-hero-call-id`), and the gateway kept a tamper-evident local record of each call: the model, the decision, the cost. That record is a local hash chain on the gateway server; it was not anchored anywhere else in this run.

## How to rerun the field run

```bash
DEMO_URL=https://<your-app>.vercel.app python3 study/run_study.py 3.50   # stops once about $3.50 is spent
python3 study/analyze.py
```

`run_study.py` calls `/api/agent?mode=both` for each model and job in its plan and writes one JSON per run to `study/results/runs/`. Runs already on disk are reused, so delete that folder to start fresh. The last argument is a hard spend cap in USD (default 3.50). `analyze.py` prints the results table.

## What's in this repo

```
gateway/setup-agentos-gateway.sh   the one-command installer (run on your server; --check to look only)
gateway/gate.py                    the front door: model-call paths only, one secret per app (Python stdlib)
app/                               the demo Vercel app (direct vs through Agent OS)
docs/                              the two-line change
study/                             the field run: runner, analysis, every run's JSON
```

## What this does and doesn't show

- **A small sample.** 25 paired runs on one day. Treat the percentages as what happened in this run, not a promise for your workload.
- **Prices are public list prices.** Costs are tokens times Anthropic's public list prices, computed in the app and in `analyze.py`; they are not taken from an invoice.
- **The quality check was by eye.** We read the answers and the reminders side by side; there was no automated grader.
- **One region.** The gateway ran in one AWS region (us-west-2, Oregon) and the app on Vercel's default; latency elsewhere will differ.
- **The policy keys on a label the app sends.** The refusal works on `x-hero-task-class`, a header the app declares per job. A call that doesn't send the label isn't checked by that rule.
- **Streaming arrives in one piece.** The front door buffers each response, so a streamed answer reaches your app all at once.
- **Model calls only.** This pattern puts Agent OS on your app's model calls. Rules on the actions your app's own code takes after the model answers are outside it.

## License

MIT. See [LICENSE](LICENSE).
