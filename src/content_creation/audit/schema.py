"""SQLite schema for the audit trail store."""

import logging
import sqlite3

logger = logging.getLogger(__name__)

AUDIT_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    timestamp TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL DEFAULT '',
    action_type TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT '',
    entity_id TEXT NOT NULL DEFAULT '',
    event_type TEXT NOT NULL DEFAULT '',
    correlation_id TEXT NOT NULL DEFAULT '',
    previous_state TEXT NOT NULL DEFAULT '',
    new_state TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    source TEXT NOT NULL DEFAULT 'workflow',
    severity TEXT NOT NULL DEFAULT 'INFO'
);
"""

AUDIT_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit(timestamp)",
    "CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit(entity_type, entity_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit(actor_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_correlation ON audit(correlation_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_event ON audit(event_type)",
    "CREATE INDEX IF NOT EXISTS idx_audit_source ON audit(source)",
    "CREATE INDEX IF NOT EXISTS idx_audit_action ON audit(action_type)",
    "CREATE INDEX IF NOT EXISTS idx_audit_seq_id ON audit(seq_id)",
]


def _migrate_audit_table(conn: sqlite3.Connection) -> None:
    """Migrate legacy audit table without seq_id to support autoincrement sequence ID."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audit'")
    if not cur.fetchone():
        return
    cols = [col[1] for col in cur.execute("PRAGMA table_info(audit)").fetchall()]
    if "seq_id" not in cols:
        cur.execute("ALTER TABLE audit RENAME TO audit_old_migrate")
        cur.execute(AUDIT_SCHEMA_SQL)
        common_cols = ", ".join(cols)
        cur.execute(
            f"INSERT INTO audit ({common_cols}) SELECT {common_cols} FROM audit_old_migrate"
        )
        cur.execute("DROP TABLE audit_old_migrate")
        conn.commit()


def create_audit_schema(conn: sqlite3.Connection) -> None:
    """Initialize the audit table and indexes.

    Uses WAL mode for concurrent read/write performance.
    Idempotent — safe to call multiple times.
    """
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")

    _migrate_audit_table(conn)
    conn.execute(AUDIT_SCHEMA_SQL)

    for index_sql in AUDIT_INDEXES_SQL:
        conn.execute(index_sql)

    conn.commit()
    logger.info("Audit store schema initialized")
