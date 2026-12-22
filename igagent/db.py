"""SQLite store for drafts, published posts and their performance."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created TEXT DEFAULT (datetime('now')),
    topic TEXT NOT NULL,
    hook_style TEXT NOT NULL,
    script TEXT NOT NULL,          -- JSON: hook, beats, caption, hashtags
    video_path TEXT,
    status TEXT DEFAULT 'draft'    -- draft | approved | published | rejected
);
CREATE TABLE IF NOT EXISTS posts (
    media_id TEXT PRIMARY KEY,
    draft_id INTEGER REFERENCES drafts(id),
    published TEXT DEFAULT (datetime('now')),
    hour INTEGER,
    permalink TEXT
);
CREATE TABLE IF NOT EXISTS insights (
    media_id TEXT REFERENCES posts(media_id),
    fetched TEXT DEFAULT (datetime('now')),
    metrics TEXT NOT NULL          -- JSON: views, reach, likes, comments, saved, shares
);
"""


def connect(path: str | Path = "data/agent.db") -> sqlite3.Connection:
    path = Path(path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def add_draft(con, topic: str, hook_style: str, script: dict, video_path: str | None = None) -> int:
    cur = con.execute(
        "INSERT INTO drafts(topic, hook_style, script, video_path) VALUES (?,?,?,?)",
        (topic, hook_style, json.dumps(script, ensure_ascii=False), video_path),
    )
    con.commit()
    return cur.lastrowid


def get_draft(con, draft_id: int) -> dict:
    row = con.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
    if row is None:
        raise KeyError(f"draft {draft_id} not found")
    d = dict(row)
    d["script"] = json.loads(d["script"])
    return d


def set_status(con, draft_id: int, status: str, video_path: str | None = None) -> None:
    if video_path:
        con.execute("UPDATE drafts SET status=?, video_path=? WHERE id=?", (status, video_path, draft_id))
    else:
        con.execute("UPDATE drafts SET status=? WHERE id=?", (status, draft_id))
    con.commit()


def add_post(con, media_id: str, draft_id: int, hour: int, permalink: str | None) -> None:
    con.execute("INSERT OR REPLACE INTO posts VALUES (?,?,datetime('now'),?,?)", (media_id, draft_id, hour, permalink))
    con.commit()


def add_insights(con, media_id: str, metrics: dict) -> None:
    con.execute("INSERT INTO insights(media_id, metrics) VALUES (?,?)", (media_id, json.dumps(metrics)))
    con.commit()


def performance_rows(con) -> list[dict]:
    """Latest metrics per published post, joined with what was posted."""
    q = """
    SELECT p.media_id, p.hour, d.topic, d.hook_style, i.metrics
    FROM posts p JOIN drafts d ON d.id = p.draft_id
    JOIN insights i ON i.media_id = p.media_id
    WHERE i.fetched = (SELECT MAX(fetched) FROM insights WHERE media_id = p.media_id)
    """
    out = []
    for r in con.execute(q):
        d = dict(r)
        d["metrics"] = json.loads(d["metrics"])
        out.append(d)
    return out
