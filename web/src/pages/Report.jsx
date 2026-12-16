import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Lines, Stack } from '../charts.jsx';
import { Check, Flag, dec1, fmt, signed } from '../ui.jsx';

// The monthly report as a working report: filters, headline figures, charts, a sortable table and
// the checks. Filters only choose which site.json values are shown and in what order; nothing is
// worked out here. Filter state lives in the address, so a filtered view can be shared.

const MEASURES = [
  { key: 'NPS', label: 'NPS', unit: '' },
  { key: 'Promoters %', label: 'Promoters', unit: '%' },
  { key: 'Detractors %', label: 'Detractors', unit: '%' },
  { key: 'Satisfied %', label: 'Satisfied', unit: '%' },
];
const COLS = [
  { key: 'Brand', label: 'Bank' },
  { key: 'Base (n)', label: 'Base' },
  { key: 'Promoters %', label: 'Promoters %' },
  { key: 'Passives %', label: 'Passives %' },
  { key: 'Detractors %', label: 'Detractors %' },
  { key: 'NPS', label: 'NPS' },
  { key: 'Change vs previous month', label: 'Change on last month' },
  { key: 'Satisfied %', label: 'Satisfied %' },
];
const FOCUS = 'Corvale Bank';
const isNum = (v) => typeof v === 'number';
const show = (v, unit = '') => (isNum(v) ? `${dec1(v)}${unit}` : v ?? 'n/a');

function readParams() {
  const q = new URLSearchParams(window.location.hash.split('?')[1] || '');
  return Object.fromEntries(q.entries());
}
function writeParams(p) {
  const q = new URLSearchParams(Object.entries(p).filter(([, v]) => v !== '' && v != null)).toString();
  // replaceState does not fire hashchange, so the page does not reload or jump to the top.
  window.history.replaceState(null, '', `#report${q ? `?${q}` : ''}`);
}

const ICON = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.75, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true };
const Prev = () => <svg {...ICON}><path d="m15 18-6-6 6-6" /></svg>;
const Next = () => <svg {...ICON}><path d="m9 18 6-6-6-6" /></svg>;
const Sliders = () => <svg {...ICON}><path d="M4 7h10M18 7h2M4 17h4M12 17h8" /><circle cx="16" cy="7" r="2" /><circle cx="10" cy="17" r="2" /></svg>;
const Cross = ({ size = 18 }) => <svg {...ICON} width={size} height={size}><path d="M18 6 6 18M6 6l12 12" /></svg>;

// Light dismiss where <dialog closedby="any"> is not supported yet (Safari): a press and release both outside the sheet.
const outside = (e, d) => { const b = d.getBoundingClientRect(); return e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom; };
const nativeLightDismiss = typeof HTMLDialogElement !== 'undefined' && 'closedBy' in HTMLDialogElement.prototype;

function Segmented({ label, value, options, onChange, hideLabel }) {
  return (
    <div className="filter">
      <span className={hideLabel ? 'sr-only' : 'filter-label'} id={`seg-${label}`}>{label}</span>
      <div className="seg" role="group" aria-labelledby={`seg-${label}`}>
        {options.map((o) => (
          <button key={o.value} type="button" aria-pressed={o.value === value} disabled={o.disabled} onClick={() => onChange(o.value)}>{o.label}</button>
        ))}
      </div>
    </div>
  );
}

/** Ranked bars with a zero line, so a negative NPS reads as below zero. Layout only. */
function Ranked({ rows, unit, focus }) {
  const vals = rows.filter((r) => isNum(r.v)).map((r) => r.v);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  const span = hi - lo || 1;
  const zero = (-lo / span) * 100;
  return (
    <ol className="ranked">
      {rows.map((r, i) => {
        const w = isNum(r.v) ? (Math.abs(r.v) / span) * 100 : 0;
        const left = isNum(r.v) && r.v < 0 ? zero - w : zero;
        return (
          <li key={r.name} className={r.name === focus ? 'me' : ''} data-tip={r.tip}>
            <span className="rk-name">{r.name}</span>
            <span className="rk-track">
              {lo < 0 && <span className="rk-zero" style={{ left: `${zero}%` }} />}
              <i className={isNum(r.v) && r.v < 0 ? 'neg' : ''} style={{ left: `${left}%`, width: `${w}%`, '--i': i }} />
            </span>
            <b>{show(r.v, unit)}</b>
          </li>
        );
      })}
    </ol>
  );
}

export default function Report({ site }) {
  const months = Object.keys(site.report).sort();
  const brands = site.report[site.latest_month].summary.map((r) => r.Brand);
  const init = readParams();
  const [month, setMonth] = useState(months.includes(init.month) ? init.month : site.latest_month);
  const [picked, setPicked] = useState(() => {
    const b = (init.banks || '').split('|').filter((x) => brands.includes(x));
    return b.length ? b : brands;
  });
  const [focus, setFocus] = useState(brands.includes(init.focus) ? init.focus : FOCUS);
  const [measure, setMeasure] = useState(MEASURES.some((m) => m.key === init.measure) ? init.measure : 'NPS');
  const [basis, setBasis] = useState(init.basis === 'pooled' ? 'pooled' : 'single');
  const [sort, setSort] = useState({ key: init.sort || 'NPS', dir: init.dir === 'asc' ? 'asc' : 'desc' });
  const [asSent, setAsSent] = useState(false);
  const sheet = useRef(null);
  const pressedOutside = useRef(false);

  useEffect(() => {
    writeParams({ month: month === site.latest_month ? '' : month, banks: picked.length === brands.length ? '' : picked.join('|'), focus: focus === FOCUS ? '' : focus, measure: measure === 'NPS' ? '' : measure, basis: basis === 'single' ? '' : basis, sort: sort.key === 'NPS' ? '' : sort.key, dir: sort.dir === 'desc' ? '' : sort.dir });
  }, [month, picked, focus, measure, basis, sort, site.latest_month, brands.length]);

  const r = site.report[month];
  const unit = MEASURES.find((m) => m.key === measure).unit;
  const measureLabel = MEASURES.find((m) => m.key === measure).label;
  const showingAsSent = asSent && month === site.latest_month;
  const checks = showingAsSent ? site.as_sent_checks : r.checks;
  const ok = !showingAsSent && r.ok;
  const pooledOk = measure === 'NPS';
  const useBasis = pooledOk ? basis : 'single';

  const prevKey = months[months.indexOf(month) - 1];
  const prev = prevKey ? site.report[prevKey] : null;
  const row = (rep, b) => rep?.summary?.find((x) => x.Brand === b);
  const fr = ok ? row(r, focus) : null;
  const pr = prev?.ok ? row(prev, focus) : null;

  const toggle = (b) => setPicked((cur) => (cur.includes(b) ? (cur.length > 1 ? cur.filter((x) => x !== b) : cur) : brands.filter((x) => cur.includes(x) || x === b)));

  // The line chart: single months from each month's report, or the three-month pooled trend.
  const chart = useMemo(() => {
    if (!ok) return null;
    if (useBasis === 'pooled') {
      const periods = Object.keys(r.trend[0]).filter((k) => k !== 'Brand');
      return { periods: periods.map((p) => p.replace('3m to ', '')), series: r.trend.filter((t) => picked.includes(t.Brand)).map((t) => ({ name: t.Brand, values: periods.map((p) => (isNum(t[p]) ? t[p] : null)) })) };
    }
    const upTo = months.slice(0, months.indexOf(month) + 1).filter((k) => site.report[k].ok);
    return {
      periods: upTo.map((k) => site.months.find((m) => String(m.month) === k)?.label ?? k),
      series: picked.map((b) => ({ name: b, values: upTo.map((k) => { const v = row(site.report[k], b)?.[measure]; return isNum(v) ? v : null; }) })),
    };
  }, [ok, useBasis, r, picked, months, month, measure, site]);

  const tableRows = ok ? [...r.summary.filter((x) => picked.includes(x.Brand))].sort((a, b) => {
    const av = a[sort.key], bv = b[sort.key];
    const c = isNum(av) && isNum(bv) ? av - bv : String(av).localeCompare(String(bv));
    return sort.dir === 'asc' ? c : -c;
  }) : [];
  const ranked = ok ? [...r.summary.filter((x) => picked.includes(x.Brand))].sort((a, b) => (isNum(b[measure]) ? b[measure] : -1e9) - (isNum(a[measure]) ? a[measure] : -1e9)).map((x) => ({ name: x.Brand, v: x[measure], tip: `${x.Brand}\n${MEASURES.find((m) => m.key === measure).label}, ${r.label}: ${show(x[measure], unit)}\nBase: ${fmt(x['Base (n)'])} people` })) : [];
  // Each month's changes on the month before, with their sampling margins (worked out in Python). A change is
  // coloured only when it is larger than its margin; otherwise it stays neutral.
  const monthMoves = showingAsSent ? null : site.movement_by_month?.[month];
  const moves = monthMoves ? Object.fromEntries(monthMoves.map((m) => [m.brand, m])) : null;
  const changeClass = (brand, v) => {
    const m = moves?.[brand];
    return !isNum(v) || !m || m.within_sampling ? 'chg-neutral' : v < 0 ? 'neg' : 'pos';
  };
  const bigNormal = moves ? tableRows.map((x) => moves[x.Brand]).filter((m) => m && m.within_sampling && Math.abs(m.change) > 5) : [];
  const warns = checks.filter((c) => c.status !== 'PASS');
  const passes = checks.filter((c) => c.status === 'PASS');

  const download = () => {
    const esc = (v) => (/[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
    const csv = [COLS.map((c) => c.label), ...tableRows.map((x) => COLS.map((c) => x[c.key]))].map((l) => l.map(esc).join(',')).join('\n');
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([csv], { type: 'text/csv' })), download: `nps-summary-${month}.csv` });
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const sortBy = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }));
  const mi = months.indexOf(month);
  const allBanks = picked.length === brands.length;
  // Every filter that differs from the default, each removable in one tap.
  const inUse = [
    !allBanks && { key: 'banks', label: `${picked.length} of ${brands.length} banks`, clear: () => setPicked(brands) },
    focus !== FOCUS && { key: 'focus', label: `Following ${focus}`, clear: () => setFocus(FOCUS) },
    useBasis === 'pooled' && { key: 'basis', label: 'Three months pooled', clear: () => setBasis('single') },
    showingAsSent && { key: 'sent', label: 'File as sent', clear: () => setAsSent(false) },
  ].filter(Boolean);
  const pickFocus = (b) => { setFocus(b); if (!picked.includes(b)) setPicked(brands.filter((x) => picked.includes(x) || x === b)); };
  const reset = () => { setMonth(site.latest_month); setPicked(brands); setFocus(FOCUS); setMeasure('NPS'); setBasis('single'); setSort({ key: 'NPS', dir: 'desc' }); setAsSent(false); };

  return (
    <div className="report">
      <header className="report-head">
        <div>
          <h1>NPS report, {r.label}</h1>
          <p>Five banks and the total market. Weighted. Checks run before any figure is shown.</p>
        </div>
        <div className="report-head-meta">
          <span className={`pill ${warns.some((c) => c.status === 'FAIL') ? 'bad' : 'ok'}`}>{passes.length} checks passed{warns.length ? `, ${warns.length} to read` : ''}</span>
        </div>
      </header>

      <section className="ctl" aria-label="Report filters">
        <div className="ctl-bar">
          <div className="stepper" role="group" aria-label="Report month">
            <button type="button" className="step" disabled={mi === 0} onClick={() => setMonth(months[mi - 1])}
              aria-label={mi > 0 ? `Previous month, ${site.report[months[mi - 1]].label}` : 'Previous month'}><Prev /></button>
            <label className="step-month">
              <span className="sr-only">Month</span>
              <select value={month} onChange={(e) => setMonth(e.target.value)}>
                {[...months].reverse().map((m) => <option key={m} value={m}>{site.report[m].label}</option>)}
              </select>
            </label>
            <button type="button" className="step" disabled={mi === months.length - 1} onClick={() => setMonth(months[mi + 1])}
              aria-label={mi < months.length - 1 ? `Next month, ${site.report[months[mi + 1]].label}` : 'Next month'}><Next /></button>
          </div>
          <div className="ctl-measure">
            <Segmented label="Measure" hideLabel value={measure} onChange={setMeasure} options={MEASURES.map((m) => ({ value: m.key, label: m.label }))} />
          </div>
          <button type="button" className="ctl-more" aria-haspopup="dialog" onClick={() => sheet.current.showModal()}>
            <Sliders /><span>Filters</span>{inUse.length > 0 && <span className="count" aria-label={`, ${inUse.length} in use`}>{inUse.length}</span>}
          </button>
        </div>
        {inUse.length > 0 && (
          <ul className="ctl-active" aria-label="Filters in use">
            {inUse.map((c) => (
              <li key={c.key}><button type="button" className="active-chip" onClick={c.clear} aria-label={`Remove filter: ${c.label}`}>{c.label}<Cross size={14} /></button></li>
            ))}
            {inUse.length > 1 && <li><button type="button" className="clear-all" onClick={reset}>Clear all</button></li>}
          </ul>
        )}
      </section>

      <dialog ref={sheet} className="sheet" closedby="any" aria-labelledby="sheet-h"
        onPointerDown={(e) => { pressedOutside.current = !nativeLightDismiss && outside(e, sheet.current); }}
        onPointerUp={(e) => { if (pressedOutside.current && outside(e, sheet.current)) sheet.current.close(); }}>
        <div className="sheet-head">
          <h2 id="sheet-h">Filters</h2>
          <button type="button" className="sheet-x" aria-label="Close filters" onClick={() => sheet.current.close()}><Cross /></button>
        </div>
        <div className="sheet-body">
          <div className="filter">
            <span className="filter-label" id="focus-label">Bank to follow</span>
            <p className="sheet-note">Its figures lead the report and its line is blue.</p>
            <div className="chips" role="group" aria-labelledby="focus-label">
              {brands.map((b) => <button key={b} type="button" className="chip" aria-pressed={focus === b} onClick={() => pickFocus(b)}>{b}</button>)}
            </div>
          </div>
          <div className="filter">
            <div className="sheet-row">
              <span className="filter-label" id="banks-label">Banks shown</span>
              <button type="button" className="clear-all" disabled={allBanks} onClick={() => setPicked(brands)}>Show all</button>
            </div>
            <div className="chips" role="group" aria-labelledby="banks-label">
              {brands.map((b) => <button key={b} type="button" className="chip" aria-pressed={picked.includes(b)} onClick={() => toggle(b)}>{b}</button>)}
            </div>
          </div>
          <Segmented label="Trend basis" value={useBasis} onChange={setBasis} options={[{ value: 'single', label: 'Single month' }, { value: 'pooled', label: 'Three months', disabled: !pooledOk }]} />
          {!pooledOk && <p className="sheet-note">Three months pooled is available for NPS only.</p>}
          {month === site.latest_month && (
            <label className="switch"><input type="checkbox" checked={asSent} onChange={(e) => setAsSent(e.target.checked)} />Show the file as the supplier sent it</label>
          )}
        </div>
        <div className="sheet-foot">
          <button type="button" className="btn ghost" onClick={reset}>Reset</button>
          <button type="button" className="btn primary" onClick={() => sheet.current.close()}>
            {showingAsSent ? 'Show the file as sent' : `Show ${picked.length === brands.length ? 'all banks' : `${picked.length} banks`}`}
          </button>
        </div>
      </dialog>

      {showingAsSent && (
        <Flag tone="bad" title="The file as sent fails its checks">
          With no fixes applied the checks stop the build, so no figures are produced. This is how the problems were caught.
        </Flag>
      )}

      {ok && fr && (
        <dl className="kpis swap-in" key={`k-${month}-${focus}`} aria-label={`${focus}, ${r.label}`}>
          <div className="kpi lead" tabIndex={0} data-tip={`NPS, ${focus}\n${r.label}: ${show(fr['NPS'])}${pr ? `\n${prev.label}: ${show(pr['NPS'])}` : ''}\nPromoters % minus detractors %`}><dt>{focus} NPS</dt><dd>{show(fr.NPS)}</dd><small>{isNum(fr['Change vs previous month']) ? `${signed(fr['Change vs previous month'])} on ${prev?.label ?? 'last month'}` : 'No earlier month'}</small></div>
          <div className="kpi" tabIndex={0} data-tip={`Promoters, ${focus}\n${r.label}: ${show(fr['Promoters %'], '%')}${pr ? `\n${prev.label}: ${show(pr['Promoters %'], '%')}` : ''}\nScored 9 or 10`}><dt>Promoters</dt><dd>{show(fr['Promoters %'], '%')}</dd><small>{pr ? `${prev.label}: ${show(pr['Promoters %'], '%')}` : 'Scored 9 or 10'}</small></div>
          <div className="kpi" tabIndex={0} data-tip={`Passives, ${focus}\n${r.label}: ${show(fr['Passives %'], '%')}${pr ? `\n${prev.label}: ${show(pr['Passives %'], '%')}` : ''}\nScored 7 or 8`}><dt>Passives</dt><dd>{show(fr['Passives %'], '%')}</dd><small>{pr ? `${prev.label}: ${show(pr['Passives %'], '%')}` : 'Scored 7 or 8'}</small></div>
          <div className="kpi" tabIndex={0} data-tip={`Detractors, ${focus}\n${r.label}: ${show(fr['Detractors %'], '%')}${pr ? `\n${prev.label}: ${show(pr['Detractors %'], '%')}` : ''}\nScored 0 to 6`}><dt>Detractors</dt><dd>{show(fr['Detractors %'], '%')}</dd><small>{pr ? `${prev.label}: ${show(pr['Detractors %'], '%')}` : 'Scored 0 to 6'}</small></div>
          <div className="kpi" tabIndex={0} data-tip={`Satisfied, ${focus}\n${r.label}: ${show(fr['Satisfied %'], '%')}${pr ? `\n${prev.label}: ${show(pr['Satisfied %'], '%')}` : ''}\nScored 4 or 5 out of 5`}><dt>Satisfied</dt><dd>{show(fr['Satisfied %'], '%')}</dd><small>{pr ? `${prev.label}: ${show(pr['Satisfied %'], '%')}` : 'Scored 4 or 5 out of 5'}</small></div>
          <div className="kpi" tabIndex={0} data-tip={`Base, ${focus}\n${r.label}: ${fmt(fr['Base (n)'])} people${pr ? `\n${prev.label}: ${fmt(pr['Base (n)'])} people` : ''}\nPeople who gave a 0 to 10 score`}><dt>Base</dt><dd>{fmt(fr['Base (n)'])}</dd><small>{pr ? `${prev.label}: ${fmt(pr['Base (n)'])}` : 'People who gave a score'}</small></div>
        </dl>
      )}

      {ok && (
        <div className="report-grid">
          <section className="panel span-2" aria-labelledby="trend-h">
            <div className="panel-head">
              <h2 id="trend-h">{measureLabel} by month{useBasis === 'pooled' ? ', three months pooled' : ''}</h2>
              <p className="note">{useBasis === 'pooled' ? 'Each point pools three months of interviews, so the line moves less than single months do.' : `Single months, on bases of ${site.bank_base_range[0]} to ${site.bank_base_range[1]} people per bank, so large moves from one month to the next can be sampling alone.`} {focus} is in blue.</p>
            </div>
            <figure className="chart-wrap" key={`t-${month}-${measure}-${useBasis}-${picked.join()}`}>
              <Lines periods={chart.periods} series={chart.series} lead={picked.includes(focus) ? focus : null} height={300}
                ariaLabel={`${measureLabel} by month for ${picked.join(', ')}, up to ${r.label}. ${focus} highlighted.`} />
              <ul className="key"><li><span className="swatch sw-lead" />{focus}</li><li><span className="swatch sw-line" />Other banks shown</li></ul>
            </figure>
          </section>

          <section className="panel" aria-labelledby="rank-h">
            <div className="panel-head">
              <h2 id="rank-h">{measureLabel}, {r.label}</h2>
              <p className="note">Highest first.</p>
            </div>
            <Ranked rows={ranked} unit={unit} focus={focus} key={`r-${month}-${measure}`} />
            <div className="panel-head sub-head">
              <h3>People asked, {r.label}</h3>
              <p className="note">Smaller bases move more from month to month.</p>
            </div>
            <ol className="bases">
              {r.summary.filter((x) => picked.includes(x.Brand) && x.Brand !== 'Total market').map((x) => (
                <li key={x.Brand} className={x.Brand === focus ? 'me' : ''} data-tip={`${x.Brand}\n${fmt(x['Base (n)'])} people gave a 0 to 10 score in ${r.label}${isNum(x['Base (n)']) && x['Base (n)'] < 50 ? '\nA small base: expect bigger swings' : ''}`}><span>{x.Brand}</span><b>{fmt(x['Base (n)'])}</b></li>
              ))}
            </ol>
          </section>

          <section className="panel span-3" aria-labelledby="mix-h">
            <div className="panel-head">
              <h2 id="mix-h">Promoters, passives and detractors, {r.label}</h2>
              <p className="note">Share of people who gave a 0 to 10 score. NPS is the green share minus the red share.</p>
            </div>
            <figure className="chart-wrap" key={`m-${month}-${picked.join()}`}>
              <Stack ariaLabel={`Promoters, passives and detractors by bank, ${r.label}`}
                rows={r.summary.filter((x) => picked.includes(x.Brand) && isNum(x['Promoters %'])).map((x) => ({ label: x.Brand, parts: [
                  { key: 'Promoters', value: x['Promoters %'], cls: 'seg-ok' },
                  { key: 'Passives', value: x['Passives %'], cls: 'seg-mid', dark: true },
                  { key: 'Detractors', value: x['Detractors %'], cls: 'seg-bad' },
                ] }))} />
              <ul className="key"><li><span className="swatch sw-ok" />Promoters, 9 or 10</li><li><span className="swatch sw-mark" />Passives, 7 or 8</li><li><span className="swatch sw-bad" />Detractors, 0 to 6</li></ul>
            </figure>
          </section>


          <section className="panel span-3" aria-labelledby="table-h">
            <div className="panel-head row">
              <div>
                <h2 id="table-h">Summary table, {r.label}</h2>
                <p className="note">Select a column heading to sort. * means a base under {site.min_base} people, not shown. n/a means no earlier month.</p>
              </div>
              <button type="button" className="btn" onClick={download}>Download CSV</button>
            </div>
            <div className="table-wrap" role="region" aria-label={`Summary table, ${r.label}`} tabIndex={0}>
              <table className="sortable">
                <thead>
                  <tr>
                    {COLS.map((c) => (
                      <th key={c.key} scope="col" className={c.key === 'Brand' ? 'left' : ''} aria-sort={sort.key === c.key ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
                        <button type="button" onClick={() => sortBy(c.key)}>{c.label}<span className="sort-mark" aria-hidden="true">{sort.key === c.key ? (sort.dir === 'asc' ? '▲' : '▼') : ''}</span></button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {tableRows.map((x) => (
                    <tr key={x.Brand} className={`${x.Brand === focus ? 'hl-focus' : ''} ${x.Brand === 'Total market' ? 'hl-grey' : ''}`}>
                      {COLS.map((c) => (
                        <td key={c.key} data-tip={c.key === 'Brand' ? `${x.Brand}, ${r.label}\nNPS: ${show(x.NPS)}\nPromoters: ${show(x['Promoters %'], '%')}\nDetractors: ${show(x['Detractors %'], '%')}\nBase: ${fmt(x['Base (n)'])} people` : `${x.Brand}, ${r.label}\n${c.label}: ${c.key === 'Base (n)' ? fmt(x[c.key]) : c.key === 'Change vs previous month' ? (isNum(x[c.key]) ? signed(x[c.key]) : x[c.key]) : show(x[c.key])}`} className={c.key === 'Brand' ? 'left' : c.key === 'Change vs previous month' ? changeClass(x.Brand, x[c.key]) : ''}>
                          {c.key === 'Brand' ? x.Brand : c.key === 'Base (n)' ? fmt(x[c.key]) : c.key === 'Change vs previous month' ? (isNum(x[c.key]) ? signed(x[c.key]) : x[c.key]) : show(x[c.key])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {moves ? (
              <div className="movement-notes">
                <p className="note"><span className="swatch-text chg-neutral">Grey</span>: within normal sampling variation. <span className="swatch-text neg">Red</span>: larger than sampling alone explains.</p>
                {bigNormal.map((m) => (
                  <p key={m.brand} className="note"><b>{m.brand} {signed(m.change)}</b>: within the ±{dec1(m.margin)} that sampling alone produces on bases of {fmt(m.prev_base)} and {fmt(m.base)}. Not evidence of a real {m.change < 0 ? 'fall' : 'rise'}.</p>
                ))}
              </div>
            ) : (
              <p className="note">The file has no month before this one, so there is no change to judge.</p>
            )}
          </section>

          <section className="panel span-3 checks-panel" aria-labelledby="checks-h">
            <div className="panel-head">
              <h2 id="checks-h">Checks</h2>
              <p className="note">A failed check stops the report. A warning lets it build, but read it before sending.</p>
            </div>
            <ul className="checks compact">{warns.map((c) => <Check key={c.name} c={c} />)}</ul>
            <details className="passed"><summary>{passes.length} checks passed</summary><ul className="checks compact">{passes.map((c) => <Check key={c.name} c={c} />)}</ul></details>
          </section>
        </div>
      )}

      {!ok && !showingAsSent && (
        <Flag tone="bad" title="No figures for this month">A check failed, so no figures are shown. A wrong number cannot be read off this page.</Flag>
      )}
      {showingAsSent && (
        <section className="panel" aria-labelledby="checks-sent-h">
          <h2 id="checks-sent-h">Checks on the file as sent</h2>
          <ul className="checks">{checks.map((c) => <Check key={c.name} c={c} />)}</ul>
        </section>
      )}
    </div>
  );
}
