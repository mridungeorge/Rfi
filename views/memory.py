"""Persistent chat memory: conversations, messages and saved notes, in SQLite.

Each browser gets a random private key in the page address (?u=...). Conversations and notes are
stored under that key, so bookmarking the page brings them back and other visitors cannot see them.
On Streamlit Community Cloud the file lives on the app's disk: it survives page reloads and new
visits, and is lost only when the app is rebuilt. Export and import keep a copy safe.
"""
import json
import secrets
import sqlite3
import time
from pathlib import Path

import streamlit as st

from tracker import config

DB = config.ROOT / "chat_memory.db"
KEEP_DAYS = 90  # conversations untouched for longer are deleted


def _db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS conversations (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
        dataset TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL, role TEXT NOT NULL,
        content TEXT NOT NULL, payload TEXT, created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, text TEXT NOT NULL, created REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS conv_owner ON conversations(owner);
    CREATE INDEX IF NOT EXISTS msg_conv ON messages(conversation);
    """)
    return con


def _valid(u):
    return isinstance(u, str) and len(u) == 22 and u.replace("-", "").replace("_", "").isalnum()


def owner():
    """This browser's private key. Kept in the session and in the page address (?u=...), so a bookmark
    or a reload brings the memory back. Call on every run: page changes can drop the address part."""
    u = st.session_state.get("owner")
    if not _valid(u):
        q = st.query_params.get("u", "")
        u = q if _valid(q) else secrets.token_urlsafe(16)[:22]
        st.session_state["owner"] = u
    if st.query_params.get("u") != u:
        st.query_params["u"] = u
    return u


def prune():
    cutoff = time.time() - KEEP_DAYS * 86400
    with _db() as con:
        old = [r[0] for r in con.execute("SELECT id FROM conversations WHERE updated < ?", (cutoff,))]
        con.executemany("DELETE FROM messages WHERE conversation = ?", [(i,) for i in old])
        con.executemany("DELETE FROM conversations WHERE id = ?", [(i,) for i in old])


def conversations(who):
    with _db() as con:
        return [dict(zip(("id", "title", "dataset", "updated"), r)) for r in con.execute(
            "SELECT id, title, dataset, updated FROM conversations WHERE owner = ? ORDER BY updated DESC LIMIT 50", (who,))]


def new_conversation(who, title, dataset):
    now = time.time()
    with _db() as con:
        cur = con.execute("INSERT INTO conversations (owner, title, dataset, created, updated) VALUES (?, ?, ?, ?, ?)",
                          (who, title[:80], dataset, now, now))
        return cur.lastrowid


def _mine(con, who, conv):
    return con.execute("SELECT 1 FROM conversations WHERE id = ? AND owner = ?", (conv, who)).fetchone() is not None


def messages(who, conv):
    with _db() as con:
        if not _mine(con, who, conv):
            return []
        return [{"role": r, "content": c, **(json.loads(p) if p else {})} for r, c, p in con.execute(
            "SELECT role, content, payload FROM messages WHERE conversation = ? ORDER BY id", (conv,))]


def add_message(who, conv, role, content, payload=None):
    with _db() as con:
        if not _mine(con, who, conv):
            return
        con.execute("INSERT INTO messages (conversation, role, content, payload, created) VALUES (?, ?, ?, ?, ?)",
                    (conv, role, content, json.dumps(payload, default=str) if payload else None, time.time()))
        con.execute("UPDATE conversations SET updated = ? WHERE id = ?", (time.time(), conv))


def delete_conversation(who, conv):
    with _db() as con:
        if _mine(con, who, conv):
            con.execute("DELETE FROM messages WHERE conversation = ?", (conv,))
            con.execute("DELETE FROM conversations WHERE id = ?", (conv,))


def notes(who):
    with _db() as con:
        return [dict(zip(("id", "text"), r)) for r in con.execute(
            "SELECT id, text FROM notes WHERE owner = ? ORDER BY id", (who,))]


def add_note(who, text):
    text = " ".join(str(text).split())[:300]
    if text:
        with _db() as con:
            if con.execute("SELECT COUNT(*) FROM notes WHERE owner = ?", (who,)).fetchone()[0] < 20:
                con.execute("INSERT INTO notes (owner, text, created) VALUES (?, ?, ?)", (who, text, time.time()))


def delete_note(who, note):
    with _db() as con:
        con.execute("DELETE FROM notes WHERE id = ? AND owner = ?", (note, who))


def forget_everything(who):
    with _db() as con:
        ids = [r[0] for r in con.execute("SELECT id FROM conversations WHERE owner = ?", (who,))]
        con.executemany("DELETE FROM messages WHERE conversation = ?", [(i,) for i in ids])
        con.execute("DELETE FROM conversations WHERE owner = ?", (who,))
        con.execute("DELETE FROM notes WHERE owner = ?", (who,))


def export(who):
    return json.dumps({"notes": [n["text"] for n in notes(who)],
                       "conversations": [{**c, "messages": messages(who, c["id"])} for c in conversations(who)]},
                      indent=1, default=str)


def import_(who, text):
    """Restore an exported file. Only text is read; nothing in it is run."""
    d = json.loads(text)
    for n in d.get("notes", [])[:20]:
        add_note(who, str(n))
    for c in d.get("conversations", [])[:50]:
        conv = new_conversation(who, str(c.get("title", "Imported"))[:80], str(c.get("dataset", "tracker"))[:40])
        for m in c.get("messages", [])[:200]:
            if m.get("role") in ("user", "assistant"):
                extra = {k: m[k] for k in ("sources", "chart", "check", "cited", "followups", "model") if k in m}
                add_message(who, conv, m["role"], str(m.get("content", ""))[:8000], extra or None)
