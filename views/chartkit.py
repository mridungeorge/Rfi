"""The chart catalogue the AI chooses from. Each chart is drawn by our code from the data, and returns
the table behind it so the reader can check every mark. The model only picks an id and parameters."""
import altair as alt
import pandas as pd

from tracker import config, grounding, metrics, profile, story
from views import common as c
from views import report

BRANDS = [b for b, _ in config.BRANDS]

TRACKER = grounding.TRACKER_CHARTS

FILE = [
    {"id": "issues_overview", "when": "Every problem found in the uploaded file and how many rows each affects."},
    {"id": "column_shares", "when": "How people answered one question.", "params": "column: a column name"},
    {"id": "nps_by_group", "when": "A 0 to 10 score as NPS within each group.", "params": "column: score column; group: group column"},
    {"id": "missing_by_column", "when": "Which columns have the most missing answers."},
]


def _bar(d, x, y, highlight=None, fmt=".1f", title=None):
    d = d.copy()
    d["hl"] = d[y] == highlight if highlight is not None else False
    base = alt.Chart(d).encode(y=alt.Y(f"{y}:N", sort=None, title=None, axis=alt.Axis(labelLimit=200)),
                               x=alt.X(f"{x}:Q", title=title))
    return (base.mark_bar(height=20, cornerRadiusEnd=3).encode(
        color=alt.condition("datum.hl", alt.value(c.ACCENT), alt.value(c.MARK)), tooltip=list(d.columns.drop("hl")))
            + base.mark_text(align="left", dx=5, font=c.SANS, fontWeight=600).encode(text=alt.Text(f"{x}:Q", format=fmt))
            ).properties(height=max(120, 34 * len(d)))


def tracker_chart(spec, raw, labels, key):
    """Returns (chart, table, caption) or None when the parameters do not fit the data."""
    k = spec["id"]
    months = [int(m) for m in sorted(raw["wave_month"].dropna().unique())]
    try:
        month = int(spec.get("month") or months[-1])
    except (TypeError, ValueError):
        month = months[-1]
    month = month if month in months else months[-1]
    if k in ("nps_by_bank", "score_mix"):
        r = c.run(raw, labels, key, month, True)
        if not r.ok:
            return None
        s = r.summary
        # Highlight the bank the answer is about (the model names it); Corvale when it names none.
        brand = spec.get("brand") if spec.get("brand") in BRANDS else "Corvale Bank"
        if k == "nps_by_bank":
            return report.nps_by_bank(s, brand), s[["Brand", "Base (n)", "NPS"]], f"NPS by bank, {c.month_name(month)}. {brand} in blue."
        return report.make_up(s, brand), s[["Brand", "Promoters %", "Passives %", "Detractors %"]], \
            f"What each bank's score is made of, {c.month_name(month)}. {brand} highlighted; other banks faded."
    if k == "bank_history":
        brand = spec.get("brand") if spec.get("brand") in BRANDS else "Corvale Bank"
        h = report.history(raw, labels, key, True)
        d = h[h["Brand"] == brand]
        chart = alt.Chart(d).mark_line(point=True, color=c.ACCENT, interpolate="linear").encode(
            x=alt.X("label:N", sort=list(d["label"]), title=None, axis=alt.Axis(labelAngle=-40)),
            y=alt.Y("NPS:Q", title="NPS"), tooltip=["label", alt.Tooltip("NPS:Q", format=".1f"), "Base (n)"]).properties(height=260)
        return chart, d[["label", "NPS", "Base (n)"]].rename(columns={"label": "Month"}), \
            f"{brand}: NPS each month. Single months on small bases move a lot."
    s = c.investigation()
    if k == "fix_steps":
        d = s["fix_steps"][["label", "corvale_nps"]].rename(columns={"label": "Step", "corvale_nps": "Corvale NPS"})
        return _bar(d, "Corvale NPS", "Step", highlight=d["Step"].iloc[-1]), d, "Corvale's October NPS after each fix."
    if k == "sent_vs_correct":
        d = s["compare"][["brand", "sep_sent", "sep_correct"]].rename(
            columns={"brand": "Bank", "sep_sent": "As sent", "sep_correct": "By the spec"})
        long = d.melt("Bank", var_name="Version", value_name="NPS")
        chart = alt.Chart(long).mark_bar(height=12).encode(
            y=alt.Y("Bank:N", sort=BRANDS, title=None), yOffset="Version:N", x=alt.X("NPS:Q"),
            color=alt.Color("Version:N", scale=alt.Scale(domain=["As sent", "By the spec"], range=[c.MARK2, c.ACCENT]),
                            legend=alt.Legend(orient="top", title=None)), tooltip=["Bank", "Version", "NPS"]).properties(height=280)
        return chart, d, "September NPS as sent to the client against September by the spec."
    if k == "september_old_vs_correct":
        d = s["september"]
        groups = ["Promoters", "Passives", "Detractors", "Don't know"]
        chart = alt.Chart(d).mark_bar(height=28).encode(
            y=alt.Y("method:N", title=None, sort=["Old report", "Correct"]), x=alt.X("pct:Q", title="% of people"),
            color=alt.Color("group:N", sort=groups, title=None, legend=alt.Legend(orient="top"),
                            scale=alt.Scale(domain=groups, range=[c.OK, c.NEUTRAL, c.BAD, c.ACCENT])),
            tooltip=["method", "group", "people", "pct"]).properties(height=140)
        return chart, d, "Corvale in September: the old formula counted “don’t know” as unhappy."
    if k == "duplicates_by_day":
        d = s["oct_days"]
        chart = alt.Chart(d).mark_bar(cornerRadiusEnd=2).encode(
            x=alt.X("day:N", sort=None, title="Day of October"), y=alt.Y("rows:Q", title="Interviews"),
            color=alt.condition(alt.datum.resent, alt.value(c.BAD), alt.value(c.MARK)), tooltip=list(d.columns)).properties(height=220)
        return chart, d, "Interviews per day in October. Red days were in the file twice."
    return None


def file_chart(spec, df, meta, issues):
    k = spec["id"]
    w = profile.weight_column(df)
    if k == "issues_overview":
        if not issues:
            return None
        d = pd.DataFrame([{"Problem": f"{i['kind'].replace('_', ' ')}{': ' + i['column'] if i['column'] else ''}",
                           "Rows": i["count"]} for i in issues])
        return _bar(d, "Rows", "Problem", fmt=",d", title="Rows affected"), d, "Every problem found, by rows affected."
    if k == "missing_by_column":
        d = profile.describe(df, meta)[["column", "missing"]].query("missing > 0").sort_values("missing", ascending=False).head(15)
        if d.empty:
            return None
        return _bar(d, "missing", "column", fmt=",d", title="Rows with no answer"), d, "Columns with missing answers."
    col = spec.get("column")
    if col not in df.columns:
        return None
    if k == "column_shares":
        d = profile.shares(df, meta, col, w).head(15)
        return _bar(d, "pct", "answer", title="% of people"), d, f"How people answered {col}" + (" (weighted)." if w else ".")
    if k == "nps_by_group":
        g = spec.get("group")
        if g not in df.columns or col not in profile.scale_columns(df, meta):
            return None
        d = profile.group_table(df, col, g, w, meta).head(15)
        return _bar(d.dropna(subset=["nps"]), "nps", "group", title="NPS"), d, f"{col} as NPS within each {g}."
    return None
