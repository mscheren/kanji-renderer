"""Analysis name inference. An analysis keeps its placeholder name until its first content arrives."""

import logging
import sqlite3

from kanji_renderer.config import Settings
from kanji_renderer.llm.client import LLMClient, LLMError
from kanji_renderer.llm.prompts import TITLE_SYSTEM
from kanji_renderer.llm.schemas import AnalysisTitle
from kanji_renderer.repository import analyses

logger = logging.getLogger(__name__)

QUOTES = "\"'`「」『』"
TEXT_TITLE_LENGTH = 30  # characters of the transcription used as the name of an analysis with Kanji


def clean_title(raw: str) -> str | None:
    """Collapse whitespace, strip quotes and cut to the maximum length. None if nothing usable is left."""
    title = " ".join(raw.split()).strip(QUOTES + " .")
    return title[: analyses.MAX_NAME_LENGTH].strip() or None


def text_title(lines: list[list[dict[str, str]]]) -> str:
    """Name an analysis after its transcribed text: lines joined by spaces, cut to TEXT_TITLE_LENGTH characters.

    Args:
        lines: Render lines, each a list of segments with a "text" key.

    Returns:
        The text, with an ellipsis if it was cut (e.g. "往人" or "日本語を勉強します 毎日練習する…").
    """
    text = " ".join("".join(segment["text"] for segment in line) for line in lines).strip()
    if len(text) <= TEXT_TITLE_LENGTH:
        return text
    return text[:TEXT_TITLE_LENGTH].rstrip() + "…"


def apply_title(conn: sqlite3.Connection, analysis_id: int, raw_title: str) -> bool:
    """Use `raw_title` as the analysis name if the analysis still has its placeholder name. True if changed."""
    title = clean_title(raw_title)
    return title is not None and analyses.set_inferred_name(conn, analysis_id, title)


def infer_title_from_message(
    conn: sqlite3.Connection, llm: LLMClient, settings: Settings, analysis_id: int, message: str
) -> bool:
    """Infer the analysis name from the first chat message (only for analyses without a name yet).

    Failures are logged and ignored: the analysis keeps its placeholder name and the chat continues.

    Returns:
        True if the name was changed.
    """
    if not message.strip() or not analyses.needs_name(conn, analysis_id):
        return False
    messages = [{"role": "system", "content": TITLE_SYSTEM}, {"role": "user", "content": message}]
    try:
        result = llm.parse(settings.model_chat, messages, AnalysisTitle, None)
    except LLMError:
        logger.warning("Title inference failed for analysis %d, keeping placeholder name", analysis_id)
        return False
    return apply_title(conn, analysis_id, result.title)
