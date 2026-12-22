"""LLM access behind a small protocol: Gemini via its OpenAI-compatible endpoint (fake in tests/fakes.py)."""

import logging
from collections.abc import Iterator
from typing import Any, Protocol, TypeVar, cast

import openai
from openai import OpenAI, Stream
from openai.types.chat import ChatCompletionChunk
from pydantic import BaseModel

from kanji_renderer.config import Settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# The OpenAI client retries 429 and 5xx with exponential back-off; Gemini reports overload as 503
MAX_RETRIES = 5
TIMEOUT_SECONDS = 90


class LLMError(RuntimeError):
    """The model returned no usable answer or the API failed. The message is safe to show to users."""


class LLMClient(Protocol):
    """What the services need from a language model."""

    def parse(self, model: str, messages: list[dict[str, Any]], schema: type[T], effort: str | None) -> T:
        """Return a structured answer validated against `schema` (temperature 0)."""

    def stream(self, model: str, messages: list[dict[str, Any]], effort: str | None) -> Iterator[str]:
        """Yield the answer text in pieces."""


def _reasoning(effort: str | None) -> Any:
    """Value for `reasoning_effort`: the configured effort, or left out of the request when not set."""
    return effort or openai.omit


def _api_error_message(exc: openai.APIError) -> str:
    status = getattr(exc, "status_code", None)
    if status == 429:
        return "The Gemini API quota is exhausted. Please try again later."
    if status is not None and status >= 500:
        return "The Gemini API is currently unavailable. Please try again later."
    return "The request to the Gemini API failed."


class GeminiClient:
    """Gemini through the OpenAI-compatible endpoint (the API does not support `seed`)."""

    def __init__(self, settings: Settings):
        self._client = OpenAI(
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            max_retries=MAX_RETRIES,
            timeout=TIMEOUT_SECONDS,
        )

    def parse(self, model: str, messages: list[dict[str, Any]], schema: type[T], effort: str | None) -> T:
        """Structured answer at temperature 0. Raises LLMError on API failures or an empty answer."""
        try:
            completion = self._client.chat.completions.parse(
                model=model,
                messages=messages,  # type: ignore[arg-type]
                response_format=schema,
                temperature=0,
                reasoning_effort=_reasoning(effort),
            )
        except openai.APIError as exc:
            logger.error("Gemini parse request failed (model %s): %s", model, exc)
            raise LLMError(_api_error_message(exc)) from exc
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            logger.error("Gemini returned no structured answer (model %s)", model)
            raise LLMError("The model returned no usable answer.")
        return parsed

    def stream(self, model: str, messages: list[dict[str, Any]], effort: str | None) -> Iterator[str]:
        """Streamed answer text. Raises LLMError on API failures (also mid-stream)."""
        try:
            # cast: with an Any-typed argument mypy cannot pick the stream=True overload
            response = cast(
                Stream[ChatCompletionChunk],
                self._client.chat.completions.create(
                    model=model,
                    messages=messages,  # type: ignore[arg-type]
                    stream=True,
                    reasoning_effort=_reasoning(effort),
                ),
            )
            for chunk in response:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except openai.APIError as exc:
            logger.error("Gemini stream request failed (model %s): %s", model, exc)
            raise LLMError(_api_error_message(exc)) from exc
