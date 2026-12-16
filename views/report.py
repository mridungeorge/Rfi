"""The monthly report, live: pick a month, a bank and a file, and the checks, figures and charts follow.

Every figure is read from pipeline.run_on(); this page only arranges and draws them.
"""
import altair as alt
import pandas as pd
import streamlit as st

from tracker import checks, config, metrics, story
from views import common as c

BRANDS = [b for b, _ in config.BRANDS]
PARTS = ["Promoters %", "Passives %", "Detractors %"]


@st.cache_data(show_spinner="Working out every month in the file")
def history(_raw, _labels, key, fixes):
    """Single-month NPS per bank for every month that passes its checks, read from each month's summary."""
    months = sorted(_raw["wave_month"].dropna().astype(int).unique())
    rows = []
    for m in months:
        r = c.run(_raw, _labels, key, int(m), fixes)
        if r.ok:
            s = r.summary[["Brand", "NPS", "Base (n)"]].assign(month=int(m), label=metrics.month_label(int(m), short=True))
            rows.append(s)
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["Brand", "NPS", "Base (n)", "month", "label"])
    out["NPS"] = pd.to_numeric(out["NPS"], errors="coerce")  # "*" (base under 30) becomes a gap
    return out


def _num(v):
    return None if isinstance(v, str) else v


def nps_by_bank(summary, focus):
    d = summary.assign(NPS=pd.to_numeric(summary["NPS"], errors="coerce"), focus=summary["Brand"] == focus)
    base = alt.Chart(d).encode(
        y=alt.Y("Brand:N", sort=BRANDS, title=None, axis=alt.Axis(labelLimit=160)),
        x=alt.X("NPS:Q", title=None, scale=alt.Scale(zero=True)),
        tooltip=[alt.Tooltip("Brand:N"), alt.Tooltip("NPS:Q", format=".1f"), alt.Tooltip("Base (n):Q", title="Base")],
    )
    bars = base.mark_bar(height=20, cornerRadiusEnd=3).encode(
        color=alt.condition("datum.focus", alt.value(c.ACCENT), alt.value(c.MARK)))
    labels = base.mark_text(align="left", dx=6, font=c.SANS, fontSize=13, fontWeight=600).encode(
        text=alt.Text("NPS:Q", format=".1f"), color=alt.condition("datum.focus", alt.value(c.INK), alt.value(c.MUTED)))
    return (bars + labels).properties(height=alt.Step(36))


def make_up(summary, focus):
    """Promoters, passives and detractors per bank: one 100% bar each, drawn in the order the report reads."""
    d = summary.melt(id_vars="Brand", value_vars=PARTS, var_name="group", value_name="pct")
    d["pct"] = pd.to_numeric(d["pct"], errors="coerce")
    d["order"] = d["group"].map({p: i for i, p in enumerate(PARTS)})
    d["focus"] = d["Brand"] == focus
    return alt.Chart(d).mark_bar(height=20).encode(
        y=alt.Y("Brand:N", sort=BRANDS, title=None, axis=alt.Axis(labelLimit=160)),
        x=alt.X("pct:Q", stack="normalize", title=None, axis=alt.Axis(format="%")),
        color=alt.Color("group:N", sort=PARTS, title=None, legend=alt.Legend(orient="bottom", labelExpr="replace(datum.label, ' %', '')"),
                        scale=alt.Scale(domain=PARTS, range=[c.OK, c.NEUTRAL, c.BAD])),
        opacity=alt.condition("datum.focus", alt.value(1), alt.value(0.55)),
        order="order:Q",
        tooltip=["Brand:N", "group:N", alt.Tooltip("pct:Q", format=".1f", title="%")],
    ).properties(height=alt.Step(36))


def month_lines(hist, focus, month):
    """Single-month NPS per bank over time. Hover a month to read every bank; click a legend name to isolate it."""
    order = list(hist.drop_duplicates("month").sort_values("month")["label"])
    hover = alt.selection_point(fields=["label"], nearest=True, on="pointerover", empty=False, clear="pointerout")
    pick = alt.selection_point(fields=["Brand"], bind="legend")
    x = alt.X("label:N", sort=order, title=None, axis=alt.Axis(labelAngle=-40))
    base = alt.Chart(hist).encode(x=x)
    scale = alt.Scale(domain=BRANDS, range=[c.ACCENT, c.COOL, "#5f7a4f", "#7d5f8f", "#a0694a", c.INK2])
    colour = alt.Color("Brand:N", sort=BRANDS, title=None, legend=alt.Legend(orient="top", columns=3), scale=scale)
    lines = base.mark_line(interpolate="linear").encode(
        y=alt.Y("NPS:Q", title="NPS"), color=colour,
        opacity=alt.condition(pick, alt.value(1), alt.value(0.12)),
        strokeWidth=alt.condition(alt.datum.Brand == focus, alt.value(3), alt.value(1.5)),
    ).add_params(pick)
    rule = base.transform_pivot("Brand", value="NPS", groupby=["label"]).mark_rule(color=c.MARK2, strokeWidth=8).encode(
        opacity=alt.condition(hover, alt.value(0.35), alt.value(0)),
        tooltip=[alt.Tooltip("label:N", title="Month")] + [alt.Tooltip(f"{b}:Q", format=".1f") for b in BRANDS],
    ).add_params(hover)
    points = base.mark_circle(size=55).encode(
        y="NPS:Q", color=alt.Color("Brand:N", sort=BRANDS, legend=None, scale=scale),
        opacity=alt.condition(hover, alt.value(1), alt.value(0)))
    now = alt.Chart(pd.DataFrame({"label": [metrics.month_label(month, short=True)]})).mark_rule(
        color=c.ACCENT, strokeDash=[4, 3]).encode(x=alt.X("label:N", sort=order))
    return (lines + now + rule + points).properties(height=320)


def rolling(trend, focus):
    d = trend.melt(id_vars="Brand", var_name="period", value_name="NPS")
    d["NPS"] = pd.to_numeric(d["NPS"], errors="coerce")
    d["focus"] = d["Brand"] == focus
    periods = list(trend.columns[1:])
    return alt.Chart(d).mark_line(point=True, interpolate="linear").encode(
        x=alt.X("period:N", sort=periods, title=None, axis=alt.Axis(labelAngle=-40)),
        y=alt.Y("NPS:Q", title="NPS, three months pooled"),
        detail="Brand:N",
        color=alt.condition("datum.focus", alt.value(c.ACCENT), alt.value(c.MARK)),
        strokeWidth=alt.condition("datum.focus", alt.value(3), alt.value(1.2)),
        tooltip=["Brand:N", "period:N", alt.Tooltip("NPS:Q", format=".1f")],
    ).properties(height=280)


def side_by_side(a, b, la, lb, focus):
    """Two months' NPS per bank as a dumbbell: where each bank was, and where it is."""
    d = pd.concat([a[["Brand", "NPS"]].assign(month=la), b[["Brand", "NPS"]].assign(month=lb)])
    d["NPS"] = pd.to_numeric(d["NPS"], errors="coerce")
    y = alt.Y("Brand:N", sort=BRANDS, title=None, axis=alt.Axis(labelLimit=160))
    link = alt.Chart(d).mark_line(color=c.MARK, strokeWidth=3, interpolate="linear").encode(y=y, x="NPS:Q", detail="Brand:N")
    dots = alt.Chart(d).mark_circle(size=140, opacity=1).encode(
        y=y, x=alt.X("NPS:Q", title="NPS"),
        color=alt.Color("month:N", sort=[lb, la], title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=[lb, la], range=[c.MARK2, c.ACCENT])),
        tooltip=["Brand:N", "month:N", alt.Tooltip("NPS:Q", format=".1f")])
    return (link + dots).properties(height=260)


def colour_table(df, moves=None):
    """One decimal place; a change is coloured only when it is bigger than sampling alone explains.

    moves: {brand: story.movement row} for a month with sampling margins. Inside the margin, or with no margins
    for the month, a change stays neutral grey: colour would claim a real rise or fall the data does not show.
    """
    change = "Change vs previous month"
    fmt = {col: "{:.1f}" for col in df.columns if col not in ("Brand", "Base (n)")}
    sty = df.style.format(fmt, na_rep="n/a")
    if change in df.columns and "Brand" in df.columns:
        def shade(row):
            v, m = row[change], (moves or {}).get(row["Brand"])
            if not isinstance(v, (int, float)) or m is None or m["within_sampling"]:
                colour = c.MUTED
            else:
                colour = c.BAD if v < 0 else c.OK
            return [f"color: {colour}" if col == change else "" for col in row.index]
        sty = sty.apply(shade, axis=1)
    return sty


@st.cache_data(show_spinner=False)
def movement_for(_raw, key, month, as_sent):
    """Sampling margins of each change on the month before (story.movement_between), for any file and month.

    None when the file has no month before this one, or for the file as sent (its figures are not built).
    """
    prev = story.previous_month(month, [int(m) for m in _raw["wave_month"].dropna().unique()])
    if prev is None or as_sent:
        return None
    return {r["brand"]: r for r in story.movement_between(_raw, prev, month)}


def page():
    raw, labels, name, key = st.session_state["src"]
    months = [int(m) for m in sorted(raw["wave_month"].dropna().astype(int).unique())]
    if not months:
        st.error("This file has no wave_month values, so there is no month to report.")
        return

    st.title("Monthly report")
    st.caption(f"From {name}. Checks run first; figures appear only when no check fails.")

    with st.container(horizontal=True, vertical_alignment="bottom", gap="medium", wrap=True):
        month = st.select_slider("Report month", months, value=months[-1], format_func=c.month_name, width=420)
        focus = st.pills("Bank to follow", BRANDS, default=BRANDS[0], width="content") or BRANDS[0]
    as_sent = st.toggle("Show the file as the supplier sent it (no fixes)", key="as_sent",
                        help="Skips the two fixes we are allowed to make: removing exact copies and approved recodes.")

    result = c.run(raw, labels, key, month, not as_sent)
    label = c.month_name(month)

    # A failed check stops the report, so it leads the page. Otherwise one line here, as on the React report,
    # and the full checks sit under the figures.
    ok = not any(x.status == checks.FAIL for x in result.checks)
    if not ok:
        with st.container(border=True, key=c.card()):
            st.markdown("**Checks**")
            c.show_checks(result.checks, label)
    else:
        n_pass = sum(x.status == checks.PASS for x in result.checks)
        n_warn = sum(x.status == checks.WARN for x in result.checks)
        with st.container(horizontal=True, gap="small", wrap=True, vertical_alignment="center"):
            st.badge(f"{n_pass} checks passed" + (f", {n_warn} to read" if n_warn else ""),
                     color="orange" if n_warn else "green", icon=":material/fact_check:")
            if n_warn:
                st.caption("Read them under the figures before this goes to the client.")

    if not ok:
        st.info("Turn off the switch above to see the report with the two approved fixes applied." if as_sent
                else "Fix the failed checks, or upload a corrected file in the sidebar, and the report will build.")
        st.download_button("Download the check report", c.check_report(result, "  (as delivered)" if as_sent else ""),
                           f"checks_{month}.txt", icon=":material/download:")
        return

    s = result.summary
    moves = movement_for(raw, key, month, as_sent)
    row = s[s["Brand"] == focus].iloc[0]
    st.subheader(f"{focus}, {label}")
    with st.container(horizontal=True, gap="small", wrap=True, key="stats_report"):
        change = _num(row["Change vs previous month"])
        st.metric("NPS", row["NPS"] if isinstance(row["NPS"], str) else f"{row['NPS']:.1f}",
                  delta=None if change is None else f"{change:+.1f}",
                  delta_color="normal" if moves and focus in moves and not moves[focus]["within_sampling"] else "off",
                  border=True, help="Promoters % minus detractors %, among people who gave a 0 to 10 score. The small figure is the change on last month.")
        st.metric("Promoters", f"{row['Promoters %']:.1f}%" if _num(row["Promoters %"]) is not None else row["Promoters %"], border=True)
        st.metric("Detractors", f"{row['Detractors %']:.1f}%" if _num(row["Detractors %"]) is not None else row["Detractors %"],
                  border=True)
        st.metric("Satisfied", f"{row['Satisfied %']:.1f}%" if _num(row["Satisfied %"]) is not None else row["Satisfied %"],
                  border=True, help="Scored 4 or 5 out of 5.")
        st.metric("Base", f"{int(row['Base (n)']):,}", border=True, help="People who gave a 0 to 10 score.")

    left, right = st.columns(2, gap="small")
    with left.container(border=True, key=c.card(), height="stretch"):
        st.markdown("**NPS by bank**")
        st.altair_chart(nps_by_bank(s, focus), width="stretch")
    with right.container(border=True, key=c.card(), height="stretch"):
        st.markdown("**What each score is made of**")
        st.altair_chart(make_up(s, focus), width="stretch")

    with st.container(border=True, key=c.card()):
        st.markdown("**The summary the client gets**")
        st.dataframe(colour_table(s, moves), hide_index=True, width="stretch")
        st.caption("Weighted. * means a base under 30 people, not shown. n/a means no earlier month in the file.")
        if moves:
            st.caption("Grey: within normal sampling variation. Red: larger than sampling alone explains.")
            for m in moves.values():
                if m["within_sampling"] and abs(m["change"]) > 5:
                    st.caption(f"**{m['brand']} {m['change']:+.1f}**: within the ±{m['margin']:.1f} that sampling alone "
                               f"produces on bases of {m['prev_base']} and {m['base']}. Not evidence of a real "
                               f"{'fall' if m['change'] < 0 else 'rise'}.")
        else:
            st.caption("The file has no month before this one, so there is no change to judge.")

    with st.container(border=True, key=c.card()):
        tab_month, tab_roll, tab_compare = st.tabs(["Month by month", "Three-month trend", "Compare two months"])
        with tab_month:
            hist = history(raw, labels, key, not as_sent)
            banks = hist[hist["Brand"] != "Total market"]["Base (n)"]
            if len(banks):
                st.caption(f"Single months, on bases of {int(banks.min())} to {int(banks.max())} people per bank, so large moves "
                           "from one month to the next can be sampling alone. Hover to read every bank; click a legend name to isolate it.")
            st.altair_chart(month_lines(hist, focus, month), width="stretch")
        with tab_roll:
            st.caption("Each point pools three months of interviews, as on the workbook's Trend sheet.")
            st.altair_chart(rolling(result.trend, focus), width="stretch")
            st.dataframe(result.trend, hide_index=True, width="stretch")
        with tab_compare:
            earlier = [m for m in months if m < month]
            if not earlier:
                st.info("There is no earlier month in the file to compare with.")
            else:
                other = st.selectbox("Compare with", earlier[::-1], format_func=c.month_name)
                r2 = c.run(raw, labels, key, other, not as_sent)
                if not r2.ok:
                    st.warning(f"{c.month_name(other)} has a failed check, so it has no figures to compare.")
                else:
                    st.altair_chart(side_by_side(s, r2.summary, label, c.month_name(other), focus), width="stretch")
                    a, b = st.columns(2)
                    a.markdown(f"**{label}**")
                    a.dataframe(colour_table(s[["Brand", "Base (n)", "NPS"]]), hide_index=True, width="stretch")
                    b.markdown(f"**{c.month_name(other)}**")
                    b.dataframe(colour_table(r2.summary[["Brand", "Base (n)", "NPS"]]), hide_index=True, width="stretch")

    with st.container(border=True, key=c.card()):
        st.markdown("**Checks**")
        c.show_checks(result.checks, label)

    st.subheader("Take it away")
    with st.container(horizontal=True, gap="small", wrap=True):
        if not as_sent:
            st.download_button("Excel workbook", c.workbook_bytes(result, key, month), c.workbook_name(month),
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               type="primary", icon=":material/table_view:")
        st.download_button("Check report", c.check_report(result), f"checks_{month}.txt", icon=":material/fact_check:")
        st.download_button("Summary (CSV)", s.to_csv(index=False), f"summary_{month}.csv", icon=":material/download:")
