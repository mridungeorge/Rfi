import React from 'react';
import { Bars } from '../charts.jsx';
import { PageHead, Table, curly, dec1, signed } from '../ui.jsx';

export default function TheFix({ site }) {
  const steps = site.fix_steps;
  const last = steps[steps.length - 1].step;

  return (
    <>
      <PageHead title="The fix">
        Three changes, one at a time, and what each does to Corvale’s October score.
      </PageHead>
      <p className="note">The code fixes only two things by itself: exact copies and approved code changes. Anything else stops the build for a person to decide.</p>

      <section className="panel" aria-labelledby="steps-title">
        <h2 id="steps-title">Corvale’s October NPS after each step</h2>
        <figure className="chart">
          <Bars
            ariaLabel={`Corvale October NPS by step: ${steps.map((s) => `${s.label} ${s.corvale_nps}`).join(', ')}.`}
            rows={steps.map((s) => ({ label: curly(s.label), value: s.corvale_nps, tone: s.step === 0 ? 'hl' : s.step === last ? 'ok' : 'ink' }))}
          />
          <figcaption className="chart-caption">
            Step 2 does not move Corvale or the total market, which always counted everyone. It brings Kestrel’s customers back into Kestrel’s own row.
          </figcaption>
        </figure>
        <h3>What each step changed</h3>
        <Table
          label="Fix steps"
          rows={steps}
          keyOf={(r) => r.step}
          cellClass={(r, k) => (k === 'corvale_nps' ? (r.step === 0 ? 'bad' : r.step === last ? 'good' : '') : '')}
          columns={[
            { key: 'label', label: 'Step', left: true, render: curly },
            { key: 'what', label: 'What it does', text: true, render: curly },
            { key: 'rows', label: 'Rows in file' },
            { key: 'oct_rows', label: 'October rows' },
            { key: 'kestrel', label: 'Kestrel in October' },
            { key: 'changed', label: 'Rows changed' },
            { key: 'corvale_nps', label: 'Corvale NPS', render: dec1 },
          ]}
        />
      </section>

      <section className="panel" aria-labelledby="compare-title">
        <div className="panel-head">
          <h2 id="compare-title">Before and after, every bank</h2>
          <p className="note">
            Struck-through figures are what the old method gave: September as sent to the client, and the first October
            draft. Beside them are the figures by the spec.
          </p>
        </div>
        <Table
          label="NPS before and after the fix"
          rows={site.nps_compare}
          keyOf={(r) => r.brand}
          rowClass={(r) => (r.brand === 'Corvale Bank' ? 'hl-strong' : '')}
          cellClass={(r, k) => (k === 'oct_draft' || k === 'sep_sent' ? 'dim' : k === 'oct_correct' ? 'good' : '')}
          columns={[
            { key: 'brand', label: 'Bank', left: true, render: (v) => v },
            { key: 'sep_sent', label: 'September, sent', render: (v) => <s>{dec1(v)}</s> },
            { key: 'sep_correct', label: 'September, by the spec', render: dec1 },
            { key: 'oct_draft', label: 'October, first draft', render: (v) => (v === null ? 'missing' : <s>{dec1(v)}</s>) },
            { key: 'oct_correct', label: 'October, corrected', render: dec1 },
            { key: 'change', label: 'Change', render: (v) => signed(v) },
          ]}
        />
        <p className="note">Kestrel had no October draft figure because its customers were under the unknown code 14.</p>
      </section>
    </>
  );
}
