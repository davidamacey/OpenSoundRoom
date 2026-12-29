"""The Celery application of every worker.

* ``celery -A opensoundroom.workers.app worker -Q gpu.music`` (or ``gpu.effects``, ``gpu.stable``)
* ``celery -A opensoundroom.workers.app worker -Q download`` fetches the models
* ``celery -A opensoundroom.workers.app worker -Q io,upkeep -B -s /tmp/beat`` runs the imports and,
  as the only one with ``-B``, the sweep

The threads pool keeps everything in one process, so an engine and its warm child live between jobs
and the worker's signals reach them. The settings are read when the configuration is first used.

Provenance: the shape of OpenPapers' backend/openpapers/pipeline/celery_app.py (commit 18bf766).
"""

from __future__ import annotations

from typing import Any

from celery import Celery

from ..settings import Settings

SWEEP_TASK = "opensoundroom.sweep"
SWEEP_EVERY_S = 30
UPKEEP_QUEUE = "upkeep"


def _configuration() -> dict[str, Any]:
    return {
        "broker_url": Settings().redis_url,
        "broker_connection_retry_on_startup": True,
        "worker_pool": "threads",
        # One thread for the job and one for what comes in meanwhile.
        "worker_concurrency": 2,
        "worker_prefetch_multiplier": 1,
        "task_ignore_result": True,
        "task_routes": {SWEEP_TASK: {"queue": UPKEEP_QUEUE}},
        # A sweep that no worker took before the next one is dropped, so none pile up.
        "beat_schedule": {
            "sweep": {
                "task": SWEEP_TASK,
                "schedule": SWEEP_EVERY_S,
                "options": {"expires": SWEEP_EVERY_S},
            }
        },
    }


app = Celery("opensoundroom", include=["opensoundroom.workers.tasks"])
app.add_defaults(_configuration)
