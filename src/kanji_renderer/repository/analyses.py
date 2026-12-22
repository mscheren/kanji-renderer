"""Analyses: create, list, rename, delete."""

import sqlite3
from typing import Any

DEFAULT_NAME = "New analysis"
MAX_NAME_LENGTH = 80


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    analysis = dict(row)
    analysis["has_render"] = bool(analysis["has_render"])
    return analysis


def list_analyses(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """All analyses, most recently changed first."""
    rows = conn.execute("SELECT * FROM analysis_list ORDER BY updated_at DESC, id DESC")
    return [analysis for row in rows if (analysis := _row(row)) is not None]


def get_analysis(conn: sqlite3.Connection, analysis_id: int) -> dict[str, Any] | None:
    """One analysis, or None if it does not exist."""
    row = conn.execute("SELECT * FROM analysis_list WHERE id = ?", (analysis_id,)).fetchone()
    return _row(row)


def create_analysis(conn: sqlite3.Connection) -> int:
    """Create an analysis with the placeholder name and return its id."""
    cursor = conn.execute("INSERT INTO analyses (name) VALUES (?)", (DEFAULT_NAME,))
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into analyses returned no id")
    return cursor.lastrowid


def update_placeholder_names(conn: sqlite3.Connection) -> int:
    """Give analyses that still have a placeholder name the current DEFAULT_NAME (after the placeholder changed).

    Returns:
        The number of renamed analyses.
    """
    cursor = conn.execute(
        "UPDATE analyses SET name = ? WHERE name_source = 'default' AND name <> ?", (DEFAULT_NAME, DEFAULT_NAME)
    )
    return cursor.rowcount


def rename_analysis(conn: sqlite3.Connection, analysis_id: int, name: str) -> bool:
    """Set a user-chosen name; inference never overwrites it afterwards. Returns False if the analysis is missing."""
    cursor = conn.execute(
        "UPDATE analyses SET name = ?, name_source = 'user', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (name, analysis_id),
    )
    return cursor.rowcount > 0


def set_inferred_name(conn: sqlite3.Connection, analysis_id: int, name: str) -> bool:
    """Set the LLM-inferred name, but only while the analysis still has its placeholder name.

    Returns:
        True if the name was changed.
    """
    cursor = conn.execute(
        "UPDATE analyses SET name = ?, name_source = 'inferred' WHERE id = ? AND name_source = 'default'",
        (name, analysis_id),
    )
    return cursor.rowcount > 0


def needs_name(conn: sqlite3.Connection, analysis_id: int) -> bool:
    """True while the analysis has its placeholder name."""
    row = conn.execute("SELECT name_source FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
    return row is not None and row["name_source"] == "default"


def touch_analysis(conn: sqlite3.Connection, analysis_id: int) -> None:
    """Mark the analysis as changed (sidebar order)."""
    conn.execute("UPDATE analyses SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (analysis_id,))


def delete_analysis(conn: sqlite3.Connection, analysis_id: int) -> bool:
    """Delete an analysis with its images, render and messages. Returns False if it did not exist."""
    return conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,)).rowcount > 0
