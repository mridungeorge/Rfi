import React, { useState } from 'react';
import { Lines } from '../charts.jsx';
import { Check, Flag, PageHead, Table, dec1, fmt, signed } from '../ui.jsx';

function Checks({ checks }) {
  const open = checks.filter((c) => c.status !== 'PASS').sort((a, b) => (a.status === 'FAIL' ? -1 : 0) - (b.status === 'FAIL' ? -1 : 0));
  const passes = checks.filter((c) => c.status === 'PASS');
  return (
    <section className="panel" aria-labelledby="checks-title">
      <div className="panel-head">
        <h2 id="checks-title">Checks</h2>
        <p className="note">These run before any figure is produced. A failed check stops the report. A warning lets it build, but read it before sending.</p>
      </div>
      {open.length > 0 && <ul className="checks">{open.map((c) => <Check key={c.name} c={c} />)}</ul>}
      <details className="passed">
        <summary>{passes.length} checks passed</summary>
        <ul className="checks">{passes.map((c) => <Check key={c.name} c={c} />)}</ul>
      </details>
    </section>
  );
}

export default function MonthlyReport({ site }) {
  const months = Object.keys(site.report).reverse();
  const [month, setMonth] = useState(site.latest_month);
  const [asSent, setAsSent] = useState(false);
  const [lead, setLead] = useState('Corvale Bank');
  const r = site.report[month];
  const showingAsSent = asSent && month === site.latest_month;
  const checks = showingAsSent ? site.as_sent_checks : r.checks;
  const ok = !showingAsSent && r.ok;

  const corv = ok ? r.summary[0] : null;
  const periods = ok ? Object.keys(r.trend[0]).filter((k) => k !== 'Brand') : [];
  const series = ok ? r.trend.map((b) => ({ name: b.Brand, values: periods.map((p) => (typeof b[p] === 'number' ? b[p] : null)) })) : [];
  const cols = ok ? Object.keys(r.summary[0]) : [];

  return (
    <>
      <PageHead title="Monthly report">
        The report the client gets, for any month in the file. Checks come first; figures appear only when no check fails.
      </PageHead>

      <div className="toolbar">
        <label className="field">
          Report month
          <select value={month} onChange={(e) => setMonth(e.target.value)}>
            {months.map((m) => <option key={m} value={m}>{site.report[m].label}</option>)}
          </select>
        </label>
        {month === site.latest_month && (
          <label className="switch">
            <input type="checkbox" checked={asSent} onChange={(e) => setAsSent(e.target.checked)} />
            Show the October file as the supplier sent it
          </label>
        )}
      </div>

      {showingAsSent && (
        <Flag tone="bad" title="The file as sent fails its checks">
          With no fixes applied the checks stop the build, so no figures are produced. This is how the problems were caught.
        </Flag>
      )}

      <div key={`${month}-${showingAsSent}`} className="swap-in"><Checks checks={checks} /></div>

      {!ok && !showingAsSent && (
        <Flag tone="bad" title="No figures for this month">
          A check failed, so no figures are shown. A wrong number cannot be read off this page.
        </Flag>
      )}

      {ok && (
        <div key={month} className="swap-in stack">
          <section aria-labelledby="corv-title" className="page-head">
            <h2 id="corv-title">Corvale Bank, {r.label}</h2>
            <dl className="panels stats">
              <div><dt>NPS</dt><dd>{dec1(corv.NPS)}</dd></div>
              <div><dt>Change on last month</dt><dd>{signed(corv['Change vs previous month'])}</dd></div>
              <div><dt>Satisfied</dt><dd>{dec1(corv['Satisfied %'])}%</dd><small>Scored 4 or 5 out of 5</small></div>
              <div><dt>Base</dt><dd>{fmt(corv['Base (n)'])}</dd><small>People who gave a 0 to 10 score</small></div>
            </dl>
          </section>

          <section className="panel" aria-labelledby="summary-title">
            <h2 id="summary-title">Summary</h2>
            <Table
              label={`Summary, ${r.label}`}
              rows={r.summary}
              keyOf={(x) => x.Brand}
              rowClass={(x) => (x.Brand === 'Corvale Bank' ? 'hl-strong' : '')}
              columns={cols.map((k) => ({
                key: k,
                label: k === 'Change vs previous month' ? 'Change on last month' : k,
                left: k === 'Brand',
                render: k === 'Change vs previous month' ? (v) => signed(v) : k === 'Brand' ? (v) => v : k === 'Base (n)' ? undefined : dec1,
              }))}
            />
            <p className="note">
              Weighted. * means a base under {site.min_base} people, not shown. n/a means no earlier month in the file. NPS is
              promoters % minus detractors %, among those who gave a 0 to 10 score.
            </p>
          </section>

          <section className="panel" aria-labelledby="trend-title">
            <div className="panel-head">
              <h2 id="trend-title">Trend: NPS, three months pooled</h2>
              <p className="note">Each point pools three months of interviews, so the line moves less than single months do. Pick a bank to follow it.</p>
            </div>
            <div className="chips" role="group" aria-label="Bank to follow">
              {series.map((s) => (
                <button key={s.name} type="button" className="chip" aria-pressed={s.name === lead} onClick={() => setLead(s.name)}>{s.name}</button>
              ))}
            </div>
            <figure className="chart">
              <Lines periods={periods.map((p) => p.replace('3m to ', ''))} series={series} lead={lead}
                ariaLabel={`NPS trend by bank, three months pooled, up to ${r.label}. ${lead} highlighted.`} />
              <ul className="key"><li><span className="swatch sw-lead" />{lead}</li><li><span className="swatch sw-line" />Other banks</li></ul>
            </figure>
            <Table
              label="Trend table"
              rows={r.trend}
              keyOf={(x) => x.Brand}
              rowClass={(x) => (x.Brand === lead ? 'hl-strong' : '')}
              columns={[{ key: 'Brand', label: 'Bank', left: true, render: (v) => v }, ...periods.map((p) => ({ key: p, label: p.replace('3m to ', ''), render: dec1 }))]}
            />
          </section>
        </div>
      )}
    </>
  );
}
