import React, { useEffect, useRef, useState } from 'react';
import { Bars, Columns, Lines, Stack } from '../charts.jsx';
import { Flag, PageHead, curly, dec1 } from '../ui.jsx';

// The chat answers only from site.assistant.facts (exported by Python). Charts are drawn here from site.json:
// the model only names one. Conversations and notes stay in this browser (localStorage) across visits.

const STORE = 'corvale-chat-v1';
const MAX_SEND = 9;
const MAX_CHARS = 1000;
const SUGGESTED = [
  'Why did the first draft say 4.8?',
  'Did Corvale really get worse in October?',
  'Which bank did best in October?',
  'What happened to Kestrel?',
  'What should I tell the client?',
];
const GROUPS = [
  { key: 'Promoters', cls: 'seg-ok' },
  { key: 'Passives', cls: 'seg-mid', dark: true },
  { key: 'Detractors', cls: 'seg-bad' },
  { key: "Don't know", cls: 'seg-dk' },
];

function load() {
  try {
    const s = JSON.parse(localStorage.getItem(STORE) || '{}');
    return { conversations: Array.isArray(s.conversations) ? s.conversations : [], notes: Array.isArray(s.notes) ? s.notes : [] };
  } catch {
    return { conversations: [], notes: [] };
  }
}

// A tiny, safe renderer for the model's markdown: paragraphs, "- " lists and **bold**. Never innerHTML.
function Rich({ text }) {
  const blocks = String(text).split(/\n{2,}/);
  const inline = (s, k) => s.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith('**') && p.endsWith('**') ? <b key={`${k}${i}`}>{curly(p.slice(2, -2))}</b> : curly(p)));
  return blocks.map((b, i) => {
    const lines = b.split('\n').filter((l) => l.trim());
    if (lines.length && lines.every((l) => /^\s*[-*•]\s/.test(l))) {
      return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*[-*•]\s/, ''), j)}</li>)}</ul>;
    }
    return <p key={i}>{lines.map((l, j) => <React.Fragment key={j}>{j > 0 && <br />}{inline(l, j)}</React.Fragment>)}</p>;
  });
}

function AnswerChart({ spec, site }) {
  if (!spec) return null;
  const months = Object.keys(site.report);
  const month = months.includes(String(spec.month)) ? String(spec.month) : site.latest_month;
  const r = site.report[month];
  const num = (v) => (typeof v === 'number' ? v : null);
  let chart = null;
  let caption = '';
  let table = null;
  if ((spec.id === 'nps_by_bank' || spec.id === 'score_mix') && r?.ok) {
    if (spec.id === 'nps_by_bank') {
      chart = <Bars ariaLabel={`NPS by bank, ${r.label}.`} rows={r.summary.filter((s) => num(s.NPS) !== null)
        .map((s) => ({ label: s.Brand, value: s.NPS, tone: s.Brand === 'Corvale Bank' ? 'acc' : 'ink' }))} />;
      caption = `NPS by bank, ${r.label}.`;
    } else {
      chart = <Stack ariaLabel={`What each bank's score is made of, ${r.label}.`} rows={r.summary.map((s) => ({
        label: s.Brand, parts: GROUPS.slice(0, 3).map((g) => ({ ...g, value: num(s[`${g.key} %`]) })).filter((p) => p.value !== null) }))} />;
      caption = `Promoters, passives and detractors, ${r.label}.`;
    }
    table = r.summary.map((s) => [s.Brand, s.NPS]);
  } else if (spec.id === 'bank_history') {
    const brand = r?.summary?.some((s) => s.Brand === spec.brand) ? spec.brand : 'Corvale Bank';
    const ok = months.filter((m) => site.report[m].ok);
    const values = ok.map((m) => num(site.report[m].summary.find((s) => s.Brand === brand)?.NPS));
    chart = <Lines periods={ok.map((m) => site.report[m].label)} series={[{ name: brand, values }]} lead={brand}
      ariaLabel={`${brand} NPS each month.`} />;
    caption = `${brand}: NPS each month. Single months on small bases move a lot.`;
    table = ok.map((m, i) => [site.report[m].label, values[i]]);
  } else if (spec.id === 'fix_steps') {
    const last = site.fix_steps[site.fix_steps.length - 1].step;
    chart = <Bars ariaLabel="Corvale October NPS after each fix." rows={site.fix_steps.map((s) => ({
      label: curly(s.label), value: s.corvale_nps, tone: s.step === 0 ? 'hl' : s.step === last ? 'ok' : 'ink' }))} />;
    caption = 'Corvale’s October NPS after each fix.';
    table = site.fix_steps.map((s) => [curly(s.label), s.corvale_nps]);
  } else if (spec.id === 'sent_vs_correct') {
    chart = <Bars ariaLabel="September NPS as sent and by the spec." rows={site.nps_compare.flatMap((b) => [
      { label: `${b.brand}, as sent`, value: b.sep_sent, tone: 'ink' },
      { label: `${b.brand}, by the spec`, value: b.sep_correct, tone: 'ok' }]).filter((x) => typeof x.value === 'number')} />;
    caption = 'September NPS as sent to the client, and by the spec.';
    table = site.nps_compare.map((b) => [b.brand, `${dec1(b.sep_sent)} sent, ${dec1(b.sep_correct)} by the spec`]);
  } else if (spec.id === 'september_old_vs_correct') {
    chart = <Stack ariaLabel="Corvale in September, old formula and by the spec." rows={[['Old report', 'Old way'], ['Correct', 'By the spec']].map(([m, label]) => ({
      label, parts: GROUPS.map((g) => ({ ...g, key: curly(g.key), value: site.september.find((x) => x.method === m && x.group === g.key)?.pct }))
        .filter((p) => typeof p.value === 'number') }))} />;
    caption = 'Corvale in September: the old formula counted “don’t know” as unhappy.';
    table = site.september.map((x) => [`${x.method}: ${curly(x.group)}`, `${dec1(x.pct)}%`]);
  } else if (spec.id === 'duplicates_by_day') {
    chart = <Columns data={site.oct_days} value={(d) => d.rows} label={(d) => String(d.day)} tickEvery={2}
      tone={(d) => (d.resent ? 'hl' : '')} ariaLabel="October interviews per day; 14 and 15 October were sent twice." />;
    caption = 'Interviews per day in October. Highlighted days were in the file twice.';
    table = site.oct_days.map((d) => [`${d.day} October`, d.rows]);
  }
  if (!chart) return null;
  return (
    <figure className="chart answer-chart">
      {chart}
      <figcaption className="chart-caption">{caption}</figcaption>
      <details className="passed"><summary>The numbers behind this chart</summary>
        <dl className="guide">{table.map(([k, v]) => <React.Fragment key={k}><dt>{k}</dt><dd>{typeof v === 'number' ? dec1(v) : v ?? 'n/a'}</dd></React.Fragment>)}</dl>
      </details>
    </figure>
  );
}

function Answer({ m, site, onAsk, last }) {
  const chk = m.check || {};
  return (
    <div className="msg bot answer">
      <Rich text={m.content} />
      <AnswerChart spec={m.chart} site={site} />
      {chk.ok && chk.checked > 0 && <p className="checked ok">All {chk.checked} figures checked against the data.</p>}
      {chk.ok === false && (
        <p className="checked warn">
          Some figures could not be traced to the data
          {chk.unsupported?.length ? ` (${chk.unsupported.map(dec1).join(', ')})` : ''}. Check them on the report pages.
        </p>
      )}
      {m.cited?.length > 0 && (
        <details className="passed sources"><summary>Where this comes from ({m.cited.length} figures)</summary>
          <ul className="source-list">
            {m.cited.map((f) => (
              <li key={f.id}><b>{typeof f.value === 'number' ? `${dec1(f.value)}${f.unit}` : curly(String(f.value))}</b> {curly(f.label)}.
                <span className="note"> Produced by <code>{f.source}</code>.</span></li>
            ))}
          </ul>
          <p className="note">Every figure was calculated by the project’s Python code. The assistant only chose which to quote.</p>
        </details>
      )}
      {last && m.followups?.length > 0 && (
        <div className="chips" role="group" aria-label="Ask next">
          {m.followups.map((f) => <button key={f} type="button" className="chip" onClick={() => onAsk(f)}>{f}</button>)}
        </div>
      )}
    </div>
  );
}

export default function Ask({ site }) {
  const [store, setStore] = useState(load);
  const [current, setCurrent] = useState(() => load().conversations[0]?.id ?? null);
  const [input, setInput] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('checking'); // checking | on | off | missing
  const [error, setError] = useState('');
  const logRef = useRef(null);
  const conv = store.conversations.find((c) => c.id === current);
  const messages = conv?.messages ?? [];

  useEffect(() => {
    try { localStorage.setItem(STORE, JSON.stringify(store)); } catch { /* storage full or blocked: memory lasts this visit only */ }
  }, [store]);

  useEffect(() => {
    // An empty request costs nothing: the endpoint answers 501 when it has no key, 400 when it is on.
    fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: [] }) })
      .then((r) => setStatus(r.status === 501 ? 'off' : r.status === 404 ? 'missing' : 'on'))
      .catch(() => setStatus('missing'));
  }, []);

  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: 'smooth' }); }, [messages.length, busy]);

  const update = (id, fn) => setStore((s) => ({ ...s, conversations: s.conversations.map((c) => (c.id === id ? fn(c) : c)) }));

  async function send(text) {
    const q = text.trim();
    if (!q || busy || status !== 'on') return;
    let id = current;
    if (!conv) {
      id = String(Date.now());
      setStore((s) => ({ ...s, conversations: [{ id, title: q.slice(0, 60), messages: [] }, ...s.conversations].slice(0, 30) }));
      setCurrent(id);
    }
    const before = messages;
    const asked = [...before, { role: 'user', content: q }];
    update(id, (c) => ({ ...c, messages: asked }));
    setInput('');
    setError('');
    setBusy(true);
    // Turns alternate and end with the question; send only the text of recent turns.
    let sendable = asked.map(({ role, content }) => ({ role, content })).slice(-MAX_SEND);
    if (sendable[0].role !== 'user') sendable = sendable.slice(1);
    try {
      const r = await fetch('/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: sendable, notes: store.notes.map((n) => n.text) }),
      });
      if (r.status === 501) { setStatus('off'); return; }
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.error || `The chat service returned ${r.status}.`);
      const { answer, ...rest } = body;
      update(id, (c) => ({ ...c, messages: [...asked, { role: 'assistant', content: answer, ...rest }] }));
    } catch (e) {
      update(id, (c) => ({ ...c, messages: before })); // take the unanswered question back out so turns still alternate
      setInput(q);
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function addNote(e) {
    e.preventDefault();
    const text = note.trim().slice(0, 300);
    if (!text || store.notes.length >= 20) return;
    setStore((s) => ({ ...s, notes: [...s.notes, { id: String(Date.now()), text }] }));
    setNote('');
  }

  if (status === 'off' || status === 'missing') {
    return (
      <>
        <PageHead title="Ask the data" />
        <Flag tone="info" title="Chat is switched off on this site">
          {status === 'off'
            ? 'No AI key has been set for this site. Everything it could tell you is on the other tabs.'
            : 'The chat only runs on the deployed site (it needs the /api/chat function). Everything it could tell you is on the other tabs.'}
        </Flag>
      </>
    );
  }

  return (
    <>
      <PageHead title="Ask the data">
        Ask in plain English. Answers use only the figures this project’s code produced, show where each one came from,
        and say so when the data cannot answer.
      </PageHead>
      <div className="ask-layout">
        <section className="panel" aria-label="Chat">
          {messages.length === 0 && (
            <div className="chips" role="group" aria-label="Suggested questions">
              {SUGGESTED.map((s) => <button key={s} type="button" className="chip" disabled={busy || status !== 'on'} onClick={() => send(s)}>{s}</button>)}
            </div>
          )}
          <div className="chat-log" ref={logRef} aria-live="polite">
            {messages.length === 0 && <p className="note">No questions yet. Pick one above or type your own.</p>}
            {messages.map((m, i) => (m.role === 'user'
              ? <div key={i} className="msg user">{m.content}</div>
              : <Answer key={i} m={m} site={site} onAsk={send} last={i === messages.length - 1 && !busy} />))}
            {busy && <div className="msg bot" role="status">Reading the figures and checking every number…</div>}
          </div>
          {error && <Flag tone="bad" title="That did not work">{error}</Flag>}
          <form className="chat-form" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <input type="text" name="question" autoComplete="off" aria-label="Your question" placeholder="Type a question" maxLength={MAX_CHARS}
              value={input} onChange={(e) => setInput(e.target.value)} disabled={status !== 'on'} />
            <button type="submit" className="btn primary" disabled={busy || !input.trim() || status !== 'on'}>Send</button>
          </form>
        </section>
        <aside className="panel ask-side" aria-label="Your conversations and notes">
          <h2>Your conversations</h2>
          <button type="button" className="btn" onClick={() => setCurrent(null)} disabled={busy}>New conversation</button>
          <ul className="conv-list">
            {store.conversations.map((c) => (
              <li key={c.id}>
                <button type="button" className="conv" aria-current={c.id === current ? 'true' : undefined} onClick={() => setCurrent(c.id)} disabled={busy}>{c.title}</button>
                <button type="button" className="conv-x" aria-label={`Delete “${c.title}”`} disabled={busy}
                  onClick={() => { setStore((s) => ({ ...s, conversations: s.conversations.filter((x) => x.id !== c.id) })); if (c.id === current) setCurrent(null); }}>Delete</button>
              </li>
            ))}
          </ul>
          <h2>Remember</h2>
          <p className="note">Preferences the assistant keeps across visits, such as who you report to. Not data. Kept only in this browser.</p>
          <form className="chat-form" onSubmit={addNote}>
            <input type="text" aria-label="Add a note" placeholder="Add a note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
            <button type="submit" className="btn">Save</button>
          </form>
          <ul className="conv-list">
            {store.notes.map((n) => (
              <li key={n.id}><span className="note-text">{n.text}</span>
                <button type="button" className="conv-x" aria-label={`Forget “${n.text}”`}
                  onClick={() => setStore((s) => ({ ...s, notes: s.notes.filter((x) => x.id !== n.id) }))}>Forget</button></li>
            ))}
          </ul>
        </aside>
      </div>
    </>
  );
}
