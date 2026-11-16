"""The LLM's answer -> checked request parts (Backend Guide section 9, Agent 2 steps 3 and 6).

1. Prompt: prompts/parse_request.md (rules, the current time and city) as the system text, the
   user's message(s) as the content; prompts/parse_request.schema.json is the structured-output
   schema. A reply to a clarifying question is sent as the whole conversation so the LLM returns
   the combined request.
2. validate(): the LLM's JSON -> Extraction (Pydantic). Extra keys are ignored, a malformed time
   becomes null; a wrong shape raises ValidationError (the caller treats it as an LLM failure).
3. check(): the hard limits, with evidence (evidence.py). Each number or time must be in the
   user's own words (all their messages in this conversation), else it is DROPPED and named in
   `dropped`:
      max_cost_inr   money amount in the text
      max_walk_m     distance in the text; else the user's saved max_walk_m (allowed: it came
                     from their preferences), else none
      arrive_by      clock time in the text; "tomorrow" only when the word is there
      depart_after   "in N minutes" or a clock time in the text, else now
   Times are resolved in code, not by the LLM: HH:MM on today's date (IST), the next day when
   that moment has already passed (or "tomorrow" was said); never before now.
   min_p_on_time is the app setting (MIN_P_ON_TIME) and only when there is an arrive_by.
4. simple_extraction(): the no-LLM fallback (places only, no limits), used when the LLM fails or
   is not configured. Deliberately narrow, because guessing a place is worse than asking: only
   "... from X to Y" and a message that starts with "to Y" / "reach Y" / "go to Y". A bare
   "X to Y" is NOT read ("Safest way to my college" would make "Safest way" the origin); the
   clarifying question asks for the "from X to Y" form instead. Words only the user knows (home,
   my college, office ...) become personal places, which are asked about, never searched.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.agents.conversation import evidence
from app.core.config import Settings
from app.schemas.common import IST, Constraints

PROMPTS = Path(__file__).resolve().parent / "prompts"

PlaceKind = Literal["place", "current_location", "personal", "none"]
Importance = Literal["high", "low", "not_stated"]
Day = Literal["today", "tomorrow"]


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore")


def _hhmm(value: Any) -> str | None:
    """'9:00' / '09:00' -> '09:00'; anything else -> None (one bad field never fails the parse)."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", value)
    if not match:
        return None
    hour, minute = int(match[1]), int(match[2])
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


class PlaceMention(_Lenient):
    text: str | None = None
    kind: PlaceKind = "none"

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split()).strip(" ,.;:!?\"'")
        return cleaned or None

    @model_validator(mode="after")
    def _consistent(self) -> PlaceMention:
        if self.kind in ("place", "personal") and self.text is None:
            self.kind = "none"
        if self.kind == "none":
            self.text = None
        return self


class Depart(_Lenient):
    time: str | None = None
    in_minutes: int | None = Field(default=None, ge=0, le=24 * 60)
    day: Day | None = None

    @field_validator("time", mode="before")
    @classmethod
    def _time(cls, value: Any) -> str | None:
        return _hhmm(value)


class ArriveBy(_Lenient):
    time: str | None = None
    day: Day | None = None

    @field_validator("time", mode="before")
    @classmethod
    def _time(cls, value: Any) -> str | None:
        return _hhmm(value)


class Preferences(_Lenient):
    time: Importance = "not_stated"
    cost: Importance = "not_stated"
    safety: Importance = "not_stated"
    crowd: Importance = "not_stated"
    walk: Importance = "not_stated"
    on_time: Importance = "not_stated"

    def stated(self) -> dict[str, Importance]:
        return {k: v for k, v in self.model_dump().items() if v != "not_stated"}


class Extraction(_Lenient):
    """What the user said about the trip (the LLM's answer, or the no-LLM fallback's)."""

    origin: PlaceMention = Field(default_factory=PlaceMention)
    destination: PlaceMention = Field(default_factory=PlaceMention)
    depart: Depart = Field(default_factory=Depart)
    arrive_by: ArriveBy = Field(default_factory=ArriveBy)
    max_cost_inr: float | None = Field(default=None, ge=0)
    max_walk_m: float | None = Field(default=None, ge=0)
    preferences: Preferences = Field(default_factory=Preferences)
    confidence: float = Field(default=0.5, ge=0, le=1)


def validate(data: dict[str, Any]) -> Extraction:
    return Extraction.model_validate(data)


# --------------------------------------------------------------------------- prompt


@cache
def schema() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(
        (PROMPTS / "parse_request.schema.json").read_text(encoding="utf-8")
    )
    return loaded


@cache
def _system_template() -> str:
    return (PROMPTS / "parse_request.md").read_text(encoding="utf-8")


def system_prompt(now: datetime, city: str) -> str:
    local = now.astimezone(IST)
    return _system_template().format(
        now=f"{local:%Y-%m-%d %H:%M}", weekday=f"{local:%A}", city=city
    )


def user_prompt(texts: Sequence[str], question: str | None = None) -> str:
    """One message, or the conversation: earlier message(s), our question, the answer."""
    if len(texts) == 1 or question is None:
        return "\n".join(f"User: {t}" for t in texts)
    earlier, answer = texts[:-1], texts[-1]
    lines = [f"User: {t}" for t in earlier]
    lines += [f"Assistant (asked): {question}", f"User: {answer}"]
    return "\n".join(lines)


# --------------------------------------------------------------------------- limits


@dataclass
class Checked:
    constraints: Constraints
    depart_after: datetime
    dropped: list[str] = field(default_factory=list)  # limits the user never stated


def _at(now: datetime, hhmm: str, day: Day | None, not_before: datetime) -> datetime:
    local = now.astimezone(IST)
    hour, minute = (int(x) for x in hhmm.split(":"))
    when = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day == "tomorrow":
        return when + timedelta(days=1)
    if when <= not_before:
        when += timedelta(days=1)  # "by 9" said at 22:00 means tomorrow 09:00
    return when


def check(
    ex: Extraction,
    texts: Sequence[str],
    now: datetime,
    settings: Settings,
    saved_max_walk_m: int | None = None,
) -> Checked:
    said = "\n".join(texts)
    dropped: list[str] = []
    now = now.astimezone(IST)

    def day_of(day: Day | None) -> Day | None:
        return day if day != "tomorrow" or evidence.has_word(said, "tomorrow") else None

    depart_after = now
    if ex.depart.in_minutes is not None:
        if evidence.has_minutes(said, ex.depart.in_minutes):
            depart_after = now + timedelta(minutes=ex.depart.in_minutes)
        else:
            dropped.append("depart_after")
    elif ex.depart.time is not None:
        hour, minute = (int(x) for x in ex.depart.time.split(":"))
        if evidence.has_clock(said, hour, minute):
            depart_after = max(now, _at(now, ex.depart.time, day_of(ex.depart.day), now))
        else:
            dropped.append("depart_after")

    arrive_by = None
    if ex.arrive_by.time is not None:
        hour, minute = (int(x) for x in ex.arrive_by.time.split(":"))
        if evidence.has_clock(said, hour, minute):
            arrive_by = _at(now, ex.arrive_by.time, day_of(ex.arrive_by.day), depart_after)
        else:
            dropped.append("arrive_by")

    max_cost = None
    if ex.max_cost_inr is not None:
        if evidence.has_money(said, ex.max_cost_inr):
            max_cost = ex.max_cost_inr
        else:
            dropped.append("max_cost_inr")

    max_walk: int | None = None
    if ex.max_walk_m is not None:
        if evidence.has_distance_m(said, ex.max_walk_m):
            max_walk = round(ex.max_walk_m)
        else:
            dropped.append("max_walk_m")
    if max_walk is None:
        max_walk = saved_max_walk_m  # from the user's saved preferences, not invented

    constraints = Constraints(
        max_cost_inr=max_cost,
        arrive_by=arrive_by,
        max_walk_m=max_walk,
        min_p_on_time=settings.min_p_on_time if arrive_by is not None else None,
    )
    return Checked(constraints, depart_after, dropped)


# --------------------------------------------------------------------------- no-LLM fallback

_STOP = r"(?=\s*(?:[,.!?;]|\bby\b|\bbefore\b|\bat\b|\bunder\b|\bwithin\b|\bfor\b|\band\b|\bin\b|$))"
_FROM_TO = re.compile(rf"\bfrom\s+(?P<o>[^,.!?;]+?)\s+to\s+(?P<d>[^,.!?;]+?){_STOP}", re.I)
_PERSONAL = re.compile(
    r"^(?:my\s+.+|home|office|work|college|school|hostel|class|the\s+office|my place)$", re.I
)
_TO_ONLY = re.compile(
    r"^\s*(?:(?:i\s+)?(?:want|need|have)\s+to\s+)?"
    r"(?:go(?:ing)?\s+to|get\s+to|reach|take\s+me\s+to|to)\s+"
    rf"(?P<d>[^,.!?;]+?){_STOP}",
    re.I,
)


def _mention(text: str) -> PlaceMention:
    words = text.strip()
    return PlaceMention(text=words, kind="personal" if _PERSONAL.match(words) else "place")


def simple_extraction(text: str) -> Extraction | None:
    """Places from "... from X to Y" or a leading "to Y"; None when the text has neither form."""
    match = _FROM_TO.search(text.strip())
    if match:
        return Extraction(
            origin=_mention(match["o"]), destination=_mention(match["d"]), confidence=0.5
        )
    match = _TO_ONLY.match(text.strip())
    if match:
        return Extraction(destination=_mention(match["d"]), confidence=0.5)
    return None
