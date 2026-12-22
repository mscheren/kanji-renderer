"""Chat about the render of an analysis: model context from the recognition result, the image and the history."""

import json
import sqlite3
from collections.abc import Iterator
from typing import Any

from kanji_renderer.config import Settings
from kanji_renderer.llm.client import LLMClient
from kanji_renderer.llm.prompts import CHAT_NO_RENDER, CHAT_SYSTEM
from kanji_renderer.repository import messages as message_repo
from kanji_renderer.repository import renders

RENDER_IMAGE_LABEL = "[Analysed image]"


def _image_part(conn: sqlite3.Connection, analysis_id: int, image_id: int) -> dict[str, Any] | None:
    image = renders.get_image(conn, analysis_id, image_id)
    return {"type": "image_url", "image_url": {"url": image.data_url()}} if image else None


def _user_content(conn: sqlite3.Connection, analysis_id: int, message: dict[str, Any]) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = []
    if message["content"]:
        parts.append({"type": "text", "text": message["content"]})
    for image_id in message["image_ids"]:
        part = _image_part(conn, analysis_id, image_id)
        if part:
            parts.append(part)
    return parts


def build_messages(conn: sqlite3.Connection, settings: Settings, analysis_id: int) -> list[dict[str, Any]]:
    """Model context: system prompt with the recognition result, then the recent history (oldest first).

    The render image is attached to the first user message of the history window, so the model always sees it.
    """
    render = renders.get_render(conn, analysis_id)
    recognition = json.dumps(render["result"], ensure_ascii=False) if render else CHAT_NO_RENDER
    history = message_repo.list_messages(conn, analysis_id, limit=settings.chat_history_limit)
    while history and history[0]["role"] != "user":
        history.pop(0)  # the window must start with a user turn
    result: list[dict[str, Any]] = [{"role": "system", "content": CHAT_SYSTEM.format(recognition=recognition)}]
    for index, message in enumerate(history):
        if message["role"] == "assistant":
            result.append({"role": "assistant", "content": message["content"]})
            continue
        content = _user_content(conn, analysis_id, message)
        if index == 0 and render:
            render_part = _image_part(conn, analysis_id, render["image_id"])
            if render_part:
                content = [{"type": "text", "text": RENDER_IMAGE_LABEL}, render_part, *content]
        result.append({"role": "user", "content": content})
    return result


def stream_reply(conn: sqlite3.Connection, llm: LLMClient, settings: Settings, analysis_id: int) -> Iterator[str]:
    """Stream the assistant's answer to the latest user message.

    Raises:
        LLMError: If the Gemini call fails.
    """
    yield from llm.stream(
        settings.model_chat, build_messages(conn, settings, analysis_id), settings.reasoning_effort_chat
    )
