"""Corvale NPS tracker, interactive.   streamlit run app.py

Thin on purpose. The monthly report calls the same pipeline.run_on() as build.py, and the
investigation pages read tracker.story, the same functions export_site.py uses. Nothing here
calculates a figure. Pages live in views/.
"""
import streamlit as st

from views import ask, common, explain, explore, home, memory, report

st.set_page_config(page_title="Corvale NPS tracker", page_icon=":material/monitoring:", layout="wide")
common.setup()
st.session_state["src"] = common.source()
memory.owner()

pages = {
    "home": st.Page(home.page, title="Home", icon=":material/home:", default=True),
    "report": st.Page(report.page, title="Monthly report", icon=":material/table_chart:", url_path="report"),
    "overview": st.Page(explain.overview, title="Overview", icon=":material/summarize:", url_path="overview"),
    "ask": st.Page(ask.page, title="Ask the data", icon=":material/forum:", url_path="ask"),
    "explore": st.Page(explore.page, title="Analyse any file", icon=":material/upload_file:", url_path="analyse"),
}
st.session_state["pages"] = pages
nav = st.navigation(
    {
        "Tracker": [pages["home"], pages["report"], pages["ask"], pages["explore"]],
        "October investigation": [
            pages["overview"],
            st.Page(explain.wrong, title="What went wrong", icon=":material/error:", url_path="wrong"),
            st.Page(explain.fix, title="The fix", icon=":material/build:", url_path="fix"),
            st.Page(explain.code, title="The code", icon=":material/code:", url_path="code"),
            st.Page(explain.data, title="The data", icon=":material/dataset:", url_path="data"),
        ],
    },
    position="top",
)
with st.sidebar:
    st.caption("All data is synthetic. Every figure comes from the project’s Python code; this app only displays it.")
nav.run()
