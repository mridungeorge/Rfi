Read this whole message before doing anything. The project folder is already in this directory (corvale-tracker). It is a take-home exercise for a job interview with an operations manager. All data in it is synthetic.

## Context

A bank survey supplier sends a monthly SPSS file (`data/Corvale Consumer Pulse Oct26.sav`). The October 2026 file has three problems, already found and fixed in Python:

1. **Duplicates.** 40 interviews from 14 and 15 Oct appear twice (file rows 7201 to 7240 copy earlier rows). This drags Corvale's NPS down.
2. **Kestrel renamed.** Kestrel Mutual became Kestrel Bank and arrived as `main_bank` 14 instead of 4. Code 14 is not in the data dictionary.
3. **Wrong formula.** The old hand-built report counted "don't know" (99) as a detractor. The spec says to leave it out. Every NPS ever sent was too low.

Corvale October NPS: first draft 4.8 → after removing copies 9.7 → after the Kestrel fix 9.7 → with "don't know" left out 18.8. September is 21.1 by the spec (13.3 as sent), so the change is −2.3, which is normal noise.

## What already exists (do not rewrite unless broken)

- `tracker/`: `config.py`, `data.py` (load and clean), `checks.py` (14 checks), `metrics.py` (the ONLY place NPS is calculated), `pipeline.py`, `workbook.py`, `story.py` (investigation figures: duplicates, bank codes, September breakdown, fix steps, code snippets, headline).
- `build.py` builds the Excel tracker for a month (`python build.py 2026-10`). `clean_data.py` writes the fixed .sav/.csv and `cleaning_log.csv`. `app.py` is a thin Streamlit app. `tests/` has 13 pytest tests.
- `export_site.py` writes `web/public/data/site.json` (all figures, checks for every month, fix steps, code snippets, headline) plus `corvale_raw.csv` and `corvale_cleaned.csv`. Run it first.
- `web/`: a Vite + React 18 + Recharts project, partly started. It already has `package.json`, `vite.config.js`, `index.html`, `src/main.jsx`, `src/styles.css` (full design system: cards, KPIs, callouts, tables, checks, code blocks, chat) and `src/ui.jsx` (helpers `fmt`, `signed`, `COLORS`, `Kpi`, `Callout`, `Table`, `Tip`, `Check`, `PyCode`). `src/App.jsx` and the pages do NOT exist yet.

## Rule that must not be broken

React does no calculation. Every number it shows comes from `site.json`, which is produced by the same Python code as the workbook and Streamlit. If a figure is missing, add it to `tracker/story.py` and `export_site.py`, not to JavaScript.

## Task 1: finish the React app (this is the main deliverable, shared as a Vercel link)

The audience is a non-technical operations manager. Plain English everywhere, short sentences, no jargon without a one-line explanation. Must work well on a phone.

Build `src/App.jsx` with a tab bar (hash routing, e.g. `#overview`, so links work) and these pages in `src/pages/`:

1. **Overview.** Headline "Corvale's NPS didn't fall 9 points". KPI cards: first draft 4.8 (bad), corrected 18.8 (good), change vs September −2.3 ("normal month-to-month movement"). Three short problem cards linking to the next tab. A "What to tell the client" callout.
2. **What went wrong.** One card per problem, each with a chart and the real rows:
   - interviews per month (bar chart, October in red), October interviews per day (14 and 15 in red), the 40 duplicate pairs table (Corvale rows highlighted);
   - the bank code table (code 4 at 0 in Oct and code 14 highlighted);
   - September Corvale as two 100% stacked bars (old method vs correct) with the arithmetic in plain words.
3. **The fix.** Fix steps as a bar chart of Corvale's NPS after each step, plus the steps table, plus the before/after table (`nps_compare`: Sep sent, Sep correct, Oct draft, Oct correct, change).
4. **The code.** Buttons for each entry in `code_steps`; show the plain explanation, "Python used" list, the code with `PyCode`, and "What it printed".
5. **Monthly report.** Month selector over `report`. The checks for that month go first (FAIL red, WARN amber, PASS collapsed). Then the Corvale KPIs, the Summary table and a trend line chart from `trend`. If a month is not `ok`, show the failures instead of figures. Add a toggle "Show the October file as the supplier sent it" that shows `as_sent_checks` (4 FAILs, no figures).
6. **The data.** Explorer over `corvale_raw.csv` (parse in the browser): filters for month and bank, a "problem rows only" toggle, resp_id search, 50 rows per page. Highlight duplicate copies red, code 14 amber, nps 99 grey. Column guide from `site.columns`. Download links for the raw and cleaned CSV.
7. **Ask.** Chat box that POSTs `{messages}` to `/api/chat`. Suggested question chips. If the endpoint answers 501, show "Chat is switched off on this site" and hide the input.

Create `web/api/chat.js` as a Vercel Node serverless function:
- Return 501 if `process.env.ANTHROPIC_API_KEY` is missing.
- Fetch `https://${req.headers.host}/data/site.json` and build a compact context from headline, nps_compare, fix_steps, the latest month's summary and checks, and as_sent_checks.
- Call the Anthropic Messages API (`https://api.anthropic.com/v1/messages`, header `anthropic-version: 2023-06-01`), model from `process.env.ANTHROPIC_MODEL` defaulting to `claude-sonnet-5-5`, max_tokens 600.
- System prompt: explain to a non-technical operations manager; use only the figures given; never invent or recalculate numbers; say plainly when something is not in the data.
- Guard: 405 for non-POST; reject more than 12 messages or any message over 1,000 characters.

Add `web/README.md` with how to run locally and deploy: Vercel project root `web`, framework Vite, build `npm run build`, output `dist`, optional env `ANTHROPIC_API_KEY`. Note that the chat spends the key owner's credit, so leave it unset unless needed.

## Task 2: Streamlit version with the same story

Extend `app.py` using `st.tabs`: "Report" (the existing page, unchanged), "What went wrong", "The fix", "The code", "The data". Take every figure from `tracker.story` and `tracker.pipeline` directly, never recalculate. Keep it thin.

## Verify before you say it's done

- `python export_site.py`, `python -m pytest -q` (all pass), `python build.py 2026-10` (exit 0).
- `cd web && npm install && npm run build` with no errors, then `npm run preview` and look at every tab at 390px and 1280px wide. Fix anything cut off, overlapping or wider than the screen.
- Spot-check on screen: Corvale 4.8 / 9.7 / 9.7 / 18.8, change −2.3, 40 duplicates, Kestrel base 44 in October, September as sent 13.3 vs correct 21.1.
- `streamlit run app.py` and open every tab.
- Update the root `README.md` with the new commands.

Then tell me the exact Vercel steps, and anything you could not finish.
