"""Analyse any file: upload survey data, see what is wrong with it, choose the fixes, get a live report.

Every figure comes from tracker.profile; this page only shows them.
"""
import pandas as pd
import streamlit as st

from tracker import config, profile
from views import chartkit
from views import common as c

SEVERITY = {"high": ("red", "Needs attention"), "medium": ("orange", "Worth checking"), "low": ("gray", "Minor")}


@st.cache_data(show_spinner="Reading the file and looking for problems")
def _load(content, name):
    df, meta = profile.load(content, name)
    return df, meta, profile.find_issues(df, meta)


def current():
    """The uploaded file's state in this session, or None."""
    return st.session_state.get("file")


def _cleaned(f):
    chosen = [i for i in f["issues"] if st.session_state.get(f"fix::{i['id']}", i["default"]) and i["fix"]]
    clean, log = profile.clean(f["df"], f["meta"], f["issues"], [i["id"] for i in chosen])
    f.update(clean=clean, log=log)
    return clean, log


def page():
    st.title("Analyse any file")
    st.write("Upload survey data in the same kind of layout (one row per person). We read it, list everything "
             "that looks wrong, you choose the fixes, and the report below follows your choices.")
    with st.container(horizontal=True, vertical_alignment="bottom", gap="small", wrap=True):
        up = st.file_uploader("SPSS (.sav), CSV or Excel file", type=["sav", "csv", "xlsx"], width=480,
                              help="Up to 50 MB. The file stays in this session only and is never stored.")
        sample = st.button("Try it with the tracker’s own file", icon=":material/science:")
    if up is not None:
        content, name = up.getvalue(), up.name
    elif sample or (current() and current()["name"] == config.DATA_FILE.name):
        content, name = config.DATA_FILE.read_bytes(), config.DATA_FILE.name
    else:
        st.info("No file yet. Upload one above, or try it with the tracker’s own October 2026 file.")
        return
    try:
        df, meta, issues = _load(content, name)
    except Exception as e:  # unreadable file: say so plainly, never show a stack trace
        st.error(f"That file could not be read. {e if isinstance(e, ValueError) else 'Check it is a valid .sav, .csv or .xlsx file.'}")
        return
    if not current() or current()["name"] != name or len(current()["df"]) != len(df):
        st.session_state["file"] = {"name": name, "df": df, "meta": meta, "issues": issues}
    f = current()

    high = sum(i["severity"] == "high" for i in issues)
    with st.container(horizontal=True, gap="small", wrap=True):
        st.metric("Rows", f"{len(df):,}", border=True, width=200)
        st.metric("Columns", f"{len(df.columns):,}", border=True, width=200)
        st.metric("Problems found", f"{len(issues):,}", border=True, width=200)
        st.metric("Need attention", f"{high:,}", border=True, width=200)

    st.subheader("What we found")
    if not issues:
        st.success("Nothing looks wrong with this file.")
    for i in sorted(issues, key=lambda x: ["high", "medium", "low"].index(x["severity"])):
        colour, word = SEVERITY[i["severity"]]
        with st.container(border=True, key=c.card()):
            st.badge(word, color=colour)
            st.markdown(i["message"])
            if i["fix"]:
                st.checkbox(f"Fix: {i['fix']}", value=i["default"], key=f"fix::{i['id']}",
                            help="Off by default when a person should confirm first." if not i["default"] else None)
            else:
                st.caption("No automatic fix: a person needs to decide.")
            if i["rows"]:
                with st.expander(f"See {min(len(i['rows']), 20)} of the rows"):
                    st.dataframe(df.iloc[i["rows"]], width="stretch")

    clean, log = _cleaned(f)
    st.subheader("What the fixes changed")
    with st.container(horizontal=True, gap="small", wrap=True):
        st.metric("Rows before", f"{len(df):,}", border=True, width=200)
        st.metric("Rows after", f"{len(clean):,}", border=True, width=200)
        st.metric("Values changed", f"{sum(e['rows_changed'] for e in log):,}", border=True, width=200)
    if log:
        st.dataframe(pd.DataFrame(log).rename(columns={"fix": "Fix", "what": "What changed", "rows_changed": "Rows changed"}),
                     hide_index=True, width="stretch")
    else:
        st.caption("No fixes chosen, so the report uses the file exactly as uploaded.")

    report(clean, meta, profile.find_issues(clean, meta))

    st.subheader("Take it away")
    with st.container(horizontal=True, gap="small", wrap=True):
        st.download_button("Cleaned data (CSV)", clean.to_csv(index=False), f"{name.rsplit('.', 1)[0]}_cleaned.csv",
                           type="primary", icon=":material/download:")
        st.download_button("What we changed (CSV)", pd.DataFrame(log).to_csv(index=False), "cleaning_log.csv",
                           icon=":material/fact_check:")
        st.download_button("Problems found (CSV)", pd.DataFrame(issues).drop(columns=["rows"]).to_csv(index=False),
                           "problems_found.csv", icon=":material/report:")
        if st.button("Ask the AI about this file", icon=":material/forum:"):
            st.session_state["ask_dataset"] = "file"
            st.switch_page(st.session_state["pages"]["ask"])


def report(df, meta, issues):
    st.subheader("Report on the cleaned data")
    w = profile.weight_column(df)
    st.caption(f"Weighted by {w}." if w else "No weight column found, so every row counts once.")
    kinds = {col: profile.kind(df, meta, col) for col in df.columns}
    cats = [col for col, k in kinds.items() if k == "category"]
    scales = profile.scale_columns(df, meta)
    period, _ = profile.period_column(df)
    with st.container(border=True, key=c.card()):
        tabs = st.tabs(["Each question", "Scores as NPS", "Compare groups", "Over time", "Every column"])
        with tabs[0]:
            if not cats:
                st.info("No question with a short list of answers was found.")
            else:
                col = st.selectbox("Question", cats, format_func=lambda x: f"{x}  {meta['column_labels'].get(x, '')}".strip())
                out = chartkit.file_chart({"id": "column_shares", "column": col}, df, meta, issues)
                st.altair_chart(out[0], width="stretch")
                st.dataframe(out[1], hide_index=True, width="stretch")
        with tabs[1]:
            if not scales:
                st.info("No 0 to 10 score was found, so there is no NPS to show.")
            else:
                a, b = st.columns(2)
                col = a.selectbox("Score", scales)
                group = b.selectbox("Split by", [g for g in cats if g != col] or [None])
                n = profile.nps(df[col], df[w] if w else None)
                with st.container(horizontal=True, gap="small", wrap=True):
                    st.metric("NPS", n["nps"], border=True, width=200, help="% scoring 9 or 10 minus % scoring 0 to 6.")
                    st.metric("Promoters", f"{n['promoters']}%", border=True, width=200)
                    st.metric("Detractors", f"{n['detractors']}%", border=True, width=200)
                    st.metric("Base", f"{n['base']:,}", border=True, width=200, help="People who gave a 0 to 10 score.")
                if group:
                    out = chartkit.file_chart({"id": "nps_by_group", "column": col, "group": group}, df, meta, issues)
                    if out:
                        st.altair_chart(out[0], width="stretch")
                        st.dataframe(out[1], hide_index=True, width="stretch")
                        st.caption("Groups with a base under 30 people move a lot; read them with care.")
        with tabs[2]:
            nums = [x for x, k in kinds.items() if k == "number"] + scales
            if not (cats and nums):
                st.info("Need at least one question and one group to compare.")
            else:
                a, b = st.columns(2)
                m = a.selectbox("Measure", list(dict.fromkeys(nums)), key="cmp_m")
                g = b.selectbox("Groups", [x for x in cats if x != m] or cats, key="cmp_g")
                t = profile.group_table(df, m, g, w, meta)
                st.altair_chart(chartkit._bar(t.dropna(subset=["mean"]), "mean", "group", title=f"Average {m}"), width="stretch")
                st.dataframe(t, hide_index=True, width="stretch")
        with tabs[3]:
            if not period:
                st.info("No column saying when each interview happened (month, wave or date) was found.")
            else:
                m = st.selectbox("Measure over time", list(dict.fromkeys(scales + [x for x, k in kinds.items() if k == "number"])) or [None],
                                 key="time_m")
                if m:
                    t = profile.group_table(df, m, period, w, meta).sort_values("group")
                    y = "nps" if m in scales else "mean"
                    import altair as alt
                    st.altair_chart(alt.Chart(t).mark_line(point=True, color=c.ACCENT, interpolate="monotone").encode(
                        x=alt.X("group:N", title=period, sort=list(t["group"]), axis=alt.Axis(labelAngle=-40)),
                        y=alt.Y(f"{y}:Q", title=y.upper() if y == "nps" else "Average"),
                        tooltip=list(t.columns)).properties(height=280), width="stretch")
                    st.dataframe(t, hide_index=True, width="stretch")
        with tabs[4]:
            st.dataframe(profile.describe(df, meta), hide_index=True, width="stretch")
