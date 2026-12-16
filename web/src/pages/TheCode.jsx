import React, { useState } from 'react';
import { PageHead, PyCode, curly } from '../ui.jsx';

export default function TheCode({ site }) {
  const steps = site.code_steps;
  const [id, setId] = useState(steps[0].id);
  const step = steps.find((s) => s.id === id);

  return (
    <>
      <PageHead title="The code">
        The Python behind each step, and what it printed when it ran.
      </PageHead>
      <p className="note">Read from the project’s own files. The note above each block says what it does, so you do not need to read the code itself.</p>

      <div className="chips" role="group" aria-label="Choose a step">
        {steps.map((s) => (
          <button key={s.id} type="button" className="chip" aria-pressed={s.id === id} onClick={() => setId(s.id)}>
            {curly(s.tab)}
          </button>
        ))}
      </div>

      <section key={id} className="panel swap-in" aria-live="polite" aria-labelledby="code-title">
        <div className="panel-head">
          <h2 id="code-title">{curly(step.title)}</h2>
          <p>{curly(step.plain)}</p>
        </div>
        <div className="panel-head">
          <h3>Python used</h3>
          <ul className="methods">{step.methods.map((m) => <li key={m}><code>{m}</code></li>)}</ul>
        </div>
        <PyCode code={step.code} />
        <h3>What it printed</h3>
        <pre className="out">{step.output}</pre>
      </section>
    </>
  );
}
