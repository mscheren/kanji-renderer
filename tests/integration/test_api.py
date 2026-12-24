"""End-to-end flows through the Flask API with the fake LLM client."""

import io
import json

from kanji_renderer.llm.schemas import KanjiRecognition
from kanji_renderer.repository import analyses
from tests.fakes import JPEG, PNG, no_kanji_recognition


def _create(client) -> int:
    response = client.post("/api/analyses")
    assert response.status_code == 201
    return response.get_json()["analysis"]["id"]


def _upload(client, analysis_id, data=PNG):
    return client.post(
        f"/api/analyses/{analysis_id}/render",
        data={"image": (io.BytesIO(data), "img.png")},
        content_type="multipart/form-data",
    )


def _chat(client, analysis_id, content="", images=()):
    data = {"content": content, "images": [(io.BytesIO(img), f"{i}.png") for i, img in enumerate(images)]}
    response = client.post(f"/api/analyses/{analysis_id}/messages", data=data, content_type="multipart/form-data")
    return response, [json.loads(line) for line in response.get_data(as_text=True).splitlines() if line]


def test_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Kanji Renderer" in response.data


def test_favicon(client):
    assert b'href="/static/favicon.svg"' in client.get("/").data
    response = client.get("/static/favicon.svg")
    assert response.status_code == 200
    assert response.mimetype == "image/svg+xml"


def test_analysis_crud(client):
    analysis_id = _create(client)
    assert client.get("/api/analyses").get_json()["analyses"][0]["name"] == analyses.DEFAULT_NAME

    response = client.patch(f"/api/analyses/{analysis_id}", json={"name": "  My   analysis "})
    assert response.get_json()["analysis"]["name"] == "My analysis"
    assert client.patch(f"/api/analyses/{analysis_id}", json={"name": " "}).status_code == 400
    assert client.patch(f"/api/analyses/{analysis_id}", json={"name": "x" * 81}).status_code == 400
    assert client.patch(f"/api/analyses/{analysis_id}", data="nope").status_code == 400

    assert client.delete(f"/api/analyses/{analysis_id}").status_code == 204
    assert client.get(f"/api/analyses/{analysis_id}").status_code == 404
    assert client.get(f"/api/analyses/{analysis_id}").get_json() == {"error": "Analysis not found."}


def test_render_upload_renders_kanji_and_infers_name(client, llm):
    analysis_id = _create(client)
    data = _upload(client, analysis_id).get_json()
    render = data["render"]
    assert render["status"] == "kanji"
    assert render["lines"][0][0] == {"text": "日本語", "reading": "ニホンゴ"}
    assert set(render["kanji"]) == {"日", "本", "語", "勉"}
    assert render["kanji"]["日"]["source"] == "dictionary"
    assert render["kanji"]["語"]["source"] == "model"
    assert data["analysis"]["name"] == "日本語を勉強します。"
    assert data["analysis"]["has_render"] is True

    image = client.get(render["image_url"])
    assert image.data == PNG
    assert image.mimetype == "image/png"
    assert image.headers["X-Content-Type-Options"] == "nosniff"
    assert llm.kinds() == ["parse:KanjiRecognition"]


def test_same_image_is_recognized_again_in_another_analysis(client, llm):
    _upload(client, _create(client))
    _upload(client, _create(client))
    assert llm.kinds() == ["parse:KanjiRecognition", "parse:KanjiRecognition"]


def test_same_image_in_same_analysis_keeps_render(client, llm):
    analysis_id = _create(client)
    first = _upload(client, analysis_id).get_json()["render"]
    second = _upload(client, analysis_id).get_json()["render"]
    assert first == second
    assert llm.kinds() == ["parse:KanjiRecognition"]


def test_no_kanji_render(client, llm):
    llm.responses[KanjiRecognition] = no_kanji_recognition
    analysis_id = _create(client)
    render = _upload(client, analysis_id).get_json()["render"]
    assert render["status"] == "no_kanji"
    assert render["message"] == "No Kanji found."


def test_replacing_render_keeps_one_render_and_user_name(client):
    analysis_id = _create(client)
    client.patch(f"/api/analyses/{analysis_id}", json={"name": "Mine"})
    first = _upload(client, analysis_id).get_json()["render"]["image_url"]
    data = _upload(client, analysis_id, JPEG).get_json()
    assert data["analysis"]["name"] == "Mine"
    assert data["render"]["image_url"] != first
    assert client.get(first).status_code == 404


def test_render_upload_errors(client, llm):
    analysis_id = _create(client)
    assert client.post(f"/api/analyses/{analysis_id}/render").get_json() == {"error": "No image was uploaded."}
    response = _upload(client, analysis_id, b"GIF89a not supported")
    assert response.status_code == 400
    assert "Unsupported" in response.get_json()["error"]
    assert _upload(client, analysis_id, PNG + b"0" * 2 * 1024 * 1024).status_code in (400, 413)
    assert _upload(client, 999).status_code == 404

    llm.fail.add("KanjiRecognition")
    response = _upload(client, analysis_id)
    assert response.status_code == 502
    assert "unavailable" in response.get_json()["error"]
    assert client.get(f"/api/analyses/{analysis_id}").get_json()["render"] is None


def test_image_of_other_analysis_is_not_served(client):
    analysis_a, analysis_b = _create(client), _create(client)
    url = _upload(client, analysis_a).get_json()["render"]["image_url"]
    image_id = url.rsplit("/", 1)[1]
    assert client.get(f"/api/analyses/{analysis_b}/images/{image_id}").status_code == 404


def test_chat_streams_answer_and_infers_name(client, llm):
    analysis_id = _create(client)
    response, events = _chat(client, analysis_id, "What does 駅 mean?", images=[PNG])
    assert response.mimetype == "application/x-ndjson"
    assert events[0]["type"] == "user"
    assert events[0]["message"]["content"] == "What does 駅 mean?"
    assert len(events[0]["message"]["images"]) == 1
    assert "".join(e["text"] for e in events if e["type"] == "delta") == "This is a test answer."
    done = events[-1]
    assert done["type"] == "done"
    assert done["message"]["role"] == "assistant"
    assert done["analysis"]["name"] == "Kanji questions"

    history = client.get(f"/api/analyses/{analysis_id}").get_json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert client.get(history[0]["images"][0]).data == PNG
    assert llm.kinds() == ["stream", "parse:AnalysisTitle"]


def test_chat_after_render_does_not_rename(client, llm):
    analysis_id = _create(client)
    _upload(client, analysis_id)
    _, events = _chat(client, analysis_id, "Explain 勉強")
    assert events[-1]["analysis"]["name"] == "日本語を勉強します。"
    assert "parse:AnalysisTitle" not in llm.kinds()


def test_chat_validation(client):
    analysis_id = _create(client)
    assert _chat(client, analysis_id, "  ")[0].status_code == 400
    assert _chat(client, analysis_id, "x" * 4001)[0].status_code == 400
    assert _chat(client, analysis_id, "Hi", images=[PNG] * 5)[0].status_code == 400
    assert _chat(client, analysis_id, "Hi", images=[b"nope"])[0].status_code == 400
    assert client.get(f"/api/analyses/{analysis_id}").get_json()["messages"] == []


def test_chat_error_keeps_user_message(client, llm):
    llm.fail.add("stream")
    analysis_id = _create(client)
    _, events = _chat(client, analysis_id, "Hello")
    assert [e["type"] for e in events] == ["user", "error"]
    assert [m["role"] for m in client.get(f"/api/analyses/{analysis_id}").get_json()["messages"]] == ["user"]


def test_chat_empty_answer_is_an_error(client, llm):
    llm.stream_text = "   "
    analysis_id = _create(client)
    _, events = _chat(client, analysis_id, "Hello")
    assert events[-1] == {"type": "error", "message": "The model returned an empty answer."}


def test_unexpected_error_returns_json(app, client, monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("kanji_renderer.web.analyses.analysis_repo.list_analyses", broken)
    response = client.get("/api/analyses")
    assert response.status_code == 500
    assert response.get_json() == {"error": "An unexpected error occurred."}


def test_desktop_page_has_no_settings_link(client):
    assert "sidebar-settings" not in client.get("/").get_data(as_text=True)
