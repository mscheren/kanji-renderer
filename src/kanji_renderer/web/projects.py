"""Project API: list, create, read, rename, delete."""

from typing import Any

from flask import Blueprint, Response, jsonify, request

from kanji_renderer.repository import projects as project_repo
from kanji_renderer.web.common import db, json_error, project_payload, require_project

bp = Blueprint("projects", __name__, url_prefix="/api/projects")


@bp.get("")
def list_projects() -> Response:
    """All projects for the sidebar."""
    return jsonify({"projects": project_repo.list_projects(db())})


@bp.post("")
def create_project() -> tuple[Response, int]:
    """Create a project with the placeholder name; the name is inferred from its first content."""
    conn = db()
    project_id = project_repo.create_project(conn)
    conn.commit()
    return jsonify(project_payload(project_id)), 201


@bp.get("/<int:project_id>")
def get_project(project_id: int) -> Response:
    """Project with render and chat history."""
    return jsonify(project_payload(project_id))


@bp.patch("/<int:project_id>")
def rename_project(project_id: int) -> Response | tuple[Response, int]:
    """Rename a project. Body: `{"name": str}`."""
    require_project(project_id)
    body: Any = request.get_json(silent=True)
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not " ".join(name.split()):
        return json_error(400, "The name must not be empty.")
    name = " ".join(name.split())
    if len(name) > project_repo.MAX_NAME_LENGTH:
        return json_error(400, f"The name must not be longer than {project_repo.MAX_NAME_LENGTH} characters.")
    conn = db()
    project_repo.rename_project(conn, project_id, name)
    conn.commit()
    return jsonify({"project": project_repo.get_project(conn, project_id)})


@bp.delete("/<int:project_id>")
def delete_project(project_id: int) -> tuple[str, int]:
    """Delete a project with all its data."""
    require_project(project_id)
    conn = db()
    project_repo.delete_project(conn, project_id)
    conn.commit()
    return "", 204
