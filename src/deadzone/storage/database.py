import sqlite3
from contextlib import contextmanager
from config.settings import DB_PATH


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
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


def save_event(event_dict: dict) -> None:
    with get_connection() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO events (
                event_id, node_id, sector, event_type, confidence,
                priority, payload, status, created_at, delivered_at, checksum
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event_dict["event_id"],
            event_dict["node_id"],
            event_dict["sector"],
            event_dict["event_type"],
            event_dict["confidence"],
            event_dict["priority"],
            event_dict["payload"],
            event_dict["status"],
            event_dict["created_at"],
            event_dict["delivered_at"],
            event_dict["checksum"],
        ))


def get_pending_events() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM events
            WHERE status = 'PENDING'
            ORDER BY priority DESC, created_at ASC
        """).fetchall()
        return [dict(r) for r in rows]


def mark_delivered(event_id: str, delivered_at: str) -> None:
    with get_connection() as conn:
        conn.execute("""
            UPDATE events
            SET status = 'DELIVERED', delivered_at = ?
            WHERE event_id = ?
        """, (delivered_at, event_id))


def get_all_events() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM events ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]