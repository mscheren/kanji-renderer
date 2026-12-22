from kanji_renderer.images import validate_image
from kanji_renderer.llm.schemas import KanjiAnalysis, KanjiInfo, Line, Segment
from kanji_renderer.repository import projects, renders
from kanji_renderer.services.analysis import NO_KANJI_MESSAGE, analyze_image, normalize, set_project_render
from tests.fakes import JPEG, PNG, FakeDictionary, FakeLLMClient, kanji_analysis, no_kanji_analysis


def test_normalize_kanji_result():
    result = normalize(kanji_analysis())
    assert result["status"] == "kanji"
    assert result["title"] == "日本語を勉強します。"  # transcribed text, not the model title
    # empty segments and lines are dropped, readings forced to Katakana
    assert result["lines"] == [
        [
            {"text": "日本語", "reading": "ニホンゴ"},
            {"text": "を", "reading": "ヲ"},
            {"text": "勉強", "reading": "ベンキョウ"},
            {"text": "します", "reading": "シマス"},
            {"text": "。", "reading": ""},
        ]
    ]
    # only Kanji that occur in the text, first entry wins, empty values dropped, on'yomi in Katakana
    assert list(result["kanji"]) == ["日", "本", "語", "勉"]
    assert result["kanji"]["日"] == {
        "meanings": ["day", "sun"],
        "onyomi": ["ニチ", "ジツ"],
        "kunyomi": ["ひ"],
        "nanori": [],
    }
    assert result["kanji"]["本"]["meanings"] == ["book"]


def test_normalize_no_kanji_when_model_says_so():
    assert normalize(no_kanji_analysis()) == {
        "status": "no_kanji",
        "message": NO_KANJI_MESSAGE,
        "title": "A blue square",
    }


def test_normalize_no_kanji_when_text_has_no_kanji_despite_model_flag():
    analysis = KanjiAnalysis(
        contains_japanese_kanji=True,
        title="Kana",
        kanji=[],
        lines=[Line(segments=[Segment(text="ひらがな", reading="ヒラガナ")])],
    )
    result = normalize(analysis)
    assert result["status"] == "no_kanji"
    assert result["message"] == "No Kanji found."


def test_analyze_image_sends_system_prompt_and_image(settings):
    llm = FakeLLMClient()
    result = analyze_image(llm, FakeDictionary(), settings, validate_image(PNG, settings.max_upload_bytes))
    assert result["lines"] == normalize(kanji_analysis())["lines"]
    assert result["kanji"]["日"]["source"] == "dictionary"
    _, messages = llm.calls[0]
    assert messages[0]["role"] == "system"
    assert messages[1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_set_project_render_stores_render_and_name(conn, settings):
    llm = FakeLLMClient()
    project_id = projects.create_project(conn)
    image = validate_image(PNG, settings.max_upload_bytes)
    assert set_project_render(conn, llm, FakeDictionary(), settings, project_id, image)
    render = renders.get_render(conn, project_id)
    assert render["sha256"] == image.sha256
    assert render["result"]["status"] == "kanji"
    assert projects.get_project(conn, project_id)["name"] == "日本語を勉強します。"


def test_same_image_in_same_project_keeps_render(conn, settings):
    llm = FakeLLMClient()
    project_id = projects.create_project(conn)
    image = validate_image(PNG, settings.max_upload_bytes)
    set_project_render(conn, llm, FakeDictionary(), settings, project_id, image)
    image_id = renders.get_render(conn, project_id)["image_id"]
    assert not set_project_render(conn, llm, FakeDictionary(), settings, project_id, image)
    assert renders.get_render(conn, project_id)["image_id"] == image_id
    assert llm.kinds() == ["parse:KanjiAnalysis"]


def test_same_image_in_other_project_is_analysed_again(conn, settings):
    llm = FakeLLMClient()
    image = validate_image(PNG, settings.max_upload_bytes)
    for _ in range(2):
        assert set_project_render(conn, llm, FakeDictionary(), settings, projects.create_project(conn), image)
    assert llm.kinds() == ["parse:KanjiAnalysis", "parse:KanjiAnalysis"]


def test_different_image_in_same_project_is_analysed(conn, settings):
    llm = FakeLLMClient()
    project_id = projects.create_project(conn)
    set_project_render(
        conn, llm, FakeDictionary(), settings, project_id, validate_image(PNG, settings.max_upload_bytes)
    )
    assert set_project_render(
        conn, llm, FakeDictionary(), settings, project_id, validate_image(JPEG, settings.max_upload_bytes)
    )
    assert len(llm.calls) == 2


def test_normalize_drops_malformed_readings():
    analysis = kanji_analysis()
    analysis.kanji[0] = KanjiInfo(
        character="日",
        meanings=["day"],
        onyomi=["にち", "ニチ", "nichi", "ジツ"],
        kunyomi=["ひ", "し強い.る", "-び", "か"],
        nanori=["あき", "ア"],
    )
    info = normalize(analysis)["kanji"]["日"]
    assert info == {"meanings": ["day"], "onyomi": ["ニチ", "ジツ"], "kunyomi": ["ひ", "-び", "か"], "nanori": ["あき"]}
