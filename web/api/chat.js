// Vercel Node serverless function: POST /api/chat with { messages: [{ role, content }, ...] }.
// Answers questions about the October report using only the figures in /data/site.json.
// Off (501) unless ANTHROPIC_API_KEY is set, because every answer is paid for by the key's owner.

const MAX_MESSAGES = 12;
const MAX_CHARS = 1000;

const SYSTEM = `You explain a bank survey tracker to a non-technical operations manager.
Use plain English and short sentences. Explain any technical word in one line.
Use only the figures in the CONTEXT below. Never invent, estimate or recalculate a number; quote figures exactly as given.
If the answer is not in the CONTEXT, say plainly that it is not in the data.
Keep answers short: a few sentences, or a short list.`;

function validate(messages) {
  if (!Array.isArray(messages) || messages.length === 0) return 'Send at least one message.';
  if (messages.length > MAX_MESSAGES) return `Send at most ${MAX_MESSAGES} messages.`;
  for (const m of messages) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant') || typeof m.content !== 'string' || !m.content.trim()) {
      return 'Each message needs a role (user or assistant) and some text.';
    }
    if (m.content.length > MAX_CHARS) return `Each message must be ${MAX_CHARS} characters or fewer.`;
  }
  if (messages[0].role !== 'user' || messages[messages.length - 1].role !== 'user') {
    return 'The conversation must start and end with a question.';
  }
  return '';
}

function context(site) {
  const latest = site.report[site.latest_month];
  const brief = (c) => ({ name: c.name, status: c.status, message: c.message });
  return JSON.stringify({
    headline: site.headline,
    nps_compare: site.nps_compare,
    fix_steps: site.fix_steps,
    september_sums: site.september_sums,
    latest_month: { label: latest.label, ok: latest.ok, summary: latest.summary, checks: latest.checks.map(brief) },
    october_file_as_sent_checks: site.as_sent_checks.map(brief),
  });
}

export default async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return res.status(405).json({ error: 'Use POST.' });
  }
  const key = process.env.ANTHROPIC_API_KEY;
  if (!key) return res.status(501).json({ error: 'Chat is switched off on this site.' });

  let body;
  try {
    body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : req.body || {};
  } catch {
    return res.status(400).json({ error: 'The request was not valid JSON.' });
  }
  const problem = validate(body.messages);
  if (problem) return res.status(400).json({ error: problem });
  const messages = body.messages.map((m) => ({ role: m.role, content: m.content }));

  try {
    const siteRes = await fetch(`https://${req.headers.host}/data/site.json`);
    if (!siteRes.ok) throw new Error(`site.json returned ${siteRes.status}`);
    const site = await siteRes.json();

    const r = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-api-key': key, 'anthropic-version': '2023-06-01' },
      body: JSON.stringify({
        model: process.env.ANTHROPIC_MODEL || 'claude-sonnet-5-5',
        max_tokens: 600,
        system: `${SYSTEM}\n\nCONTEXT (JSON):\n${context(site)}`,
        messages,
      }),
    });
    const data = await r.json();
    if (!r.ok) {
      console.error('Anthropic API error', r.status, data?.error?.message);
      return res.status(502).json({ error: 'The chat service is not available right now. Please try again later.' });
    }
    const reply = (data.content || []).filter((b) => b.type === 'text').map((b) => b.text).join('\n').trim();
    return res.status(200).json({ reply: reply || 'Sorry, I could not answer that.' });
  } catch (e) {
    console.error('chat failed', e);
    return res.status(500).json({ error: 'Something went wrong. Please try again.' });
  }
}
