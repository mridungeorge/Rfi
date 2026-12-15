import React from 'react';
import { PageHead, curly, fmt, signed } from '../ui.jsx';

export default function Overview({ site }) {
  const h = site.headline;
  const steps = site.fix_steps;
  const last = steps[steps.length - 1].step;
  const movement = site.report[site.latest_month].checks.find((c) => c.name === 'Month-on-month movement');
  // What each step was about, in plain words; the counts come from site.json.
  const why = {
    1: `${fmt(h.duplicates)} interviews from 14 and 15 October were in the file twice. ${fmt(h.corvale_duplicates)} of them were Corvale customers.`,
    2: `Kestrel Bank arrived as code 14, which is not in our code list, so ${fmt(h.kestrel_new_code)} interviews were counted under no bank. Corvale does not move here.`,
    3: `The old report counted “don’t know” as unhappy. The spec says to leave it out.`,
  };

  return (
    <>
      <PageHead title="Corvale’s NPS didn’t fall 9 points">
        The first draft of the October report was wrong. Three problems in the data and in the old formula pulled
        Corvale down. Fixed, October is close to September.
      </PageHead>

      <section className="panel" aria-labelledby="reading-title">
        <h2 id="reading-title" className="visually-hidden">Corvale’s October NPS</h2>
        <div className="reading">
          <div className="reading-figure">
            <div className="struck">First draft <s>{fmt(h.corvale_draft)}</s></div>
            <div className="big">{fmt(h.corvale_correct)}</div>
            <div className="reading-label">Corvale Bank NPS, October 2026, corrected</div>
          </div>
          <dl className="record">
            <div>
              <dt>September, by the spec</dt>
              <dd className="cool">{fmt(h.corvale_sep_correct)}</dd>
            </div>
            <div>
              <dt>Change on September</dt>
              <dd>{signed(h.corvale_change)}</dd>
            </div>
            <div>
              <dt>What that means</dt>
              <dd className="ok word">Normal monthly movement</dd>
            </div>
          </dl>
        </div>
        <p className="note">
          NPS (Net Promoter Score) is the share of customers who would recommend their bank (a score of 9 or 10) minus
          the share who would not (0 to 6). It runs from −100 to +100.
        </p>
      </section>

      <section className="panel" aria-labelledby="trail-title">
        <div className="panel-head">
          <h2 id="trail-title">How {fmt(h.corvale_draft)} became {fmt(h.corvale_correct)}</h2>
          <p className="note">Each problem was fixed in turn. The figure on the right is Corvale’s October NPS after that step.</p>
        </div>
        <ol className="trail">
          {steps.map((s) => (
            <li key={s.step}>
              <span className={`pin ${s.step === last ? 'done' : ''}`} aria-hidden="true">{s.step}</span>
              <div className="what">
                <b>{s.step === 0 ? 'The file as the supplier sent it' : curly(s.what)}</b>
                <span>{s.step === 0 ? 'Worked out the old way. This is the first draft.' : why[s.step]}</span>
              </div>
              <div className={`after ${s.step === 0 ? 'bad' : s.step === last ? 'ok' : ''}`}>
                <span className="num">{fmt(s.corvale_nps)}</span>
                <small>{s.step === 0 ? 'as drafted' : 'after this step'}</small>
              </div>
            </li>
          ))}
        </ol>
        <p><a className="go" href="#wrong">See the real rows</a></p>
      </section>

      <section className="band say" aria-labelledby="say-title">
        <h2 id="say-title">What to tell the client</h2>
        <q>
          Corvale’s NPS for October is {fmt(h.corvale_correct)}, {signed(h.corvale_change)} on September. That is normal
          month-to-month movement. The first draft double-counted some interviews after a supplier upload problem; we
          caught it before anything was sent.
        </q>
        <p>
          One decision is still needed. From October, NPS leaves out “don’t know”, as the spec says. That lifts every
          figure, past months included: September was sent as {fmt(h.corvale_sep_sent)} and is {fmt(h.corvale_sep_correct)} by
          the spec. The client should get a short note explaining why.
        </p>
      </section>

      {movement && (
        <p className="note">
          Why {signed(h.corvale_change)} counts as normal: every monthly change is checked against what sampling alone could
          produce. The check reads: “{movement.message}”
        </p>
      )}
    </>
  );
}
