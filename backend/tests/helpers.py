"""Test helpers: a real (minimal) PDF writer and a scriptable fake LLM."""

from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel

from backend.services.llm import LLMError

T = TypeVar("T", bound=BaseModel)


def make_pdf(lines: list[str]) -> bytes:
    """Build a valid one-page PDF whose text layer contains ``lines``."""

    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 11 Tf", "14 TL", "72 740 Td"]
    ops += [f"({esc(line)}) Tj T*" for line in lines]
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref_at,
    )
    return bytes(out)


class FakeLLM:
    """Returns scripted payloads per operation; unscripted operations fail.

    Failing by default means every test that does not script the model
    exercises the degraded path, which is the one most likely to regress.
    """

    def __init__(self) -> None:
        self.scripted: dict[str, Any] = {}
        self.calls: list[tuple[str, str]] = []

    def script(self, operation: str, payload: Any) -> None:
        self.scripted[operation] = payload

    async def generate(self, prompt: str, schema: type[T], *, operation: str) -> T:
        self.calls.append((operation, prompt))
        payload = self.scripted.get(operation)
        if payload is None:
            raise LLMError(f"{operation} not scripted")
        if isinstance(payload, Exception):
            raise payload
        try:
            return schema.model_validate(payload)
        except ValueError as exc:  # mirror GeminiClient: invalid output is an LLMError
            raise LLMError("invalid output") from exc
