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

# Console paper palette, the same as web/src/tokens.css (converted from OKLCH).
INK, INK2, MUTED, RULE, MARK, MARK2 = "#17130f", "#342f2b", "#5a5450", "#dddad5", "#ccc6c0", "#9d9790"
ACCENT, COOL, OK, BAD = "#925100", "#005ca5", "#0f6a31", "#b02b27"
OK_SOFT, BAD_SOFT, ACCENT_SOFT, PAPER3 = "#dff6e2", "#ffe8e6", "#faebcf", "#f0ede7"
MONO = "Atkinson Hyperlegible Mono, ui-monospace, monospace"
SANS = "Host Grotesk, ui-sans-serif, system-ui, sans-serif"

CSS = f"""
<style>
/* Blocks settle in as a page opens or a control changes; nothing moves under reduced motion. */
@keyframes rise {{ from {{ opacity: 0; transform: translateY(10px); }} }}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > div {{
  animation: rise 480ms cubic-bezier(0.16, 1, 0.3, 1) both;
}}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > div:nth-child(2) {{ animation-delay: 40ms; }}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > div:nth-child(3) {{ animation-delay: 80ms; }}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > div:nth-child(4) {{ animation-delay: 120ms; }}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] > div:nth-child(n+5) {{ animation-delay: 160ms; }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; transition: none !important; }} }}

/* Figures read as measurements: the mono face, tabular digits. */
[data-testid="stMetricValue"], .reading-big, .trail-num {{ font-family: {MONO}; font-variant-numeric: tabular-nums slashed-zero; letter-spacing: -0.02em; }}
[data-testid="stMetric"] {{ transition: border-color 160ms ease-out; }}
[data-testid="stMetric"]:hover {{ border-color: {MARK2}; }}

.reading {{ display: grid; gap: 4px; }}
.reading-struck {{ color: {MUTED}; font-size: 1.15rem; }}
.reading-struck s {{ font-family: {MONO}; text-decoration-color: {BAD}; text-decoration-thickness: 2px; margin-left: 8px; }}
.reading-big {{ font-size: clamp(4rem, 12vw, 7rem); line-height: 0.95; color: {INK}; }}
.reading-label {{ color: {MUTED}; font-size: 0.875rem; }}
.trail-num {{ font-size: 1.6rem; text-align: right; }}
.trail-num.bad {{ color: {BAD}; }} .trail-num.ok {{ color: {OK}; }}
.say {{ background: {ACCENT_SOFT}; border: 1px solid #e6c48d; border-radius: 10px; padding: 16px 20px; font-size: 1.1rem; line-height: 1.5; }}
.muted {{ color: {MUTED}; font-size: 0.875rem; }}
</style>
"""


@alt.theme.register("console", enable=True)
def _console_theme():
    """Charts in the site's look: hairline grid, muted labels, one accent."""
    return alt.theme.ThemeConfig(config={
        "background": "transparent",
        "font": SANS,
        "view": {"stroke": None},
        "axis": {"labelColor": MUTED, "titleColor": MUTED, "gridColor": RULE, "domainColor": RULE,
                 "tickColor": RULE, "labelFont": SANS, "titleFont": SANS, "titleFontWeight": 500},
        "legend": {"labelColor": INK2, "titleColor": MUTED, "labelFont": SANS, "titleFont": SANS},
        "title": {"font": SANS, "color": INK, "fontWeight": 500},
        "bar": {"cornerRadiusEnd": 2},
    })


def setup():
    st.html(CSS)


# ---- the supplier file ----------------------------------------------------------------------
@st.cache_data(show_spinner="Reading the supplier's file")
def _read(content):
    if content is None:
        return data.load_raw(config.DATA_FILE)
    with tempfile.NamedTemporaryFile(suffix=".sav", delete=False) as f:
        f.write(content)
        path = f.name
    try:
        return data.load_raw(path)
    finally:
        Path(path).unlink(missing_ok=True)


def source():
    """The supplier file in use: the bundled October 2026 file, or one uploaded in the sidebar."""
    with st.sidebar:
        st.subheader("Supplier file")
        up = st.file_uploader("Run a newer file through the same checks", type=["sav"],
                              help="An SPSS file in the supplier's usual layout. It stays in this session only.")
    if up is not None:
        content = up.getvalue()
        try:
            raw, labels = _read(content)
            key = hashlib.sha256(content).hexdigest()[:12]
            st.sidebar.success(f"Using **{up.name}**: {len(raw):,} rows.")
            return raw, labels, up.name, key
        except Exception as e:  # a broken or non-SPSS file: say so and fall back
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
