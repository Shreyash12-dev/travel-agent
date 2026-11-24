"""OPTIONAL live check of the real LLM (Gemini) with the real parse and explanation prompts.

Skipped when LLM_API_KEY is empty, so CI and machines without a key never call the API. With a
key it makes ONE real call per test (about 1-2 s each). The timeout is generous here: this checks
that the prompts, schemas and model work together, not the request latency budget.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.agents.conversation.evidence import has_money
from app.agents.conversation.parser import schema, system_prompt, user_prompt, validate
from app.agents.conversation.translate import LLMTranslator, to_english
from app.agents.decision.explain import check_text, word
from app.clients.llm_client import GeminiClient, LLMError, make_llm_client
from app.core.config import Settings
from tests.otp_fakes import dt
from tests.unit.test_decision import ALL, decide, request

SETTINGS = Settings()

pytestmark = pytest.mark.skipif(
    not SETTINGS.llm_api_key.strip(), reason="LLM_API_KEY is empty: live LLM test skipped"
)


@pytest.fixture(autouse=True)
def skip_when_gemini_is_overloaded(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTTP 503 ("high demand") or 429 after the client's retry and fallback model: Google is
    busy, our code is not wrong, so the test is SKIPPED, not failed. Every live call (parse,
    explanation, translation, ASR) goes through GeminiClient.generate_json_from. pytest.skip
    raises a BaseException, so the app's `except Exception` fallbacks cannot swallow it."""
    real = GeminiClient.generate_json_from

    async def guarded(self: GeminiClient, **kwargs: Any) -> dict[str, Any]:
        try:
            return await real(self, **kwargs)
        except LLMError as exc:
            if exc.overloaded:
                pytest.skip(f"Gemini overloaded (HTTP {exc.status}) after retry and fallback "
                            f"model: live test skipped, not failed. {exc.message}")  # fmt: skip
            raise

    monkeypatch.setattr(GeminiClient, "generate_json_from", guarded)


async def test_gemini_parses_a_full_sentence() -> None:
    llm = make_llm_client(SETTINGS)
    assert llm is not None
    text = (
        "I have Rs 100, need to reach COEP by 9 AM from Hinjewadi Phase 1, don't want to walk much"
    )
    data = await llm.generate_json(
        system=system_prompt(dt("07:40"), "pune"),
        prompt=user_prompt([text]),
        schema=schema(),
        timeout_s=10.0,
    )
    ex = validate(data)
    assert ex.origin.kind == "place" and "hinjewadi" in (ex.origin.text or "").lower()
    assert ex.destination.kind == "place" and (ex.destination.text or "").upper() == "COEP"
    assert ex.max_cost_inr == 100 and ex.max_walk_m is None
    assert ex.arrive_by.time == "09:00"
    assert ex.preferences.walk == "high"


async def test_gemini_explains_in_hindi_using_only_the_facts() -> None:
    llm = make_llm_client(SETTINGS)
    assert llm is not None
    result = decide(ALL, request("hi", max_cost_inr=100, arrive_by="09:00"))
    wording = await word(result.explanation_text, result.facts, "hi", llm, timeout_s=10.0)
    print(wording)  # shown with pytest -s: the wording the real model chose
    assert wording.source == "llm", wording.reason
    assert check_text(wording.text, result.facts, "hi") is None


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        ("mr", "मला हिंजवडीहून स्वारगेटला नऊ वाजेपर्यंत पोहोचायचं आहे, शंभर रुपयांच्या आत"),
        ("hi", "मुझे हिंजवडी से स्वारगेट नौ बजे तक पहुँचना है, सौ रुपये के अंदर"),
    ],
)
async def test_gemini_translates_then_parses_keeping_place_names(lang: str, text: str) -> None:
    llm = make_llm_client(SETTINGS)
    assert llm is not None
    result = await to_english(text, lang, LLMTranslator(llm), timeout_s=10.0)
    print(result.text)  # shown with pytest -s
    assert result.translated, result.reason
    assert "स्वारगेट" in result.text  # the place name kept in its script, case ending removed
    assert has_money(result.text, 100)  # "शंभर" / "सौ" became digits the evidence check reads

    data = await llm.generate_json(
        system=system_prompt(dt("07:40"), "pune"),
        prompt=user_prompt([result.text]),
        schema=schema(),
        timeout_s=10.0,
    )
    ex = validate(data)
    assert ex.destination.text == "स्वारगेट" and ex.max_cost_inr == 100
    assert ex.arrive_by.time == "09:00"


async def test_gemini_transcribes_a_marathi_voice_note() -> None:
    """gTTS speaks a Marathi request (network, no key); Gemini transcribes it (2 real calls)."""
    from app.agents.conversation.asr import instructions
    from app.agents.conversation.asr import schema as asr_schema
    from app.clients.asr_client import GeminiASR
    from app.clients.tts_client import GTTSClient

    speech = await GTTSClient().synthesize(
        "मला स्वारगेटला जायचं आहे, शंभर रुपयांच्या आत", language="mr", timeout_s=10.0
    )
    gemini = make_llm_client(SETTINGS)
    assert isinstance(gemini, GeminiClient)
    asr = GeminiASR(gemini, instructions=instructions(), schema=asr_schema())
    heard = await asr.transcribe(speech.data, mime_type="audio/mp3", language_hint="mr",
                                 timeout_s=10.0)  # fmt: skip
    print(heard)
    assert heard.language == "mr" and heard.confidence >= SETTINGS.asr_min_confidence
    assert "स्वारगेट" in heard.text
    assert heard.english is not None and has_money(heard.english, 100)
