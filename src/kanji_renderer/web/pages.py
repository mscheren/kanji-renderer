"""The single HTML page; everything else is loaded through the JSON API."""

from flask import Blueprint, render_template

bp = Blueprint("pages", __name__)


@bp.get("/")
def index() -> str:
    """Render the app shell."""
    return render_template("index.html")
