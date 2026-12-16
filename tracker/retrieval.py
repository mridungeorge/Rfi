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
