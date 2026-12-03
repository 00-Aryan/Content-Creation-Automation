"""Database schema definition for the notifications table."""

import sqlite3

NOTIFICATIONS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS notifications (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    severity TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'UNREAD',
    timestamp TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    event_id TEXT,
    entity_type TEXT,
    entity_id TEXT
);
"""

NOTIFICATIONS_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_notifications_status ON notifications (status);",
    "CREATE INDEX IF NOT EXISTS idx_notifications_timestamp ON notifications (timestamp DESC);",
    "CREATE INDEX IF NOT EXISTS idx_notifications_category ON notifications (category);",
    "CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications (status, timestamp DESC) WHERE status = 'UNREAD';",
    "CREATE INDEX IF NOT EXISTS idx_notifications_seq_id ON notifications (seq_id);",
]


def _migrate_notifications_table(conn: sqlite3.Connection) -> None:
    """Migrate legacy notifications table without seq_id to support autoincrement sequence ID."""
    cur = conn.cursor()
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='notifications'"
    )
    if not cur.fetchone():
        return
    cols = [
        col[1] for col in cur.execute("PRAGMA table_info(notifications)").fetchall()
    ]
    if "seq_id" not in cols:
        cur.execute("ALTER TABLE notifications RENAME TO notifications_old_migrate")
        cur.execute(NOTIFICATIONS_SCHEMA_SQL)
        common_cols = ", ".join(cols)
        cur.execute(
            f"INSERT INTO notifications ({common_cols}) SELECT {common_cols} FROM notifications_old_migrate"
        )
        cur.execute("DROP TABLE notifications_old_migrate")
        conn.commit()


def create_notification_schema(conn: sqlite3.Connection) -> None:
    """Initialize the SQLite schema, tables, and indexes for notifications.

    Ensures WAL mode is enabled for parallel reading/writing.
    """
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA synchronous=NORMAL;")

    _migrate_notifications_table(conn)
    conn.execute(NOTIFICATIONS_SCHEMA_SQL)

    for index_sql in NOTIFICATIONS_INDEXES_SQL:
        conn.execute(index_sql)

    conn.commit()
