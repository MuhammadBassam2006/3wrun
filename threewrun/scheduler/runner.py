"""Background scheduler (Feature 6).

A daemon thread checks the jobs table every ~30s. For each due job it runs the
agent on the job prompt and delivers the result to the target connector/chat via
that connector's send(). Jobs are stored in SQLite (MemoryStore).
"""
from __future__ import annotations

import datetime as _dt
import threading
import time

from .cron import is_due


class Scheduler:
    def __init__(self, agent, store, connectors: dict):
        """connectors: {surface_name: Connector} for delivering results."""
        self.agent = agent
        self.store = store
        self.connectors = connectors
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def add_job(self, prompt: str, cron: str, surface: str, chat_id: str) -> int:
        return self.store.add_job(prompt, cron, surface, chat_id)

    def _tick(self) -> None:
        now = _dt.datetime.now()
        for job in self.store.list_jobs():
            if is_due(job["cron"], now, job["last_run"]):
                self.store.mark_job_run(job["id"], time.time())
                self._fire(job)

    def _fire(self, job: dict) -> None:
        try:
            reply = self.agent.run(
                job["prompt"], surface=job["surface"], chat_id=job["chat_id"]
            )
        except Exception as e:
            reply = f"(scheduled job failed: {e})"
        conn = self.connectors.get(job["surface"])
        if conn is not None:
            conn.send(job["chat_id"], reply)

    def start(self) -> None:
        def loop():
            while not self._stop.wait(30):
                try:
                    self._tick()
                except Exception as e:  # keep the scheduler alive
                    print(f"[scheduler] tick error: {e}")

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
