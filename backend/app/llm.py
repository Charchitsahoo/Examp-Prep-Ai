"""Structured output from the language model, behind a small interface."""

import logging
import time
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from .config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

ATTEMPTS = 3
RETRY_STATUS = {408, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """A failure whose message is safe to show the user."""


class LLM(Protocol):
    def generate(self, system: str, prompt: str, schema: type[T]) -> T: ...


class GeminiLLM:
    def __init__(self, client, model: str, backoff_seconds: float = 5):
        self._client = client
        self._model = model
        self._backoff = backoff_seconds

    def generate(self, system: str, prompt: str, schema: type[T]) -> T:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                interaction = self._client.interactions.create(
                    model=self._model,
                    system_instruction=system,
                    input=prompt,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema.model_json_schema(),
                    },
                    store=False,  # do not keep document text on the provider's side
                )
                return schema.model_validate_json(interaction.output_text or "")
            except ValidationError as exc:
                log.warning("model output did not match the schema (attempt %d)", attempt)
                if attempt == ATTEMPTS:
                    raise LLMError("The model returned data in an unexpected format.") from exc
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                log.warning("Gemini request failed (attempt %d): %s", attempt, exc)
                if status not in RETRY_STATUS or attempt == ATTEMPTS:
                    raise LLMError(_explain(status)) from exc
                time.sleep(self._backoff * attempt**2)
        raise AssertionError("unreachable")


def _explain(status) -> str:
    if status == 429:
        return "Gemini rate limit reached. Try again in a few minutes."
    if status in (401, 403):
        return "Gemini rejected the API key. Check GEMINI_API_KEY."
    if status == 404:
        return "The configured Gemini model was not found. Check GEMINI_MODEL."
    return "The Gemini request failed. See the server log."


def get_llm() -> LLM:
    settings = get_settings()
    key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
    if not key:
        raise LLMError("Add GEMINI_API_KEY to backend/.env, restart, then run extraction again.")
    from google import genai

    return GeminiLLM(genai.Client(api_key=key), settings.gemini_model)
