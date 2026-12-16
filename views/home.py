"""Home: Corvale's NPS by month and the October correction. Figures come from the pipeline and tracker.story."""
import altair as alt
import streamlit as st

from tracker import metrics
from views import common as c
from views import explain, report


def trend(corv):
    """Corvale's monthly NPS as one line; the latest month is marked and labelled."""
    x = alt.X("label:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelOverlap=True, ticks=False))
    y = alt.Y("NPS:Q", title=None, axis=alt.Axis(tickCount=4))
    tip = [alt.Tooltip("label:N", title="Month"), alt.Tooltip("NPS:Q", format=".1f")]
    base = alt.Chart(corv).encode(x=x, y=y, tooltip=tip)
    line = base.mark_line(color=c.ACCENT, strokeWidth=2.5, interpolate="linear")
    last = alt.Chart(corv.tail(1)).encode(x=x, y=y)
    dot = last.mark_circle(size=90, color=c.ACCENT, opacity=1)
    text = last.mark_text(align="right", dx=-8, dy=20, fontSize=14, fontWeight=600, color=c.ACCENT_TEXT).encode(text=alt.Text("NPS:Q", format=".1f"))
    return (line + dot + text).properties(height=280)


def page():
    raw, labels, name, key = st.session_state["src"]
    h = c.investigation()["headline"]
    hist = report.history(raw, labels, key, True)
    corv = hist[hist["Brand"] == "Corvale Bank"].dropna(subset=["NPS"])
    if corv.empty:  # every month failed its checks: nothing to chart
        st.title("Corvale NPS")
        st.error(f"No month in {name} passes its checks, so there are no figures. The monthly report lists each failed check.")
        st.page_link(st.session_state["pages"]["report"], label="Open the monthly report", icon=":material/arrow_forward:")
        return
    pages = st.session_state["pages"]

    st.title(f"Corvale NPS, {metrics.month_label(int(corv.iloc[-1]['month']))}")
    st.html("<p class='lead'>Built from the supplier’s file. The checks run first, and a figure appears only when they pass.</p>")
    with st.container(horizontal=True, vertical_alignment="center"):
        if st.button("Open the monthly report", type="primary"):
            st.switch_page(pages["report"])
        st.page_link(pages["ask"], label="Ask the data", icon=":material/chat:")

    left, right = st.columns([3, 2], gap="small")
    with left.container(border=True, key=c.card(), height="stretch"):
        st.markdown("**Corvale Bank NPS by month**")
        st.altair_chart(trend(corv), width="stretch")
    with right.container(border=True, key=c.card(), height="stretch"):
        if key == "bundled":  # the October 2026 file: the correction story
            st.html(f"""<div class="fix-label">October 2026, corrected</div>
              <div class="fix-draft">First draft <s>{h['corvale_draft']:.1f}</s></div>
              <div class="fix-big">{h['corvale_correct']:.1f}</div>
              <div class="facts">
                <div><span>Duplicate interviews removed</span><b>{h['duplicates']}</b></div>
                <div><span>Kestrel interviews recovered</span><b>{h['kestrel_recovered']}</b></div>
                <div><span>Change on September</span><b>{explain.signed(h['corvale_change'])}</b></div>
              </div>""")
            st.page_link(pages["overview"], label="What went wrong", icon=":material/arrow_forward:")
        else:  # an uploaded file: its own latest month, with the change judged against sampling
            last = corv.iloc[-1]
            mv = (report.movement_for(raw, key, int(last["month"]), False) or {}).get("Corvale Bank")
            change = (f"{explain.signed(mv['change'])} (±{mv['margin']:.1f}, "
                      f"{'within' if mv['within_sampling'] else 'beyond'} sampling)") if mv else "n/a"
            st.html(f"""<div class="fix-label">{metrics.month_label(int(last['month']))}, from {name}</div>
              <div class="fix-big">{last['NPS']:.1f}</div>
              <div class="facts">
                <div><span>Change on the month before</span><b>{change}</b></div>
                <div><span>People who gave a score</span><b>{int(last['Base (n)'])}</b></div>
              </div>""")
            st.page_link(pages["report"], label="Open the monthly report", icon=":material/arrow_forward:")
