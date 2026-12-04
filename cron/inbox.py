"""File a delivered report on the cron run that produced it, within the owning profile."""

import json
import time


def includes_inbox(deliver) -> bool:
    if isinstance(deliver, (list, tuple)):
        return any(includes_inbox(value) for value in deliver)
    return any(part.strip().lower() == "inbox" for part in str(deliver or "").split(","))


def validate_delivery(no_agent, deliver, failure_deliver):
    if no_agent and (includes_inbox(deliver) or includes_inbox(failure_deliver)):
        raise ValueError("Inbox delivery requires an agent run with a conversation. Choose local for a script-only job.")


def file_run(job: dict, content: str) -> str | None:
    from hermes_state_registry import acquire, release_or_close
    job_id = str(job["id"])
    root = job.get("_inbox_session_id")
    if not root or not root.startswith(f"cron_{job_id}_"):
        return "Inbox delivery could not find this execution's conversation."
    db = acquire()
    try:
        marker = {"root_id": root, "job_id": job_id, "name": str(job.get("name") or job_id),
                  "delivered_at": time.time(), "preview": content.strip()[:280]}

        def file_once(conn):
            row = conn.execute("SELECT 1 FROM sessions WHERE id = ? AND source = 'cron'", (root,)).fetchone()
            if row is None:
                return "Inbox delivery could not find this execution's conversation."
            # Retried deliveries must preserve the user's read watermark and the original ordering.
            merged = db._merge_model_config_json(conn, root, {"cron_inbox": marker}, on_missing="raise")
            conn.execute(
                """UPDATE sessions SET model_config = ?, last_read_at = 0 WHERE id = ? AND
                   CASE WHEN json_valid(model_config) THEN json_extract(model_config, '$.cron_inbox.root_id') END IS NOT ?""",
                (merged, root, root),
            )
            return None

        return db._execute_write(file_once)
    finally:
        release_or_close(db)


def list_items(db, limit: int = 40, offset: int = 0) -> dict:
    size = min(100, max(1, limit))
    # A continuation may copy model_config. Only the original row owns the receipt.
    rows = db._read_all(
        """SELECT id, last_read_at, json_extract(model_config, '$.cron_inbox') AS receipt
           FROM sessions WHERE archived = 0 AND
             CASE WHEN json_valid(model_config) THEN json_extract(model_config, '$.cron_inbox.root_id') END = id
           ORDER BY json_extract(model_config, '$.cron_inbox.delivered_at') DESC, id DESC LIMIT ? OFFSET ?""",
        (size + 1, max(0, offset)),
    )
    items = []
    for row in rows[:size]:
        marker = json.loads(row["receipt"])
        items.append({"session_id": row["id"], "job_id": marker["job_id"], "name": marker["name"],
                      "preview": marker["preview"], "delivered_at": marker["delivered_at"],
                      "unread": (row["last_read_at"] or 0) < marker["delivered_at"]})
    return {"items": items, "has_more": len(rows) > size}


def open_item(db, root: str) -> str | None:
    marker = db.get_session_model_config_value(root, "cron_inbox")
    if not isinstance(marker, dict) or marker.get("root_id") != root:
        return None
    if not db.set_session_read(root):
        return None
    return db.get_compression_tip(root) or root
