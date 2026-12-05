"""Retry/timeout policy of the Gemini client, with the network call faked."""

import asyncio
import time

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel

from backend.services.llm import (
    GeminiClient,
    LLMError,
    LLMNotConfiguredError,
    UnconfiguredLLMClient,
)


class Out(BaseModel):
    answer: str


def _client(
    responses: list[object], *, timeout: float = 1.0, attempts: int = 3
) -> tuple[GeminiClient, list[int]]:
    client = GeminiClient(
        "test-key",
        "test-model",
        timeout_seconds=timeout,
        max_attempts=attempts,
        backoff_base_seconds=0,
    )
    calls: list[int] = []

    async def fake_call(prompt: str) -> str:
        calls.append(1)
        item = responses[min(len(calls), len(responses)) - 1]
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, float):  # simulate latency
            await asyncio.sleep(item)
            return '{"answer": "late"}'
        return str(item)

    client._call = fake_call  # type: ignore[method-assign]
    return client, calls


async def test_returns_validated_object() -> None:
    client, calls = _client(['{"answer": "42"}'])
    assert (await client.generate("p", Out, operation="t")).answer == "42"
    assert len(calls) == 1


async def test_retries_invalid_json_then_succeeds() -> None:
    client, calls = _client(["not json", '{"wrong_key": 1}', '{"answer": "ok"}'])
    assert (await client.generate("p", Out, operation="t")).answer == "ok"
    assert len(calls) == 3


async def test_gives_up_after_max_attempts() -> None:
    client, calls = _client(["nope"], attempts=2)
    with pytest.raises(LLMError):
        await client.generate("p", Out, operation="t")
    assert len(calls) == 2


async def test_timeout_is_enforced_per_attempt() -> None:
    client, calls = _client([5.0], timeout=0.05, attempts=2)
    started = time.perf_counter()
    with pytest.raises(LLMError):
        await client.generate("p", Out, operation="t")
    assert time.perf_counter() - started < 1.0
    assert len(calls) == 2


async def test_does_not_retry_permanent_client_errors() -> None:
    bad_key = genai_errors.ClientError(
        403, {"error": {"code": 403, "message": "forbidden", "status": "PERMISSION_DENIED"}}
    )
    client, calls = _client([bad_key])
    with pytest.raises(LLMError):
        await client.generate("p", Out, operation="t")
    assert len(calls) == 1


async def test_retries_rate_limit_and_server_errors() -> None:
    limited = genai_errors.ClientError(
        429, {"error": {"code": 429, "message": "slow down", "status": "RESOURCE_EXHAUSTED"}}
    )
    server = genai_errors.ServerError(
        503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}}
    )
    client, calls = _client([limited, server, '{"answer": "fine"}'])
    assert (await client.generate("p", Out, operation="t")).answer == "fine"
    assert len(calls) == 3


async def test_waiting_on_the_model_does_not_block_the_event_loop() -> None:
    client, _ = _client([0.2])
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    task = asyncio.create_task(ticker())
    await client.generate("p", Out, operation="t")
    task.cancel()
    assert ticks >= 10  # other coroutines kept running during the 200 ms call


async def test_unconfigured_client_fails_fast() -> None:
    with pytest.raises(LLMNotConfiguredError):
        await UnconfiguredLLMClient().generate("p", Out, operation="t")
