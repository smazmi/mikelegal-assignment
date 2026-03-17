"""
Background Task Runner
======================
Uses Python's built-in `concurrent.futures.ThreadPoolExecutor` — no Celery
or Redis dependency needed for this scope. The caller gets an instant response
and the notification runs in a daemon thread.

To swap in Celery later: replace `enqueue_notification` to call `.delay()`.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

from app.services.notification_service import send_significant_change_notification

logger = logging.getLogger(__name__)

# Single shared executor; daemon=True so threads don't block shutdown
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="notif-worker")


def enqueue_notification(
    document_id: int,
    document_title: str,
    version_number: int,
    changed_by: str,
    change_ratio: float,
    summary: str,
) -> None:
    """Non-blocking: submits notification to thread pool and returns immediately."""
    future = _executor.submit(
        send_significant_change_notification,
        document_id=document_id,
        document_title=document_title,
        version_number=version_number,
        changed_by=changed_by,
        change_ratio=change_ratio,
        summary=summary,
    )
    future.add_done_callback(_log_errors)


def _log_errors(future):
    exc = future.exception()
    if exc:
        logger.error("Notification task failed: %s", exc, exc_info=exc)
