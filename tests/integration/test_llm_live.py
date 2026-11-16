"""OPTIONAL live check of the real LLM (Gemini) with the real parse prompt and schema.

Skipped when LLM_API_KEY is empty, so CI and machines without a key never call the API. With a
key it makes ONE real call (about 1-2 s). The timeout is generous here: this checks that the
prompt, schema and model work together, not the request latency budget.
"""

from __future__ import annotations

import pytest

from app.agents.conversation.parser import schema, system_prompt, user_prompt, validate
from app.clients.llm_client import make_llm_client
from app.core.config import Settings
from tests.otp_fakes import dt

SETTINGS = Settings()

pytestmark = pytest.mark.skipif(
    not SETTINGS.llm_api_key.strip(), reason="LLM_API_KEY is empty: live LLM test skipped"
)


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
