"""One SQLite file per local installation. Source deletion cascades to study data."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .documents import extract

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "samples" / "Machine Learning Essentials.pdf"
DB = Path(os.getenv("STUDYMATE_HOME", ROOT / "data")) / "study.sqlite3"


@contextmanager
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=12)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS documents(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, total INTEGER, readable INTEGER,
          demo INTEGER, created REAL, pages TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS challenges(
          id TEXT PRIMARY KEY, doc TEXT REFERENCES documents ON DELETE CASCADE,
          card TEXT, topic TEXT, mode TEXT, solution TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS attempts(
          id TEXT PRIMARY KEY REFERENCES challenges ON DELETE CASCADE,
          correct INTEGER NOT NULL, stamp REAL NOT NULL, seconds REAL);
        CREATE TABLE IF NOT EXISTS history(
          id INTEGER PRIMARY KEY, scope TEXT, question TEXT, response TEXT, stamp REAL);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY);
        CREATE INDEX IF NOT EXISTS by_time ON attempts(stamp);
        """)
        if not db.execute("SELECT 1 FROM meta WHERE key='started'").fetchone():
            add_document(db, DEMO.name, DEMO.read_bytes(), demo=True)
            db.execute("INSERT INTO meta VALUES ('started')")
        db.execute(
            """DELETE FROM challenges WHERE created < ?
                      AND NOT EXISTS (SELECT 1 FROM attempts a WHERE a.id=challenges.id)""",
            (time.time() - 7 * 86400,),
        )


def add_document(db, name, data, ocr=False, demo=False):
    key = hashlib.sha256(data).hexdigest()[:24]
    if db.execute("SELECT 1 FROM documents WHERE id=?", (key,)).fetchone():
        return {"id": key, "duplicate": True}
    pages, total = extract(name, data, ocr)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    used = db.execute("SELECT coalesce(sum(length(pages)),0) FROM documents").fetchone()[0]
    encoded = json.dumps(pages, ensure_ascii=False)
    if used + len(encoded) > 4_000_000:
        raise ValueError("This workspace is full. Remove an old source before adding more.")
    result = db.execute(
        "INSERT OR IGNORE INTO documents VALUES(?,?,?,?,?,?,?)",
        (key, name, total, len(pages), int(demo), time.time(), encoded),
    )
    return {"id": key, "duplicate": result.rowcount == 0, "skipped": total - len(pages)}


def load_pages(db, ids):
    pages = []
    for idx in sorted(set(ids)):
        row = db.execute("SELECT name,pages FROM documents WHERE id=?", (idx,)).fetchone()
        if not row:
            raise ValueError("A selected source was removed. Refresh and choose another.")
        for page in json.loads(row["pages"]):
            pages.append(dict(page, doc=idx, name=row["name"]))
    if not pages:
        raise ValueError("Select at least one source.")
    return pages


def activity(db, ids):
    markers = ",".join("?" for _ in ids)
    return [
        dict(row)
        for row in db.execute(
            f"""
        SELECT c.doc,c.topic,c.card,c.mode,a.correct,a.stamp,a.seconds
        FROM attempts a JOIN challenges c ON c.id=a.id
        WHERE c.doc IN ({markers}) ORDER BY a.stamp""",
            ids,
        )
    ]
