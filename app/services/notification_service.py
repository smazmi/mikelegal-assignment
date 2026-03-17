"""
Notification Service
====================
Deliberately thin — the actual heavy lifting (email SMTP, Slack webhook, etc.)
is wired up here. For now we log to stdout so it's easy to verify in tests
and swap in a real transport later without changing callers.
"""

import logging

logger = logging.getLogger(__name__)


def send_significant_change_notification(
    document_id: int,
    document_title: str,
    version_number: int,
    changed_by: str,
    change_ratio: float,
    summary: str,
) -> None:
    """
    Called from a background thread/task so the HTTP response is never blocked.
    Replace the logger calls below with real email / webhook logic.
    """
    logger.info(
        "[NOTIFICATION] Significant change detected in document '%s' (id=%d). "
        "Version %d uploaded by '%s'. Change ratio: %.1f%%. Summary: %s",
        document_title,
        document_id,
        version_number,
        changed_by,
        change_ratio * 100,
        summary,
    )
    # --- Swap in real transport here ---
    # e.g. send_email(to="lawyers@firm.com", subject=..., body=...)
    # e.g. post_to_slack(webhook_url=..., message=...)
