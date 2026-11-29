"""SQLite connection and schema migrations."""

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "hangul.db"

# Each entry is one migration; never edit an entry once committed, append a new one.
MIGRATIONS = [
    """
    CREATE TABLE texts (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        source TEXT,
        body TEXT NOT NULL,
        word_count INTEGER NOT NULL,
        position INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE words (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL DEFAULT 'word' CHECK (kind IN ('word', 'phrase')),
        lemma TEXT NOT NULL,
        pos TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'new'
            CHECK (status IN ('new', 'learning', 'known', 'ignored')),
        meaning TEXT,
        notes TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (kind, lemma, pos)
    );
    """,
    """
    CREATE TABLE llm_cache (
        key TEXT PRIMARY KEY,
        response TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """,
    """
    -- Claude's full explanation (JSON), for the Words page and review cards.
    ALTER TABLE words ADD COLUMN details TEXT;
    -- Sentences a saved word was met in; cloze cards are made from these.
    CREATE TABLE contexts (
        id INTEGER PRIMARY KEY,
        word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
        text_id INTEGER REFERENCES texts(id) ON DELETE SET NULL,
        surface TEXT NOT NULL,
        sentence TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (word_id, sentence)
    );
    """,
    """
    -- A Korean text made by translating an English one. Its text row holds the Korean so far.
    CREATE TABLE translations (
        text_id INTEGER PRIMARY KEY REFERENCES texts(id) ON DELETE CASCADE,
        source_id INTEGER REFERENCES texts(id) ON DELETE SET NULL,  -- the English original
        level TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'done', 'failed')),
        guide TEXT,  -- JSON, once Claude has written it
        conversation TEXT NOT NULL DEFAULT '[]',  -- JSON: every turn so far, sent with each batch
        batches_done INTEGER NOT NULL DEFAULT 0,
        batch_count INTEGER NOT NULL,
        usage TEXT NOT NULL DEFAULT '[]',  -- JSON: token counts per call, to check caching
        error TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    -- Paragraph n of the English, and of the Korean text.
    CREATE TABLE translated_paragraphs (
        text_id INTEGER NOT NULL REFERENCES translations(text_id) ON DELETE CASCADE,
        n INTEGER NOT NULL,
        batch INTEGER NOT NULL,
        en TEXT NOT NULL,
        ko TEXT,  -- null until translated
        refused INTEGER NOT NULL DEFAULT 0,  -- Claude declined: the Korean text shows the English
        PRIMARY KEY (text_id, n)
    );
    """,
]


def db_path() -> Path:
    return Path(os.environ.get("HANGUL_DB", DEFAULT_DB))


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # FastAPI may run a dependency and its endpoint on different threads.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
        conn.executescript(script)
        conn.execute(f"PRAGMA user_version = {number}")
    conn.commit()


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
