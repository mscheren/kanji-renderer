"""Analysis API: list, create, read, rename, delete."""

from typing import Any

from flask import Blueprint, Response, jsonify, request

from kanji_renderer.repository import analyses as analysis_repo
from kanji_renderer.web.common import analysis_payload, db, json_error, require_analysis

bp = Blueprint("analyses", __name__, url_prefix="/api/analyses")


@bp.get("")
def list_analyses() -> Response:
    """All analyses for the sidebar."""
    return jsonify({"analyses": analysis_repo.list_analyses(db())})


@bp.post("")
def create_analysis() -> tuple[Response, int]:
    """Create an analysis with the placeholder name; the name is inferred from its first content."""
    conn = db()
    analysis_id = analysis_repo.create_analysis(conn)
    conn.commit()
    return jsonify(analysis_payload(analysis_id)), 201


@bp.get("/<int:analysis_id>")
def get_analysis(analysis_id: int) -> Response:
    """Analysis with render and chat history."""
    return jsonify(analysis_payload(analysis_id))


@bp.patch("/<int:analysis_id>")
def rename_analysis(analysis_id: int) -> Response | tuple[Response, int]:
    """Rename an analysis. Body: `{"name": str}`."""
    require_analysis(analysis_id)
    body: Any = request.get_json(silent=True)
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not " ".join(name.split()):
        return json_error(400, "The name must not be empty.")
    name = " ".join(name.split())
    if len(name) > analysis_repo.MAX_NAME_LENGTH:
        return json_error(400, f"The name must not be longer than {analysis_repo.MAX_NAME_LENGTH} characters.")
    conn = db()
    analysis_repo.rename_analysis(conn, analysis_id, name)
    conn.commit()
    return jsonify({"analysis": analysis_repo.get_analysis(conn, analysis_id)})


@bp.delete("/<int:analysis_id>")
def delete_analysis(analysis_id: int) -> tuple[str, int]:
    """Delete an analysis with all its data."""
    require_analysis(analysis_id)
    conn = db()
    analysis_repo.delete_analysis(conn, analysis_id)
    conn.commit()
    return "", 204
