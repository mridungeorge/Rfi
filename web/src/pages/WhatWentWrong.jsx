import React from 'react';
import { Columns, Stack } from '../charts.jsx';
import { Flag, PageHead, Table, fmt } from '../ui.jsx';

const GROUPS = [
  { key: 'Promoters', cls: 'seg-ok', sw: 'sw-ok' },
  { key: 'Passives', cls: 'seg-mid', sw: 'sw-mark', dark: true },
  { key: 'Detractors', cls: 'seg-bad', sw: 'sw-bad' },
  { key: "Don't know", cls: 'seg-dk', sw: 'sw-dk' },
];
const groupName = (g) => (g === "Don't know" ? 'Don’t know' : g);

function Problem({ n, title, id, children }) {
  return (
    <section className="panel" aria-labelledby={id}>
      <h2 id={id}>{n}. {title}</h2>
      {children}
    </section>
  );
}

export default function WhatWentWrong({ site }) {
  const h = site.headline;
  const latestMonth = Number(site.latest_month);
  const kestrel = site.report[site.latest_month].summary?.find((r) => r.Brand === 'Kestrel Mutual');
  const sums = site.september_sums;
  // Reshape only: one row per method, one part per group, values already % from site.json.
  const sept = [['Old report', 'Old way'], ['Correct', 'By the spec']].map(([method, label]) => ({
    label,
    parts: GROUPS.map((g) => ({ ...g, key: groupName(g.key), value: site.september.find((r) => r.method === method && r.group === g.key)?.pct }))
      .filter((p) => typeof p.value === 'number'),
  }));

  return (
    <>
      <PageHead title="What went wrong">
        Three separate problems, each shown with the real rows from the supplier’s file.
      </PageHead>

      <Problem n="1" id="p1" title="The same interviews were sent twice">
        <p>
          Every month has about 450 interviews. October had <span className="num">{fmt(h.oct_rows)}</span>. The supplier’s
          upload failed and they resent two days, so {fmt(h.duplicates)} interviews from 14 and 15 October appear twice.
          {' '}{fmt(h.corvale_duplicates)} of them are Corvale customers, many of them unhappy, so counting them twice pulled
          Corvale’s score down.
        </p>
        <div className="split">
          <figure className="chart">
            <figcaption><h3>Interviews per month</h3></figcaption>
            <Columns data={site.months} value={(d) => d.rows} label={(d) => d.label} tickEvery={3}
              tone={(d) => (d.month === latestMonth ? 'hl' : '')}
              ariaLabel={`Interviews per month. Every month has about 450; October 2026 has ${h.oct_rows}.`} />
            <ul className="key"><li><span className="swatch sw-bad" />October 2026</li><li><span className="swatch sw-mark" />Other months</li></ul>
          </figure>
          <figure className="chart">
            <figcaption><h3>October interviews per day</h3></figcaption>
            <Columns data={site.oct_days} value={(d) => d.rows} label={(d) => String(d.day)} tickEvery={2}
              tone={(d) => (d.resent ? 'hl' : '')}
              ariaLabel="October interviews per day. 14 and 15 October are higher because they were sent twice." />
            <ul className="key"><li><span className="swatch sw-bad" />14 and 15 October, sent twice</li><li><span className="swatch sw-mark" />Other days</li></ul>
          </figure>
        </div>
        <h3>The {fmt(h.duplicates)} copies</h3>
        <p className="note">Each copy matches an earlier row in every column. Corvale rows come first and are shaded.</p>
        <Table
          label="Duplicate interviews"
          rows={site.duplicates}
          keyOf={(r) => r.copy_row}
          rowClass={(r) => (r.bank === 'Corvale Bank' ? 'hl-bad' : '')}
          columns={[
            { key: 'resp_id', label: 'Person ID', render: (v) => v },
            { key: 'bank', label: 'Bank', left: true, render: (v) => v },
            { key: 'date', label: 'Interviewed', render: (v) => v },
            { key: 'score', label: 'Score, 0 to 10', render: (v) => (v === "Don't know" ? 'Don’t know' : v) },
            { key: 'first_row', label: 'First row', render: (v) => v },
            { key: 'copy_row', label: 'Copy row', render: (v) => v },
          ]}
        />
      </Problem>

      <Problem n="2" id="p2" title="Kestrel arrived under a new code">
        <p>
          Each bank is stored as a number. Kestrel Mutual has always been code 4. On 1 October it became Kestrel Bank, and
          the supplier gave it a new code, 14. Code 14 is not in our code list, so the old process found no Kestrel
          customers in October at all.
        </p>
        <Table
          label="Rows by bank code, file as sent"
          rows={site.bank_codes}
          keyOf={(r) => r.code}
          rowClass={(r) => (r.code === 14 ? 'hl-warn' : '')}
          cellClass={(r, k) => (r.code === 4 && k === 'oct' ? 'bad' : '')}
          columns={[
            { key: 'code', label: 'Code' },
            { key: 'bank', label: 'Bank', left: true, render: (v) => v },
            { key: 'aug', label: 'August' },
            { key: 'sep', label: 'September' },
            { key: 'oct', label: 'October' },
            { key: 'in_dictionary', label: 'In our code list', left: true, render: (v) => (v ? 'Yes' : 'No') },
          ]}
        />
        <p className="note">
          Why {fmt(site.corvale_oct_rows.all_rows)} here and {fmt(site.corvale_oct_rows.scored)} in the report: this table counts every row in
          the file as sent. Remove the {fmt(site.corvale_oct_rows.copies)} copies and the {fmt(site.corvale_oct_rows.dont_know)} people who
          answered “don’t know”, and {fmt(site.corvale_oct_rows.scored)} people gave a score. That is the report’s base.
        </p>
        <Flag tone="ok" title="Fixed">
          Code 14 now counts as Kestrel (code 4). With the copies removed, Kestrel’s October base is{' '}
          <span className="num">{kestrel ? fmt(kestrel['Base (n)']) : 'n/a'}</span> people who gave a score. A new code that
          nobody has approved still stops the build, so nothing is guessed.
        </Flag>
      </Problem>

      <Problem n="3" id="p3" title="“Don’t know” was counted as unhappy">
        <p>
          The old hand-built report treated “don’t know” (stored as 99) as a detractor. The report spec says to leave it
          out. Counting it against the score always pulls NPS down when anyone says “don’t know”. Here is Corvale in September: <span className="num">{fmt(h.sep_people)}</span> people,
          of whom <span className="num">{fmt(h.sep_dont_know)}</span> said “don’t know”.
        </p>
        <figure className="chart">
          <Stack rows={sept} ariaLabel={`September, Corvale. Old way: NPS ${sums.old.nps}. By the spec: NPS ${sums.correct.nps}.`} />
          <ul className="key">{GROUPS.map((g) => <li key={g.key}><span className={`swatch ${g.sw}`} />{groupName(g.key)}</li>)}</ul>
        </figure>
        <div className="diff" role="group" aria-label="The two sums">
          <div className="minus">
            <span className="sign" aria-hidden="true">−</span>
            <div>
              <b>Old way, what was sent</b>
              {fmt(sums.old.promoters)}% promoters minus {fmt(sums.old.counted_against)}% counted against the bank
              ({fmt(sums.old.detractors)}% detractors plus {fmt(sums.old.dont_know)}% “don’t know”)
            </div>
            <span className="num">{fmt(sums.old.nps)}</span>
          </div>
          <div className="plus">
            <span className="sign" aria-hidden="true">+</span>
            <div>
              <b>By the spec</b>
              Leave the {fmt(h.sep_dont_know)} “don’t know” people out: {fmt(sums.correct.promoters)}% promoters minus{' '}
              {fmt(sums.correct.detractors)}% detractors
            </div>
            <span className="num">{fmt(sums.correct.nps)}</span>
          </div>
        </div>
        <p className="note">Percentages are weighted and rounded to one decimal place, so a sum can look 0.1 out.</p>
      </Problem>
    </>
  );
}
