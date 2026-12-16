import React, { useEffect, useMemo, useState } from 'react';
import { Flag, PageHead, Table } from '../ui.jsx';

const PAGE = 25;
const SHOWN = ['file_row', 'problem', 'resp_id', 'wave_month', 'int_date', 'main_bank', 'nps_rec', 'sat_overall', 'weight'];

// The exported CSV has no quoted fields (only numbers, dates and the problem label), so a plain split is enough.
function parseCsv(text) {
  const [head, ...lines] = text.trim().split(/\r?\n/);
  const cols = head.split(',');
  return lines.map((line) => Object.fromEntries(line.split(',').map((v, i) => [cols[i], v])));
}

// Highlight from the problem label that export_site.py wrote; nothing is worked out here.
const rowClass = (r) =>
  r.problem.includes('copy') ? 'hl-bad' : r.problem.includes('code 14') ? 'hl-warn' : r.problem.includes("don't know") ? 'hl-grey' : '';

const cell = (key, v, bankName) =>
  key === 'main_bank' ? `${v} ${bankName[v] ?? ''}` : (key === 'nps_rec' || key === 'sat_overall') && v === '99' ? '99, don’t know' : key === 'problem' ? v.replace("don't", 'don’t') : v;

export default function TheData({ site }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const [month, setMonth] = useState(site.latest_month);
  const [bank, setBank] = useState('');
  const [problemsOnly, setProblemsOnly] = useState(false);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);

  useEffect(() => {
    fetch('/data/corvale_raw.csv')
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(`corvale_raw.csv returned ${r.status}`))))
      .then((t) => setRows(parseCsv(t)))
      .catch((e) => setError(e.message));
  }, []);

  const bankName = useMemo(() => Object.fromEntries(site.bank_codes.map((b) => [String(b.code), b.bank])), [site]);

  const filtered = useMemo(() => {
    if (!rows) return [];
    const q = search.trim();
    return rows.filter((r) =>
      (!month || r.wave_month === month) &&
      (!bank || r.main_bank === bank) &&
      (!problemsOnly || r.problem) &&
      (!q || r.resp_id.includes(q)));
  }, [rows, month, bank, problemsOnly, search]);

  useEffect(() => setPage(0), [month, bank, problemsOnly, search]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE));
  const shown = filtered.slice(page * PAGE, page * PAGE + PAGE);
  const clear = () => { setMonth(''); setBank(''); setProblemsOnly(false); setSearch(''); };

  return (
    <>
      <PageHead title="The data">
        The supplier’s file exactly as it arrived, one row per interview.
      </PageHead>
      <p className="note">Problem rows are shaded so you can find them.</p>

      <section className="panel" aria-labelledby="rows-title">
        <h2 id="rows-title" className="visually-hidden">Rows in the supplier’s file</h2>
        <div className="toolbar">
          <label className="field">
            Month
            <select value={month} onChange={(e) => setMonth(e.target.value)}>
              <option value="">All months</option>
              {[...site.months].reverse().map((m) => <option key={m.month} value={String(m.month)}>{m.label}</option>)}
            </select>
          </label>
          <label className="field">
            Bank
            <select value={bank} onChange={(e) => setBank(e.target.value)}>
              <option value="">All banks</option>
              {site.bank_codes.map((b) => <option key={b.code} value={String(b.code)}>{b.code} {b.bank}</option>)}
            </select>
          </label>
          <label className="field">
            Person ID
            <input type="search" name="resp_id" inputMode="numeric" autoComplete="off" placeholder="For example 106757"
              value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <label className="switch">
            <input type="checkbox" checked={problemsOnly} onChange={(e) => setProblemsOnly(e.target.checked)} />
            Problem rows only
          </label>
        </div>
        <ul className="key">
          <li><span className="swatch sw-bad" />Second copy of an earlier row</li>
          <li><span className="swatch sw-dk" />Kestrel under the new code 14</li>
          <li><span className="swatch sw-mark" />“Don’t know”, stored as 99</li>
        </ul>

        {error && <Flag tone="bad" title="The file could not be loaded">{error}. Reload the page to try again.</Flag>}
        {!rows && !error && <p className="note" role="status">Loading the file…</p>}
        {rows && (
          <>
            <p className="note" role="status"><span className="num">{filtered.length.toLocaleString('en-AU')}</span> rows match.</p>
            {filtered.length === 0 ? (
              <Flag tone="info" title="No rows match these filters">
                <button type="button" className="btn" onClick={clear}>Clear the filters</button>
              </Flag>
            ) : (
              <Table
                label="Supplier file rows"
                rows={shown}
                keyOf={(r) => r.file_row}
                rowClass={rowClass}
                columns={SHOWN.map((k) => ({ key: k, label: k, left: k === 'problem' || k === 'main_bank', render: (v) => cell(k, v, bankName) }))}
              />
            )}
            <div className="pager">
              <button type="button" className="btn" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous page</button>
              <span>Page <span className="num">{page + 1}</span> of <span className="num">{pages}</span></span>
              <button type="button" className="btn" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next page</button>
            </div>
          </>
        )}
      </section>

      <section className="panel" aria-labelledby="guide-title">
        <h2 id="guide-title">What each column means</h2>
        <dl className="guide">
          {site.columns.map((c) => (
            <div key={c.name}><dt><code>{c.name}</code></dt><dd>{c.meaning}</dd></div>
          ))}
        </dl>
        <p className="note">The file also has region, age band, gender and products held, which this report does not use.</p>
        <div className="chips">
          <a className="btn" href="/data/corvale_raw.csv" download>Download the file as sent</a>
          <a className="btn" href="/data/corvale_cleaned.csv" download>Download the fixed file</a>
        </div>
      </section>
    </>
  );
}
