"""Production queue sketch.

Install celery + redis and move run_task-style logic into this worker for durable jobs.
"""

import os

from celery import Celery

celery_app = Celery(
    "smart_filter",
    broker=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    backend=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
)


@celery_app.task(name="process_content_task")
def process_content_task(task_id: str):
    """Load a task from PostgreSQL, process it, and save the result.

    Steps:
    1. Mark task as extracting.
    2. Extract YouTube/article content.
    3. Chunk long text if needed.
    4. Call LLM.
    5. Save result and mark completed.
    6. On failure, mark failed and refund credits if appropriate.
    """
    raise NotImplementedError("Wire this to your SQLAlchemy repositories for production.")
