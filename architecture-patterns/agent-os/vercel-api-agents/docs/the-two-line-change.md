# The change that puts Agent OS in the path

In your Vercel project settings, add two environment variables:

```
ANTHROPIC_BASE_URL=https://<your-agent-os-gateway>
GATE_SECRET=<the secret the installer made: cat ~/agentos-gate/secret on the server>
```

The Anthropic SDK reads `ANTHROPIC_BASE_URL` on its own. Add one line so each call carries the app's front-door secret:

```js
import Anthropic from "@anthropic-ai/sdk";
const client = new Anthropic({ defaultHeaders: { "x-gate-secret": process.env.GATE_SECRET } });
```

To label a kind of work so a policy can allow or refuse it, add one header. A new gateway refuses a label it has no rule for, so add the rule on the gateway first (see the README):

```js
defaultHeaders: { "x-gate-secret": process.env.GATE_SECRET, "x-hero-task-class": "billing-run" }
```

Remove `ANTHROPIC_BASE_URL` and you're back to calling Anthropic directly.
