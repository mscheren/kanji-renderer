import pytest

from kanji_renderer.repository import projects
from kanji_renderer.services.titles import (
    TEXT_TITLE_LENGTH,
    apply_title,
    clean_title,
    infer_title_from_message,
    text_title,
)
from tests.fakes import FakeLLMClient


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('  "Tokyo   Station sign". ', "Tokyo Station sign"),
        ("「駅の看板」", "駅の看板"),
        ("x" * 100, "x" * projects.MAX_NAME_LENGTH),
        ('" . "', None),
    ],
)
def test_clean_title(raw, expected):
    assert clean_title(raw) == expected


def test_apply_title_only_replaces_placeholder(conn):
    project_id = projects.create_project(conn)
    assert apply_title(conn, project_id, "First")
    assert not apply_title(conn, project_id, "Second")
    assert projects.get_project(conn, project_id)["name"] == "First"


def test_apply_title_never_overwrites_user_name(conn):
    project_id = projects.create_project(conn)
    projects.rename_project(conn, project_id, "Mine")
    assert not apply_title(conn, project_id, "Inferred")
    assert projects.get_project(conn, project_id)["name_source"] == "user"


def test_infer_title_from_message(conn, settings):
    llm = FakeLLMClient()
    project_id = projects.create_project(conn)
    assert infer_title_from_message(conn, llm, settings, project_id, "What does 駅 mean?")
    assert projects.get_project(conn, project_id)["name"] == "Kanji questions"
    # second message: name already set, no further LLM call
    assert not infer_title_from_message(conn, llm, settings, project_id, "And 東?")
    assert llm.kinds() == ["parse:ProjectTitle"]


def test_infer_title_skips_empty_message(conn, settings):
    llm = FakeLLMClient()
    project_id = projects.create_project(conn)
    assert not infer_title_from_message(conn, llm, settings, project_id, "  ")
    assert llm.calls == []


def test_infer_title_failure_keeps_placeholder(conn, settings):
    llm = FakeLLMClient(fail={"ProjectTitle"})
    project_id = projects.create_project(conn)
    assert not infer_title_from_message(conn, llm, settings, project_id, "Hello")
    assert projects.get_project(conn, project_id)["name"] == projects.DEFAULT_NAME


def _lines(*texts):
    return [[{"text": text, "reading": ""}] for text in texts]


def test_text_title_uses_transcribed_text():
    assert text_title(_lines("往人")) == "往人"
    assert text_title(_lines("日本語の勉強", "毎日練習する")) == "日本語の勉強 毎日練習する"


def test_text_title_cuts_long_text():
    title = text_title(_lines("漢" * 40))
    assert title == "漢" * TEXT_TITLE_LENGTH + "…"
