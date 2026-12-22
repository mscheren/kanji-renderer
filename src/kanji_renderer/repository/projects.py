"""Projects: create, list, rename, delete."""

import sqlite3
from typing import Any

DEFAULT_NAME = "New analysis"  # shown in the UI, where projects are called analyses
MAX_NAME_LENGTH = 80


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    project = dict(row)
    project["has_render"] = bool(project["has_render"])
    return project


def list_projects(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """All projects, most recently changed first."""
    rows = conn.execute("SELECT * FROM project_list ORDER BY updated_at DESC, id DESC")
    return [project for row in rows if (project := _row(row)) is not None]


def get_project(conn: sqlite3.Connection, project_id: int) -> dict[str, Any] | None:
    """One project, or None if it does not exist."""
    row = conn.execute("SELECT * FROM project_list WHERE id = ?", (project_id,)).fetchone()
    return _row(row)


def create_project(conn: sqlite3.Connection) -> int:
    """Create a project with the placeholder name and return its id."""
    cursor = conn.execute("INSERT INTO projects (name) VALUES (?)", (DEFAULT_NAME,))
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into projects returned no id")
    return cursor.lastrowid


def update_placeholder_names(conn: sqlite3.Connection) -> int:
    """Give projects that still have a placeholder name the current DEFAULT_NAME (after the placeholder changed).

    Returns:
        The number of renamed projects.
    """
    cursor = conn.execute(
        "UPDATE projects SET name = ? WHERE name_source = 'default' AND name <> ?", (DEFAULT_NAME, DEFAULT_NAME)
    )
    return cursor.rowcount


def rename_project(conn: sqlite3.Connection, project_id: int, name: str) -> bool:
    """Set a user-chosen name; inference never overwrites it afterwards. Returns False if the project is missing."""
    cursor = conn.execute(
        "UPDATE projects SET name = ?, name_source = 'user', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (name, project_id),
    )
    return cursor.rowcount > 0


def set_inferred_name(conn: sqlite3.Connection, project_id: int, name: str) -> bool:
    """Set the LLM-inferred name, but only while the project still has its placeholder name.

    Returns:
        True if the name was changed.
    """
    cursor = conn.execute(
        "UPDATE projects SET name = ?, name_source = 'inferred' WHERE id = ? AND name_source = 'default'",
        (name, project_id),
    )
    return cursor.rowcount > 0


def needs_name(conn: sqlite3.Connection, project_id: int) -> bool:
    """True while the project has its placeholder name."""
    row = conn.execute("SELECT name_source FROM projects WHERE id = ?", (project_id,)).fetchone()
    return row is not None and row["name_source"] == "default"


def touch_project(conn: sqlite3.Connection, project_id: int) -> None:
    """Mark the project as changed (sidebar order)."""
    conn.execute("UPDATE projects SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (project_id,))


def delete_project(conn: sqlite3.Connection, project_id: int) -> bool:
    """Delete a project with its images, render and messages. Returns False if it did not exist."""
    return conn.execute("DELETE FROM projects WHERE id = ?", (project_id,)).rowcount > 0
