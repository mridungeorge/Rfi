"""Vectors for the web chat's facts, worked out once when the site is exported.

The web chat (web/api/chat.js) finds the facts a question needs by keyword search and by meaning (these vectors),
merges the two, reranks the best with NVIDIA's reranker and sends only those to the model: a short prompt is a
fast answer, and every month can be in the fact list. Vectors are int8, 256 numbers per fact, in one public file:
they hold nothing that is not already in site.json.
"""
import base64
import json
import os
import tomllib
import urllib.request

from tracker import config

EMBED_URL = "https://integrate.api.nvidia.com/v1/embeddings"
EMBED_MODEL = "nvidia/nemotron-3.5-embed-1b"
DIMS = 256


def fact_text(f):
    """What is searched and embedded for one fact: its label and its value."""
    value = f["value"] if isinstance(f["value"], str) else f"{f['value']}{f.get('unit', '')}"
    return f"{f['label']}: {value}" if value != "" else f["label"]


def api_key():
    key = os.environ.get("NVIDIA_API_KEY")
    if key:
        return key
    secrets = config.ROOT / ".streamlit" / "secrets.toml"
    if secrets.exists():
        return tomllib.loads(secrets.read_text()).get("NVIDIA_API_KEY")
    return None


def embed(texts, key, input_type="passage"):
    out = []
    for i in range(0, len(texts), 64):
        body = {"model": EMBED_MODEL, "input": texts[i:i + 64], "input_type": input_type,
                "encoding_format": "float", "dimensions": DIMS}
        req = urllib.request.Request(EMBED_URL, data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out += [d["embedding"] for d in sorted(json.load(r)["data"], key=lambda d: d["index"])]
    return out


def quantise(vectors):
    """Unit length, then int8. Cosine similarity survives with plenty of precision for ranking."""
    rows = []
    for v in vectors:
        n = sum(x * x for x in v) ** 0.5 or 1.0
        rows.append(bytes((max(-127, min(127, round(x / n * 127))) & 0xFF) for x in v))
    return base64.b64encode(b"".join(rows)).decode()


def fact_vectors(facts):
    """{model, dims, ids, b64} for the facts, or None when no key is available (the chat then uses keywords only)."""
    key = api_key()
    if not key:
        return None
    vectors = embed([fact_text(f) for f in facts], key)
    return {"model": EMBED_MODEL, "dims": DIMS, "ids": [f["id"] for f in facts], "b64": quantise(vectors)}


# ---- finding the facts one question needs (the same method as web/api/retrieve.js) -----------------
import math
import re
import time

RERANK_MODEL = "nvidia/nemotron-3.5-rerank-1b"
RERANK_URL = f"https://ai.api.nvidia.com/v1/retrieval/{RERANK_MODEL}/reranking"
EMBED_S, RERANK_S, POOL, KEEP = 2.5, 1.5, 48, 28
MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
               "november", "december"]
BANK_WORDS = {"corvale_bank": ["corvale"], "northgate_bank": ["northgate"], "harbourline": ["harbourline", "harbour"],
              "kestrel_mutual": ["kestrel"], "copperfield_bank": ["copperfield"],
              "total_market": ["total market", "market", "overall", "all banks"]}
COLUMN_WORDS = {"Satisfied %": ["satisf"], "Promoters %": ["promoter"], "Detractors %": ["detractor"],
                "Passives %": ["passive"], "Base (n)": ["base", "sample", "how many people", "respondents"],
                "Change vs previous month": ["change", "moved", "rise", "fall", "drop"]}
STOP = set("the and what was were did does how why which for with this that its are is of in to an on at by it do me "
           "tell about show".split())
RANKING = re.compile(r"\b(best|worst|highest|lowest|most|least|top|bottom|rank|ranked|ranking|leader|lead|compare|versus|vs)\b")


def which_period(question, ent, months, names):
    """The question back, asked by the app (no model call) when entities() finds no period. No figures in it."""
    label = lambda m: f"{MONTH_NAMES[m % 100 - 1].title()} {m // 100}"
    latest, prev = label(months[-1]), label(months[-2])
    bank = names.get(ent["banks"][0]) if ent["banks"] and not ent["ranking"] else None
    if bank:
        moved, options = f"how {bank} has moved", [f"How did {bank} do in {latest}?", f"How did {bank} do in {prev}?",
                                                    f"How has {bank}'s NPS moved month by month?"]
    else:
        word = "lowest" if re.search(r"\b(worst|lowest|least|bottom)\b", question.lower()) else "highest"
        moved, options = "how the banks have moved", [f"Which bank had the {word} NPS in {latest}?",
                                                      f"Which bank had the {word} NPS in {prev}?",
                                                      "How has each bank's NPS moved month by month?"]
    return {"answer": f"Which period do you mean: {latest} (the latest month), a different month, or {moved} month by month?",
            "sources": ["coverage.months"], "chart": None, "followups": options, "parsed": True}


def _tokens(s):
    return [t for t in re.sub(r"[^a-z0-9%]+", " ", str(s).lower()).split() if len(t) > 1 and t not in STOP]


PERFORMANCE = re.compile(r"\b(doing|perform\w*|going|top|bottom)\b")

def entities(q, months, latest):
    """The months, banks and measures a question names. 'Last month' gives both readings."""
    s = q.lower()
    found = []
    for m in months:
        name, y = MONTH_NAMES[m % 100 - 1], m // 100
        if re.search(rf"\b({name}|{name[:3]})\w*[\s,'-]*({y}|'?{str(y)[2:]})\b", s):
            found.append(m)
    if not found:
        for i, name in enumerate(MONTH_NAMES):
            if re.search(rf"\b({name}|{name[:3]})\b", s):
                m = next((x for x in reversed(months) if x % 100 == i + 1), None)
                if m:
                    found.append(m)
    if re.search(r"\blast month\b|\bprevious month\b", s) and latest in months:
        found += [latest] + ([months[months.index(latest) - 1]] if months.index(latest) else [])
    if re.search(r"\bthis month\b|\blatest\b|\bnow\b|\bcurrent\b", s):
        found.append(latest)
    banks = [k for k, words in BANK_WORDS.items() if any(w in s for w in words)]
    cols = [c for c, words in COLUMN_WORDS.items() if any(w in s for w in words)]
    ranking = bool(RANKING.search(s))
    # Ranks banks or asks how a bank is doing, with no month named: unclear, so the app asks which period.
    return {"months": list(dict.fromkeys(found)), "banks": banks, "cols": cols, "ranking": ranking,
            "period_missing": not found and (ranking or bool(PERFORMANCE.search(s)))}


def _bm25(docs, q):
    qt, n = set(_tokens(q)), len(docs)
    df = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    avg = sum(map(len, docs)) / max(n, 1)
    out = []
    for d in docs:
        s = 0.0
        for t in qt:
            tf = sum(1 for x in d if x == t or (len(t) > 4 and x.startswith(t[:-1])))
            if tf:
                idf = math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
                s += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * len(d) / avg))
        out.append(s)
    return out


def load_vectors(path=None):
    """The vectors export_site.py wrote for the bundled file's facts, or None."""
    path = path or config.ROOT / "web" / "public" / "data" / "fact_vectors.json"
    if not path.exists():
        return None
    v = json.loads(path.read_text())
    raw = base64.b64decode(v["b64"])
    d = v["dims"]
    rows = {fid: [b - 256 if b > 127 else b for b in raw[i * d:(i + 1) * d]] for i, fid in enumerate(v["ids"])}
    return {"model": v["model"], "dims": d, "rows": rows}


def _post(url, body, key, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def select(question, history, facts, months, latest, vectors=None, key=None):
    """The facts to send for this question: hybrid search, reranked, plus everything the question names."""
    t0 = time.time()
    query = " \n ".join(list(history)[-1:] + [question])
    ent = entities(query, months, latest)
    by_id = {f["id"]: f for f in facts}
    texts = [fact_text(f) for f in facts]
    kw = _bm25([_tokens(f"{re.sub(r'[._]', ' ', f['id'])} {t}") for f, t in zip(facts, texts)], query)
    sem = None
    if vectors and key:
        try:
            q = _post(EMBED_URL, {"model": vectors["model"], "input": [query], "input_type": "query",
                                  "encoding_format": "float", "dimensions": vectors["dims"]}, key, EMBED_S)["data"][0]["embedding"]
            n = math.sqrt(sum(x * x for x in q)) or 1.0
            sem = [sum(a * b for a, b in zip(vectors["rows"][f["id"]], q)) / n / 127 if f["id"] in vectors["rows"] else -1
                   for f in facts]
        except Exception:
            sem = None  # slow or down: keyword search alone

    def ranks(scores):
        order = sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])
        return {i: k for k, i in enumerate(order)}
    kr, sr = ranks(kw), ranks(sem) if sem else {}
    fused = [(1 / (60 + kr[i]) if i in kr else 0) + (1 / (60 + sr[i]) if i in sr else 0) for i in range(len(facts))]
    for i, f in enumerate(facts):
        m = re.match(r"^m(\d{6})\.([a-z_]+)\.(.+)$", f["id"])
        if m:
            fused[i] += (0.01 if int(m[1]) in ent["months"] else 0) + (0.01 if m[2] in ent["banks"] else 0) \
                + (0.005 if m[3] in ent["cols"] else 0)
    pool = sorted((i for i, s in enumerate(fused) if s > 0), key=lambda i: -fused[i])[:POOL]
    chosen, reranked = pool[:KEEP], False
    if key and len(pool) > KEEP:
        try:
            out = _post(RERANK_URL, {"model": RERANK_MODEL, "query": {"text": query},
                                     "passages": [{"text": texts[i]} for i in pool], "truncate": "END"}, key, RERANK_S)
            chosen, reranked = [pool[r["index"]] for r in out["rankings"][:KEEP]], True
        except Exception:
            pass  # keep the fused order

    ids = {facts[i]["id"] for i in chosen}
    ids |= {f["id"] for f in facts if re.match(r"^(definition|coverage|headline|movement|old_definition)\.", f["id"])}
    named = ent["months"] or ([latest] if ent["banks"] or ent["cols"] or ent["ranking"] else [])
    for m in named:
        for b in BANK_WORDS:
            if f"m{m}.{b}.NPS" in by_id:
                ids.add(f"m{m}.{b}.NPS")
            if b in ent["banks"]:
                ids |= {f["id"] for f in facts if f["id"].startswith(f"m{m}.{b}.")}
            ids |= {f"m{m}.{b}.{c}" for c in ent["cols"] if f"m{m}.{b}.{c}" in by_id}
        ids |= {f["id"] for f in facts if f["id"].startswith(f"m{m}.check.") or f["id"] == f"m{m}.status"}
        if ent["ranking"]:
            ids |= {f"m{m}.ranking.{c}" for c in (ent["cols"] or ["NPS"]) if f"m{m}.ranking.{c}" in by_id}
    if ent["banks"] and not ent["months"]:
        ids |= {f"m{m}.{b}.NPS" for b in ent["banks"] for m in months if f"m{m}.{b}.NPS" in by_id}
    return {"facts": [f for f in facts if f["id"] in ids], "entities": ent, "semantic": sem is not None,
            "reranked": reranked, "seconds": round(time.time() - t0, 2)}
