"""Structured output from the language model, behind a small interface."""

import logging
import time
from functools import lru_cache
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from .config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

ROUNDS = 3  # passes over the model list
TIMEOUT_SECONDS = 120
# No status at all means a timeout or dropped connection.
RETRY_STATUS = {None, 408, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """A failure whose message is safe to show the user."""


class LLM(Protocol):
    def generate(self, system: str, prompt: str, schema: type[T]) -> T: ...


class GeminiLLM:
    def __init__(self, client, models: list[str], backoff_seconds: float = 5):
        self._client = client
        self._models = list(dict.fromkeys(m for m in models if m))
        self._backoff = backoff_seconds

    def generate(self, system: str, prompt: str, schema: type[T]) -> T:
        """Try each model in turn, so one overloaded model does not fail the job."""
        status, bad_output = None, None
        for round_number in range(1, ROUNDS + 1):
            for model in self._models:
                try:
                    return self._ask(model, system, prompt, schema)
                except ValidationError as exc:
                    log.warning("%s output did not match the schema", model)
                    bad_output = exc
                except Exception as exc:
                    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                    log.warning("request to %s failed: %s", model, exc)
                    # A bad key or request fails the same way everywhere; a missing
                    # model (404) does not.
                    if status not in RETRY_STATUS | {404}:
                        raise LLMError(_explain(status)) from exc
            if round_number < ROUNDS:
                time.sleep(self._backoff * round_number**2)
        if bad_output:
            raise LLMError("The model returned data in an unexpected format.") from bad_output
        raise LLMError(_explain(status))

    def _ask(self, model: str, system: str, prompt: str, schema: type[T]) -> T:
        interaction = self._client.interactions.create(
            model=model,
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
    return GeminiLLM(gemini_client(key), [settings.gemini_model, settings.gemini_fallback_model])


@lru_cache(maxsize=1)
def gemini_client(key: str):
    """One client for the whole process."""
    from google import genai
    from google.genai import types

    # Callers do the retrying, so turn off the SDK's own retries.
    options = types.HttpOptions(
        timeout=TIMEOUT_SECONDS * 1000, retry_options=types.HttpRetryOptions(attempts=1)
    )
    return genai.Client(api_key=key, http_options=options)
