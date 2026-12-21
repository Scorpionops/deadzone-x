import sqlite3
from contextlib import contextmanager
from config.settings import DB_PATH


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                node_id TEXT NOT NULL,
                sector TEXT NOT NULL,
                event_type TEXT NOT NULL,
                confidence INTEGER NOT NULL,
                priority INTEGER NOT NULL,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL,
                delivered_at TEXT,
                checksum TEXT NOT NULL
            )
        """)


def save_event(event_dict: dict) -> str:
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT checksum, payload FROM events WHERE event_id = ?",
            (event_dict["event_id"],)
        ).fetchone()
        if existing:
            if (existing["checksum"] != event_dict["checksum"] or
                    existing["payload"] != event_dict["payload"]):
                return "INTEGRITY_CONFLICT"
            return "DUPLICATE_IGNORED"

        conn.execute("""
            INSERT INTO events (
                event_id, node_id, sector, event_type, confidence,
                priority, payload, status, created_at, delivered_at, checksum
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event_dict["event_id"], event_dict["node_id"], event_dict["sector"],
            event_dict["event_type"], event_dict["confidence"], event_dict["priority"],
            event_dict["payload"], event_dict["status"], event_dict["created_at"],
            event_dict["delivered_at"], event_dict["checksum"],
        ))
        return "INSERTED"


def claim_pending_events() -> list[dict]:
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            rows = conn.execute(
                "SELECT * FROM events WHERE status = 'PENDING' ORDER BY priority DESC, created_at ASC"
            ).fetchall()
            claimed = []
            for r in rows:
                cur = conn.execute(
                    "UPDATE events SET status = 'CLAIMED' WHERE event_id = ? AND status = 'PENDING'",
                    (r["event_id"],)
                )
                if cur.rowcount == 1:
                    d = dict(r)
                    d["status"] = "CLAIMED"
                    claimed.append(d)
            conn.execute("COMMIT")
            return claimed
        except Exception:
            conn.execute("ROLLBACK")
            raise


def reset_to_pending(event_id: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE events SET status = 'PENDING' WHERE event_id = ?", (event_id,))


def mark_sent(event_id: str, delivered_at: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE events SET status = 'SENT', delivered_at = ? WHERE event_id = ?",
            (delivered_at, event_id)
        )


def mark_acknowledged(event_id: str, ack_time: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE events SET status = 'ACKNOWLEDGED', delivered_at = ? WHERE event_id = ?",
            (ack_time, event_id)
        )


def mark_failed(event_id: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE events SET status = 'FAILED' WHERE event_id = ?", (event_id,))


def recover_stale_claims() -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE events SET status = 'PENDING' WHERE status IN ('CLAIMED', 'SENT')"
        )
        return cur.rowcount


def get_pending_events() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE status = 'PENDING' ORDER BY priority DESC, created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_events(limit: int = 500) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM events ORDER BY created_at DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]