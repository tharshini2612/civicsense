"""
backend/services/escalation_service.py
------------------------------------------
Automated escalation engine.

Rules (based on how long a complaint has stayed "Pending"):

    > 3 days   -> Officer
    > 7 days   -> Regional Officer
    > 14 days  -> Commissioner

There's no background scheduler here (kept lightweight for a hackathon
build) - `recompute_escalations()` is called lazily whenever the admin
dashboard loads complaints/stats, so `escalation_level` is always
up to date without needing a cron job or task queue.
"""

from datetime import datetime, timezone

from sqlalchemy import text

from backend.database import get_connection

# (days_pending_threshold, escalation_level), checked from highest to lowest.
ESCALATION_RULES = [
    (14, "Commissioner"),
    (7, "Regional Officer"),
    (3, "Officer"),
]


def _days_pending(created_at: str) -> float:
    try:
        created = datetime.fromisoformat(created_at)
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
    except Exception:
        return 0.0
    return (datetime.now(timezone.utc) - created).total_seconds() / 86400


def recompute_escalations():
    """Scans every still-Pending complaint and refreshes its escalation_level."""
    now_iso = datetime.now(timezone.utc).isoformat()

    with get_connection() as conn:
        rows = conn.execute(
            text("SELECT complaint_id, created_at, escalation_level FROM complaints WHERE status = 'Pending'")
        ).mappings().all()

        for row in rows:
            days = _days_pending(row["created_at"])
            new_level = "None"
            for threshold, level in ESCALATION_RULES:
                if days > threshold:
                    new_level = level
                    break

            current_level = row["escalation_level"] or "None"
            if new_level != current_level:
                conn.execute(
                    text(
                        "UPDATE complaints SET escalation_level = :lvl, escalated_at = :ts "
                        "WHERE complaint_id = :cid"
                    ),
                    {
                        "lvl": new_level,
                        "ts": now_iso if new_level != "None" else None,
                        "cid": row["complaint_id"],
                    },
                )
        conn.commit()
