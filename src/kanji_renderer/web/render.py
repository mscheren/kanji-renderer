"""Render API: upload and analyse the project image, serve stored images."""

import logging

from flask import Blueprint, Response, abort, jsonify, request
from werkzeug.datastructures import FileStorage

from kanji_renderer.images import ImageData, ImageError, validate_image
from kanji_renderer.llm.client import LLMError
from kanji_renderer.repository import renders
from kanji_renderer.services.analysis import set_project_render
from kanji_renderer.web.common import db, dictionary, json_error, llm, project_payload, require_project, settings

logger = logging.getLogger(__name__)

bp = Blueprint("render", __name__, url_prefix="/api/projects/<int:project_id>")


def read_upload(file: FileStorage) -> ImageData:
    """Read and validate an uploaded file.

    Raises:
        ImageError: If the file is not a supported image or too large.
    """
    limit = settings().max_upload_bytes
    return validate_image(file.stream.read(limit + 1), limit)


@bp.post("/render")
def upload_render(project_id: int) -> Response | tuple[Response, int]:
    """Analyse an uploaded image and make it the project's render (replaces an existing one).

    Form field: `image`. The previous render stays untouched if validation or analysis fails, and is kept as it is
    when the same image is uploaded again.
    """
    require_project(project_id)
    file = request.files.get("image")
    if file is None:
        return json_error(400, "No image was uploaded.")
    try:
        image = read_upload(file)
    except ImageError as exc:
        return json_error(400, str(exc))
    conn = db()
    try:
        set_project_render(conn, llm(), dictionary(), settings(), project_id, image)
    except LLMError as exc:
        return json_error(502, str(exc))
    conn.commit()
    return jsonify(project_payload(project_id))


@bp.get("/images/<int:image_id>")
def get_image(project_id: int, image_id: int) -> Response:
    """Serve an image of the project with the MIME type detected at upload."""
    image = renders.get_image(db(), project_id, image_id)
    if image is None:
        abort(404, description="Image not found.")
    response = Response(image.data, mimetype=image.mime)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return response
