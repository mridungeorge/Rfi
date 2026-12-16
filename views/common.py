"""Shared pieces for the Streamlit pages: the supplier file, cached runs, chart theme and styling.

Nothing here calculates a figure. Every number comes from tracker.pipeline or tracker.story,
the same code that builds the workbook and exports the React site.
"""
import hashlib
import tempfile
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from tracker import checks, config, data, metrics, pipeline, story, workbook

# RFI blue, the same tokens as the React site (web/src/tokens.css): pale blue page, white surfaces, navy ink,
# electric blue marks only the figure that matters.
INK, INK2, MUTED, RULE, MARK, MARK2 = "#000d32", "#2b3558", "#5b6484", "#e1e6f3", "#c9d1e8", "#8f9ac0"
ACCENT, ACCENT_TEXT, COOL, OK, BAD = "#003ffb", "#0035d4", "#0f766e", "#0f7044", "#c8293f"
OK_SOFT, BAD_SOFT, ACCENT_SOFT, PAPER3 = "#e7f5ee", "#fdecee", "#e6ecff", "#eef2fc"  # table row highlights
NEUTRAL = "#c9d1e8"  # the middle group in a stacked bar
SUNK = "#eef2fc"
SANS = 'Raleway, -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
MONO = SANS  # figures are set in the text face with tabular digits

CSS = f"""
<style>
/* hallmark · audit and fix (with unslop) · app screens · modern-minimal · theme: RFI blue by request, matching the React site (pale blue page, white surfaces, navy ink, one electric blue) · signature: the struck first-draft figure beside the corrected one */
/* critique: the first pass dressed a work tool as a landing page (glow buttons, peach washes, sparkle icons, a drawn chat box, three equal feature cards, hover lifts); this pass keeps the chrome quiet and lets the NPS line and the correction carry the page */
:root {{
  --page: #f7f9ff; --surface: #ffffff; --sunk: {SUNK}; --ink: {INK}; --ink-2: {INK2}; --muted: {MUTED};
  --line: rgb(0 13 50 / 9%); --accent: {ACCENT}; --accent-ink: {ACCENT_TEXT}; --bad: {BAD};
  --font: {SANS};
  --r-card: 16px; --r-inner: 12px; --r-control: 10px;
  --shadow: 0 1px 2px rgb(0 0 0 / 4%);
  --ease: cubic-bezier(.16, 1, .3, 1);
}}
html, body {{ overflow-x: clip; }}
html, body, [data-testid="stApp"] {{ font-family: var(--font); -webkit-font-smoothing: antialiased; }}
[data-testid="stApp"] {{ background: var(--page); }}
[data-testid="stMainBlockContainer"] {{ max-width: 1200px; padding-top: 64px; padding-bottom: 80px; }}

h1 {{ font-weight: 800 !important; letter-spacing: -0.02em !important; font-size: clamp(2rem, 1.5rem + 1.6vw, 2.75rem) !important;
      line-height: 1.1 !important; color: var(--ink); overflow-wrap: break-word; min-width: 0; }}
h2, h3 {{ font-weight: 600 !important; color: var(--ink); }}
[data-testid="stCaptionContainer"] {{ color: var(--muted); }}

[data-testid="stHeader"] {{ background: var(--page); border-bottom: 1px solid var(--line); }}
[data-testid="stSidebar"] {{ background: var(--sunk); border-right: 1px solid var(--line); }}

/* surfaces: one card level, hairline border, a small neutral shadow */
[class*="st-key-card_"], [data-testid="stMetric"], [data-testid="stChatMessage"] {{
  background: var(--surface); border: 1px solid var(--line) !important; border-radius: var(--r-card); box-shadow: var(--shadow);
}}
[class*="st-key-card_"] {{ padding: 20px 24px; }}
[data-testid="stMetric"] {{ border-radius: var(--r-inner); padding: 16px 20px; min-height: 112px; box-sizing: border-box; }}
/* stat rows: equal tiles that share the row and wrap two to a line on a phone */
[class*="st-key-stats_"] > div {{ flex: 1 1 150px !important; min-width: 150px; max-width: none !important; width: auto !important; }}
.st-key-stats_report [data-testid="stMetric"] {{ min-height: 152px; }}  /* room for the change figure, so all five match */
/* a figure inside a card is set flat: no box inside a box */
[class*="st-key-card_"] [data-testid="stMetric"] {{ background: none; border: 0 !important; box-shadow: none; padding: 0; min-height: 0; }}
[data-testid="stMetricLabel"] {{ color: var(--muted); }}
[data-testid="stMetricValue"] {{ font-size: 1.875rem; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--ink); }}
[data-testid="stChatMessage"] {{ padding: 16px 20px; }}
[data-testid="stExpander"] details, [data-testid="stDataFrame"], [data-testid="stAlert"] > div {{ border-radius: var(--r-inner); }}
[data-testid="stDataFrame"] {{ border: 1px solid var(--line); overflow: hidden; }}

/* controls: one radius, colour-only hover, a small press */
.stButton button, .stDownloadButton button, [data-testid="stPageLink"] a {{
  border-radius: var(--r-control) !important; font-weight: 500;
  transition: background-color 150ms ease-out, border-color 150ms ease-out, color 150ms ease-out, transform 150ms var(--ease);
}}
.stButton button:active, .stDownloadButton button:active {{ transform: scale(0.98); }}
[data-testid="stBaseButton-secondary"] {{ background: var(--surface); border: 1px solid var(--line); }}
[data-testid="stBaseButton-secondary"]:hover {{ background: var(--sunk); border-color: var(--line); color: var(--ink); }}
[data-testid="stPageLink"] a {{ padding-left: 0; padding-right: 0; }}
[data-testid="stPageLink"] a:hover {{ background: none; color: var(--accent-ink); }}
/* centre the sample button on the upload box beside it */
.st-key-sample {{ margin-bottom: 14px; }}
:focus-visible {{ outline: 2px solid var(--accent-ink); outline-offset: 2px; transition: none; }}

/* one entrance: the page fades up once */
@keyframes enter {{ from {{ opacity: 0; transform: translateY(8px); }} }}
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > div {{ animation: enter 480ms var(--ease) both; }}
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > div:nth-child(n+3) {{ animation-delay: 60ms; }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; transition: none !important; }} }}

/* home */
.lead {{ color: var(--ink); font-size: 1rem; line-height: 1.6; max-width: 72ch; margin: 0; text-wrap: pretty; }}
.fix-label {{ color: var(--muted); font-size: 0.875rem; }}
.fix-draft {{ color: var(--muted); font-size: 1rem; margin-top: 12px; }}
.fix-draft s {{ text-decoration-color: var(--bad); text-decoration-thickness: 2px; font-variant-numeric: tabular-nums; margin-left: 4px; }}
.fix-big {{ font-size: 4rem; font-weight: 600; letter-spacing: -0.03em; line-height: 1; color: var(--accent-ink); font-variant-numeric: tabular-nums; margin: 4px 0 20px; }}
.facts {{ margin: 0; }}
.facts div {{ display: flex; justify-content: space-between; gap: 16px; padding: 10px 0; border-top: 1px solid var(--line); font-size: 0.9375rem; }}
.facts span {{ color: var(--ink-2); }}
.facts b {{ font-weight: 500; font-variant-numeric: tabular-nums; color: var(--ink); }}

/* overview: the reading */
.reading {{ display: grid; gap: 8px; }}
.reading-struck {{ color: var(--muted); font-size: 1.125rem; }}
.reading-struck s {{ text-decoration-color: var(--bad); text-decoration-thickness: 2px; margin-left: 8px; font-variant-numeric: tabular-nums; }}
.reading-big {{ font-size: clamp(4rem, 12vw, 7rem); font-weight: 600; letter-spacing: -0.04em; line-height: 0.95; color: var(--accent-ink); font-variant-numeric: tabular-nums; }}
.reading-label {{ color: var(--muted); font-size: 0.9375rem; }}
.ledger {{ margin: 0; }}
.ledger div {{ display: flex; align-items: baseline; justify-content: space-between; gap: 16px; padding: 12px 0; border-top: 1px solid var(--line); }}
.ledger div:first-child {{ border-top: 0; padding-top: 0; }}
.ledger div:last-child {{ padding-bottom: 0; }}
.ledger span {{ font-weight: 500; color: var(--ink); }}
.trail-num {{ font-size: 1.5rem; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; color: var(--ink); }}
.trail-num.bad {{ color: var(--bad); }} .trail-num.ok {{ color: {OK}; }}
.say {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-card); padding: 24px 28px; font-size: 1.125rem; line-height: 1.55; }}
</style>
"""


def card():
    """A unique key for a bordered container, so the stylesheet can find it: st.container(border=True, key=card())."""
    n = st.session_state["_cards"] = st.session_state.get("_cards", 0) + 1
    return f"card_{n}"


@alt.theme.register("warm", enable=True)
def _warm_theme():
    """Charts in the site's look: hairline grid, muted labels, one accent."""
    return alt.theme.ThemeConfig(config={
        "background": "transparent",
        "font": SANS,
        "view": {"stroke": None},
        "axis": {"labelColor": MUTED, "titleColor": MUTED, "gridColor": RULE, "domainColor": RULE,
                 "tickColor": RULE, "labelFont": SANS, "titleFont": SANS, "titleFontWeight": 500},
        "legend": {"labelColor": INK2, "titleColor": MUTED, "labelFont": SANS, "titleFont": SANS},
        "title": {"font": SANS, "color": INK, "fontWeight": 500},
        "bar": {"cornerRadiusEnd": 3},
        "range": {"category": [ACCENT, COOL, MARK2, INK2]},
    })


def setup():
    st.session_state["_cards"] = 0
    st.html(CSS)


# ---- the supplier file ----------------------------------------------------------------------
@st.cache_data(show_spinner="Reading the supplier's file")
def _read(content, suffix=".sav"):
    if content is None:
        return data.load_raw(config.DATA_FILE)
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(content)
        path = f.name
    try:
        return data.load_raw(path)
    finally:
        Path(path).unlink(missing_ok=True)


def _keep_upload():
    """Remember the uploaded file in the session, so it stays in use on every page until the user removes it."""
    f = st.session_state.get("supplier_file")
    st.session_state["upload"] = (f.name, f.getvalue()) if f is not None else None


def source():
    """The supplier file in use: the bundled October 2026 file, or one uploaded in the sidebar."""
    with st.sidebar:
        st.subheader("Supplier file")
        st.file_uploader("Run a newer file through the same checks", type=["sav", "csv", "xlsx"], key="supplier_file",
                         on_change=_keep_upload,
                         help="The supplier's file: SPSS, or the same columns as CSV or Excel. Every page except "
                              "the October investigation then uses it. It stays in this session only.")
    kept = st.session_state.get("upload")
    if kept:
        name, content = kept
        try:
            raw, labels = _read(content, Path(name).suffix.lower())
            key = hashlib.sha256(content).hexdigest()[:12]
            st.sidebar.success(f"Using **{name}**: {len(raw):,} rows.")
            return raw, labels, name, key
        except Exception as e:  # a broken or unreadable file: say so and fall back
            st.sidebar.error(f"That file could not be read ({e.__class__.__name__}). Showing the bundled file instead.")
    raw, labels = _read(None)
    st.sidebar.caption(f"Using the bundled file, {config.DATA_FILE.name}: {len(raw):,} rows.")
    return raw, labels, config.DATA_FILE.name, "bundled"


@st.cache_data(show_spinner="Running the checks and the report")
def run(_raw, _labels, key, month, fixes):
    """pipeline.run_on, cached per file, month and fix setting."""
    return pipeline.run_on(_raw, _labels, month, apply_fixes=fixes)


@st.cache_data(show_spinner=False)
def workbook_bytes(_result, key, month):
    with tempfile.TemporaryDirectory() as d:
        path = workbook.write(_result, Path(d) / "tracker.xlsx")
        return Path(path).read_bytes()


def check_report(result, heading=""):
    return checks.format_report(result.checks, result.month, heading)


def month_name(m):
    return metrics.month_label(int(m))


def workbook_name(month):
    return f"Corvale NPS Tracker - {pd.Timestamp(year=month // 100, month=month % 100, day=1):%b %Y}.xlsx"


# ---- the investigation (always the October 2026 file) ----------------------------------------
def story_note():
    """On the investigation pages: say they explain the bundled October 2026 file when another file is loaded."""
    _, _, name, key = st.session_state["src"]
    if key != "bundled":
        st.info(f"These pages explain the October 2026 file ({config.DATA_FILE.name}). Home, the monthly report and "
                f"Ask the data are using {name}.", icon=":material/info:")


@st.cache_data(show_spinner="Loading the investigation")
def investigation():
    raw, labels = _read(None)
    flagged = raw.assign(problem=story.row_flags(raw))
    flagged.insert(0, "file_row", range(1, len(raw) + 1))
    return dict(
        headline=story.headline(raw), months=pd.DataFrame(story.months_count(raw)),
        oct_days=pd.DataFrame(story.oct_days(raw)),
        duplicates=pd.DataFrame(story.duplicate_pairs(raw, labels)).astype({"score": str}),  # a number or "Don't know"
        bank_codes=pd.DataFrame(story.bank_codes(raw, labels)), september=pd.DataFrame(story.september_breakdown(raw)),
        sums=story.september_sums(raw), compare=pd.DataFrame(story.nps_compare(raw)),
        fix_steps=pd.DataFrame(story.fix_steps(raw)),
        movement={r["brand"]: r for r in story.movement(raw)}, corvale_oct_rows=story.corvale_oct_rows(raw), old_definition=story.old_definition(raw),
        code_steps=story.code_steps((config.OUTPUT_DIR / "cleaning_steps.txt").read_text()),
        flagged=flagged,
    )


def show_checks(result_checks, month_label):
    failed = [c for c in result_checks if c.status == checks.FAIL]
    warned = [c for c in result_checks if c.status == checks.WARN]
    passed = [c for c in result_checks if c.status == checks.PASS]
    if failed:
        st.error(f"**{len(failed)} check(s) failed.** The report for {month_label} has not been built.")
    elif warned:
        st.warning(f"**Built with {len(warned)} warning(s).** Read them before this goes to the client.")
    else:
        st.success(f"**All {len(passed)} checks passed.**")
    for c in failed:
        st.error(f"**{c.name}.** {c.message}\n\n**Next step:** {c.action}")
    for c in warned:
        st.warning(f"**{c.name}.** {c.message}\n\n**Next step:** {c.action}")
    with st.expander(f"{len(passed)} checks passed"):
        for c in passed:
            st.markdown(f"- **{c.name}.** {c.message}")
    return not failed
