// Finds the facts one question needs, so the model reads ~40 facts instead of all 733.
// Hybrid search: keyword (BM25) and meaning (embeddings) ranked separately and merged by reciprocal rank fusion,
// plus every fact for a bank and month the question names. The best of those are reranked by NVIDIA's reranker
// under a strict time limit; if it is slow or down, the merged order stands. Core facts are always included.

const EMBED_URL = 'https://integrate.api.nvidia.com/v1/embeddings';
const RERANK_MODEL = 'nvidia/nemotron-3.5-rerank-1b';
const RERANK_URL = `https://ai.api.nvidia.com/v1/retrieval/${RERANK_MODEL}/reranking`;
const EMBED_MS = 2500;
const RERANK_MS = 1500;
const POOL = 48; // candidates sent to the reranker
const KEEP = 28; // reranked facts sent to the model, on top of the pinned and named ones

const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'];
const BANKS = {
  corvale_bank: ['corvale'], northgate_bank: ['northgate'], harbourline: ['harbourline', 'harbour'],
  kestrel_mutual: ['kestrel'], copperfield_bank: ['copperfield'], total_market: ['total market', 'market', 'overall', 'all banks'],
};
const COLUMN_WORDS = {
  'Satisfied %': ['satisf'], 'Promoters %': ['promoter'], 'Detractors %': ['detractor'], 'Passives %': ['passive'],
  'Base (n)': ['base', 'sample', 'how many people', 'respondents'], 'Change vs previous month': ['change', 'moved', 'rise', 'fall', 'drop'],
};

export const factText = (f) => {
  const v = typeof f.value === 'string' ? f.value : `${f.value}${f.unit || ''}`;
  return v === '' ? f.label : `${f.label}: ${v}`;
};

const tokens = (s) => String(s).toLowerCase().replace(/[^a-z0-9%]+/g, ' ').split(' ').filter((t) => t.length > 1 && !STOP.has(t));
const STOP = new Set(['the', 'and', 'what', 'was', 'were', 'did', 'does', 'how', 'why', 'which', 'for', 'with', 'this', 'that', 'its', 'are', 'is', 'of', 'in', 'to', 'a', 'an', 'on', 'at', 'by', 'it', 'do', 'me', 'tell', 'about', 'show']);

// ---- an index built once per warm function instance ----------------------------------------------
export function buildIndex(facts, vectors) {
  const docs = facts.map((f) => tokens(`${f.id.replace(/[._]/g, ' ')} ${factText(f)}`));
  const df = new Map();
  docs.forEach((d) => new Set(d).forEach((t) => df.set(t, (df.get(t) || 0) + 1)));
  const avg = docs.reduce((s, d) => s + d.length, 0) / docs.length;
  let vec = null;
  if (vectors?.b64 && vectors.ids?.length) {
    const bytes = Uint8Array.from(Buffer.from(vectors.b64, 'base64'));
    const at = new Map(vectors.ids.map((id, i) => [id, i]));
    vec = { dims: vectors.dims, model: vectors.model, row: (id) => (at.has(id) ? new Int8Array(bytes.buffer, at.get(id) * vectors.dims, vectors.dims) : null) };
  }
  return { facts, docs, df, avg, vec };
}

function bm25(index, q) {
  const qt = [...new Set(tokens(q))];
  const N = index.docs.length;
  return index.docs.map((d) => {
    let s = 0;
    for (const t of qt) {
      const tf = d.filter((x) => x === t || (t.length > 4 && x.startsWith(t.slice(0, -1)))).length;
      if (!tf) continue;
      const idf = Math.log(1 + (N - (index.df.get(t) || 0) + 0.5) / ((index.df.get(t) || 0) + 0.5));
      s += idf * ((tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * (d.length / index.avg))));
    }
    return s;
  });
}

async function embedQuery(key, model, text) {
  const r = await fetch(EMBED_URL, {
    method: 'POST', signal: AbortSignal.timeout(EMBED_MS),
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, input: [text], input_type: 'query', encoding_format: 'float', dimensions: 256 }),
  });
  if (!r.ok) throw new Error(`embed ${r.status}`);
  const v = (await r.json()).data[0].embedding;
  const n = Math.hypot(...v) || 1;
  return v.map((x) => x / n);
}

async function rerank(key, query, passages) {
  const r = await fetch(RERANK_URL, {
    method: 'POST', signal: AbortSignal.timeout(RERANK_MS),
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ model: RERANK_MODEL, query: { text: query }, passages: passages.map((text) => ({ text })), truncate: 'END' }),
  });
  if (!r.ok) throw new Error(`rerank ${r.status}`);
  return (await r.json()).rankings.map((x) => x.index);
}

// Which months and banks the question names. "Last month" is the month before the latest.
export function entities(q, months, latest) {
  const s = q.toLowerCase();
  const found = new Set();
  for (const m of months) {
    const y = Math.floor(m / 100); const mo = m % 100; const name = MONTHS[mo - 1];
    const yearNamed = new RegExp(`\\b(${name}|${name.slice(0, 3)})\\w*[\\s,'-]*(${y}|'?${String(y).slice(2)})\\b`).test(s);
    if (yearNamed) found.add(m);
  }
  if (!found.size) {
    // A month without a year means its most recent occurrence in the file.
    MONTHS.forEach((name, i) => {
      if (new RegExp(`\\b(${name}|${name.slice(0, 3)})\\b`).test(s)) {
        const m = [...months].reverse().find((x) => x % 100 === i + 1);
        if (m) found.add(m);
      }
    });
  }
  // "Last month" is ambiguous (the report month, or the one before it): give both and let the answer name one.
  if (/\blast month\b|\bprevious month\b/.test(s)) { found.add(latest); found.add(months[months.indexOf(latest) - 1]); }
  if (/\bthis month\b|\blatest\b|\bnow\b|\bcurrent\b/.test(s)) found.add(latest);
  const banks = Object.entries(BANKS).filter(([, words]) => words.some((w) => s.includes(w))).map(([k]) => k);
  const cols = Object.entries(COLUMN_WORDS).filter(([, words]) => words.some((w) => s.includes(w))).map(([c]) => c);
  const ranking = /\b(best|worst|highest|lowest|most|least|top|bottom|rank|ranked|ranking|leader|lead|compare|versus|vs)\b/.test(s);
  // A ranking or "how is it doing" question that names no month is unclear: the code decides, and the
  // assistant asks which period is meant (same rule as tracker/retrieval.py).
  const periodMissing = !found.size && (ranking || /\b(doing|perform\w*|going|top|bottom)\b/.test(s));
  return { months: [...found].filter(Boolean), banks, cols, ranking, periodMissing };
}

/** The question back, asked by the app (no model call) when entities() finds no period. Same as retrieval.which_period. */
export function whichPeriod(question, ent, months) {
  const label = (m) => `${MONTHS[(m % 100) - 1][0].toUpperCase()}${MONTHS[(m % 100) - 1].slice(1)} ${Math.floor(m / 100)}`;
  const latest = label(months[months.length - 1]); const prev = label(months[months.length - 2]);
  const slug = ent.banks.length && !ent.ranking ? ent.banks[0] : null;
  const bank = slug && (slug === 'total_market' ? 'Total market' : slug.split('_').map((w) => w[0].toUpperCase() + w.slice(1)).join(' '));
  const word = /\b(worst|lowest|least|bottom)\b/.test(question.toLowerCase()) ? 'lowest' : 'highest';
  const [moved, followups] = bank
    ? [`how ${bank} has moved`, [`How did ${bank} do in ${latest}?`, `How did ${bank} do in ${prev}?`, `How has ${bank}'s NPS moved month by month?`]]
    : ['how the banks have moved', [`Which bank had the ${word} NPS in ${latest}?`, `Which bank had the ${word} NPS in ${prev}?`, "How has each bank's NPS moved month by month?"]];
  return { answer: `Which period do you mean: ${latest} (the latest month), a different month, or ${moved} month by month?`,
    sources: ['coverage.months'], chart: null, followups };
}

/**
 * Pick the facts for this question. `history` is the earlier user questions, newest last, so a follow-up such
 * as "and Northgate?" keeps the month and measure of the question before it.
 */
export async function retrieve({ index, key, question, history = [], months, latest }) {
  const t0 = Date.now();
  const query = [...history.slice(-1), question].join(' \n ');
  const facts = index.facts;
  const byId = new Map(facts.map((f) => [f.id, f]));
  const ent = entities(query, months, latest);
  const timings = {};

  // Meaning search runs while keyword search is worked out.
  const embedding = index.vec && key ? embedQuery(key, index.vec.model, query).catch(() => null) : Promise.resolve(null);
  const kw = bm25(index, query);
  const qv = await embedding;
  timings.embed_ms = Date.now() - t0;
  const sem = qv ? facts.map((f) => { const r = index.vec.row(f.id); if (!r) return -1; let s = 0; for (let i = 0; i < r.length; i++) s += r[i] * qv[i]; return s / 127; }) : null;

  // Reciprocal rank fusion of the two rankings.
  const rankOf = (scores) => { const order = scores.map((s, i) => [s, i]).filter(([s]) => s > 0).sort((a, b) => b[0] - a[0]); const r = new Map(); order.forEach(([, i], k) => r.set(i, k)); return r; };
  const kr = rankOf(kw); const sr = sem ? rankOf(sem) : new Map();
  const fused = facts.map((f, i) => (kr.has(i) ? 1 / (60 + kr.get(i)) : 0) + (sr.has(i) ? 1 / (60 + sr.get(i)) : 0));
  // Facts about a named bank or month are what the question is about.
  facts.forEach((f, i) => {
    const m = f.id.match(/^m(\d{6})\.([a-z_]+)\.(.+)$/);
    if (!m) return;
    if (ent.months.length && ent.months.includes(Number(m[1]))) fused[i] += 0.01;
    if (ent.banks.length && ent.banks.includes(m[2])) fused[i] += 0.01;
    if (ent.cols.length && ent.cols.includes(m[3])) fused[i] += 0.005;
  });
  const pool = fused.map((s, i) => [s, i]).filter(([s]) => s > 0).sort((a, b) => b[0] - a[0]).slice(0, POOL).map(([, i]) => i);

  let chosen = pool.slice(0, KEEP);
  timings.reranked = false;
  if (key && pool.length > KEEP) {
    const t1 = Date.now();
    try {
      const order = await rerank(key, query, pool.map((i) => factText(facts[i])));
      chosen = order.slice(0, KEEP).map((k) => pool[k]);
      timings.reranked = true;
    } catch { /* slow or down: keep the fused order */ }
    timings.rerank_ms = Date.now() - t1;
  }

  // Always: the definitions and the headline story. Plus every figure for a named bank and month,
  // and a named month's NPS for every bank, so comparisons are never missing a row.
  const ids = new Set(chosen.map((i) => facts[i].id));
  facts.forEach((f) => { if (/^(definition|coverage|headline|movement|old_definition)\./.test(f.id)) ids.add(f.id); });
  const ms = ent.months.length ? ent.months : (ent.banks.length || ent.cols.length || ent.ranking ? [latest] : []);
  for (const m of ms) {
    for (const b of Object.keys(BANKS)) {
      if (byId.has(`m${m}.${b}.NPS`)) ids.add(`m${m}.${b}.NPS`);
      if (ent.banks.includes(b)) facts.forEach((f) => { if (f.id.startsWith(`m${m}.${b}.`)) ids.add(f.id); });
      for (const c of ent.cols) if (byId.has(`m${m}.${b}.${c}`)) ids.add(`m${m}.${b}.${c}`);
    }
    facts.forEach((f) => { if (f.id.startsWith(`m${m}.check.`) || f.id === `m${m}.status`) ids.add(f.id); });
    if (ent.ranking) for (const c of ent.cols.length ? ent.cols : ['NPS']) if (byId.has(`m${m}.ranking.${c}`)) ids.add(`m${m}.ranking.${c}`);
  }
  // A named bank with no month: its NPS in every month, for trend questions.
  if (ent.banks.length && !ent.months.length) for (const b of ent.banks) for (const m of months) if (byId.has(`m${m}.${b}.NPS`)) ids.add(`m${m}.${b}.NPS`);

  timings.total_ms = Date.now() - t0;
  return { facts: facts.filter((f) => ids.has(f.id)), entities: ent, timings, semantic: !!qv };
}
