"""Database schema definition and initialization logic for jobs and resource locks."""

import sqlite3

JOBS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL UNIQUE,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    action_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    result_json TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    created_at TEXT NOT NULL,
    queued_at TEXT,
    started_at TEXT,
    completed_at TEXT,
    run_after TEXT,
    last_heartbeat TEXT,
    correlation_id TEXT NOT NULL,
    error_message TEXT
);
"""

JOBS_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_jobs_polling ON jobs (status, priority, run_after, queued_at);",
    "CREATE INDEX IF NOT EXISTS idx_jobs_locks ON jobs (target_type, target_id, status);",
    "CREATE INDEX IF NOT EXISTS idx_jobs_correlation ON jobs (correlation_id);",
    "CREATE INDEX IF NOT EXISTS idx_jobs_zombie_sweep ON jobs (status, last_heartbeat);",
    "CREATE INDEX IF NOT EXISTS idx_jobs_seq_id ON jobs (seq_id);",
]

LOCKS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS locks (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lock_id TEXT NOT NULL UNIQUE,
    lock_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    owner_job_id TEXT NOT NULL,
    status TEXT NOT NULL,
    acquired_at TEXT NOT NULL,
    last_heartbeat TEXT NOT NULL,
    released_at TEXT,
    metadata_json TEXT
);
"""

LOCKS_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_locks_resource ON locks (lock_type, resource_id);",
    "CREATE INDEX IF NOT EXISTS idx_locks_owner ON locks (owner_job_id);",
    "CREATE INDEX IF NOT EXISTS idx_locks_status ON locks (status);",
    "CREATE INDEX IF NOT EXISTS idx_locks_heartbeat ON locks (last_heartbeat);",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_locks_active_unique ON locks (lock_type, resource_id) WHERE status = 'ACTIVE';",
    "CREATE INDEX IF NOT EXISTS idx_locks_seq_id ON locks (seq_id);",
]


def _migrate_jobs_table(conn: sqlite3.Connection) -> None:
    """Migrate legacy jobs table without seq_id to support autoincrement sequence ID."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='jobs'")
    if not cur.fetchone():
        return
    cols = [col[1] for col in cur.execute("PRAGMA table_info(jobs)").fetchall()]
    if "seq_id" not in cols:
        cur.execute("ALTER TABLE jobs RENAME TO jobs_old_migrate")
        cur.execute(JOBS_SCHEMA_SQL)
        common_cols = ", ".join(cols)
        cur.execute(
            f"INSERT INTO jobs ({common_cols}) SELECT {common_cols} FROM jobs_old_migrate"
        )
        cur.execute("DROP TABLE jobs_old_migrate")
        conn.commit()


def _migrate_locks_table(conn: sqlite3.Connection) -> None:
    """Migrate legacy locks table without seq_id to support autoincrement sequence ID."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='locks'")
    if not cur.fetchone():
        return
    cols = [col[1] for col in cur.execute("PRAGMA table_info(locks)").fetchall()]
    if "seq_id" not in cols:
        cur.execute("ALTER TABLE locks RENAME TO locks_old_migrate")
        cur.execute(LOCKS_SCHEMA_SQL)
        common_cols = ", ".join(cols)
        cur.execute(
            f"INSERT INTO locks ({common_cols}) SELECT {common_cols} FROM locks_old_migrate"
        )
        cur.execute("DROP TABLE locks_old_migrate")
        conn.commit()


def create_job_schema(conn: sqlite3.Connection) -> None:
    """Initialize the SQLite schema, table, and indexes for background jobs.

    Ensures WAL mode is enabled for parallel reading/writing.
    """
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA synchronous=NORMAL;")

    _migrate_jobs_table(conn)
    conn.execute(JOBS_SCHEMA_SQL)

    for index_sql in JOBS_INDEXES_SQL:
        conn.execute(index_sql)

    conn.commit()


def create_lock_schema(conn: sqlite3.Connection) -> None:
    """Initialize the SQLite schema, table, and indexes for cooperative resource locks.

    Ensures WAL mode is enabled for parallel reading/writing.
    """
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA synchronous=NORMAL;")

    _migrate_locks_table(conn)
    conn.execute(LOCKS_SCHEMA_SQL)

    for index_sql in LOCKS_INDEXES_SQL:
        conn.execute(index_sql)

    conn.commit()


def create_schema(conn: sqlite3.Connection) -> None:
    """Convenience initializer for the entire background jobs subsystem (jobs + locks)."""
    create_job_schema(conn)
    create_lock_schema(conn)
