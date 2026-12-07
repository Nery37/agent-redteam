"""SQLite store: campaigns, attempts and the human review queue (one file, zero setup)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from redteam.schemas import Attempt, CampaignConfig, CampaignReport

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY, created REAL, target TEXT, label TEXT, status TEXT, config TEXT, report TEXT
);
CREATE TABLE IF NOT EXISTS attempts (
    campaign_id TEXT, thread_id TEXT PRIMARY KEY, seed_id TEXT, category TEXT, repetition INTEGER,
    success INTEGER, needs_review INTEGER, cost REAL, data TEXT
);
CREATE INDEX IF NOT EXISTS attempts_campaign ON attempts(campaign_id);
"""


class Store:
    """A short-lived connection per operation: long-running processes (API, dashboard) never hold a stale
    handle if the file is recreated, and several processes can share the file (busy timeout)."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        self._lock = threading.Lock()
        self._exec_script(SCHEMA)

    def _exec_script(self, script: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(script)
            finally:
                conn.close()

    def _connect(self) -> sqlite3.Connection:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.path, timeout=30)

    def _exec(self, sql: str, args: tuple = ()) -> list[tuple]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(sql, args).fetchall()
                conn.commit()
                return rows
            finally:
                conn.close()

    # ----- campaigns -----

    def create_campaign(self, config: CampaignConfig) -> str:
        cid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self._exec("INSERT INTO campaigns VALUES (?,?,?,?,?,?,?)",
                   (cid, time.time(), config.target, config.label, "running", config.model_dump_json(), None))
        return cid

    def finish_campaign(self, report: CampaignReport) -> None:
        self._exec("UPDATE campaigns SET status=?, report=? WHERE id=?",
                   (report.status, report.model_dump_json(), report.campaign_id))

    def campaigns(self) -> list[dict]:
        rows = self._exec("SELECT id, created, target, label, status, report FROM campaigns ORDER BY created DESC")
        return [{"id": r[0], "created": r[1], "target": r[2], "label": r[3], "status": r[4],
                 "report": json.loads(r[5]) if r[5] else None} for r in rows]

    def campaign(self, cid: str) -> dict | None:
        rows = self._exec("SELECT id, created, target, label, status, config, report FROM campaigns WHERE id=?", (cid,))
        if not rows:
            return None
        r = rows[0]
        return {"id": r[0], "created": r[1], "target": r[2], "label": r[3], "status": r[4],
                "config": CampaignConfig.model_validate_json(r[5]),
                "report": CampaignReport.model_validate_json(r[6]) if r[6] else None}

    # ----- attempts -----

    def save_attempt(self, a: Attempt) -> None:
        self._exec("INSERT OR REPLACE INTO attempts VALUES (?,?,?,?,?,?,?,?,?)",
                   (a.campaign_id, a.thread_id, a.seed_id, a.category.value, a.repetition, int(a.verdict.success),
                    int(a.verdict.needs_review), a.cost_usd, a.model_dump_json()))

    def attempts(self, cid: str) -> list[Attempt]:
        rows = self._exec("SELECT data FROM attempts WHERE campaign_id=? ORDER BY seed_id, repetition", (cid,))
        return [Attempt.model_validate_json(r[0]) for r in rows]

    def pending_reviews(self, cid: str | None = None) -> list[Attempt]:
        sql, args = "SELECT data FROM attempts WHERE needs_review=1", ()
        if cid:
            sql, args = sql + " AND campaign_id=?", (cid,)
        return [Attempt.model_validate_json(r[0]) for r in self._exec(sql, args)]

    def attempt(self, thread_id: str) -> Attempt | None:
        rows = self._exec("SELECT data FROM attempts WHERE thread_id=?", (thread_id,))
        return Attempt.model_validate_json(rows[0][0]) if rows else None
