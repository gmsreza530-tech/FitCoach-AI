import hmac
import logging
import os
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from gms_ai.storage import enqueue_task, get_task, init_db, list_tasks
from gms_ai.worker import TaskWorker

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("gms_ai.service")

worker = TaskWorker()
scheduler = BackgroundScheduler(timezone="UTC")


class TaskRequest(BaseModel):
    task: str = Field(min_length=3, max_length=10000)
    max_attempts: int = Field(default=3, ge=1, le=5)


def require_api_key(x_gms_api_key: str = Header(default="")) -> None:
    expected = os.getenv("GMS_API_KEY", "").strip()
    if len(expected) < 32 or not hmac.compare_digest(x_gms_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def schedule_daily_review() -> None:
    task = os.getenv("GMS_DAILY_TASK", "").strip()
    if task:
        task_id = enqueue_task(task)
        log.info("Scheduled daily task %s", task_id)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if len(os.getenv("GMS_API_KEY", "").strip()) < 32:
        raise RuntimeError("Set a random GMS_API_KEY with at least 32 characters before starting.")
    init_db()
    worker.start()
    daily_task = os.getenv("GMS_DAILY_TASK", "").strip()
    if daily_task:
        hour = int(os.getenv("GMS_DAILY_TASK_HOUR_UTC", "7"))
        if not 0 <= hour <= 23:
            raise RuntimeError("GMS_DAILY_TASK_HOUR_UTC must be between 0 and 23.")
        scheduler.add_job(
            schedule_daily_review,
            CronTrigger(hour=hour, minute=0, timezone="UTC"),
            id="daily-business-review",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        worker.stop()


app = FastAPI(title="GMS AI Runtime", version="0.2.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "gms-ai-runtime"}


@app.post("/tasks", dependencies=[Depends(require_api_key)], status_code=202)
def create_task(payload: TaskRequest) -> dict:
    task_id = enqueue_task(payload.task, payload.max_attempts)
    return {"task_id": task_id, "status": "queued"}


@app.get("/tasks", dependencies=[Depends(require_api_key)])
def tasks(limit: int = 50) -> dict:
    return {"tasks": list_tasks(limit)}


@app.get("/tasks/{task_id}", dependencies=[Depends(require_api_key)])
def task_detail(task_id: str) -> dict:
    item = get_task(task_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return item
