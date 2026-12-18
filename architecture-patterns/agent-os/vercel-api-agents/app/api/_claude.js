// One shared helper: call Claude the way a normal customer app does.
// The key comes from Vercel's environment (ANTHROPIC_API_KEY); this code never prints it.
// If ANTHROPIC_BASE_URL is set, the SDK sends the call there instead of api.anthropic.com.
import Anthropic from "@anthropic-ai/sdk";

export async function askClaude(prompt, who) {
  const client = new Anthropic({ // reads ANTHROPIC_API_KEY and ANTHROPIC_BASE_URL from env
    // GATE_SECRET: the app's secret for the gateway's front door (gateway/gate.py).
    defaultHeaders: process.env.GATE_SECRET ? { "x-gate-secret": process.env.GATE_SECRET } : {},
  });
  const started = Date.now();
  const { data, response } = await client.messages
    .create({
      model: "claude-sonnet-5-5", // what the app ASKS for; Route may serve something else
      max_tokens: 100,
      messages: [{ role: "user", content: prompt }],
    })
    .withResponse();
  const hero = {};
  for (const [k, v] of response.headers.entries()) if (k.startsWith("x-hero")) hero[k] = v;
  return {
    who,
    went_to: process.env.ANTHROPIC_BASE_URL || "https://api.anthropic.com (direct)",
    asked_model: "claude-sonnet-5-5",
    served_model: data.model,
    tokens: data.usage,
    ms: Date.now() - started,
    agent_os_headers: Object.keys(hero).length ? hero : "none (Agent OS not in the path)",
    answer: data.content?.[0]?.text,
  };
}
