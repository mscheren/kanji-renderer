"""Images and the single render per analysis."""

import json
import sqlite3
from typing import Any

from kanji_renderer.images import ImageData


def add_image(conn: sqlite3.Connection, analysis_id: int, image: ImageData) -> int:
    """Store an image for an analysis and return its id."""
    cursor = conn.execute(
        "INSERT INTO images (analysis_id, sha256, mime, data) VALUES (?, ?, ?, ?)",
        (analysis_id, image.sha256, image.mime, image.data),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into images returned no id")
    return cursor.lastrowid


def get_image(conn: sqlite3.Connection, analysis_id: int, image_id: int) -> ImageData | None:
    """An image of the given analysis, or None (also when it belongs to another analysis)."""
    row = conn.execute(
        "SELECT data, mime FROM images WHERE id = ? AND analysis_id = ?", (image_id, analysis_id)
    ).fetchone()
    return ImageData(data=bytes(row["data"]), mime=row["mime"]) if row else None


def get_render(conn: sqlite3.Connection, analysis_id: int) -> dict[str, Any] | None:
    """The render of the analysis as `{"image_id": int, "sha256": str, "result": dict}`, or None."""
    row = conn.execute(
        "SELECT r.image_id, i.sha256, r.result FROM renders r JOIN images i ON i.id = r.image_id "
        "WHERE r.analysis_id = ?",
        (analysis_id,),
    ).fetchone()
    if row is None:
        return None
    return {"image_id": row["image_id"], "sha256": row["sha256"], "result": json.loads(row["result"])}


def set_render(conn: sqlite3.Connection, analysis_id: int, image_id: int, result: dict[str, Any]) -> None:
    """Create or replace the single render of the analysis. The image of a replaced render is deleted."""
    previous = get_render(conn, analysis_id)
    conn.execute(
        "INSERT INTO renders (analysis_id, image_id, result) VALUES (?, ?, ?) "
        "ON CONFLICT (analysis_id) DO UPDATE SET image_id = excluded.image_id, result = excluded.result, "
        "created_at = CURRENT_TIMESTAMP",
        (analysis_id, image_id, json.dumps(result, ensure_ascii=False)),
    )
    if previous and previous["image_id"] != image_id:
        conn.execute("DELETE FROM images WHERE id = ?", (previous["image_id"],))
