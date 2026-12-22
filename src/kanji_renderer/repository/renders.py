"""Images and the single render per project."""

import json
import sqlite3
from typing import Any

from kanji_renderer.images import ImageData


def add_image(conn: sqlite3.Connection, project_id: int, image: ImageData) -> int:
    """Store an image for a project and return its id."""
    cursor = conn.execute(
        "INSERT INTO images (project_id, sha256, mime, data) VALUES (?, ?, ?, ?)",
        (project_id, image.sha256, image.mime, image.data),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into images returned no id")
    return cursor.lastrowid


def get_image(conn: sqlite3.Connection, project_id: int, image_id: int) -> ImageData | None:
    """An image of the given project, or None (also when it belongs to another project)."""
    row = conn.execute(
        "SELECT data, mime FROM images WHERE id = ? AND project_id = ?", (image_id, project_id)
    ).fetchone()
    return ImageData(data=bytes(row["data"]), mime=row["mime"]) if row else None


def get_render(conn: sqlite3.Connection, project_id: int) -> dict[str, Any] | None:
    """The project's render as `{"image_id": int, "sha256": str, "result": dict}`, or None."""
    row = conn.execute(
        "SELECT r.image_id, i.sha256, r.result FROM renders r JOIN images i ON i.id = r.image_id "
        "WHERE r.project_id = ?",
        (project_id,),
    ).fetchone()
    if row is None:
        return None
    return {"image_id": row["image_id"], "sha256": row["sha256"], "result": json.loads(row["result"])}


def set_render(conn: sqlite3.Connection, project_id: int, image_id: int, result: dict[str, Any]) -> None:
    """Create or replace the project's single render. The image of a replaced render is deleted."""
    previous = get_render(conn, project_id)
    conn.execute(
        "INSERT INTO renders (project_id, image_id, result) VALUES (?, ?, ?) "
        "ON CONFLICT (project_id) DO UPDATE SET image_id = excluded.image_id, result = excluded.result, "
        "created_at = CURRENT_TIMESTAMP",
        (project_id, image_id, json.dumps(result, ensure_ascii=False)),
    )
    if previous and previous["image_id"] != image_id:
        conn.execute("DELETE FROM images WHERE id = ?", (previous["image_id"],))
