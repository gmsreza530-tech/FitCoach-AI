import logging
import os
import threading
import time

from gms_ai.graph import run_business_task
from gms_ai.storage import claim_task, complete_task, fail_task

log = logging.getLogger("gms_ai.worker")


class TaskWorker:
    def __init__(self) -> None:
        self.poll_seconds = max(1, int(os.getenv("GMS_WORKER_POLL_SECONDS", "5")))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="gms-task-worker", daemon=True)
        self._thread.start()
        log.info("GMS task worker started")

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                task = claim_task()
                if task is None:
                    self._stop.wait(self.poll_seconds)
                    continue
                try:
                    result = run_business_task(task["task"])
                    complete_task(task["id"], result)
                    log.info("Task %s completed", task["id"])
                except Exception as exc:
                    log.exception("Task %s failed", task["id"])
                    fail_task(task, f"{type(exc).__name__}: {exc}")
            except Exception:
                log.exception("Worker loop error")
                time.sleep(self.poll_seconds)
