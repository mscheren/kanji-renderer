"""Image analysis: Gemini call, deterministic post-processing, and storing the result as the project render.

The render result has a fixed shape:
    {"status": "no_kanji", "message": "No Kanji found.", "title": str}  # title: the model's image description
    {"status": "kanji", "title": str,  # title: the start of the transcribed text
     "lines": [[{"text": str, "reading": str}, ...], ...],
     "kanji": {char: {"meanings": [...], "onyomi": [...], "kunyomi": [...], "nanori": [...]}}}
"""

import logging
import sqlite3
from collections.abc import Callable
from typing import Any

from kanji_renderer.config import Settings
from kanji_renderer.dictionary.client import KanjiDictionary
from kanji_renderer.images import ImageData
from kanji_renderer.kana import contains_kanji, is_hiragana_reading, is_kanji, is_katakana_reading, to_katakana
from kanji_renderer.llm.client import LLMClient
from kanji_renderer.llm.prompts import ANALYSIS_SYSTEM
from kanji_renderer.llm.schemas import KanjiAnalysis
from kanji_renderer.repository import projects, renders
from kanji_renderer.services.kanji_info import add_dictionary_data
from kanji_renderer.services.titles import apply_title, text_title

logger = logging.getLogger(__name__)

NO_KANJI_MESSAGE = "No Kanji found."


def _clean_list(values: list[str]) -> list[str]:
    """Strip, drop empty values and duplicates, keep order."""
    return list(dict.fromkeys(v.strip() for v in values if v.strip()))


def _readings(values: list[str], valid: Callable[[str], bool], kind: str, char: str) -> list[str]:
    """Clean readings and drop malformed ones (e.g. a kun'yomi containing Kanji); dropped values are logged."""
    cleaned = _clean_list(values)
    kept = [value for value in cleaned if valid(value)]
    if len(kept) != len(cleaned):
        logger.warning("Dropped malformed %s readings of %s: %s", kind, char, [v for v in cleaned if v not in kept])
    return kept


def normalize(analysis: KanjiAnalysis) -> dict[str, Any]:
    """Turn the model answer into the render result. Never trusts `contains_japanese_kanji` alone.

    The result is "no_kanji" unless the model says so *and* the transcription contains at least one Kanji.
    Segment readings and on'yomi are forced to Katakana, malformed dictionary readings are dropped, and
    dictionary entries are kept only for Kanji that occur in the text. A result with Kanji is titled with its
    transcribed text, so the project name is specific to the image; the model's description is only used
    for images without Kanji.
    """
    title = " ".join(analysis.title.split())
    lines = [
        [{"text": s.text.strip(), "reading": to_katakana(s.reading.strip())} for s in line.segments if s.text.strip()]
        for line in analysis.lines
    ]
    lines = [line for line in lines if line]
    text = "".join(segment["text"] for line in lines for segment in line)
    if not analysis.contains_japanese_kanji or not contains_kanji(text):
        return {"status": "no_kanji", "message": NO_KANJI_MESSAGE, "title": title}
    used = {char for char in text if is_kanji(char)}
    kanji: dict[str, dict[str, list[str]]] = {}
    for info in analysis.kanji:
        char = info.character.strip()
        if char in used and char not in kanji:
            kanji[char] = {
                "meanings": _clean_list(info.meanings),
                "onyomi": _readings([to_katakana(r) for r in info.onyomi], is_katakana_reading, "on'yomi", char),
                "kunyomi": _readings(info.kunyomi, is_hiragana_reading, "kun'yomi", char),
                "nanori": _readings(info.nanori, is_hiragana_reading, "nanori", char),
            }
    missing = used - kanji.keys()
    if missing:
        logger.warning("Model returned no dictionary entry for %d Kanji: %s", len(missing), "".join(sorted(missing)))
    return {"status": "kanji", "title": text_title(lines), "lines": lines, "kanji": kanji}


def analyze_image(llm: LLMClient, dictionary: KanjiDictionary, settings: Settings, image: ImageData) -> dict[str, Any]:
    """Analyse an image with Gemini (temperature 0) and return the render result.

    The transcription and the contextual readings come from the model; the per-Kanji hover data comes from the
    dictionary where available (see services/kanji_info.py).

    Raises:
        LLMError: If the Gemini call fails.
    """
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": ANALYSIS_SYSTEM},
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": image.data_url()}}]},
    ]
    analysis = llm.parse(settings.model_analysis, messages, KanjiAnalysis, settings.reasoning_effort_analysis)
    result = add_dictionary_data(normalize(analysis), dictionary)
    logger.info("Analysed image %s: %s", image.sha256[:12], result["status"])
    return result


def set_project_render(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    conn: sqlite3.Connection,
    llm: LLMClient,
    dictionary: KanjiDictionary,
    settings: Settings,
    project_id: int,
    image: ImageData,
) -> bool:
    """Make `image` the project's single render and infer the project name if it is still the placeholder.

    Every project analyses its own image; results are never shared between projects. Uploading the image that is
    already the project's render keeps the stored render (same result, no new Gemini call). The caller commits.

    Returns:
        True if the image was analysed, False if the existing render was kept.

    Raises:
        LLMError: If the Gemini call fails; the previous render stays untouched.
    """
    current = renders.get_render(conn, project_id)
    if current is not None and current["sha256"] == image.sha256:
        logger.info("Project %d: same image uploaded again, keeping the existing render", project_id)
        return False
    result = analyze_image(llm, dictionary, settings, image)
    image_id = renders.add_image(conn, project_id, image)
    renders.set_render(conn, project_id, image_id, result)
    apply_title(conn, project_id, result.get("title", ""))
    projects.touch_project(conn, project_id)
    return True
