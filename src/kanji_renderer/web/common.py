"""Request-scoped helpers shared by the blueprints: DB connection, settings, clients, access check, errors."""

import hmac
import logging
import sqlite3
from typing import Any, cast

from flask import Flask, Response, abort, current_app, g, jsonify, request
from werkzeug.exceptions import HTTPException

from kanji_renderer.config import Settings
from kanji_renderer.db import connect
from kanji_renderer.dictionary.client import KanjiDictionary
from kanji_renderer.llm.client import LLMClient
from kanji_renderer.repository import analyses as analysis_repo
from kanji_renderer.repository import messages as message_repo
from kanji_renderer.repository import renders

logger = logging.getLogger(__name__)

SETTINGS_KEY = "kanji_settings"
LLM_KEY = "kanji_llm"
DICTIONARY_KEY = "kanji_dictionary"
ACCESS_COOKIE = "kr_token"


def settings() -> Settings:
    """The app's settings."""
    return cast(Settings, current_app.extensions[SETTINGS_KEY])


def llm() -> LLMClient:
    """The app's LLM client."""
    return cast(LLMClient, current_app.extensions[LLM_KEY])


def dictionary() -> KanjiDictionary:
    """The app's Kanji dictionary client."""
    return cast(KanjiDictionary, current_app.extensions[DICTIONARY_KEY])


def db() -> sqlite3.Connection:
    """The connection for the current request (opened on first use)."""
    if "db" not in g:
        g.db = connect(settings().db_path)
    return cast(sqlite3.Connection, g.db)


def close_db(_exc: BaseException | None = None) -> None:
    """Close the request's connection, if one was opened."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def check_access_token() -> None:
    """Reject requests without the access token, if one is configured.

    On Android every app on the phone can reach a localhost server; without the token it could use the Gemini key.
    """
    expected = settings().access_token
    if expected is None:
        return
    if not hmac.compare_digest(request.cookies.get(ACCESS_COOKIE, "").encode(), expected.encode()):
        abort(403, description="Access denied.")


def require_analysis(analysis_id: int) -> dict[str, Any]:
    """The analysis or a 404 response."""
    analysis = analysis_repo.get_analysis(db(), analysis_id)
    if analysis is None:
        abort(404, description="Analysis not found.")
    return analysis


def image_url(analysis_id: int, image_id: int) -> str:
    """URL under which an image of the analysis is served."""
    return f"/api/analyses/{analysis_id}/images/{image_id}"


def render_payload(analysis_id: int) -> dict[str, Any] | None:
    """The render of the analysis for the UI: the recognition result plus the image URL."""
    render = renders.get_render(db(), analysis_id)
    if render is None:
        return None
    return {**render["result"], "image_url": image_url(analysis_id, render["image_id"])}


def message_payload(analysis_id: int, message: dict[str, Any]) -> dict[str, Any]:
    """A chat message for the UI, with attachment URLs instead of ids."""
    return {
        "id": message["id"],
        "role": message["role"],
        "content": message["content"],
        "created_at": message["created_at"],
        "images": [image_url(analysis_id, image_id) for image_id in message["image_ids"]],
    }


def analysis_payload(analysis_id: int) -> dict[str, Any]:
    """Everything the UI shows for one analysis."""
    analysis = require_analysis(analysis_id)
    messages = message_repo.list_messages(db(), analysis_id)
    return {
        "analysis": analysis,
        "render": render_payload(analysis_id),
        "messages": [message_payload(analysis_id, m) for m in messages],
    }


def json_error(status: int, message: str) -> tuple[Response, int]:
    """A JSON error response `{"error": message}`."""
    return jsonify({"error": message}), status


def register_error_handlers(app: Flask) -> None:
    """Return JSON for all HTTP errors under /api and log unexpected exceptions."""

    @app.errorhandler(HTTPException)
    def handle_http(exc: HTTPException) -> tuple[Response, int]:
        if exc.code == 413:
            return json_error(413, "The upload is too large.")
        return json_error(exc.code or 500, exc.description or exc.name)

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception) -> tuple[Response, int]:
        logger.exception("Unhandled error: %s", exc)
        return json_error(500, "An unexpected error occurred.")
