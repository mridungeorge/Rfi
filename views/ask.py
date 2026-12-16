"""Ask the data: an AI analyst that answers only from the figures our code produced.

Each answer shows where every figure came from, whether every number checked out, and a chart drawn
from the data by our code. Conversations and saved notes persist (views/memory.py).
"""
import time

import pandas as pd
import streamlit as st

from tracker import assistant, config, grounding, profile, retrieval
from views import chartkit, explore, memory
from views import common as c

PER_HOUR = 40
STARTERS = {
    "tracker": ["Why did Corvale's score look so low in the first draft?", "Which bank did best in October?",
                "How has Corvale's NPS moved this year?", "What should we tell the client about September?"],
    "file": ["What is wrong with this file?", "What did the cleaning change?", "What is the overall score?",
             "Which group scores highest?"],
}


@st.cache_data(show_spinner="Gathering the figures the assistant may use")
def tracker_facts(_raw, _labels, key):
    # Every month in full, with rankings; the search below sends only what each question needs.
    if key == "bundled":
        return grounding.tracker_facts(_raw, _labels, every_month=True)
    return grounding.month_facts(_raw, _labels, every_month=True)  # an uploaded supplier file: its own reports only


@st.cache_resource
def fact_vectors():
    """Vectors exported with the site; they describe the bundled file's facts only."""
    return retrieval.load_vectors()


def _key():
    try:
        return st.secrets.get("NVIDIA_API_KEY")
    except Exception:  # no secrets file at all
        return None


def _models():
    try:
        m = st.secrets.get("NVIDIA_MODEL")
    except Exception:
        m = None
    return [m] + [x for x in assistant.MODELS if x != m] if m else assistant.MODELS


def _context(dataset):
    raw, labels, name, key = st.session_state["src"]
    if dataset == "file" and explore.current() and "clean" in explore.current():
        f = explore.current()
        issues = f["issues"]
        facts = profile.facts(f["clean"], f["meta"], issues, f["name"], f.get("log"))
        return facts, chartkit.FILE, f"Uploaded file {f['name']} after the chosen fixes", ("file", f)
    return tracker_facts(raw, labels, key), chartkit.TRACKER, f"Corvale NPS tracker, file {name}", ("tracker", (raw, labels, key))


def _chart(spec, ctx):
    if not spec:
        return
    kind, data = ctx
    try:
        out = chartkit.tracker_chart(spec, *data) if kind == "tracker" else \
            chartkit.file_chart(spec, data["clean"], data["meta"], data["issues"])
    except Exception:
        out = None
    if out:
        chart, table, caption = out
        st.altair_chart(chart, width="stretch")
        st.caption(caption)
        with st.expander("The numbers behind this chart"):
            st.dataframe(table, hide_index=True, width="stretch")


def _show(m, ctx, i):
    with st.chat_message(m["role"], avatar=":material/person:" if m["role"] == "user" else ":material/insights:"):
        st.markdown(m["content"])
        if m["role"] != "assistant":
            return
        _chart(m.get("chart"), ctx)
        chk, cited = m.get("check") or {}, m.get("cited") or []
        if chk.get("ok") and chk.get("checked"):
            st.badge(f"All {chk['checked']} figures checked against the data", icon=":material/verified:", color="green")
        elif chk.get("ok"):
            st.badge("No figures quoted", icon=":material/info:", color="gray")
        elif chk:
            bad = ", ".join(f"{n:g}" for n in chk.get("unsupported", []))
            st.badge("Some figures could not be traced to the data", icon=":material/warning:", color="orange")
            st.caption(f"Not found in the cited figures: {bad or 'unknown sources ' + ', '.join(chk.get('unknown_sources', []))}. "
                       "Treat them with care and check the report pages.")
        if cited:
            with st.expander(f"Where this comes from ({len(cited)} figures)"):
                st.dataframe(pd.DataFrame(cited).rename(columns={"id": "Figure id", "label": "What it is", "value": "Value",
                                                                 "unit": "Unit", "source": "Produced by"}),
                             hide_index=True, width="stretch")
                st.caption("Every figure was calculated by the project’s Python code, named in “Produced by”. "
                           "The assistant only chose which figures to quote.")
        if m.get("model"):
            st.caption(f"Answered by {m['model']} in {m.get('seconds', '?')} s.")
        if m.get("followups") and i is not None:
            pick = st.pills("Ask next", m["followups"], key=f"fu{i}", label_visibility="collapsed")
            if pick:
                st.session_state["queued"] = pick


def page():
    who = memory.owner()
    memory.prune()
    st.title("Ask the data")
    st.write("Ask in plain words. Answers use only figures our code produced, show where each came from, "
             "and say so when the data cannot answer.")

    has_file = bool(explore.current() and "clean" in explore.current())
    options = {"tracker": "Corvale tracker", "file": "Your uploaded file"}
    default = st.session_state.pop("ask_dataset", "tracker")
    dataset = st.segmented_control("About", list(options), format_func=options.get,
                                   default=default if (default == "tracker" or has_file) else "tracker", key="dataset")
    dataset = dataset or "tracker"
    if dataset == "file" and not has_file:
        st.info("Upload a file on the “Analyse any file” page first.")
        return

    convs = memory.conversations(who)
    with st.sidebar:
        st.subheader("Your conversations")
        if st.button("New conversation", icon=":material/add:", width="stretch"):
            st.session_state.pop("conv", None)
        for x in convs[:15]:
            tag = "" if x["dataset"] == "tracker" else "  (file)"
            if st.button(x["title"] + tag, key=f"c{x['id']}", width="stretch",
                         type="primary" if st.session_state.get("conv") == x["id"] else "secondary"):
                st.session_state["conv"] = x["id"]
                if x["dataset"] != dataset and (x["dataset"] == "tracker" or has_file):
                    st.session_state["ask_dataset"] = x["dataset"]
                    st.rerun()
        st.subheader("Remember")
        st.caption("Preferences the assistant keeps across visits (not data). Bookmark this page to keep them.")
        with st.form("note", clear_on_submit=True, border=False):
            text = st.text_input("Add a note", placeholder="e.g. I report to the Corvale account team", label_visibility="collapsed")
            if st.form_submit_button("Save note", icon=":material/bookmark_add:") and text:
                memory.add_note(who, text)
        for n in memory.notes(who):
            a, b = st.columns([5, 1], vertical_alignment="center")
            a.caption(n["text"])
            if b.button("", icon=":material/close:", key=f"n{n['id']}", help="Forget this note"):
                memory.delete_note(who, n["id"])
                st.rerun()
        with st.expander("Keep a copy or start over"):
            st.download_button("Export conversations", memory.export(who), "chat_memory.json", icon=":material/download:")
            imp = st.file_uploader("Import a copy", type=["json"], key="imp")
            if imp is not None and st.button("Import"):
                try:
                    memory.import_(who, imp.getvalue().decode("utf-8"))
                    st.success("Imported.")
                except Exception:
                    st.error("That is not an exported conversations file.")
            if st.button("Forget everything", type="primary"):
                memory.forget_everything(who)
                st.session_state.pop("conv", None)
                st.rerun()

    key = _key()
    if not key:
        st.warning("The assistant is off: no NVIDIA_API_KEY in the app’s secrets. The report pages still work.")
        return

    conv = st.session_state.get("conv")
    if conv not in [x["id"] for x in convs]:
        conv = None
    history = memory.messages(who, conv) if conv else []
    facts, charts, label, ctx = _context(dataset)

    if not history:
        st.caption(f"Answering from {len(facts)} figures about {'the Corvale tracker' if dataset == 'tracker' else 'your uploaded file'}. Try these:")
        pick = st.pills("Try", STARTERS[dataset], label_visibility="collapsed", key="starter")
        if pick:
            st.session_state["queued"] = pick
    for i, m in enumerate(history):
        _show(m, ctx, i if i == len(history) - 1 else None)

    question = st.chat_input("Ask about the data", max_chars=assistant.MAX_QUESTION) or st.session_state.pop("queued", None)
    if not question:
        return
    stamps = [t for t in st.session_state.get("asked", []) if t > time.time() - 3600]
    if len(stamps) >= PER_HOUR:
        st.warning("That is the limit of questions for this hour. Try again shortly.")
        return
    st.session_state["asked"] = stamps + [time.time()]
    if not conv:
        conv = memory.new_conversation(who, question, dataset)
        st.session_state["conv"] = conv
    memory.add_message(who, conv, "user", question)
    _show({"role": "user", "content": question}, ctx, None)
    notes = [n["text"] for n in memory.notes(who)]
    with st.chat_message("assistant", avatar=":material/insights:"):
        with st.status("Reading the figures and checking every number", expanded=False):
            try:
                sent = facts
                if ctx[0] == "tracker":  # search the tracker's facts; an uploaded file's few facts all go
                    raw, labels, src = ctx[1]
                    months = sorted(int(m) for m in raw["wave_month"].dropna().unique())
                    earlier = [m["content"] for m in history if m["role"] == "user"]
                    found = retrieval.select(question, earlier, facts, months, months[-1],
                                             fact_vectors() if src == "bundled" else None, key)
                    sent = found["facts"]
                if ctx[0] == "tracker" and found["entities"]["period_missing"]:  # unclear: ask which period
                    names = {b.lower().replace(" ", "_"): b for b, _ in config.BRANDS}
                    reply = assistant.asked_back(retrieval.which_period(question, found["entities"], months, names), facts, time.time())
                else:
                    reply = assistant.ask(key, question, history, facts, charts, notes, label, _models(), prompt_facts=sent)
            except Exception as e:
                reply = None
                err = str(e)
    if reply is None:
        st.error(f"The assistant could not answer just now ({err}). Your question is saved; try again.")
        return
    payload = {k: reply[k] for k in ("sources", "chart", "check", "cited", "followups", "model", "seconds")}
    memory.add_message(who, conv, "assistant", reply["answer"], payload)
    st.rerun()
