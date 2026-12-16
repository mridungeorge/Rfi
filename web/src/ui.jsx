import React from 'react';

// Formatting only. Every value comes from site.json; nothing here works a figure out.
export const fmt = (v) => (typeof v === 'number' ? (Number.isInteger(v) ? v.toLocaleString('en-AU') : v.toFixed(1)) : v ?? 'n/a');
// One decimal place, as in the workbook (JSON drops the .0 from whole numbers). Text such as * or n/a passes through.
export const dec1 = (v) => (typeof v === 'number' ? (v < 0 ? `\u2212${Math.abs(v).toFixed(1)}` : v.toFixed(1)) : v ?? 'n/a');
// A real minus sign, so negative figures read as numbers rather than hyphenated text.
export const signed = (v) => (typeof v === 'number' ? (v > 0 ? `+${v.toFixed(1)}` : v < 0 ? `−${Math.abs(v).toFixed(1)}` : '0.0') : v ?? 'n/a');

// Typographic quotes for plain strings exported from Python (display only).
export const curly = (s) => (typeof s === 'string' ? s.replace(/"([^"]*)"/g, '\u201C$1\u201D').replace(/'/g, '\u2019') : s);

export const STATUS_WORD = { FAIL: 'Failed', WARN: 'Warning', PASS: 'Passed' };

export function PageHead({ title, children }) {
  return (
    <header className="page-head">
      <h1>{title}</h1>
      {children && <p className="lede">{children}</p>}
    </header>
  );
}

export function Flag({ tone = 'info', title, children }) {
  return (
    <div className={`flag ${tone}`} role={tone === 'bad' ? 'alert' : undefined}>
      {title && <b>{title}</b>}
      <div>{children}</div>
    </div>
  );
}

// What a table cell says when pointed at: the row's name, the column and the value, as plain text.
const plain = (v) => (v === null || v === undefined ? 'n/a' : typeof v === 'number' ? (Number.isInteger(v) ? v.toLocaleString('en-AU') : (v < 0 ? `\u2212${Math.abs(v).toFixed(1)}` : v.toFixed(1))) : String(v));
function tipFor(columns, r, ci) {
  const name = r[columns[0].key] == null ? 'n/a' : String(r[columns[0].key]);
  if (ci === 0) return columns.length > 1 ? `${name}\n${columns.slice(1, 5).map((c) => `${c.label}: ${plain(r[c.key])}`).join('\n')}` : undefined;
  return `${name}\n${columns[ci].label}: ${plain(r[columns[ci].key])}`;
}

/** The one tooltip: follows the pointer over anything with data-tip, and sits by a focused element for keyboard users. */
export function Tip() {
  const [tip, setTip] = React.useState(null);
  React.useEffect(() => {
    let cur = null; let pos = [0, 0];
    const at = (el, x, y) => { cur = el; pos = [x, y]; const text = el?.getAttribute('data-tip'); setTip(text ? { text, x, y } : null); };
    // A chart rewrites its data-tip as the pointer crosses periods; show the new text as soon as it lands.
    const mo = new MutationObserver((ms) => { if (ms.some((m) => m.target === cur)) at(cur, ...pos); });
    mo.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['data-tip'] });
    const move = (e) => at(e.target.closest?.('[data-tip], .chart svg'), e.clientX, e.clientY);
    const focus = (e) => { const el = e.target.closest?.('[data-tip]'); if (!el) return; const b = el.getBoundingClientRect(); at(el, b.left + b.width / 2, b.bottom); };
    const hide = () => setTip(null);
    document.addEventListener('pointermove', move, { passive: true });
    document.addEventListener('pointerdown', move, { passive: true });
    document.addEventListener('focusin', focus);
    document.addEventListener('focusout', hide);
    window.addEventListener('scroll', hide, { passive: true });
    document.documentElement.addEventListener('pointerleave', hide);
    return () => {
      document.removeEventListener('pointermove', move); document.removeEventListener('pointerdown', move);
      document.removeEventListener('focusin', focus); document.removeEventListener('focusout', hide);
      window.removeEventListener('scroll', hide); mo.disconnect(); document.documentElement.removeEventListener('pointerleave', hide);
    };
  }, []);
  if (!tip) return null;
  const left = tip.x > window.innerWidth - 260;
  const up = tip.y > window.innerHeight - 160;
  return (
    <div className="tip" role="tooltip" style={{ left: tip.x, top: tip.y, '--tx': left ? 'calc(-100% - 14px)' : '14px', '--ty': up ? 'calc(-100% - 14px)' : '18px' }}>
      {tip.text.split('\n').map((l, i) => (i === 0 ? <b key={i}>{l}</b> : <span key={i}>{l}</span>))}
    </div>
  );
}

export function Table({ label, columns, rows, rowClass, cellClass, keyOf }) {
  // tabIndex lets keyboard users scroll a wide table; the label names the scroll region.
  return (
    <div className="table-wrap" role="region" aria-label={label} tabIndex={0}>
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c.key} scope="col" className={c.left || c.text ? 'left' : ''}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={keyOf ? keyOf(r) : i} className={rowClass ? rowClass(r) : ''}>
              {columns.map((c, ci) => (
                <td key={c.key} className={[c.text ? 'text' : '', c.left ? 'left' : '', cellClass ? cellClass(r, c.key) : ''].join(' ').trim() || undefined}
                  data-tip={tipFor(columns, r, ci)}>
                  {c.render ? c.render(r[c.key], r) : fmt(r[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Check({ c }) {
  return (
    <li className="check">
      <span><span className={`status ${c.status}`}>{STATUS_WORD[c.status] ?? c.status}</span></span>
      <div>
        <b>{curly(c.name)}.</b> {curly(c.message)}
        {c.action && c.status !== 'PASS' && <div className="next">Next step: {curly(c.action)}</div>}
      </div>
    </li>
  );
}

export function Skeleton() {
  return (
    <div className="skeleton" role="status" aria-busy="true" aria-label="Loading the figures">
      <div className="s1" /><div className="s2" /><div className="s3" />
    </div>
  );
}

/* A very small Python highlighter: comments, strings and keywords only. */
const KW = /\b(def|return|for|in|if|elif|else|import|from|as|with|not|and|or|is|None|True|False|lambda|while|try|except)\b/g;
export function PyCode({ code }) {
  const html = code
    .split('\n')
    .map((line) => {
      const esc = line.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      const hash = esc.search(/(^|\s)#/);
      const body = hash >= 0 ? esc.slice(0, hash) : esc;
      const comment = hash >= 0 ? `<span class="cm">${esc.slice(hash)}</span>` : '';
      const coloured = body
        .replace(/("""[^]*?"""|"[^"]*"|'[^']*')/g, '<span class="st">$1</span>')
        .replace(KW, (m) => `<span class="kw">${m}</span>`);
      return coloured + comment;
    })
    .join('\n');
  // The code comes from our own repository files, exported at build time, and is escaped above.
  return <pre className="code" tabIndex={0} aria-label="Python code" dangerouslySetInnerHTML={{ __html: html }} />;
}
