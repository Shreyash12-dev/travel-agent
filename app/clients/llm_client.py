"""LLM client: one door to the language model (Backend Guide section 9, Agent 2 step 3).

The LLM is used for language only (CLAUDE.md rule 2): parsing the user's request into JSON
(Conversation agent), wording the explanation, and by default transcribing voice and translating
Hindi / Marathi (app/agents/conversation/asr.py, translate.py). Everything that decides stays in
code.

    llm = make_llm_client(settings)          # None when no key is set: callers use their fallback
    data = await llm.generate_json(system=..., prompt=..., schema=..., timeout_s=1.5)

LLMClient is the interface (a Protocol): any provider with generate_json() can replace Gemini;
LLM_PROVIDER selects it. Tests use a fake with the same method and never call a real API.

GeminiClient (google-genai SDK, key LLM_API_KEY, model LLM_MODEL):
- structured output: response_mime_type application/json + response_json_schema, temperature 0;
- thinking: LLM_THINKING_LEVEL (minimal by default; empty = the model's own default). Measured
  on 2026-11-16 from Pune with the real parse prompt: gemini-3.5-flash-lite with minimal thinking
  answers in a median of ~1.4 s (1.2-1.9 s), its default thinking ~1.5 s, gemini-3.1-flash-lite
  ~2 s; thinking_budget=0 is refused (HTTP 400) by the 3.5 models. No model answered under 1 s,
  so the 600 ms conversation budget cannot hold for a parse: see LLM_TIMEOUT_MS;
- a hard time limit per call with asyncio.wait_for (the request is cancelled on our side), so a
  slow answer never holds the request. NOT the SDK's own timeout: the SDK sends it to Google as a
  server deadline and the API refuses deadlines under 10 s (HTTP 400). No SDK retries either (the
  request has no time for them);
- every failure (timeout, HTTP error, blocked or empty answer, text that is not a JSON object)
  raises LLMError with a short code, never anything else. The caller decides the fallback.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Literal, Protocol, runtime_checkable

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)

LLMErrorCode = Literal["not_configured", "timeout", "unavailable", "bad_output"]


class LLMError(Exception):
    """The LLM gave no usable answer. `code` says why (for logs and tests)."""

    def __init__(self, code: LLMErrorCode, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code: LLMErrorCode = code
        self.message = message


@runtime_checkable
class LLMClient(Protocol):
    """What the agents need from any LLM provider."""

    @property
    def model_version(self) -> str:
        """Provider and model, e.g. gemini:gemini-3.5-flash-lite (logged with each parse)."""
        ...

    async def generate_json(
        self, *, system: str, prompt: str, schema: dict[str, Any], timeout_s: float
    ) -> dict[str, Any]:
        """One JSON object that follows `schema`, within `timeout_s`; LLMError otherwise."""
        ...


def parse_json_object(text: str | None) -> dict[str, Any]:
    """The model's text -> a JSON object, tolerating a ```json fence around it."""
    if not text or not text.strip():
        raise LLMError("bad_output", "empty answer")
    body = text.strip()
    if body.startswith("```"):
        body = body.strip("`")
        body = body.removeprefix("json").strip()
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise LLMError("bad_output", f"not JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise LLMError("bad_output", f"expected a JSON object, got {type(data).__name__}")
    return data


class GeminiClient:
    """Google Gemini through the official google-genai SDK."""

    def __init__(self, *, settings: Settings | None = None, client: Any | None = None) -> None:
        cfg = settings or get_settings()
        self.model = cfg.llm_model
        self.thinking_level = cfg.llm_thinking_level.strip() or None
        if client is None:
            if not cfg.llm_api_key.strip():
                raise LLMError("not_configured", "LLM_API_KEY is empty")
            from google import genai  # imported here: the SDK is only needed with a key
            from google.genai import types

            client = genai.Client(
                api_key=cfg.llm_api_key,
                http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
            )
        self._client = client

    @property
    def model_version(self) -> str:
        return f"gemini:{self.model}"

    async def generate_json(
        self, *, system: str, prompt: str, schema: dict[str, Any], timeout_s: float
    ) -> dict[str, Any]:
        return await self.generate_json_from(
            system=system, contents=prompt, schema=schema, timeout_s=timeout_s
        )

    async def generate_json_from(
        self, *, system: str, contents: Any, schema: dict[str, Any], timeout_s: float
    ) -> dict[str, Any]:
        """generate_json() with any Gemini contents, e.g. [audio Part, text] for transcription."""
        from google.genai import errors, types

        thinking = (
            types.ThinkingConfig(thinking_level=self.thinking_level)
            if self.thinking_level
            else None
        )
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.0,
            response_mime_type="application/json",
            response_json_schema=schema,
            thinking_config=thinking,
        )
        started = time.perf_counter()
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self.model, contents=contents, config=config
                ),
                timeout_s,
            )
        except TimeoutError as exc:
            raise LLMError("timeout", f"no answer within {timeout_s * 1000:.0f} ms") from exc
        except errors.APIError as exc:
            raise LLMError("unavailable", f"HTTP {exc.code}: {exc.message}") from exc
        except Exception as exc:  # noqa: BLE001 - network errors, SDK bugs: one error type out
            raise LLMError("unavailable", f"{type(exc).__name__}: {exc}") from exc
        try:
            text = response.text
        except Exception as exc:  # noqa: BLE001 - a blocked answer can raise on .text
            raise LLMError("bad_output", f"no text in the answer: {exc}") from exc
        data = parse_json_object(text)
        log.info(
            "llm %s answered in %d ms",
            self.model_version,
            int((time.perf_counter() - started) * 1000),
        )
        return data


def make_llm_client(settings: Settings | None = None) -> LLMClient | None:
    """The configured provider, or None when it cannot be used (no key): callers fall back."""
    cfg = settings or get_settings()
    if not cfg.llm_api_key.strip():
        log.info("LLM_API_KEY is empty: requests in words get the no-LLM fallback")
        return None
    if cfg.llm_provider == "gemini":
        return GeminiClient(settings=cfg)
    raise ValueError(f"unknown LLM_PROVIDER {cfg.llm_provider!r}; supported: gemini")
