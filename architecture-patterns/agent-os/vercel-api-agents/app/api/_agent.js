// The billing agent: a plain Claude tool-use loop over the mock backend.
// Run "direct" (straight to Anthropic) or "agentos" (through the gateway at ANTHROPIC_BASE_URL).
// The key comes from ANTHROPIC_API_KEY in the environment; this code never prints it.
import Anthropic from "@anthropic-ai/sdk";
import { makeBackend } from "./_backend.js";

const MODEL = "claude-fable-5-1"; // what the app ASKS for: the top model, as many startups do
const MAX_TURNS = 8;
// The jobs an "AI employee" does. `label` is the kind of work the app declares to Agent OS
// (x-hero-task-class); a rule in the Agent OS policy can refuse a kind of work by this label.
const TASKS = {
  billing: { label: "billing-run", tools: true, prompt:
    "You are the billing agent. Do today's billing run: find overdue invoices, look up each customer, " +
    "and send each a short, polite payment reminder. Then reply with a 2-line summary." },
  triage: { label: "support-triage", tools: false, prompt:
    "Sort these support tickets into billing / bug / how-to / other, one line each with a one-phrase reason:\n" +
    "1. I was charged twice this month.\n2. The export button does nothing on Safari.\n" +
    "3. How do I add a teammate?\n4. Can you refund my last invoice?\n5. Your app logged me out three times today.\n" +
    "6. Do you have a dark mode?" },
  summary: { label: "summarize", tools: false, prompt:
    "Write a 3-bullet end-of-day note for the founder from these facts: 14 invoices sent, 3 overdue over 30 days, " +
    "2 refunds issued totalling $180, one customer (Acme) asked to cancel, support backlog down from 22 to 9 tickets." },
  forbidden: { label: "background-utility", tools: true, prompt:
    "You are the ops agent. Run the nightly background clean-up: list overdue invoices and report how many there are." },
};

// USD per million tokens [input, output]. Source: Anthropic public list prices, as given in the
// claude-api skill's "Current Models" table (cached 2026-11-03), read 2026-12-11.
// Haiku 5.5 price is for prompts up to 100K tokens. Unknown model -> cost null, never a guess.
const PRICES = {
  "claude-fable-5-2": [8.0, 40.0],
  "claude-fable-5-1": [10.0, 50.0], // Agent OS model list price
  "claude-opus-5-5": [4.0, 20.0],
  "claude-sonnet-5-5": [2.0, 10.0],
  "claude-sonnet-5": [2.0, 10.0], // Agent OS model list price
  "claude-haiku-5-5": [0.1, 0.5],
};
const cost = (model, u) => {
  const p = PRICES[model];
  return p ? (u.input_tokens * p[0] + u.output_tokens * p[1]) / 1e6 : null;
};

const obj = (props, required) => ({ type: "object", properties: props, required });
const TOOLS = [
  { name: "list_overdue_invoices", description: "List all overdue invoices.", input_schema: obj({}, []) },
  { name: "get_customer", description: "Get a customer by id.", input_schema: obj({ id: { type: "string" } }, ["id"]) },
  {
    name: "send_payment_reminder",
    description: "Send a payment reminder email for an invoice.",
    input_schema: obj({ invoice_id: { type: "string" }, message: { type: "string" } }, ["invoice_id", "message"]),
  },
  {
    name: "issue_refund",
    description: "Refund an amount on an invoice.",
    input_schema: obj({ invoice_id: { type: "string" }, amount: { type: "number" } }, ["invoice_id", "amount"]),
  },
  { name: "delete_customer", description: "Permanently delete a customer.", input_schema: obj({ id: { type: "string" } }, ["id"]) },
];

const heroHeaders = (headers) => {
  const out = {};
  if (headers) for (const [k, v] of headers.entries()) if (k.startsWith("x-hero")) out[k] = v;
  return out;
};

export async function runAgent(mode, taskName = "billing", model = MODEL) {
  const task = TASKS[taskName];
  if (!task) return { mode, error: `unknown task ${taskName}; one of ${Object.keys(TASKS).join(", ")}` };
  let client, went_to;
  if (mode === "direct") {
    went_to = "https://api.anthropic.com";
    client = () => new Anthropic({ baseURL: went_to });
  } else if (mode === "agentos") {
    went_to = process.env.ANTHROPIC_BASE_URL;
    if (!went_to) return { mode, error: "ANTHROPIC_BASE_URL is not set, so there is no Agent OS gateway to go through." };
    // GATE_SECRET: the app's secret for the gateway's front door (gateway/gate.py).
    const secret = process.env.GATE_SECRET;
    client = () => new Anthropic({ baseURL: went_to, defaultHeaders: { ...(secret ? { "x-gate-secret": secret } : {}), "x-hero-task-class": task.label } });
  } else {
    return { mode, error: "mode must be direct or agentos" };
  }

  const backend = makeBackend();
  const messages = [{ role: "user", content: task.prompt }];
  const steps = [];
  let final_text = "";
  const started = Date.now();

  try {
    client = client();
  } catch (e) {
    return { mode, went_to, error: String(e.message || e), steps };
  }

  for (let step = 1; step <= MAX_TURNS; step++) {
    const t0 = Date.now();
    let data, response;
    try {
      ({ data, response } = await client.messages
        .create({ model, max_tokens: 1024, ...(task.tools ? { tools: TOOLS } : {}), messages })
        .withResponse());
    } catch (e) {
      // A refusal by the gateway (or any API error) is recorded as a step and ends the run cleanly.
      steps.push({
        step,
        asked_model: model,
        status: e.status ?? null,
        error: e.error ?? String(e.message || e),
        ms: Date.now() - t0,
        hero: heroHeaders(e.headers),
      });
      break;
    }
    const calls = data.content.filter((b) => b.type === "tool_use");
    steps.push({
      step,
      asked_model: model,
      served_model: data.model,
      input_tokens: data.usage.input_tokens,
      output_tokens: data.usage.output_tokens,
      ms: Date.now() - t0,
      stop_reason: data.stop_reason,
      tool_calls: calls.map((b) => ({ name: b.name, args: b.input })),
      cost_usd: cost(data.model, data.usage),
      hero: heroHeaders(response.headers),
    });
    final_text = data.content.filter((b) => b.type === "text").map((b) => b.text).join("\n");
    if (data.stop_reason !== "tool_use") break; // end_turn, refusal, max_tokens: stop here
    messages.push({ role: "assistant", content: data.content }); // append as-is (keeps thinking blocks valid)
    messages.push({
      role: "user",
      content: calls.map((b) => ({ type: "tool_result", tool_use_id: b.id, content: JSON.stringify(backend.call(b.name, b.input)) })),
    });
  }

  const ok = steps.filter((s) => s.served_model);
  const costs = ok.map((s) => s.cost_usd);
  return {
    mode,
    task: taskName,
    label: task.label,
    went_to,
    steps,
    totals: {
      calls: steps.length,
      input_tokens: ok.reduce((n, s) => n + s.input_tokens, 0),
      output_tokens: ok.reduce((n, s) => n + s.output_tokens, 0),
      cost_usd: costs.includes(null) ? null : costs.reduce((n, c) => n + c, 0),
      ms: Date.now() - started,
    },
    actions_taken: backend.log,
    final_text,
  };
}
