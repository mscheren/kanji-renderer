import json

from kanji_renderer.images import validate_image
from kanji_renderer.llm.prompts import CHAT_NO_RENDER
from kanji_renderer.repository import messages, projects, renders
from kanji_renderer.services.chat import RENDER_IMAGE_LABEL, build_messages, stream_reply
from tests.fakes import JPEG, PNG, FakeLLMClient


def _project_with_render(conn):
    project_id = projects.create_project(conn)
    image_id = renders.add_image(conn, project_id, validate_image(PNG, 10_000))
    renders.set_render(conn, project_id, image_id, {"status": "kanji", "title": "駅"})
    return project_id


def test_build_messages_includes_analysis_and_render_image(conn, settings):
    project_id = _project_with_render(conn)
    attachment = renders.add_image(conn, project_id, validate_image(JPEG, 10_000))
    messages.add_message(conn, project_id, "user", "What is this?", [attachment])

    result = build_messages(conn, settings, project_id)
    assert result[0]["role"] == "system"
    assert json.dumps({"status": "kanji", "title": "駅"}, ensure_ascii=False) in result[0]["content"]
    parts = result[1]["content"]
    assert parts[0] == {"type": "text", "text": RENDER_IMAGE_LABEL}
    assert parts[1]["image_url"]["url"].startswith("data:image/png")
    assert parts[2] == {"type": "text", "text": "What is this?"}
    assert parts[3]["image_url"]["url"].startswith("data:image/jpeg")


def test_build_messages_without_render(conn, settings):
    project_id = projects.create_project(conn)
    messages.add_message(conn, project_id, "user", "Hello")
    result = build_messages(conn, settings, project_id)
    assert CHAT_NO_RENDER in result[0]["content"]
    assert result[1] == {"role": "user", "content": [{"type": "text", "text": "Hello"}]}


def test_history_window_starts_with_user_turn(conn, settings):
    # chat_history_limit is 4 in the test settings: the window would start with an assistant message
    project_id = _project_with_render(conn)
    for index in range(3):
        messages.add_message(conn, project_id, "user", f"q{index}")
        messages.add_message(conn, project_id, "assistant", f"a{index}")
    messages.add_message(conn, project_id, "user", "q3")

    result = build_messages(conn, settings, project_id)
    roles = [m["role"] for m in result]
    assert roles == ["system", "user", "assistant", "user"]
    assert result[1]["content"][0]["text"] == RENDER_IMAGE_LABEL  # render image moves with the window
    assert result[1]["content"][2]["text"] == "q2"


def test_stream_reply_streams_from_llm(conn, settings):
    project_id = _project_with_render(conn)
    messages.add_message(conn, project_id, "user", "Hi")
    llm = FakeLLMClient(stream_text="Hello there")
    assert "".join(stream_reply(conn, llm, settings, project_id)) == "Hello there"
    assert llm.kinds() == ["stream"]
