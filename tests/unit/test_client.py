from types import SimpleNamespace
from unittest.mock import MagicMock

import openai
import pytest

from kanji_renderer.llm.client import GeminiClient, LLMError
from kanji_renderer.llm.schemas import AnalysisTitle

MESSAGES = [{"role": "user", "content": "Hi"}]


@pytest.fixture
def gemini(settings):
    client = GeminiClient(settings)
    client._client = MagicMock()  # noqa: SLF001 - replace the OpenAI client with a mock
    return client


def _status_error(status: int) -> openai.APIStatusError:
    response = MagicMock(status_code=status, headers={})
    return openai.APIStatusError("error", response=response, body=None)


def test_parse_uses_temperature_zero_and_effort(gemini):
    completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=AnalysisTitle(title="T")))])
    gemini._client.chat.completions.parse.return_value = completion
    assert gemini.parse("model", MESSAGES, AnalysisTitle, "low") == AnalysisTitle(title="T")
    kwargs = gemini._client.chat.completions.parse.call_args.kwargs
    assert kwargs["temperature"] == 0
    assert kwargs["reasoning_effort"] == "low"
    assert kwargs["response_format"] is AnalysisTitle


def test_parse_omits_effort_when_not_set(gemini):
    completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=AnalysisTitle(title="T")))])
    gemini._client.chat.completions.parse.return_value = completion
    gemini.parse("model", MESSAGES, AnalysisTitle, None)
    assert gemini._client.chat.completions.parse.call_args.kwargs["reasoning_effort"] is openai.omit


def test_parse_without_structured_answer(gemini):
    completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=None))])
    gemini._client.chat.completions.parse.return_value = completion
    with pytest.raises(LLMError, match="no usable answer"):
        gemini.parse("model", MESSAGES, AnalysisTitle, None)


@pytest.mark.parametrize(
    ("status", "message"), [(429, "quota"), (503, "unavailable"), (400, "request to the Gemini API failed")]
)
def test_parse_maps_api_errors(gemini, status, message):
    gemini._client.chat.completions.parse.side_effect = _status_error(status)
    with pytest.raises(LLMError, match=message):
        gemini.parse("model", MESSAGES, AnalysisTitle, None)


def test_stream_yields_content_pieces(gemini):
    def chunk(text):
        return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text))])

    gemini._client.chat.completions.create.return_value = iter(
        [chunk("Hel"), chunk(None), chunk("lo"), SimpleNamespace(choices=[])]
    )
    assert list(gemini.stream("model", MESSAGES, "low")) == ["Hel", "lo"]
    assert gemini._client.chat.completions.create.call_args.kwargs["stream"] is True


def test_stream_maps_api_errors(gemini):
    gemini._client.chat.completions.create.side_effect = _status_error(503)
    with pytest.raises(LLMError, match="unavailable"):
        list(gemini.stream("model", MESSAGES, None))
