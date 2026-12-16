import React, { useEffect, useRef } from 'react';
import { countUp, lightWords, tilt } from '../motion.js';
import { curly, dec1, fmt, signed } from '../ui.jsx';

const Chevron = () => (
  <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3l5 5-5 5" /></svg>
);

// The hero's small line: Corvale's single-month NPS from each month's report in site.json.
function Spark({ site }) {
  const keys = Object.keys(site.report).sort();
  const pts = keys.map((k) => site.report[k]).filter((r) => r.ok).map((r) => ({ label: r.label, v: r.summary[0].NPS }));
  const W = 360, H = 88, top = 40;
  const x = (i) => (i * W) / (pts.length - 1);
  const y = (v) => H - (v / top) * H;
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.v).toFixed(1)}`).join(' ');
  const last = pts[pts.length - 1];
  return (
    <figure className="spark">
      <svg viewBox={`0 0 ${W} ${H + 22}`} role="img" aria-label={`Corvale Bank NPS by month, ${pts[0].label} to ${last.label}, ending at ${fmt(last.v)}`}>
        <line className="grid" x1="0" x2={W} y1={H} y2={H} />
        <line className="grid" x1="0" x2={W} y1={H / 2} y2={H / 2} />
        <path className="ln" pathLength="1" d={d} />
        <circle className="dot" cx={x(pts.length - 1)} cy={y(last.v)} r="4" />
        <text x="0" y={H + 18}>{pts[0].label}</text>
        <text x={W} y={H + 18} textAnchor="end">{last.label}</text>
      </svg>
    </figure>
  );
}


export default function Overview({ site }) {
  const h = site.headline;
  const steps = site.fix_steps;
  const last = steps[steps.length - 1].step;
  const movement = site.report[site.latest_month].checks.find((c) => c.name === 'Month-on-month movement');
  const mv = site.movement.find((r) => r.brand === 'Corvale Bank');
  const od = site.old_definition;
  // Whether a move is normal is read from the data (within_sampling), never assumed.
  const normal = (r) => (r.within_sampling
    ? <>That is normal month-to-month movement, {r.share_of_margin < 0.5 ? 'well within' : 'within'} the ±{dec1(r.margin)} that sampling alone can produce{r.share_of_margin < 0.5 ? '' : ', though not by much'}.</>
    : <>That is larger than sampling alone (±{dec1(r.margin)}) explains, so it needs an explanation before it goes out.</>);
  const draft = <>The first draft double-counted some interviews after a supplier upload problem; we caught it before anything was sent.</>;
  // What each step was about, in plain words; the counts come from site.json.
  const why = {
    1: `${fmt(h.duplicates)} interviews from 14 and 15 October were in the file twice. ${fmt(h.corvale_duplicates)} of them were Corvale customers.`,
    2: `Kestrel Bank arrived as code 14, which is not in our code list, so ${fmt(h.kestrel_new_code)} rows (${fmt(h.kestrel_recovered)} interviews once copies are removed) were counted under no bank. Corvale does not move here.`,
    3: `The old report counted “don’t know” as unhappy. The spec says to leave it out.`,
  };

  const stage = useRef(null);
  const story = useRef(null);
  useEffect(() => tilt(stage.current), []);
  useEffect(() => lightWords(story.current?.querySelector('.statement')), []);
  useEffect(() => countUp(story.current), []);
  const banks = [...site.report[site.latest_month].summary].sort((a, b) => b.NPS - a.NPS);
  const top = banks[0].NPS;
  const checks = site.report[site.latest_month].checks;
  const passed = checks.filter((c) => c.status === 'PASS').length;
  const kestrel = steps.find((s) => s.step === 2)?.kestrel;

  return (
    <>
      <section className="rfi-hero" aria-labelledby="hero-title">
        <svg className="chevrons" viewBox="0 0 800 600" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
          <path className="c1" d="M260 -40h230l300 340-300 340H260l300-340z" />
          <path className="c2" d="M470 -40h170l300 340-300 340H470l300-340z" />
        </svg>
        <div className="hero-copy">
          <h1 id="hero-title">
            <span className="line"><span className="w" style={{ '--i': 0 }}>Corvale’s NPS is</span></span>
            <span className="line"><span className="w fig" style={{ '--i': 1 }}>{fmt(h.corvale_correct)},</span> <span className="w" style={{ '--i': 2 }}>not <s>{fmt(h.corvale_draft)}</s></span></span>
          </h1>
          <p className="hero-lede">Three problems in the supplier’s file made the first draft wrong. All three are fixed.</p>
          <div className="hero-actions">
            <a className="btn pill-white" href="#report">Open the October report <Chevron /></a>
            <a className="hero-link" href="#wrong">See what went wrong</a>
          </div>
        </div>
        <div className="stage" ref={stage}>
          <article className="tilt-card c-nps" data-depth="1">
            <div className="tc-head"><b>Corvale Bank NPS</b><span>October 2026</span></div>
            <div className="tc-big"><strong>{fmt(h.corvale_correct)}</strong><span className="delta">{signed(h.corvale_change)} on September</span></div>
            <div className="tc-draft">First draft <s>{fmt(h.corvale_draft)}</s> <span className="tc-pass">{passed} checks passed</span></div>
            <Spark site={site} />
          </article>
          <article className="tilt-card c-rank" data-depth="1.5">
            <div className="tc-head"><b>NPS by bank</b><span>October</span></div>
            <ol className="rank">
              {banks.map((r, i) => (
                <li key={r.Brand} className={r.Brand === 'Corvale Bank' ? 'me' : ''} data-tip={`${r.Brand}\nNPS, October 2026: ${dec1(r.NPS)}\nBase: ${fmt(r['Base (n)'])} people`}>
                  <span>{r.Brand}</span>
                  <span className="bar"><i style={{ '--v': `${Math.max(0, (r.NPS / top) * 100)}%`, '--i': i }} /></span>
                  <b>{dec1(r.NPS)}</b>
                </li>
              ))}
            </ol>
          </article>
        </div>
      </section>

      <nav className="numbered" aria-label="Inside the report">
        <h2>Inside the report</h2>
        <ol>
          <li><span className="n">01</span><a href="#wrong"><b>What went wrong</b><span>{fmt(h.duplicates)} interviews sent twice, a new bank code, and “don’t know” counted against the score</span><em>Read now</em></a></li>
          <li><span className="n">02</span><a href="#fix"><b>The fix, step by step</b><span>Corvale’s figure after each of the three fixes</span><em>Read now</em></a></li>
          <li><span className="n">03</span><a href="#report"><b>The monthly report</b><span>Every bank, every month, with the checks that run first</span><em>Open</em></a></li>
          <li><span className="n">04</span><a href="#ask"><b>Ask the data</b><span>Plain-English answers, every figure traced to its source</span><em>Ask</em></a></li>
        </ol>
      </nav>

      <section className="navy-band" ref={story} aria-labelledby="story-title">
        <h2 id="story-title" className="visually-hidden">What happened</h2>
        <p className="statement">
          The first draft said Corvale fell to <em>{fmt(h.corvale_draft)}.</em> It didn’t. The supplier sent {fmt(h.duplicates)} interviews
          twice, Kestrel arrived under a new code, and “don’t know” was counted against the score. Fixed, October
          is <em>{fmt(h.corvale_correct)},</em> close to September.
        </p>
        <dl className="count-stats">
          <div><dt>Duplicate interviews removed</dt><dd data-count={h.duplicates}>{fmt(h.duplicates)}</dd></div>
          <div><dt>Kestrel interviews counted again</dt><dd data-count={kestrel}>{fmt(kestrel)}</dd></div>
          <div><dt>Change on September{mv.within_sampling ? ', normal movement' : ''}</dt><dd data-count={h.corvale_change} data-dp="1">{signed(h.corvale_change)}</dd></div>
        </dl>
        <p className="navy-note">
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
        <p className="say-decision">One decision is still needed: which definition the client sees. Until it’s made, don’t send either.</p>
        <div className="say-scripts">
          <article className="say-script recommended" aria-labelledby="say-spec">
            <h3 id="say-spec">If the spec definition is approved <span className="say-tag">Recommended</span></h3>
            <q>
              Corvale’s NPS for October is {fmt(mv.oct_nps)}, {signed(mv.change)} on September, which is restated
              as {fmt(mv.sep_nps)} (September was sent as {fmt(od.sep_sent)}). {normal(mv)} {draft} Every past figure
              rises because “don’t know” is now left out of the score, as the report spec says.
            </q>
          </article>
          <article className="say-script" aria-labelledby="say-old">
            <h3 id="say-old">If the old definition stays</h3>
            <q>
              Corvale’s NPS for October is {fmt(od.oct_old)}, {signed(od.change)} on the {fmt(od.sep_sent)} we sent for
              September. {normal(od)} {draft}
            </q>
          </article>
        </div>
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
