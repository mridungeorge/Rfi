import React, { useEffect, useRef, useState } from 'react';
import { Flag, PageHead } from '../ui.jsx';

const SUGGESTED = [
  'Why did the first draft say 4.8?',
  'Did Corvale really get worse in October?',
  'What happened to Kestrel?',
  'Why were past months too low?',
  'What should I tell the client?',
];
const MAX_MESSAGES = 12;
const MAX_CHARS = 1000;

export default function Ask() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('checking'); // checking | on | off | missing
  const [error, setError] = useState('');
  const logRef = useRef(null);

  useEffect(() => {
    // An empty request costs nothing: the endpoint answers 501 when it has no key, 400 when it is on.
    fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: [] }) })
      .then((r) => setStatus(r.status === 501 ? 'off' : r.status === 404 ? 'missing' : 'on'))
      .catch(() => setStatus('missing'));
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [messages, busy]);

  async function send(text) {
    const q = text.trim();
    if (!q || busy) return;
    // Turns alternate and end with the question, so an odd-length tail always starts with a question.
    const next = [...messages, { role: 'user', content: q }].slice(-(MAX_MESSAGES - 1));
    setMessages(next);
    setInput('');
    setError('');
    setBusy(true);
    try {
      const r = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: next }),
      });
      if (r.status === 501) {
        setStatus('off');
        return;
      }
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.error || `The chat service returned ${r.status}.`);
      setMessages([...next, { role: 'assistant', content: body.reply }]);
    } catch (e) {
      setMessages(messages); // take the unanswered question back out so turns still alternate
      setInput(q);
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (status === 'off' || status === 'missing') {
    return (
      <>
        <PageHead title="Ask" />
        <Flag tone="info" title="Chat is switched off on this site">
          {status === 'off'
            ? 'Every answer would be paid for by the site owner, so it has been left off. Everything it could tell you is on the other tabs.'
            : 'The chat only runs on the deployed site (it needs the /api/chat function). Everything it could tell you is on the other tabs.'}
        </Flag>
      </>
    );
  }

  return (
    <>
      <PageHead title="Ask">
        Ask a question in plain English. The answers use only the figures on this site, and say so when something is not
        in the data.
      </PageHead>
      <section className="panel" aria-label="Chat">
        <div className="chips" role="group" aria-label="Suggested questions">
          {SUGGESTED.map((s) => (
            <button key={s} type="button" className="chip" disabled={busy || status !== 'on'} onClick={() => send(s)}>{s}</button>
          ))}
        </div>
        <div className="chat-log" ref={logRef} aria-live="polite">
          {messages.length === 0 && <p className="note">No questions yet. Pick one above or type your own.</p>}
          {messages.map((m, i) => (
            <div key={i} className={`msg ${m.role === 'user' ? 'user' : 'bot'}`}>{m.content}</div>
          ))}
          {busy && <div className="msg bot" role="status">Thinking…</div>}
        </div>
        {error && <Flag tone="bad" title="That did not work">{error}</Flag>}
        <form className="chat-form" onSubmit={(e) => { e.preventDefault(); send(input); }}>
          <input type="text" name="question" autoComplete="off" aria-label="Your question" placeholder="Type a question" maxLength={MAX_CHARS}
            value={input} onChange={(e) => setInput(e.target.value)} disabled={status !== 'on'} />
          <button type="submit" className="btn primary" disabled={busy || !input.trim() || status !== 'on'}>Send</button>
        </form>
      </section>
    </>
  );
}
