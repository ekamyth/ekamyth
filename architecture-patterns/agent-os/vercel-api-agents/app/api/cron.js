// The scheduled job: Vercel calls GET /api/cron on the schedule in vercel.json.
// If CRON_SECRET is set in Vercel, only Vercel's scheduler (which sends it) can trigger this.
import { askClaude } from "./_claude.js";
export default async function handler(req, res) {
  const secret = process.env.CRON_SECRET;
  if (secret && req.headers.authorization !== `Bearer ${secret}`) {
    return res.status(401).json({ error: "not the scheduler" });
  }
  try {
    const out = await askClaude("Write a one-line daily status note.", "cron");
    console.log(JSON.stringify({ cron_run: true, ...out, answer: undefined }));
    res.status(200).json(out);
  } catch (e) {
    console.error("cron failed", String(e.message || e));
    res.status(502).json({ error: String(e.message || e) });
  }
}
