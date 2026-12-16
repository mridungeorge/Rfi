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
    // Highlight the bank the answer is about (the model names it); Corvale when it names none.
    const focus = r.summary.some((s) => s.Brand === spec.brand) ? spec.brand : 'Corvale Bank';
    if (spec.id === 'nps_by_bank') {
      chart = <Bars ariaLabel={`NPS by bank, ${r.label}. ${focus} highlighted.`} rows={r.summary.filter((s) => num(s.NPS) !== null)
        .map((s) => ({ label: s.Brand, value: s.NPS, tone: s.Brand === focus ? 'acc' : 'ink' }))} />;
      caption = `NPS by bank, ${r.label}. ${focus} in blue.`;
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
    const short = Object.fromEntries(site.months.map((x) => [String(x.month), x.label]));
    chart = <Lines periods={ok.map((m) => short[m] ?? site.report[m].label)} series={[{ name: brand, values }]} lead={brand}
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

const Icon = {
  check: <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3 3 7-7" /></svg>,
  warn: <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2l6.5 11.5h-13zM8 6.5v3M8 11.5v.5" /></svg>,
  send: <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13V3M3.5 7.5L8 3l4.5 4.5" /></svg>,
  stop: <svg viewBox="0 0 16 16" aria-hidden="true"><rect x="4" y="4" width="8" height="8" rx="1.5" /></svg>,
  copy: <svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5" y="5" width="8.5" height="8.5" rx="1.5" /><path d="M10.5 3H4a1.5 1.5 0 00-1.5 1.5V11" /></svg>,
};

function Answer({ m, site, onAsk, last }) {
  const chk = m.check || {};
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard?.writeText(m.content).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1600); });
  return (
    <article className="turn bot" aria-label="Answer">
      <div className="answer-text"><Rich text={m.content} /></div>
      <AnswerChart spec={m.chart} site={site} />
      {chk.ok && chk.checked > 0 && (
        <p className="verify ok">{Icon.check}{chk.checked === 1 ? 'The figure matches' : `All ${chk.checked} figures match`} the report data.</p>
      )}
      {chk.ok && !chk.checked && <p className="verify ok">{Icon.check}No figures quoted.</p>}
      {chk.ok === false && (
        <p className="verify warn">{Icon.warn}
          {chk.unsupported?.length ? `${chk.unsupported.map(dec1).join(', ')} could not be traced to the report data.` : 'A source could not be found.'} Check {chk.unsupported?.length === 1 ? 'it' : 'them'} on the report pages before using.</p>
      )}
      {m.cited?.length > 0 && (
        <details className="sources">
          <summary>Sources <span className="count">{m.cited.length}</span></summary>
          <ol className="source-list">
            {m.cited.map((f) => (
              <li key={f.id}><b>{typeof f.value === 'number' ? `${Number.isInteger(f.value) ? f.value.toLocaleString('en-AU') : dec1(f.value)}${f.unit}` : curly(String(f.value))}</b><span>{curly(f.label)}</span></li>
            ))}
          </ol>
          <p className="note">Every figure was worked out by the project’s Python code. The assistant only chose which to quote.</p>
        </details>
      )}
      <div className="turn-actions">
        <button type="button" className="icon-btn" onClick={copy}>{Icon.copy}{copied ? 'Copied' : 'Copy'}</button>
      </div>
      {last && m.followups?.length > 0 && (
        <div className="related" role="group" aria-label="Ask next">
          <span className="related-label">Ask next</span>
          {m.followups.map((f) => <button key={f} type="button" className="related-q" onClick={() => onAsk(f)}>{f}</button>)}
        </div>
      )}
    </article>
  );
}

// Named steps while waiting (no tokens flow until the answer is checked), with a skeleton where the answer will go.
function Thinking({ started }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(t); }, []);
  const s = (now - started) / 1000;
  const step = s < 3 ? 'Finding the figures that answer this' : s < 12 ? 'Checking every number against the report data' : 'Still checking. The AI service is slow right now';
  return (
    <div className="turn bot thinking" role="status">
      <p className="thinking-step"><span className="pulse" aria-hidden="true" /><span>{step}</span></p>
      <div className="thinking-lines" aria-hidden="true"><i /><i /><i /></div>
    </div>
  );
}

export default function Ask({ site }) {
  const [store, setStore] = useState(load);
  const [current, setCurrent] = useState(() => load().conversations[0]?.id ?? null);
  const [input, setInput] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(0); // 0, or the time the question was sent
  const [status, setStatus] = useState('checking'); // checking | on | off | missing
  const [failed, setFailed] = useState(null); // { q, message }
  const logEnd = useRef(null);
  const box = useRef(null);
  const ctrl = useRef(null);
  const [sideOpen] = useState(() => window.matchMedia('(min-width: 56rem)').matches);
  const conv = store.conversations.find((c) => c.id === current);
  const messages = conv?.messages ?? [];
  const suggested = [`Why did the first draft say ${dec1(site.headline.corvale_draft)}?`, ...SUGGESTED.slice(1)];

  useEffect(() => {
    try { localStorage.setItem(STORE, JSON.stringify(store)); } catch { /* storage full or blocked: memory lasts this visit only */ }
  }, [store]);

  useEffect(() => {
    // An empty request costs nothing: the endpoint answers 501 when it has no key, 400 when it is on.
    fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: [] }) })
      .then((r) => setStatus(r.status === 501 ? 'off' : r.status === 404 ? 'missing' : 'on'))
      .catch(() => setStatus('missing'));
  }, []);

  useEffect(() => { if (messages.length || busy) logEnd.current?.scrollIntoView({ block: 'end', behavior: 'smooth' }); }, [messages.length, busy]);

  // The box grows with the question, up to about five lines.
  useEffect(() => { const el = box.current; if (!el) return; el.style.height = 'auto'; el.style.height = `${Math.min(el.scrollHeight, 140)}px`; }, [input]);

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
    setFailed(null);
    setBusy(Date.now());
    let sendable = asked.map(({ role, content }) => ({ role, content })).slice(-MAX_SEND);
    if (sendable[0].role !== 'user') sendable = sendable.slice(1);
    ctrl.current = new AbortController();
    const timer = setTimeout(() => ctrl.current?.abort('timeout'), 75000);
    try {
      const r = await fetch('/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: ctrl.current.signal,
        body: JSON.stringify({ messages: sendable, notes: store.notes.map((n) => n.text) }),
      });
      if (r.status === 501) { setStatus('off'); return; }
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.error || 'The AI service did not answer.');
      const { answer, ...rest } = body;
      update(id, (c) => ({ ...c, messages: [...asked, { role: 'assistant', content: answer, ...rest }] }));
    } catch (e) {
      update(id, (c) => ({ ...c, messages: before })); // take the unanswered question back out so turns still alternate
      const stopped = ctrl.current?.signal.aborted;
      setFailed(stopped && ctrl.current.signal.reason !== 'timeout' ? null
        : { q, message: stopped ? 'No answer after 75 seconds. The AI service is busy.' : e.message });
      if (stopped && ctrl.current.signal.reason !== 'timeout') setInput(q);
    } finally {
      clearTimeout(timer);
      setBusy(0);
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

  const shown = failed ? [...messages, { role: 'user', content: failed.q, failed: true }] : messages;
  return (
    <>
      <PageHead title="Ask the data">Plain-English answers that quote only this report’s figures, each one checked.</PageHead>
      <div className="ask-layout">
        <section className="panel chat" aria-label="Chat">
          <div className="chat-head">
            <h2>{conv ? curly(conv.title) : 'New conversation'}</h2>
            {conv && <button type="button" className="btn ghost" onClick={() => { setCurrent(null); setFailed(null); }} disabled={!!busy}>New conversation</button>}
          </div>
          <div className="chat-log" aria-live="polite">
            {shown.length === 0 && !busy && (
              <div className="starter">
                <p className="starter-title">What do you want to know about the October report?</p>
                <div className="starter-grid" role="group" aria-label="Suggested questions">
                  {suggested.map((s) => <button key={s} type="button" className="starter-q" disabled={status !== 'on'} onClick={() => send(s)}>{s}</button>)}
                </div>
              </div>
            )}
            {shown.map((m, i) => (m.role === 'user'
              ? (
                <div key={i} className={`turn user${m.failed ? ' failed' : ''}`}>
                  <p className="q">{m.content}</p>
                  {m.failed && (
                    <p className="fail" role="alert">{Icon.warn}<span>{failed.message} Your question was not answered.</span>
                      <button type="button" className="btn ghost" onClick={() => send(failed.q)}>Try again</button></p>
                  )}
                </div>
              )
              : <Answer key={i} m={m} site={site} onAsk={send} last={i === shown.length - 1 && !busy} />))}
            {!!busy && <Thinking started={busy} />}
            <div ref={logEnd} />
          </div>
          <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <textarea ref={box} rows={1} name="question" aria-label="Your question" placeholder="Ask about the figures" maxLength={MAX_CHARS}
              value={input} onChange={(e) => setInput(e.target.value)} disabled={status !== 'on'}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(input); } }} />
            {busy
              ? <button type="button" className="send stop" onClick={() => ctrl.current?.abort('stop')} aria-label="Stop">{Icon.stop}</button>
              : <button type="submit" className="send" disabled={!input.trim() || status !== 'on'} aria-label="Send">{Icon.send}</button>}
          </form>
          <p className="composer-note">Answers quote only figures this project’s code produced. Check anything important on the report pages.</p>
        </section>
        <details className="panel ask-side" open={sideOpen}>
          <summary>Past conversations and notes</summary>
          <div className="ask-side-body">
          <h2>Past conversations</h2>
          {store.conversations.length === 0 ? <p className="note">None yet.</p> : (
            <ul className="conv-list">
              {store.conversations.map((c) => (
                <li key={c.id}>
                  <button type="button" className="conv" aria-current={c.id === current ? 'true' : undefined} onClick={() => { setCurrent(c.id); setFailed(null); }} disabled={!!busy}>{curly(c.title)}</button>
                  <button type="button" className="conv-x" aria-label={`Delete “${c.title}”`} disabled={!!busy}
                    onClick={() => { setStore((s) => ({ ...s, conversations: s.conversations.filter((x) => x.id !== c.id) })); if (c.id === current) setCurrent(null); }}>Delete</button>
                </li>
              ))}
            </ul>
          )}
          <h2>Remember</h2>
          <p className="note">Preferences kept across visits, such as who you report to. Not data. Stored only in this browser.</p>
          <form className="note-form" onSubmit={addNote}>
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
          </div>
        </details>
      </div>
    </>
  );
}
