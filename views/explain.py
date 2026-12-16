"""The investigation of the October 2026 file: overview, what went wrong, the fix, the code, the data.

Every figure comes from tracker.story (the same functions export_site.py uses for the React site).
"""
import altair as alt
import pandas as pd
import streamlit as st

from tracker import metrics, story
from views import common as c


def signed(v):
    """One decimal, with a real minus sign."""
    return f"{v:+.1f}".replace("-", "\u2212")


def highlight(df, test, colour):
    """Colour whole rows where test(row) is true. Display only."""
    return df.style.apply(lambda r: [f"background-color: {colour}" if test(r) else ""] * len(r), axis=1)


def bars(df, x, y, red, title=None):
    return alt.Chart(df).mark_bar(cornerRadiusEnd=2).encode(
        x=alt.X(f"{x}:N", sort=None, title=title, axis=alt.Axis(labelAngle=-40)), y=alt.Y(f"{y}:Q", title=None),
        color=alt.condition(red, alt.value(c.BAD), alt.value(c.MARK)), tooltip=[x, y]).properties(height=240)


def overview():
    s = c.investigation()
    h = s["headline"]
    st.title(f"Corvale's NPS didn't fall to {h['corvale_draft']:.1f}")
    st.write("The first draft of the October report was wrong. Three problems in the data and in the old formula "
             "pulled Corvale down. Fixed, October is close to September.")

    with st.container(border=True, key=c.card()):
        left, right = st.columns([3, 2], gap="medium")
        with left:
            st.html(f"""<div class="reading">
              <div class="reading-struck">First draft <s>{h['corvale_draft']:.1f}</s></div>
              <div class="reading-big">{h['corvale_correct']:.1f}</div>
              <div class="reading-label">Corvale Bank NPS, October 2026, corrected</div></div>""")
        with right:
            st.metric("September, by the spec", f"{h['corvale_sep_correct']:.1f}")
            st.metric("Change on September", signed(h["corvale_change"]))
            st.markdown(f":green[**Normal monthly movement**]")
        st.caption("NPS (Net Promoter Score) is the share of customers who would recommend their bank (9 or 10) "
                   "minus the share who would not (0 to 6). It runs from −100 to +100.")

    st.subheader(f"How {h['corvale_draft']:.1f} became {h['corvale_correct']:.1f}")
    steps = s["fix_steps"]
    last = steps["step"].max()
    rows = "".join(
        f'<div><span>{"The file as the supplier sent it" if r.step == 0 else r.what}</span>'
        f'<b class="trail-num {"bad" if r.step == 0 else "ok" if r.step == last else ""}">{r.corvale_nps:.1f}</b></div>'
        for r in steps.itertuples())
    with st.container(border=True, key=c.card()):
        st.html(f'<div class="ledger">{rows}</div>')

    st.subheader("What to tell the client")
    mv, od = s["movement"]["Corvale Bank"], s["old_definition"]
    # Whether a move is normal is read from the data (within_sampling), never assumed.
    normal = lambda r: (f"That is normal month-to-month movement, {'well within' if r['share_of_margin'] < 0.5 else 'within'} "
                        f"the ±{r['margin']:.1f} that sampling alone can produce{'' if r['share_of_margin'] < 0.5 else ', though not by much'}."
                        if r["within_sampling"] else
                        f"That is larger than sampling alone (±{r['margin']:.1f}) explains, so it needs an explanation before it goes out.")
    draft = ("The first draft double-counted some interviews after a supplier upload problem; we caught it before "
             "anything was sent.")
    st.markdown("**One decision is still needed: which definition the client sees. Until it’s made, don’t send either.**")
    left, right = st.columns(2)
    with left, st.container(border=True, key=c.card()):
        st.markdown("##### If the spec definition is approved (recommended)")
        st.html(f'<div class="say">“Corvale’s NPS for October is {mv["oct_nps"]:.1f}, {signed(mv["change"])} on September, '
                f'which is restated as {mv["sep_nps"]:.1f} (September was sent as {od["sep_sent"]:.1f}). {normal(mv)} {draft} '
                f'Every past figure rises because “don’t know” is now left out of the score, as the report spec says.”</div>')
    with right, st.container(border=True, key=c.card()):
        st.markdown("##### If the old definition stays")
        st.html(f'<div class="say">“Corvale’s NPS for October is {od["oct_old"]:.1f}, {signed(od["change"])} on the '
                f'{od["sep_sent"]:.1f} we sent for September. {normal(od)} {draft}”</div>')


def wrong():
    s = c.investigation()
    h = s["headline"]
    st.title("What went wrong")
    with st.container(border=True, key=c.card()):
        st.subheader("1. The same interviews were sent twice")
        st.write(f"October had {h['oct_rows']} interviews against the usual 450. {h['duplicates']} interviews from "
                 f"14 and 15 October appear twice; {h['corvale_duplicates']} of them are Corvale customers.")
        a, b = st.columns(2)
        a.altair_chart(bars(s["months"], "label", "rows", alt.datum.month == story.OCT), width="stretch")
        b.altair_chart(bars(s["oct_days"], "day", "rows", alt.datum.resent, title="Day of October"), width="stretch")
        st.dataframe(highlight(s["duplicates"], lambda r: r["bank"] == "Corvale Bank", c.BAD_SOFT),
                     hide_index=True, width="stretch")

    with st.container(border=True, key=c.card()):
        st.subheader("2. Kestrel arrived under a new code")
        st.write("Kestrel Mutual (code 4) became Kestrel Bank and arrived as code 14, which is not in the data "
                 "dictionary. The old process found no Kestrel customers in October.")
        st.dataframe(highlight(s["bank_codes"], lambda r: r["code"] == 14, c.ACCENT_SOFT), hide_index=True, width="stretch")
        cr = s["corvale_oct_rows"]
        st.caption(f"Why {cr['all_rows']} here and {cr['scored']} in the report: this table counts every row in the file as "
                   f"sent. Remove the {cr['copies']} copies and the {cr['dont_know']} people who answered “don’t know”, and "
                   f"{cr['scored']} people gave a score. That is the report’s base.")

    with st.container(border=True, key=c.card()):
        st.subheader("3. “Don’t know” was counted as unhappy")
        st.write(f"Corvale in September: {h['sep_people']} people, {h['sep_dont_know']} said “don’t know”.")
        groups = ["Promoters", "Passives", "Detractors", "Don't know"]
        st.altair_chart(alt.Chart(s["september"]).mark_bar(height=28).encode(
            y=alt.Y("method:N", title=None, sort=["Old report", "Correct"]), x=alt.X("pct:Q", title="% of people"),
            color=alt.Color("group:N", sort=groups, title=None, legend=alt.Legend(orient="top"),
                            scale=alt.Scale(domain=groups, range=[c.OK, c.NEUTRAL, c.BAD, c.ACCENT])),
            order=alt.Order("group_order:Q"), tooltip=["method", "group", "people", "pct"],
        ).transform_calculate(group_order="indexof(['Promoters','Passives','Detractors',\"Don't know\"], datum.group)")
            .properties(height=150), width="stretch")
        old, ok = s["sums"]["old"], s["sums"]["correct"]
        st.error(f"**Old way, what was sent:** {old['promoters']}% promoters minus {old['counted_against']}% counted "
                 f"against ({old['detractors']}% detractors plus {old['dont_know']}% don’t know) = **{old['nps']}**.")
        st.success(f"**By the spec:** {ok['promoters']}% promoters minus {ok['detractors']}% detractors = **{ok['nps']}**.")
        st.caption("Percentages are weighted and rounded to one decimal, so a sum can look 0.1 out.")


def fix():
    s = c.investigation()
    st.title("The fix")
    st.write("Three changes, in order. The tracker now makes two of these by itself: exact copies and approved "
             "code changes. Anything else stops the build for a person to decide.")
    steps = s["fix_steps"]
    last = steps["step"].max()
    d = steps.assign(tone=steps["step"].map(lambda k: "bad" if k == 0 else "ok" if k == last else "mid"))
    base = alt.Chart(d).encode(y=alt.Y("label:N", sort=list(steps["label"]), title=None, axis=alt.Axis(labelLimit=200)),
                               x=alt.X("corvale_nps:Q", title="Corvale October NPS"))
    chart = base.mark_bar(height=26, cornerRadiusEnd=3).encode(
        color=alt.Color("tone:N", legend=None, scale=alt.Scale(domain=["bad", "mid", "ok"], range=[c.BAD, c.MARK, c.OK])),
        tooltip=["label", "what", "corvale_nps"]) + base.mark_text(align="left", dx=6, font=c.SANS, fontSize=13, fontWeight=600).encode(
        text=alt.Text("corvale_nps:Q", format=".1f"))
    st.altair_chart(chart.properties(height=200), width="stretch")
    st.caption("Step 2 does not move Corvale or the total market, which always counted everyone. It brings Kestrel’s customers back into Kestrel’s own row.")
    st.dataframe(steps.drop(columns="step"), hide_index=True, width="stretch")
    st.subheader("Before and after, every bank")
    st.dataframe(s["compare"], hide_index=True, width="stretch")


def code():
    s = c.investigation()
    st.title("The code")
    st.write("The actual Python behind each step, read from the project’s own files, and what it printed when it ran.")
    steps = {x["tab"]: x for x in s["code_steps"]}
    pick = st.segmented_control("Step", list(steps), default=list(steps)[0], label_visibility="collapsed") or list(steps)[0]
    x = steps[pick]
    with st.container(border=True, key=c.card()):
        st.subheader(x["title"])
        st.write(x["plain"])
        st.markdown("**Python used:** " + ", ".join(f"`{m}`" for m in x["methods"]))
        st.code(x["code"], language="python")
        st.markdown("**What it printed**")
        st.code(x["output"], language="text")


def data():
    s = c.investigation()
    st.title("The data")
    st.write("The supplier’s file as it arrived. Red: second copy of an earlier row. Amber: Kestrel under code 14. "
             "Grey: “don’t know” (99).")
    df = s["flagged"]
    with st.container(horizontal=True, vertical_alignment="bottom", gap="small", wrap=True):
        month_pick = st.selectbox("Month", ["All"] + sorted(df["wave_month"].astype(int).unique(), reverse=True),
                                  format_func=lambda m: m if m == "All" else metrics.month_label(m), width=200)
        banks = {int(r.code): r.bank for r in s["bank_codes"].itertuples()}
        bank_pick = st.selectbox("Bank", ["All"] + list(banks),
                                 format_func=lambda k: k if k == "All" else f"{k} {banks[k]}", width=220)
        rid = st.text_input("Search person ID", width=200)
        only = st.toggle("Problem rows only")
    view = df
    if month_pick != "All":
        view = view[view["wave_month"] == month_pick]
    if bank_pick != "All":
        view = view[view["main_bank"] == bank_pick]
    if only:
        view = view[view["problem"] != ""]
    if rid.strip():
        view = view[view["resp_id"].astype(int).astype(str).str.contains(rid.strip(), regex=False)]
    st.caption(f"{len(view):,} rows")
    colour = lambda p: c.BAD_SOFT if "copy" in p else c.ACCENT_SOFT if "code 14" in p else c.PAPER3 if "don't know" in p else ""
    st.dataframe(view.style.apply(lambda r: [f"background-color: {colour(r['problem'])}" if colour(r["problem"]) else ""] * len(r), axis=1),
                 hide_index=True, width="stretch", height=480)
    with st.expander("What each column means"):
        for name, meaning in story.COLUMNS:
            st.markdown(f"- **`{name}`**: {meaning}")
    with st.container(horizontal=True, gap="small"):
        st.download_button("The file as sent (CSV)", df.drop(columns="problem").to_csv(index=False), "corvale_raw.csv",
                           icon=":material/download:")
        cleaned = c.config.OUTPUT_DIR / "Corvale Consumer Pulse Oct26 - CLEANED.csv"
        if cleaned.exists():
            st.download_button("The fixed file (CSV)", cleaned.read_bytes(), "corvale_cleaned.csv", icon=":material/download:")
