"""Centralized SQLite database manager, connection factory, and schema initialization.

Standardized canonical implementation provided by content_creation.storage.sqlite_db.
"""

from content_creation.storage.sqlite_db import (
    DEFAULT_DB_REL_PATH,
    _apply_schemas,
    configure_connection,
    create_connection,
    get_db_path,
    init_content_factory_db,
)

__all__ = [
    "DEFAULT_DB_REL_PATH",
    "get_db_path",
    "configure_connection",
    "create_connection",
    "init_content_factory_db",
    "_apply_schemas",
]
