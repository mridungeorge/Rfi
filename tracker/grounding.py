"""Guard rails for the AI chat: no figure reaches a reader unless it can be traced to the data.

1. Facts. Every figure the chat may use is a fact: an id, a plain label, the value and the code that
   produced it. The model sees only these, never the raw file.
2. Replies. The model answers in JSON: the answer, the fact ids it relied on, and at most one chart
   from a fixed catalogue. The chart is drawn from the data by our code, never from numbers the
   model writes.
3. Checking. Every number in the answer must appear in a cited fact (or in the question). Anything
   else is shown to the reader as unverified.
"""
import json
import re

from . import config, data, metrics, pipeline, story

NUM = re.compile(r"(?<![\w.])([−\-]?\d[\d,]*(?:\.\d+)?)(%?)")
LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.M)


def fact(id, label, value, source, unit=""):
    return {"id": id, "label": label, "value": value, "unit": unit, "source": source}


def numbers_in(text):
    """Every number written in the text, as floats. Real minus signs and thousands commas are understood."""
    text = LIST_MARKER.sub(" ", str(text))
    out = []
    for m in NUM.finditer(text):
        s = m.group(1).replace(",", "").replace("−", "-")
        try:
            out.append(float(s))
        except ValueError:
            continue
    return [int(x) if x.is_integer() and abs(x) >= 1000 else x for x in out]


def _matches(n, allowed):
    for a in allowed:
        if abs(n - a) < 0.051 or abs(abs(n) - abs(a)) < 0.051:  # "down 2.3" for a change of -2.3
            return True
        if float(n).is_integer() and round(a) == n and abs(a) >= 1:  # rounded to a whole number
            return True
    return False


def verify(answer, sources, facts, question=""):
    """Check that every number in the answer comes from a cited fact or from the question."""
    by_id = {f["id"]: f for f in facts}
    unknown = [s for s in sources if s not in by_id]
    allowed = set(numbers_in(question))
    for s in sources:
        if s in by_id:
            f = by_id[s]
            allowed.update(numbers_in(f["label"]))
            if isinstance(f["value"], (int, float)) and not isinstance(f["value"], bool):
                allowed.add(float(f["value"]))
            else:
                allowed.update(numbers_in(f["value"]))
    unsupported = [n for n in numbers_in(answer) if not _matches(n, allowed)]
    return {"ok": not unknown and not unsupported, "unsupported": unsupported, "unknown_sources": unknown,
            "checked": len(numbers_in(answer))}


def parse_reply(text, chart_ids):
    """Read the model's JSON reply strictly. Anything unexpected is dropped, never executed."""
    raw = str(text or "").strip()
    m = re.search(r"\{.*\}", raw, re.S)
    obj = None
    if m:
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            obj = None
    if not isinstance(obj, dict) or not isinstance(obj.get("answer"), str):
        return {"answer": raw[:4000], "sources": [], "chart": None, "followups": [], "parsed": False}
    sources = [s for s in obj.get("sources", []) if isinstance(s, str)][:20]
    chart = obj.get("chart")
    if not (isinstance(chart, dict) and chart.get("id") in chart_ids):
        chart = None
    else:
        chart = {k: v for k, v in chart.items() if k in ("id", "brand", "month", "column", "group") and isinstance(v, (str, int))}
    followups = [f for f in obj.get("followups", []) if isinstance(f, str)][:3]
    return {"answer": obj["answer"][:4000], "sources": sources, "chart": chart, "followups": followups, "parsed": True}


# ---- the charts the model may choose for the tracker (drawn by views/chartkit.py and web/src/pages/Ask.jsx)
TRACKER_CHARTS = [
    {"id": "nps_by_bank", "when": "Compare every bank's NPS in one month.",
     "params": "month: YYYYMM (default latest); brand: the bank your answer is about, which the chart highlights "
               "(one of " + ", ".join(b for b, _ in config.BRANDS) + ")"},
    {"id": "bank_history", "when": "How one bank's single-month NPS moved over time.", "params": "brand: one of " + ", ".join(b for b, _ in config.BRANDS)},
    {"id": "score_mix", "when": "Promoters, passives and detractors for every bank in one month.",
     "params": "month: YYYYMM; brand: the bank your answer is about, which the chart highlights"},
    {"id": "fix_steps", "when": "How Corvale's October figure moved with each fix (4.8 to 18.8)."},
    {"id": "sent_vs_correct", "when": "September as sent to the client against September by the spec, every bank."},
    {"id": "september_old_vs_correct", "when": "Why the old formula was wrong: how 'don't know' was counted."},
    {"id": "duplicates_by_day", "when": "Interviews per day in October, showing the days sent twice."},
]


# ---- the tracker's facts -------------------------------------------------------------------
HEADLINE = {
    "total_rows": "Rows in the supplier's October 2026 file",
    "oct_rows": "Interviews dated October 2026 in the file as sent",
    "duplicates": "October interviews that were in the file twice",
    "corvale_duplicates": "Of the duplicated interviews, how many were Corvale customers",
    "kestrel_new_code": "Rows (not interviews) in the file as sent under the unknown bank code 14 (Kestrel); some are copies, so say rows, never interviews",
    "kestrel_recovered": "Kestrel interviews recovered and counted as Kestrel: the code 14 rows once exact copies are removed",
    "corvale_draft": "Corvale Bank NPS, October 2026, in the first (wrong) draft",
    "corvale_correct": "Corvale Bank NPS, October 2026, corrected",
    "corvale_change": "Corvale Bank NPS change from September to October 2026 (corrected)",
    "corvale_sep_sent": "Corvale Bank NPS, September 2026, as sent to the client (old formula)",
    "corvale_sep_correct": "Corvale Bank NPS, September 2026, by the spec",
    "sep_dont_know": "Corvale customers in September 2026 who answered \"don't know\"",
    "oct_dont_know_draft": "Corvale rows in the October 2026 file as sent (copies included) that answered \"don't know\": what the first draft counted as detractors",
    "oct_dont_know": "Corvale customers in October 2026, after removing copies, who answered \"don't know\"",
    "sep_people": "Corvale customers interviewed in September 2026",
}


def within_words(r):
    """How to say whether a move is within sampling, decided here from share_of_margin, not by the model."""
    if not r["within_sampling"]:
        return "no, larger than sampling alone explains"
    if r["share_of_margin"] < 0.5:
        return "yes, well within normal sampling variation: not evidence of a real rise or fall"
    return "yes, within normal sampling variation, though not by much: not evidence of a real rise or fall"


def movement_facts(rows):
    """Facts for story.movement_between rows: each change with its sampling margin, named by its months."""
    out = []
    for r in rows:
        b, key = r["brand"], r["brand"].lower().replace(" ", "_")
        a, z = metrics.month_label(r["prev_month"]), metrics.month_label(r["month"])
        src = "tracker.story.movement_between"
        out.append(fact(f"movement.{key}.change", f"{b}: NPS change {a} to {z}", r["change"], src))
        out.append(fact(f"movement.{key}.margin", f"{b}: 95% sampling margin of that change (plus or minus); a change inside it can be sampling alone",
                        r["margin"], src))
        out.append(fact(f"movement.{key}.within_sampling", f"{b}: is the {a} to {z} change within normal sampling variation?",
                        within_words(r), src))
        out.append(fact(f"movement.{key}.share_of_margin", f"{b}: size of the change as a share of its margin "
                        "(under 0.5 is well within; 0.5 to 1 is within, though not by much)", r["share_of_margin"], src))
        out.append(fact(f"movement.{key}.bases", f"{b}: people asked, {a} and {z}", f"{r['prev_base']} and {r['base']}", src))
    return out


def tracker_facts(raw, labels, month=None, every_month=False):
    """Every figure the chat may quote about the tracker, each with the function that produced it.

    every_month=True gives every summary column for every month (for the web chat, which retrieves only the
    facts a question needs); otherwise only the report month is in full and other months give NPS.
    """
    out = [fact("definition.nps", "NPS definition: % promoters (scored 9 or 10) minus % detractors (0 to 6), "
                "among people who gave a 0 to 10 score; runs from -100 to +100", "", "report spec")]
    h = story.headline(raw)
    out += [fact(f"headline.{k}", label, h[k], "tracker.story.headline") for k, label in HEADLINE.items() if k in h]
    for r in story.nps_compare(raw):
        b = r["brand"]
        key = b.lower().replace(" ", "_")
        for k, what in [("sep_sent", "September 2026 NPS as sent"), ("sep_correct", "September 2026 NPS by the spec"),
                        ("oct_draft", "October 2026 NPS in the first draft"), ("oct_correct", "October 2026 NPS corrected"),
                        ("change", "NPS change September to October 2026, corrected")]:
            if r[k] is not None:
                out.append(fact(f"compare.{key}.{k}", f"{b}: {what}", r[k], "tracker.story.nps_compare"))
    # Is each September-to-October move bigger than sampling alone produces? (The chat must not call a move
    # inside its margin a real rise or fall.)
    # The September to October movement facts come with month_facts below (the latest month against the one before).
    od = story.old_definition(raw)
    out.append(fact("old_definition.oct_old", "Corvale October 2026 NPS by the old definition (don't know counted as a detractor), on the fixed file",
                    od["oct_old"], "tracker.story.old_definition"))
    out.append(fact("old_definition.change", "Corvale: change from the September 2026 figure the client was sent to October 2026 by the old definition",
                    od["change"], "tracker.story.old_definition"))
    out.append(fact("old_definition.margin", "Corvale: 95% sampling margin (plus or minus) of that old-definition change",
                    od["margin"], "tracker.story.old_definition"))
    out.append(fact("old_definition.within_sampling", "Corvale: is the old-definition change within normal sampling variation?",
                    within_words(od), "tracker.story.old_definition"))
    out.append(fact("old_definition.share_of_margin", "Corvale: size of the old-definition change as a share of its margin "
                    "(under 0.5 is well within; 0.5 to 1 is within, though not by much)", od["share_of_margin"], "tracker.story.old_definition"))
    out.append(fact("old_definition.sep_sent", "Corvale September 2026 NPS as sent to the client (old definition)",
                    od["sep_sent"], "tracker.story.old_definition"))
    for s in story.fix_steps(raw):
        out.append(fact(f"fix.step{s['step']}", f"Corvale October 2026 NPS after fix step {s['step']} "
                        f"({s['what']}); rows in file {s['rows']}, rows changed {s['changed']}",
                        s["corvale_nps"], "tracker.story.fix_steps"))
    sums = story.september_sums(raw)
    for k, v in sums["old"].items():
        out.append(fact(f"sepsum.old.{k}", f"Corvale September 2026, old formula: {k.replace('_', ' ')}", v,
                        "tracker.story.september_sums", unit="" if k == "nps" else "%"))
    for k, v in sums["correct"].items():
        out.append(fact(f"sepsum.correct.{k}", f"Corvale September 2026, by the spec: {k}", v,
                        "tracker.story.september_sums", unit="" if k == "nps" else "%"))
    out += month_facts(raw, labels, month, every_month=every_month)
    return out


def month_facts(raw, labels, month=None, fixes=True, every_month=False):
    """The client summary for one month (default the latest), plus single-month NPS history per bank."""
    months = sorted(int(m) for m in raw["wave_month"].dropna().unique())
    month = month or months[-1]
    out = [fact("coverage.months", "Months in the file (first to last) and how many",
                f"{metrics.month_label(months[0])} to {metrics.month_label(months[-1])}, {len(months)} months",
                "tracker.data.load_raw (wave_month)")]
    for m in months:
        r = pipeline.run_on(raw, labels, m, apply_fixes=fixes)
        name = metrics.month_label(m)
        if not r.ok:
            failed = "; ".join(c.name for c in r.checks if c.status == "FAIL")
            out.append(fact(f"m{m}.status", f"{name}: report not built, failed checks", failed, "tracker.pipeline.run_on"))
            continue
        for row in r.summary.to_dict("records"):
            key = row["Brand"].lower().replace(" ", "_")
            if m == month or every_month:
                for col, v in row.items():
                    if col == "Brand" or v is None:
                        continue
                    out.append(fact(f"m{m}.{key}.{col}", f"{row['Brand']}, {name}: {col}", v,
                                    "tracker.pipeline.run_on (summary)", unit="%" if "%" in col else ""))
            else:
                out.append(fact(f"m{m}.{key}.NPS", f"{row['Brand']}, {name}: NPS", row["NPS"],
                                "tracker.pipeline.run_on (summary)"))
        if m == month or every_month:
            # Ready-made rankings, so "which bank is highest" is a lookup, never a comparison the model makes.
            banks = [row for row in r.summary.to_dict("records") if row["Brand"] != "Total market"]
            for col in ("NPS", "Promoters %", "Detractors %", "Satisfied %", "Base (n)"):
                shown = sorted((b for b in banks if isinstance(b[col], (int, float))), key=lambda b: -b[col])
                hidden = [b["Brand"] for b in banks if not isinstance(b[col], (int, float))]
                unit = "%" if "%" in col else ""
                value = ", ".join(f"{b['Brand']} {b[col]}{unit}" for b in shown) + (
                    f" (not shown, base under 30: {', '.join(hidden)})" if hidden else "")
                out.append(fact(f"m{m}.ranking.{col}", f"{name}: banks ranked by {col}, highest first "
                                f"(Total market not ranked)", value, "tracker.pipeline.run_on (summary)"))
        if m == month:
            for c in r.checks:
                if c.status != "PASS":
                    out.append(fact(f"m{m}.check.{c.name}", f"{name} check '{c.name}' ({c.status})", c.message,
                                    "tracker.checks"))
    prev = story.previous_month(month, months)
    if fixes and prev:  # is the latest move bigger than sampling alone produces?
        out += movement_facts(story.movement_between(raw, prev, month))
    return out


def load_tracker():
    raw, labels = data.load_raw(config.DATA_FILE)
    return raw, labels
