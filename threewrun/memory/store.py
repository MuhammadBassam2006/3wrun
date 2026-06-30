"""Persistent memory + session storage, backed by SQLite (Feature 2 + sessions).

Stores facts/preferences (searchable, FTS5 when available) and conversation
messages keyed by (surface, chat_id) so memory is shared across chat surfaces.
Scheduled cron jobs also live here (Feature 6) to keep one DB file.
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path


class MemoryStore:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: the scheduler thread and gateway share one store.
        # ponytail: a single connection with a process-wide lock. Ceiling: not for
        # high concurrency. Upgrade path: connection-per-thread or a real DB.
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.fts = self._detect_fts5()
        self._init_schema()

    def _detect_fts5(self) -> bool:
        try:
            self.conn.execute("CREATE VIRTUAL TABLE _fts_probe USING fts5(x)")
            self.conn.execute("DROP TABLE _fts_probe")
            return True
        except sqlite3.OperationalError:
            return False

    def _init_schema(self) -> None:
        c = self.conn
        c.execute(
            """CREATE TABLE IF NOT EXISTS facts(
                id INTEGER PRIMARY KEY,
                key TEXT, value TEXT NOT NULL,
                created REAL NOT NULL)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY,
                surface TEXT NOT NULL, chat_id TEXT NOT NULL,
                role TEXT NOT NULL, content TEXT NOT NULL,
                created REAL NOT NULL)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS jobs(
                id INTEGER PRIMARY KEY,
                prompt TEXT NOT NULL, cron TEXT NOT NULL,
                surface TEXT NOT NULL, chat_id TEXT NOT NULL,
                last_run REAL NOT NULL DEFAULT 0,
                enabled INTEGER NOT NULL DEFAULT 1)"""
        )
        if self.fts:
            c.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts "
                "USING fts5(value, content='facts', content_rowid='id')"
            )
        c.commit()

    # ---- facts ----
    def add_fact(self, value: str, key: str | None = None) -> int:
        cur = self.conn.execute(
            "INSERT INTO facts(key, value, created) VALUES(?,?,?)",
            (key, value, time.time()),
        )
        if self.fts:
            self.conn.execute(
                "INSERT INTO facts_fts(rowid, value) VALUES(?,?)",
                (cur.lastrowid, value),
            )
        self.conn.commit()
        return cur.lastrowid

    def search_facts(self, query: str, limit: int = 5) -> list[str]:
        if self.fts and query.strip():
            # Quote the query as a single FTS phrase to avoid syntax errors on
            # punctuation in user input.
            phrase = '"' + query.replace('"', '""') + '"'
            try:
                rows = self.conn.execute(
                    "SELECT value FROM facts_fts WHERE facts_fts MATCH ? "
                    "ORDER BY rank LIMIT ?",
                    (phrase, limit),
                ).fetchall()
                return [r["value"] for r in rows]
            except sqlite3.OperationalError:
                pass  # fall through to LIKE
        rows = self.conn.execute(
            "SELECT value FROM facts WHERE value LIKE ? "
            "ORDER BY created DESC LIMIT ?",
            (f"%{query}%", limit),
        ).fetchall()
        return [r["value"] for r in rows]

    def all_facts(self, limit: int = 50) -> list[str]:
        rows = self.conn.execute(
            "SELECT value FROM facts ORDER BY created DESC LIMIT ?", (limit,)
        ).fetchall()
        return [r["value"] for r in rows]

    # ---- conversation history ----
    def add_message(self, surface: str, chat_id: str, role: str, content: str) -> None:
        self.conn.execute(
            "INSERT INTO messages(surface, chat_id, role, content, created) "
            "VALUES(?,?,?,?,?)",
            (surface, str(chat_id), role, content, time.time()),
        )
        self.conn.commit()

    def history(self, surface: str, chat_id: str, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT role, content FROM messages WHERE surface=? AND chat_id=? "
            "ORDER BY id DESC LIMIT ?",
            (surface, str(chat_id), limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    # ---- jobs (Feature 6) ----
    def add_job(self, prompt: str, cron: str, surface: str, chat_id: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO jobs(prompt, cron, surface, chat_id) VALUES(?,?,?,?)",
            (prompt, cron, surface, str(chat_id)),
        )
        self.conn.commit()
        return cur.lastrowid

    def list_jobs(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE enabled=1 ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_job_run(self, job_id: int, when: float) -> None:
        self.conn.execute("UPDATE jobs SET last_run=? WHERE id=?", (when, job_id))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
