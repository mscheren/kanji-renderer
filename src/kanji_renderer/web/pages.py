"""The single HTML page; everything else is loaded through the JSON API."""

from flask import Blueprint, render_template

from kanji_renderer.web import common

bp = Blueprint("pages", __name__)


@bp.get("/")
def index() -> str:
    """Render the app shell."""
    return render_template("index.html", settings_url=common.settings().settings_url)
