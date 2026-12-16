import React, { useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { revealOnScroll, transition } from './motion.js';
import Overview from './pages/Overview.jsx';
import WhatWentWrong from './pages/WhatWentWrong.jsx';
import TheFix from './pages/TheFix.jsx';
import TheCode from './pages/TheCode.jsx';
import Report from './pages/Report.jsx';
import TheData from './pages/TheData.jsx';
import Ask from './pages/Ask.jsx';
import { Skeleton, Tip } from './ui.jsx';

const PAGES = [
  { id: 'report', label: 'Report', Page: Report },
  { id: 'overview', label: 'The story', Page: Overview },
  { id: 'wrong', label: 'What went wrong', Page: WhatWentWrong },
  { id: 'fix', label: 'The fix', Page: TheFix },
  { id: 'data', label: 'The data', Page: TheData },
  { id: 'code', label: 'The code', Page: TheCode },
  { id: 'ask', label: 'Ask', Page: Ask },
];

const pageFromHash = () => {
  // The part after ? holds a page's own filters (the report keeps its filters there).
  const id = window.location.hash.replace('#', '').split('?')[0];
  return PAGES.some((p) => p.id === id) ? id : 'report';
};

export default function App() {
  const [page, setPage] = useState(pageFromHash);
  const [site, setSite] = useState(null);
  const [error, setError] = useState('');
  const navRef = useRef(null);

  useEffect(() => {
    // Every figure on the site comes from this one file, written by export_site.py.
    fetch('/data/site.json')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`site.json returned ${r.status}`))))
      .then(setSite)
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    let last = pageFromHash();
    const onHash = () => {
      if (pageFromHash() === last) return;
      last = pageFromHash();
      // Cross-fade between sections where the browser supports view transitions.
      transition(() => {
        flushSync(() => setPage(pageFromHash()));
        window.scrollTo(0, 0);
      });
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    // Keep the current tab visible in the scrolling tab bar on a phone.
    navRef.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [page]);

  // Blocks reveal as they scroll into view; re-armed for each page.
  useEffect(() => (site ? revealOnScroll(document) : undefined), [site, page]);

  const { Page, label } = PAGES.find((p) => p.id === page);
  useEffect(() => {
    document.title = `${label}: Corvale NPS, October 2026`;
  }, [label]);

  return (
    <>
      <div className="progress" aria-hidden="true" />
      <header className="topbar">
        <div className="shell">
          <a className="wordmark" href="#report" aria-label="Corvale NPS tracker, the report">
            <span className="mark" aria-hidden="true"><svg viewBox="0 0 16 16"><path d="M4 1.5h4.2L13 8l-4.8 6.5H4L8.8 8z" /></svg></span>
            Corvale NPS tracker
          </a>
          <span className="for">Prepared for RFI Global</span>
          <nav className="sections" aria-label="Sections" ref={navRef}>
            {PAGES.filter((p) => p.id !== 'ask').map((p) => (
              <a key={p.id} href={`#${p.id}`} aria-current={p.id === page ? 'page' : undefined}>
                {p.label}
              </a>
            ))}
          </nav>
          <a className="btn primary ask-cta" href="#ask" aria-current={page === 'ask' ? 'page' : undefined}>Ask the data</a>
        </div>
      </header>
      <main className="shell">
        {error && (
          <div className="flag bad" role="alert">
            <b>The figures could not be loaded</b>
            <div>{error}. Run <code>python export_site.py</code>, then reload this page.</div>
          </div>
        )}
        {!site && !error && <Skeleton />}
        {site && <Page site={site} />}
      </main>
      <Tip />
      <footer className="foot">
        <div className="shell">
          <span>Synthetic data, prepared as a take-home exercise for RFI Global. Not an RFI Global product.</span>
          <span>
            Every figure was produced by the project’s Python code{site ? ` on ${site.generated.slice(0, 10)}` : ''}; this site only displays them.
          </span>
        </div>
      </footer>
    </>
  );
}
