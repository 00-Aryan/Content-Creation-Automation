"""SQLite schema for the metrics persistence store."""

import logging
import sqlite3

logger = logging.getLogger(__name__)

METRICS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS metrics (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    metric_name TEXT NOT NULL,
    metric_type TEXT NOT NULL,
    value REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT '',
    entity_id TEXT NOT NULL DEFAULT '',
    dimensions_json TEXT NOT NULL DEFAULT '{}'
);
"""

METRICS_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_metrics_name ON metrics(metric_name)",
    "CREATE INDEX IF NOT EXISTS idx_metrics_type ON metrics(metric_type)",
    "CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_metrics_entity ON metrics(entity_type, entity_id)",
    "CREATE INDEX IF NOT EXISTS idx_metrics_name_timestamp ON metrics(metric_name, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_metrics_seq_id ON metrics(seq_id)",
]


def _migrate_metrics_table(conn: sqlite3.Connection) -> None:
    """Migrate legacy metrics table without seq_id to support autoincrement sequence ID."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='metrics'")
    if not cur.fetchone():
        return
    cols = [col[1] for col in cur.execute("PRAGMA table_info(metrics)").fetchall()]
    if "seq_id" not in cols:
        cur.execute("ALTER TABLE metrics RENAME TO metrics_old_migrate")
        cur.execute(METRICS_SCHEMA_SQL)
        common_cols = ", ".join(cols)
        cur.execute(
            f"INSERT INTO metrics ({common_cols}) SELECT {common_cols} FROM metrics_old_migrate"
        )
        cur.execute("DROP TABLE metrics_old_migrate")
        conn.commit()


def create_metrics_schema(conn: sqlite3.Connection) -> None:
    """Initialize the metrics table and indexes.

    Uses WAL mode for concurrent read/write performance.
    Idempotent — safe to call multiple times.
    """
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")

    _migrate_metrics_table(conn)
    conn.execute(METRICS_SCHEMA_SQL)

    for index_sql in METRICS_INDEXES_SQL:
        conn.execute(index_sql)

    conn.commit()
    logger.info("Metrics store schema initialized")
