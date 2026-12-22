"""Render API: upload and recognize the analysis image, serve stored images."""

import logging

from flask import Blueprint, Response, abort, jsonify, request
from werkzeug.datastructures import FileStorage

from kanji_renderer.images import ImageData, ImageError, validate_image
from kanji_renderer.llm.client import LLMError
from kanji_renderer.repository import renders
from kanji_renderer.services.recognition import set_analysis_render
from kanji_renderer.web.common import analysis_payload, db, dictionary, json_error, llm, require_analysis, settings

logger = logging.getLogger(__name__)

bp = Blueprint("render", __name__, url_prefix="/api/analyses/<int:analysis_id>")


def read_upload(file: FileStorage) -> ImageData:
    """Read and validate an uploaded file.

    Raises:
        ImageError: If the file is not a supported image or too large.
    """
    limit = settings().max_upload_bytes
    return validate_image(file.stream.read(limit + 1), limit)


@bp.post("/render")
def upload_render(analysis_id: int) -> Response | tuple[Response, int]:
    """Recognize an uploaded image and make it the render of the analysis (replaces an existing one).

    Form field: `image`. The previous render stays untouched if validation or recognition fails, and is kept as it is
    when the same image is uploaded again.
    """
    require_analysis(analysis_id)
    file = request.files.get("image")
    if file is None:
        return json_error(400, "No image was uploaded.")
    try:
        image = read_upload(file)
    except ImageError as exc:
        return json_error(400, str(exc))
    conn = db()
    try:
        set_analysis_render(conn, llm(), dictionary(), settings(), analysis_id, image)
    except LLMError as exc:
        return json_error(502, str(exc))
    conn.commit()
    return jsonify(analysis_payload(analysis_id))


@bp.get("/images/<int:image_id>")
def get_image(analysis_id: int, image_id: int) -> Response:
    """Serve an image of the analysis with the MIME type detected at upload."""
    image = renders.get_image(db(), analysis_id, image_id)
    if image is None:
        abort(404, description="Image not found.")
    response = Response(image.data, mimetype=image.mime)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return response
