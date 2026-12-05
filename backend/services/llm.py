"""Structured LLM calls with a timeout, bounded retries and schema validation.

The model is asked for JSON and its reply is parsed into a Pydantic model;
anything that does not validate is treated like any other failure. Callers
receive either a validated object or an ``LLMError`` and decide how to
degrade. Nothing here blocks the event loop: the Gemini SDK's async client is
used and every attempt is bounded by ``asyncio.wait_for``.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Protocol, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The model could not produce a valid answer (after retries)."""


class LLMNotConfiguredError(LLMError):
    pass


class LLMClient(Protocol):
    async def generate(self, prompt: str, schema: type[T], *, operation: str) -> T: ...


class _RetryableError(Exception):
    pass


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, ValidationError, ValueError, _RetryableError)):
        return True  # timeouts and malformed output may succeed on a second try
    if isinstance(exc, genai_errors.ServerError):
        return True
    if isinstance(exc, genai_errors.ClientError):
        return exc.code == 429  # rate limited; other 4xx (bad key, bad request) won't heal
    return False


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout_seconds: float,
        max_attempts: int,
        backoff_base_seconds: float = 0.5,
    ) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._timeout = timeout_seconds
        self._max_attempts = max_attempts
        self._backoff = backoff_base_seconds

    async def _call(self, prompt: str) -> str:
        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json", temperature=0.4
            ),
        )
        if not response.text:
            raise _RetryableError("empty response")
        return response.text

    async def generate(self, prompt: str, schema: type[T], *, operation: str) -> T:
        last_error: BaseException | None = None
        for attempt in range(1, self._max_attempts + 1):
            started = time.perf_counter()
            try:
                text = await asyncio.wait_for(self._call(prompt), timeout=self._timeout)
                result = schema.model_validate_json(text)
                logger.info(
                    "llm_call",
                    extra={
                        "operation": operation,
                        "attempt": attempt,
                        "outcome": "ok",
                        "duration_ms": round((time.perf_counter() - started) * 1000),
                    },
                )
                return result
            except Exception as exc:  # classified below; never swallowed silently
                last_error = exc
                retryable = _is_retryable(exc)
                logger.warning(
                    "llm_call",
                    extra={
                        "operation": operation,
                        "attempt": attempt,
                        "outcome": "retry"
                        if retryable and attempt < self._max_attempts
                        else "fail",
                        "error_type": type(exc).__name__,
                        "duration_ms": round((time.perf_counter() - started) * 1000),
                    },
                )
                if not retryable or attempt == self._max_attempts:
                    break
                # Exponential backoff with full jitter.
                await asyncio.sleep(random.uniform(0, self._backoff * 2 ** (attempt - 1)))  # noqa: S311  (jitter, not security)
        raise LLMError(f"{operation} failed: {type(last_error).__name__}") from last_error


class UnconfiguredLLMClient:
    """Used when GEMINI_API_KEY is not set: every call degrades immediately."""

    async def generate(self, prompt: str, schema: type[T], *, operation: str) -> T:
        raise LLMNotConfiguredError("GEMINI_API_KEY is not configured")
