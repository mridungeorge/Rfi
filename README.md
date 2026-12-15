# Corvale Bank Brand NPS Tracker

Builds the monthly tracker workbook straight from the supplier's SPSS file, with checks that
run first and stop the build when something is wrong.

## Run it

```bash
pip install -r requirements.txt

python clean_data.py                 # make the fixed data file, one step at a time
python build.py 2026-10              # checks, then the workbook, into output/
python build.py 2026-10 --no-fixes   # check the file exactly as delivered (shows what the checks catch)
streamlit run app.py                 # live report (any month, any uploaded file) plus the October investigation
python -m pytest -q                  # 39 tests
python export_site.py                # figures for the React site -> web/public/data/site.json (+ raw and fixed CSVs)

cd web && npm install && npm run build && npm run preview   # the explainer site, http://localhost:4173
```

The React site in `web/` is shared as a Vercel link. It does no calculation: every number comes from
`site.json`, written by `export_site.py` from the same code as the workbook and Streamlit. Run
`export_site.py` again whenever the data changes. Deploy steps are in `web/README.md`.

`build.py` works for any month in the file. Exit code 0 means built; 1 means a check failed and
no workbook was written. Other options: `--data path/to/file.sav`, `--out folder`.

## What is here

| Path | What it does |
|---|---|
| `tracker/config.py` | Decisions, not code: brand rows, approved recodes, sample target, thresholds. |
| `tracker/data.py` | Reads the `.sav`. Removes exact duplicate rows and applies approved recodes. |
| `tracker/checks.py` | 14 checks, each PASS / WARN / FAIL with a plain message and a next step. |
| `tracker/metrics.py` | Every figure in the report. The only place anything is calculated. |
| `tracker/pipeline.py` | `run(month)`: clean, check, calculate. Called by both the build and the app. |
| `tracker/workbook.py` | Writes the figures into the template layout. |
| `tracker/story.py` | The investigation as data: duplicates, bank codes, September breakdown, fix steps, code snippets, row flags. |
| `build.py`, `app.py` | The one command, and the Streamlit app. |
| `views/` | Streamlit pages: `report.py` (month slider, bank to follow, checks, charts, compare months, workbook download, upload a new `.sav`), `explain.py` (the October investigation), `common.py` (caching, theme), `ask.py` (AI chat with charts and sources), `memory.py` (saved conversations and notes), `chartkit.py` (the charts the AI may pick), `explore.py` (analyse any file). |
| `.streamlit/config.toml` | The app's theme, matching the React site. Deploy steps: `DEPLOY_STREAMLIT.md`. |
| `tracker/grounding.py`, `tracker/assistant.py` | The AI chat's guard rails: the list of facts it may quote (each with its source), strict reply parsing, a check of every number in an answer, and the NVIDIA API call. |
| `tracker/profile.py` | Any-file analysis: read `.sav`/`.csv`/`.xlsx`, find problems, apply chosen fixes with a log, report figures. |
| `export_site.py` | Writes `web/public/data/site.json` and the CSVs the React site shows. |
| `web/` | The React explainer site (Vite, hand-drawn SVG charts, scroll motion) and `web/api/chat.js`, the optional chat function. |
| `clean_data.py` | Writes the fixed data file step by step (copies out, Kestrel recoded), with a log of every row changed. |
| `output/` | October 2026 workbook, check reports, the fixed data file (.sav and .csv), `cleaning_log.csv` and `cleaning_steps.txt`. |
| `docs/` | Reply to the account manager, technical note, dashboard screenshot. |

FAIL stops the build and needs a person. WARN builds, but should be read before sending.
The code only fixes two things itself: exact duplicate rows, and codes listed in `RECODES`.
Anything else fails. A new code fails the first time it appears, and a person adds it to `RECODES`.

## Running unattended each month

1. Supplier drops the file in a shared folder. A scheduled job (cron, GitHub Actions or Azure
   Automation) watches the folder and starts when a new `.sav` lands.
2. The job takes the report month from the latest `wave_month` in the file and runs `build.py`.
3. Exit 0: workbook and check report go to a "ready for review" folder; the team is messaged with any warnings.
4. Exit 1: nothing is published; the check report goes to the team channel, which says what to do next.
5. Each run keeps its check report and a hash of the input file, so any figure can be traced.
6. Dependencies are pinned and the tests run in CI before a change reaches the scheduled job.
7. Sending to the client stays a human step: the account director releases it.

## Tools used

I used Claude (Anthropic's AI assistant) to profile the data file, write the code and tests, and
draft the two documents. I directed the approach, checked the findings against the data and ran
everything myself. The figures were verified two ways: an independent pandas calculation in the
tests, and reproducing last month's client workbook cell for cell to confirm how it had been built.

## Not done

- The workbook copies the template's layout but not extra formatting.
- No significance testing in the report itself, only as a check.
- No CI or packaging; the unattended run above is a design, not built.
