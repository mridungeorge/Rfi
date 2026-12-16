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

/**
 * The one tooltip. Mouse: follows the pointer. Touch: opens on a tap (never on a drag or scroll), sits above the
 * thing tapped, and closes on a tap elsewhere, a second tap or a scroll. Keyboard: sits by the focused element.
 * Always kept inside the screen.
 */
export function Tip() {
  const [tip, setTip] = React.useState(null);
  const ref = React.useRef(null);
  React.useEffect(() => {
    let cur = null; let place = null; let down = null;
    const show = (el, p) => { cur = el; place = p; const text = el?.getAttribute('data-tip'); setTip(text ? { text, ...p } : null); };
    const hide = () => { cur = null; setTip(null); };
    // A chart rewrites its data-tip as the pointer crosses periods; show the new text as soon as it lands.
    const mo = new MutationObserver((ms) => { if (cur && ms.some((m) => m.target === cur)) show(cur, place); });
    mo.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['data-tip'] });
    const target = (e) => e.target.closest?.('[data-tip], .chart svg');
    const move = (e) => { if (e.pointerType === 'mouse') show(target(e), { x: e.clientX, y: e.clientY, mode: 'pointer' }); };
    const pdown = (e) => { if (e.pointerType !== 'mouse') down = { x: e.clientX, y: e.clientY, t: Date.now() }; };
    const pup = (e) => {
      if (e.pointerType === 'mouse' || !down) return;
      const tap = Math.hypot(e.clientX - down.x, e.clientY - down.y) < 10 && Date.now() - down.t < 500;
      down = null;
      if (!tap) return;
      const el = target(e);
      // In a chart the readout depends on where the finger landed, so a second tap there moves it rather than closing it.
      if (!el || (el === cur && !el.matches('.chart svg'))) return hide();
      const b = el.getBoundingClientRect();
      requestAnimationFrame(() => show(el, { x: el.matches('.chart svg') ? e.clientX : b.left + b.width / 2, top: b.top, bottom: b.bottom, mode: 'anchor' }));
    };
    const focus = (e) => { const el = e.target.closest?.('[data-tip]'); if (!el) return; const b = el.getBoundingClientRect(); show(el, { x: b.left + b.width / 2, top: b.top, bottom: b.bottom, mode: 'anchor' }); };
    document.addEventListener('pointermove', move, { passive: true });
    document.addEventListener('pointerdown', pdown, { passive: true });
    document.addEventListener('pointerup', pup, { passive: true });
    document.addEventListener('focusin', focus);
    document.addEventListener('focusout', hide);
    window.addEventListener('scroll', hide, { passive: true, capture: true });
    window.addEventListener('resize', hide);
    document.documentElement.addEventListener('pointerleave', hide);
    return () => {
      document.removeEventListener('pointermove', move); document.removeEventListener('pointerdown', pdown); document.removeEventListener('pointerup', pup);
      document.removeEventListener('focusin', focus); document.removeEventListener('focusout', hide);
      window.removeEventListener('scroll', hide, { capture: true }); window.removeEventListener('resize', hide);
      mo.disconnect(); document.documentElement.removeEventListener('pointerleave', hide);
    };
  }, []);
  // Place after measuring, so it never runs off the screen.
  React.useLayoutEffect(() => {
    const el = ref.current; if (!el || !tip) return;
    const w = el.offsetWidth; const h = el.offsetHeight; const vw = window.innerWidth; const vh = window.innerHeight; const m = 8;
    let x; let y;
    if (tip.mode === 'pointer') {
      x = tip.x + 14 + w > vw - m ? tip.x - 14 - w : tip.x + 14;
      y = tip.y + 18 + h > vh - m ? tip.y - 14 - h : tip.y + 18;
    } else {
      x = tip.x - w / 2;
      y = tip.top - 10 - h >= m ? tip.top - 10 - h : tip.bottom + 10;
    }
    el.style.left = `${Math.max(m, Math.min(x, vw - w - m))}px`;
    el.style.top = `${Math.max(m, Math.min(y, vh - h - m))}px`;
    el.style.visibility = 'visible';
  }, [tip]);
  if (!tip) return null;
  return (
    <div ref={ref} className="tip" role="tooltip" style={{ left: 0, top: 0, visibility: 'hidden' }}>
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
