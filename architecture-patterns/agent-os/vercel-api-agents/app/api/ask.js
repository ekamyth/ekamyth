// The customer-facing web route: GET /api/ask?q=...
import { askClaude } from "./_claude.js";
export default async function handler(req, res) {
  try {
    const q = (req.query.q || "Say hello in five words.").slice(0, 200);
    res.status(200).json(await askClaude(q, "web"));
  } catch (e) {
    res.status(502).json({ error: String(e.message || e) });
  }
}
