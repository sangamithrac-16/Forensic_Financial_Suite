"""
Celery application — Redis as broker and result backend.
"""
from __future__ import annotations

import os
import sys

# Ensure the root project directory is on the PYTHONPATH
root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from dotenv import load_dotenv
load_dotenv()

from celery import Celery  # type: ignore

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "fis_worker",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,              # re-queue on worker crash
    worker_prefetch_multiplier=1,     # one task at a time per worker thread
    result_expires=86_400,            # 24h result TTL
)
