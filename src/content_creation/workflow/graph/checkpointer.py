"""Durable SqliteSaver checkpointer context and helpers for production LangGraph.

Dedicated checkpoint store: data/langgraph_checkpoints.sqlite.
Kept strictly separate from the operational store (data/content_factory.db) as required by
langgraph-checkpoint-sqlite to prevent checkpointer serialization conflicts.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Union

from langgraph.checkpoint.sqlite import SqliteSaver

# Dedicated checkpoint store kept cleanly separate from operational content_factory.db
DEFAULT_CHECKPOINT_DB = Path("data/langgraph_checkpoints.sqlite")


def get_thread_config(topic_id: str) -> Dict[str, Any]:
    """Build thread config dictionary for LangGraph keyed by topic_id.
    
    Args:
        topic_id: Unique topic identifier
        
    Returns:
        Config dict formatted for LangGraph checkpoint lookup
    """
    return {"configurable": {"thread_id": f"topic_{topic_id}"}}


def configure_sqlite_connection(conn: sqlite3.Connection) -> None:
    """Apply production SQLite PRAGMA configuration for WAL mode and durability."""
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
    except Exception:
        pass


@contextmanager
def get_sqlite_checkpointer(
    db_path: Optional[Union[str, Path]] = None,
) -> Iterator[SqliteSaver]:
    """Context manager yielding a durable SqliteSaver checkpointer.

    Args:
        db_path: Path to the SQLite database file, or ':memory:'. Defaults to
                 'data/langgraph_checkpoints.sqlite'.

    Yields:
        SqliteSaver instance attached to the configured SQLite connection.
    """
    target = Path(db_path) if db_path else DEFAULT_CHECKPOINT_DB
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target), check_same_thread=False)
    configure_sqlite_connection(conn)
    saver = SqliteSaver(conn)
    try:
        yield saver
    finally:
        conn.close()


def create_sqlite_saver(db_path: Optional[Union[str, Path]] = None) -> SqliteSaver:
    """Create a persistent SqliteSaver instance.

    Args:
        db_path: Path to the SQLite database file, or ':memory:'. Defaults to
                 'data/langgraph_checkpoints.sqlite'.

    Returns:
        SqliteSaver instance attached to an open connection. Caller owns connection lifecycle.
    """
    target = Path(db_path) if db_path else DEFAULT_CHECKPOINT_DB
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target), check_same_thread=False)
    configure_sqlite_connection(conn)
    return SqliteSaver(conn)
