import React, { useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { revealOnScroll, transition } from './motion.js';
import Overview from './pages/Overview.jsx';
import WhatWentWrong from './pages/WhatWentWrong.jsx';
import TheFix from './pages/TheFix.jsx';
import TheCode from './pages/TheCode.jsx';
import MonthlyReport from './pages/MonthlyReport.jsx';
import TheData from './pages/TheData.jsx';
import Ask from './pages/Ask.jsx';
import { Skeleton } from './ui.jsx';

const PAGES = [
  { id: 'overview', label: 'Overview', Page: Overview },
  { id: 'wrong', label: 'What went wrong', Page: WhatWentWrong },
  { id: 'fix', label: 'The fix', Page: TheFix },
  { id: 'code', label: 'The code', Page: TheCode },
  { id: 'report', label: 'Monthly report', Page: MonthlyReport },
  { id: 'data', label: 'The data', Page: TheData },
  { id: 'ask', label: 'Ask', Page: Ask },
];

const pageFromHash = () => {
  const id = window.location.hash.replace('#', '');
  return PAGES.some((p) => p.id === id) ? id : 'overview';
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
    const onHash = () => {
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
          <a className="wordmark" href="#overview" aria-label="Corvale NPS tracker, overview">
            Corvale NPS tracker <span>October 2026</span>
          </a>
          <nav className="sections" aria-label="Sections" ref={navRef}>
            {PAGES.map((p) => (
              <a key={p.id} href={`#${p.id}`} aria-current={p.id === page ? 'page' : undefined}>
                {p.label}
              </a>
            ))}
          </nav>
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
      <footer className="foot">
        <div className="shell">
          All data is synthetic. Every figure on this site was produced by the project’s Python code
          {site ? ` on ${site.generated.slice(0, 10)}` : ''}; the site only displays them.
        </div>
      </footer>
    </>
  );
}
