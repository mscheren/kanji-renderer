"""SQLite connection handling, schema initialisation and migration of older databases."""

import logging
import sqlite3
from pathlib import Path

from kanji_renderer.repository.analyses import update_placeholder_names

logger = logging.getLogger(__name__)

SCHEMA_FILE = Path(__file__).with_name("schema.sql")

# Databases created before 2026-12-22 call an analysis a "project". The global recognition cache removed on
# 2026-12-21 was a table named `analyses`; where it still exists it is dropped first. One transaction: a failure
# leaves the database unchanged. ALTER TABLE ... RENAME also updates the foreign keys of the other tables.
MIGRATE_PROJECTS_TO_ANALYSES = """
BEGIN;
DROP TABLE IF EXISTS analyses;
DROP VIEW IF EXISTS project_list;
DROP INDEX IF EXISTS idx_images_project;
DROP INDEX IF EXISTS idx_messages_project;
ALTER TABLE projects RENAME TO analyses;
ALTER TABLE images RENAME COLUMN project_id TO analysis_id;
ALTER TABLE renders RENAME COLUMN project_id TO analysis_id;
ALTER TABLE messages RENAME COLUMN project_id TO analysis_id;
COMMIT;
"""


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a connection with row access by name and enforced foreign keys.

    Args:
        db_path: Path of the SQLite file; parent directories are created if needed.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Bring a database of an older version to the current table names. Does nothing on a current database."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "projects" in tables:
        logger.info("Migrating database: renaming projects to analyses")
        conn.executescript(MIGRATE_PROJECTS_TO_ANALYSES)


def init_db(db_path: Path) -> None:
    """Migrate an older database, create missing tables and update stored placeholder names (idempotent)."""
    conn = connect(db_path)
    try:
        _migrate(conn)
        conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        update_placeholder_names(conn)
        conn.commit()
    finally:
        conn.close()
