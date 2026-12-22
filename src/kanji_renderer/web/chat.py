"""Chat API: store the user's message and stream the assistant's answer as NDJSON.

Stream events (one JSON object per line):
    {"type": "user", "message": {...}}        the stored user message
    {"type": "delta", "text": str}            a piece of the answer
    {"type": "done", "message": {...}, "project": {...}}   the stored answer and the (possibly renamed) project
    {"type": "error", "message": str}         the answer failed; the user message stays stored
"""

import json
import logging
from collections.abc import Iterator
from typing import Any

from flask import Blueprint, Response, current_app, request, stream_with_context

from kanji_renderer.images import ImageData, ImageError
from kanji_renderer.llm.client import LLMError
from kanji_renderer.repository import messages as message_repo
from kanji_renderer.repository import projects as project_repo
from kanji_renderer.repository import renders
from kanji_renderer.services.chat import stream_reply
from kanji_renderer.services.titles import infer_title_from_message
from kanji_renderer.web.common import db, json_error, llm, message_payload, require_project, settings
from kanji_renderer.web.render import read_upload

logger = logging.getLogger(__name__)

bp = Blueprint("chat", __name__, url_prefix="/api/projects/<int:project_id>")

MAX_MESSAGE_LENGTH = 4000


def _event(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False) + "\n"


def _stored_message(project_id: int, message_id: int) -> dict[str, Any]:
    stored = message_repo.get_message(db(), project_id, message_id)
    if stored is None:
        raise RuntimeError(f"Message {message_id} was not stored")
    return message_payload(project_id, stored)


@bp.post("/messages")
def post_message(project_id: int) -> Response | tuple[Response, int]:
    """Send a chat message. Form fields: `content` (text) and `images` (0 to MAX_ATTACHMENTS files)."""
    require_project(project_id)
    content = request.form.get("content", "").strip()
    files = request.files.getlist("images")
    if not content and not files:
        return json_error(400, "The message is empty.")
    if len(content) > MAX_MESSAGE_LENGTH:
        return json_error(400, f"The message must not be longer than {MAX_MESSAGE_LENGTH} characters.")
    if len(files) > current_app.config["MAX_ATTACHMENTS"]:
        return json_error(400, f"At most {current_app.config['MAX_ATTACHMENTS']} images per message.")
    try:
        images: list[ImageData] = [read_upload(file) for file in files]
    except ImageError as exc:
        return json_error(400, str(exc))
    conn = db()
    image_ids = [renders.add_image(conn, project_id, image) for image in images]
    message_id = message_repo.add_message(conn, project_id, "user", content, image_ids)
    project_repo.touch_project(conn, project_id)
    conn.commit()
    user_message = _stored_message(project_id, message_id)
    return Response(stream_with_context(_answer(project_id, content, user_message)), mimetype="application/x-ndjson")


def _answer(project_id: int, content: str, user_message: dict[str, Any]) -> Iterator[str]:
    """Stream the answer, then store it and infer the project name if it is still the placeholder."""
    conn = db()
    yield _event({"type": "user", "message": user_message})
    parts: list[str] = []
    try:
        for piece in stream_reply(conn, llm(), settings(), project_id):
            parts.append(piece)
            yield _event({"type": "delta", "text": piece})
    except LLMError as exc:
        yield _event({"type": "error", "message": str(exc)})
        return
    answer = "".join(parts).strip()
    if not answer:
        logger.warning("Empty chat answer for project %d", project_id)
        yield _event({"type": "error", "message": "The model returned an empty answer."})
        return
    message_id = message_repo.add_message(conn, project_id, "assistant", answer)
    infer_title_from_message(conn, llm(), settings(), project_id, content)
    conn.commit()
    yield _event(
        {
            "type": "done",
            "message": _stored_message(project_id, message_id),
            "project": project_repo.get_project(conn, project_id),
        }
    )
