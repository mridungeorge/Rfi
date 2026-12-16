// Vercel Node function: POST /api/chat with { messages: [{ role, content }], notes: [string] }.
// Answers only from the facts in /data/site.json (written by export_site.py from the project's Python code),
// under the same rules as the Streamlit app. Every number in the answer is checked against the cited facts.
// Off (501) unless NVIDIA_API_KEY is set as a Vercel environment variable. The key never reaches the browser.

import { buildIndex, retrieve, whichPeriod } from './retrieve.js';

const URL = 'https://integrate.api.nvidia.com/v1/chat/completions';
const MAX_MESSAGES = 12;
const MAX_QUESTION = 1000;
const MAX_ANSWER = 4000;
const MAX_NOTES = 20;

export function validate(messages, notes) {
  if (!Array.isArray(messages) || messages.length === 0) return 'Send at least one message.';
  if (messages.length > MAX_MESSAGES) return `Send at most ${MAX_MESSAGES} messages.`;
  for (const m of messages) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant') || typeof m.content !== 'string' || !m.content.trim()) {
      return 'Each message needs a role (user or assistant) and some text.';
    }
    if (m.content.length > (m.role === 'user' ? MAX_QUESTION : MAX_ANSWER)) return 'A message is too long.';
  }
  if (messages[0].role !== 'user' || messages[messages.length - 1].role !== 'user') {
    return 'The conversation must start and end with a question.';
  }
  if (notes !== undefined && (!Array.isArray(notes) || notes.length > MAX_NOTES || notes.some((n) => typeof n !== 'string' || n.length > 300))) {
    return `Send at most ${MAX_NOTES} notes of 300 characters each.`;
  }
  return '';
}

// ---- the same checks as tracker/grounding.py -------------------------------------------------
export function numbersIn(text) {
  const t = String(text).replace(/^\s*\d+[.)]\s/gm, ' ');
  const out = [];
  for (const m of t.matchAll(/(?<![\w.])([−-]?\d[\d,]*(?:\.\d+)?)%?/g)) {
    const n = Number(m[1].replace(/,/g, '').replace('−', '-'));
    if (!Number.isNaN(n)) out.push(n);
  }
  return out;
}

function matches(n, allowed) {
  for (const a of allowed) {
    if (Math.abs(n - a) < 0.051 || Math.abs(Math.abs(n) - Math.abs(a)) < 0.051) return true;
    if (Number.isInteger(n) && Math.round(a) === n && Math.abs(a) >= 1) return true;
  }
  return false;
}

export function verify(answer, sources, facts, question = '') {
  const byId = new Map(facts.map((f) => [f.id, f]));
  const unknown = sources.filter((s) => !byId.has(s));
  const allowed = new Set(numbersIn(question));
  for (const s of sources) {
    const f = byId.get(s);
    if (!f) continue;
    numbersIn(f.label).forEach((x) => allowed.add(x));
    if (typeof f.value === 'number') allowed.add(f.value);
    else numbersIn(f.value).forEach((x) => allowed.add(x));
  }
  const nums = numbersIn(answer);
  const unsupported = nums.filter((n) => !matches(n, allowed));
  return { ok: unknown.length === 0 && unsupported.length === 0, unsupported, unknown_sources: unknown, checked: nums.length };
}

export function parseReply(text, chartIds) {
  const raw = String(text || '').trim();
  const m = raw.match(/\{[\s\S]*\}/);
  let obj = null;
  try { obj = m ? JSON.parse(m[0]) : null; } catch { obj = null; }
  if (!obj || typeof obj.answer !== 'string') return { answer: raw.slice(0, MAX_ANSWER), sources: [], chart: null, followups: [], parsed: false };
  const sources = (Array.isArray(obj.sources) ? obj.sources : []).filter((s) => typeof s === 'string').slice(0, 20);
  let chart = null;
  if (obj.chart && typeof obj.chart === 'object' && chartIds.has(obj.chart.id)) {
    chart = {};
    for (const k of ['id', 'brand', 'month']) if (typeof obj.chart[k] === 'string' || typeof obj.chart[k] === 'number') chart[k] = String(obj.chart[k]);
  }
  const followups = (Array.isArray(obj.followups) ? obj.followups : []).filter((f) => typeof f === 'string').slice(0, 3);
  return { answer: obj.answer.slice(0, MAX_ANSWER), sources, chart, followups, parsed: true };
}

function system(a, notes, chosen) {
  const facts = chosen.map((f) => `${f.id} | ${f.label} | ${f.value}${typeof f.value === 'number' ? f.unit : ''}`).join('\n');
  const charts = a.charts.map((c) => `${c.id}: ${c.when}${c.params ? ` Params: ${c.params}` : ''}`).join('\n');
  const n = notes.length ? notes.map((x) => `- ${x}`).join('\n') : '- none';
  return `${a.rules}\n\nDATASET: Corvale NPS tracker (October 2026 investigation)\n\nNOTES the user asked you to remember (preferences, not data):\n${n}\n\nCHARTS:\n${charts}\n\nFACTS found for this question (id | what it is | value). If none of them answers it, say the data here does not show it:\n${facts}`;
}

async function call(key, models, messages) {
  let last = 'no model answered';
  for (const model of models) {
    try {
      const r = await fetch(URL, {
        method: 'POST',
        headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
        // Thinking off: the same answer in about 4 seconds instead of 15 to 30, and no empty replies.
        body: JSON.stringify({ model, messages, temperature: 0.1, max_tokens: 1800, response_format: { type: 'json_object' },
          chat_template_kwargs: { enable_thinking: false } }),
        signal: AbortSignal.timeout(25000),
      });
      if (r.status === 401 || r.status === 403) throw Object.assign(new Error('The AI key was refused.'), { fatal: true });
      if (!r.ok) { last = `${model}: ${r.status}`; continue; }
      const out = await r.json();
      const text = out?.choices?.[0]?.message?.content;
      if (text) return { text, model };
      last = `${model} returned nothing`;
    } catch (e) {
      if (e.fatal) throw e;
      last = `${model}: ${e.name}`;
    }
  }
  throw new Error(last);
}

// Site data, its search index and the fact vectors load once per warm instance, not on every question.
let loaded = null;
function load(origin) {
  if (!loaded) {
    loaded = (async () => {
      const [site, vectors] = await Promise.all([
        fetch(`${origin}/data/site.json`).then((r) => r.json()),
        fetch(`${origin}/data/fact_vectors.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      const months = Object.keys(site.report).map(Number).sort((x, y) => x - y);
      return { site, index: buildIndex(site.assistant.facts, vectors), months, latest: Number(site.latest_month) };
    })().catch((e) => { loaded = null; throw e; });
  }
  return loaded;
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Use POST.' });
  const key = process.env.NVIDIA_API_KEY;
  if (!key) return res.status(501).json({ error: 'Chat is switched off on this site.' });

  let body = req.body;
  if (typeof body === 'string') {
    try { body = JSON.parse(body); } catch { return res.status(400).json({ error: 'Send JSON.' }); }
  }
  const messages = body?.messages;
  const notes = body?.notes ?? [];
  const problem = validate(messages, notes);
  if (problem) return res.status(400).json({ error: problem });

  try {
    const t0 = Date.now();
    const { site, index, months, latest } = await load(`${req.headers['x-forwarded-proto'] || 'https'}://${req.headers.host}`);
    const a = site.assistant;
    const question0 = messages[messages.length - 1].content;
    const earlier = messages.filter((m) => m.role === 'user').slice(0, -1).map((m) => m.content);
    // CHAT_RETRIEVAL=off sends every fact (slower, for comparison or if retrieval ever misbehaves).
    const found = process.env.CHAT_RETRIEVAL === 'off'
      ? { facts: a.facts, timings: { total_ms: 0 }, semantic: false }
      : await retrieve({ index, key, question: question0, history: earlier, months, latest });
    if (found.entities?.periodMissing) {  // unclear (no month named): the app asks which period, no model call
      const back = whichPeriod(question0, found.entities, months);
      const byIdBack = new Map(a.facts.map((f) => [f.id, f]));
      return res.status(200).json({ ...back, model: 'asked back by the app (no model call)', check: verify(back.answer, back.sources, a.facts, ''),
        timing: { ...found.timings, total_ms: Date.now() - t0 }, cited: back.sources.map((s) => byIdBack.get(s)).filter(Boolean) });
    }
    const t1 = Date.now();
    const preferred = process.env.NVIDIA_MODEL;
    const models = preferred ? [preferred, ...a.models.filter((m) => m !== preferred)] : a.models;
    const chartIds = new Set(a.charts.map((c) => c.id));
    const convo = [{ role: 'system', content: system(a, notes, found.facts) }, ...messages.slice(-9)];
    let { text, model } = await call(key, models, convo);
    let reply = parseReply(text, chartIds);
    if (!reply.parsed) {
      ({ text, model } = await call(key, [model], [...convo, { role: 'assistant', content: text.slice(0, 2000) },
        { role: 'user', content: 'That was not one complete JSON object. Reply again, shorter, as the JSON object only.' }]));
      reply = parseReply(text, chartIds);
    }
    const question = messages[messages.length - 1].content;
    const byId = new Map(a.facts.map((f) => [f.id, f]));
    let check = verify(reply.answer, reply.sources, a.facts, question);
    if (!check.ok) {
      // One chance to fix it: cite the fact behind each number, or drop the number. Keep whichever reply checks out.
      try {
        const again = await call(key, [model], [...convo, { role: 'assistant', content: text.slice(0, 2000) }, { role: 'user', content:
          `These numbers in your answer are not in the facts you cited: ${[...check.unsupported, ...check.unknown_sources].join(', ')}. ` +
          'Add the id of the fact each number comes from to sources, or remove the number. Reply as the JSON object only.' }]);
        const fixed = parseReply(again.text, chartIds);
        const fixedCheck = fixed.parsed ? verify(fixed.answer, fixed.sources, a.facts, question) : { ok: false };
        if (fixedCheck.ok) { reply = fixed; check = fixedCheck; }
      } catch { /* keep the first reply; the page shows which figures could not be traced */ }
    }
    return res.status(200).json({
      answer: reply.answer, sources: reply.sources, chart: reply.chart, followups: reply.followups, model,
      check,
      timing: { ...found.timings, facts_sent: found.facts.length, semantic: found.semantic, answer_ms: Date.now() - t1, total_ms: Date.now() - t0 },
      cited: reply.sources.filter((s) => byId.has(s)).map((s) => byId.get(s)),
    });
  } catch (e) {
    return res.status(502).json({ error: e.fatal ? e.message : 'The assistant could not answer just now. Try again.' });
  }
}
