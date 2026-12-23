"""Kanji Renderer web app. Start with `uv run kanji-renderer`."""

import logging

from flask import Flask

from kanji_renderer.config import Settings, load_settings
from kanji_renderer.db import init_db
from kanji_renderer.dictionary.client import JotobaClient, KanjiDictionary
from kanji_renderer.llm.client import GeminiClient, LLMClient
from kanji_renderer.web import analyses, chat, common, pages, render

MAX_ATTACHMENTS = 4  # chat images per message; also sizes the request limit


def create_app(
    settings: Settings | None = None, llm: LLMClient | None = None, dictionary: KanjiDictionary | None = None
) -> Flask:
    """Build the Flask app.

    Args:
        settings: Defaults to `load_settings()` (reads .env).
        llm: Defaults to the Gemini client; tests pass a fake.
        dictionary: Defaults to the Jotoba client; tests pass a fake.

    Raises:
        ConfigError: If the settings are invalid.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = settings or load_settings()
    init_db(settings.db_path)
    app = Flask(__name__)
    app.json.sort_keys = False  # type: ignore[attr-defined]  # keep Kanji in order of appearance
    # one render image or up to MAX_ATTACHMENTS chat images, plus form overhead
    app.config["MAX_CONTENT_LENGTH"] = settings.max_upload_bytes * MAX_ATTACHMENTS + 1024 * 1024
    app.config["MAX_ATTACHMENTS"] = MAX_ATTACHMENTS
    app.extensions[common.SETTINGS_KEY] = settings
    app.extensions[common.LLM_KEY] = llm or GeminiClient(settings)
    app.extensions[common.DICTIONARY_KEY] = dictionary or JotobaClient(settings)
    app.before_request(common.check_access_token)
    app.teardown_appcontext(common.close_db)
    common.register_error_handlers(app)
    for blueprint in (pages.bp, analyses.bp, render.bp, chat.bp):
        app.register_blueprint(blueprint)
    return app
