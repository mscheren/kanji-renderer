"""Entry point for the Android app: runs the web app in-process for the WebView (called from Kotlin via Chaquopy)."""

import logging
import os
import secrets
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from werkzeug.serving import BaseWSGIServer, make_server

from kanji_renderer import create_app
from kanji_renderer.config import ConfigError, settings_from_mapping

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
DB_NAME = "app.db"


@dataclass(frozen=True)
class _Running:
    server: BaseWSGIServer
    thread: threading.Thread
    token: str

    def info(self) -> dict[str, int | str]:
        """What the shell needs to open the app."""
        return {"port": self.server.server_port, "token": self.token}


_lock = threading.Lock()
_state: dict[str, _Running] = {}  # at most one entry: the running server


def start(
    api_key: str, data_dir: str, ca_bundle: str, options: Mapping[str, str] | None = None
) -> dict[str, int | str]:
    """Start the server on a free port. If it already runs, return its data; call `stop()` first to apply new values.

    Args:
        api_key: Gemini API key.
        data_dir: Private directory of the app for the database.
        ca_bundle: PEM file with CA certificates. Needed because httpx2 only searches Linux system paths.
        options: Further settings, keys as in .env.example.

    Returns:
        `port` and `token`; the token is required as cookie `common.ACCESS_COOKIE` on every request.

    Raises:
        ConfigError: If a value is invalid or the CA bundle is missing.
    """
    with _lock:
        if running := _state.get("server"):
            return running.info()
        if not Path(ca_bundle).is_file():
            raise ConfigError(f"CA bundle not found: {ca_bundle}")
        os.environ["SSL_CERT_FILE"] = ca_bundle
        token = secrets.token_urlsafe(32)
        values = {**(options or {}), "GEMINI_API_KEY": api_key, "DB_PATH": str(Path(data_dir) / DB_NAME)}
        app = create_app(settings_from_mapping(values, access_token=token))
        server = make_server(HOST, 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, name="kanji-renderer", daemon=True)
        thread.start()
        _state["server"] = _Running(server, thread, token)
        logger.info("Server started on port %d", server.server_port)
        return _state["server"].info()


def stop() -> None:
    """Stop the server, if it runs."""
    with _lock:
        if running := _state.pop("server", None):
            running.server.shutdown()
            running.thread.join()
            running.server.server_close()
            logger.info("Server stopped")
