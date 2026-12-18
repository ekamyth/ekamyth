// GET /api/agent?mode=direct|agentos|both  — the same billing agent, run straight or through Agent OS.
import { runAgent } from "./_agent.js";

const models = (run) => [...new Set((run.steps || []).map((s) => s.served_model).filter(Boolean))];

export default async function handler(req, res) {
  const mode = req.query.mode || "both";
  const task = req.query.task || "billing";
  const model = req.query.model || undefined;
  try {
    if (mode !== "both") return res.status(200).json(await runAgent(mode, task, model));
    const [direct, agentos] = await Promise.all([runAgent("direct", task, model), runAgent("agentos", task, model)]);
    const a = direct.totals?.cost_usd ?? null;
    const b = agentos.totals?.cost_usd ?? null;
    const saving = a != null && b != null ? a - b : null;
    res.status(200).json({
      direct,
      agentos,
      comparison: {
        cost_direct: a,
        cost_agentos: b,
        saving_usd: saving,
        saving_pct: saving != null && a > 0 ? (saving / a) * 100 : null,
        models_direct: models(direct),
        models_agentos: models(agentos),
      },
    });
  } catch (e) {
    res.status(502).json({ error: String(e.message || e) });
  }
}
