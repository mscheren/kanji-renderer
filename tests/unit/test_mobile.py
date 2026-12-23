"""The Android entry point, run on the desktop: real server on a free port, no external requests."""

import os

import httpx2
import pytest

from kanji_renderer import mobile
from kanji_renderer.config import ConfigError
from kanji_renderer.web.common import ACCESS_COOKIE


@pytest.fixture
def ca_bundle(tmp_path, monkeypatch) -> str:
    monkeypatch.setenv("SSL_CERT_FILE", "")  # restored after the test
    path = tmp_path / "cacert.pem"
    path.write_text("", encoding="utf-8")
    return str(path)


@pytest.fixture
def start(tmp_path, ca_bundle, monkeypatch):
    # the clients would load the (empty) CA bundle when they are created
    monkeypatch.setattr("kanji_renderer.GeminiClient", lambda settings: settings)
    monkeypatch.setattr("kanji_renderer.JotobaClient", lambda settings: settings)
    yield lambda **kwargs: mobile.start("key", str(tmp_path), ca_bundle, **kwargs)
    mobile.stop()


def _get(info, path="/api/analyses", token=None) -> int:
    cookies = {ACCESS_COOKIE: token} if token is not None else {}
    with httpx2.Client(cookies=cookies, trust_env=False, verify=False) as client:  # noqa: S501 - plain http
        return client.get(f"http://127.0.0.1:{info['port']}{path}").status_code


def test_start_serves_the_app_only_with_token(start, tmp_path, ca_bundle):
    info = start()
    assert _get(info, token=info["token"]) == 200
    assert _get(info, "/static/app.css", token=info["token"]) == 200
    assert _get(info) == 403
    assert _get(info, "/static/app.css", token="wrong") == 403  # noqa: S106 - not a secret
    assert (tmp_path / "app.db").is_file()
    assert os.environ["SSL_CERT_FILE"] == ca_bundle


def test_start_twice_returns_the_running_server(start):
    assert start() == start()


def test_stop_and_restart_with_new_token(start):
    first = start()
    mobile.stop()
    with pytest.raises(httpx2.ConnectError):
        _get(first)
    second = start(options={"REASONING_EFFORT_CHAT": "high"})
    assert second["token"] != first["token"]


def test_stop_without_server_does_nothing():
    mobile.stop()


@pytest.mark.parametrize("options", [{"MAX_UPLOAD_MB": "x"}, {"REASONING_EFFORT_CHAT": "extreme"}])
def test_invalid_options(start, options):
    with pytest.raises(ConfigError):
        start(options=options)


def test_missing_ca_bundle(tmp_path):
    with pytest.raises(ConfigError, match="CA bundle"):
        mobile.start("key", str(tmp_path), str(tmp_path / "missing.pem"))
