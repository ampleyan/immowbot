import json
import logging
import os
import queue
import threading
import time
from collections import deque
from datetime import datetime, timezone

from src.buyer.property_store import PropertyStore
from src.scraper_manager import ScraperManager


BACKUP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "backups"))


def _save_listings_backup(store, run_id, transaction_type="sale", user_id=None):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    listings = store.latest_listings(transaction_type, user_id)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
    path = os.path.join(BACKUP_DIR, f"{timestamp}_run-{run_id}.json")
    with open(path, "w", encoding="utf-8") as backup_file:
        json.dump(listings, backup_file, ensure_ascii=False, indent=2, default=str)


def start_collection_worker(job, store_dsn, search_id, selected_listings=None, transaction="sale"):
    """Start one full or selected collection with shared run lifecycle handling."""
    cancel_event = job["cancel_event"]
    progress_queue = queue.Queue()
    selected_count = len(selected_listings) if selected_listings is not None else 0

    def worker(store_dsn, search_id, selected, cancel, progress):
        store = None

        def on_translate(done, total, current):
            if done >= total:
                job["translation"] = None
            else:
                job["translation"] = {"total": total, "done": done, "current": current}

        try:
            from src.buyer.collector import run_collection, run_selected_collection

            store = PropertyStore(store_dsn)
            manager = ScraperManager()
            if selected is None:
                run_id = run_collection(
                    store,
                    search_id,
                    manager,
                    on_progress=progress.put,
                    should_cancel=cancel.is_set,
                    on_translate_progress=on_translate,
                )
            else:
                run_id = run_selected_collection(
                    store,
                    search_id,
                    manager,
                    selected,
                    on_progress=progress.put,
                    should_cancel=cancel.is_set,
                    on_translate_progress=on_translate,
                )
            job["run_id"] = run_id
            progress.put({"status": store.get_run(run_id)["status"]})
            _save_listings_backup(store, run_id, transaction, job.get("user_id"))
        except Exception as exc:
            progress.put({"status": "error", "error": str(exc)})
        finally:
            job["translation"] = None
            if store is not None:
                store.close()

    thread = threading.Thread(
        target=worker,
        args=(store_dsn, search_id, selected_listings, cancel_event, progress_queue),
        daemon=True,
    )
    job.update({
        "thread": thread,
        "cancel_event": cancel_event,
        "progress_queue": progress_queue,
        "selected": selected_count,
        "transaction": transaction,
        "progress": {"checked": 0, "saved": 0, "failed": 0, "status": "running", "phase": "starting"},
    })
    thread.start()
    return thread


class CollectionQueue:
    """One FIFO collector in the production API process."""

    def __init__(self):
        self._lock = threading.Lock()
        self._pending = deque()
        self._active = None
        self._latest = {}
        self._runner = None

    def submit(self, user_id, dsn, search_id, transaction, selections=None, on_complete=None):
        with self._lock:
            key = (user_id, transaction)
            previous = self._latest.get(key)
            if previous is not None and (previous is self._active or previous in self._pending):
                raise ValueError("You already have a search running or queued in this workspace.")
            job = {
                "user_id": user_id, "transaction": transaction, "started_at": time.time(),
                "cancel_event": threading.Event(), "progress": {"status": "queued"},
                "selected": len(selections or []), "translation": None,
                "dsn": dsn, "search_id": search_id, "selections": selections,
                "on_complete": on_complete,
            }
            self._pending.append(job)
            self._latest[key] = job
            if self._runner is None:
                self._runner = threading.Thread(target=self._run, daemon=True)
                self._runner.start()
            return job["started_at"]

    def _run(self):
        while True:
            with self._lock:
                if not self._pending:
                    self._runner = None
                    return
                job = self._pending.popleft()
                self._active = job
                job["progress"] = {"status": "running", "phase": "starting"}
            try:
                thread = start_collection_worker(
                    job, job["dsn"], job["search_id"], job["selections"], job["transaction"]
                )
                thread.join()
            except Exception:
                job["progress"] = {"status": "error", "phase": "error"}
            finally:
                with self._lock:
                    self._consume_progress(job)
                    job["finished_at"] = time.time()
                    self._active = None
            if job.get("on_complete") and job.get("run_id"):
                try:
                    job["on_complete"](job)
                except Exception:
                    logging.getLogger("immowbot.automation").exception("Run completion hook failed")

    @staticmethod
    def _consume_progress(job):
        progress_queue = job.get("progress_queue")
        if progress_queue:
            while True:
                try:
                    job["progress"].update(progress_queue.get_nowait())
                except queue.Empty:
                    break

    def snapshot(self, user_id, transaction):
        with self._lock:
            job = self._latest.get((user_id, transaction))
            if job is None:
                return None
            self._consume_progress(job)
            position = next((i for i, pending in enumerate(self._pending, 1) if pending is job), None)
            return {
                "alive": self._active is job,
                "queued": position is not None,
                "queue_position": position,
                "transaction": job["transaction"],
                "started_at": job["started_at"],
                "finished_at": job.get("finished_at"),
                "selected": job["selected"],
                "cancelling": self._active is job and job["cancel_event"].is_set(),
                "translation": dict(job["translation"]) if job["translation"] else None,
                **job["progress"],
            }

    def cancel(self, user_id, transaction):
        with self._lock:
            job = self._latest.get((user_id, transaction))
            if job is None:
                return False
            if self._active is job:
                job["cancel_event"].set()
                return True
            if job in self._pending:
                self._pending.remove(job)
                job["progress"] = {"status": "cancelled", "phase": "cancelled"}
                job["finished_at"] = time.time()
                return True
            return False

    def busy(self):
        with self._lock:
            return self._active is not None or bool(self._pending)
