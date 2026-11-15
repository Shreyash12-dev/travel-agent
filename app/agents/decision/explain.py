"""Step 7, explanation (Backend Guide section 9, Agent 7), deterministic for now.

1. Build a facts list in code: every number the user will read, with a stable key.
2. Write the text from the facts with the templates in app/utils/i18n.py (en, hi, mr).
The LLM writer (week 5) will get the same facts and must use only them; the template stays its
fallback. Text in the normal case:
    Best: Bus 125 + auto. Rs 55, about 48 min, 400 m of walking in total.
    88% chance to arrive by 09:00.                      (only with a deadline)
    Metro + auto was removed: Rs 120 is over your Rs 100 limit.   (the nearest miss, if any)
When nothing passes, see explain_nothing().
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.agents.decision.candidate import Candidate
from app.agents.decision.filter import Violation, total_excess
from app.schemas.common import IST, ROAD_MODES, TRANSIT_MODES, Language
from app.schemas.journey import Journey
from app.utils.i18n import mode_name, money, t


@dataclass(frozen=True)
class Fact:
    key: str
    value: Any


def journey_label(journey: Journey, lang: Language | str) -> str:
    """'Bus 125 + auto', 'Metro', 'Cab', 'Walk': the vehicles in order, walking left out."""
    parts: list[str] = []
    for leg in journey.legs:
        mode = str(leg.mode)
        if mode in TRANSIT_MODES:
            name = mode_name(lang, mode)
            route = leg.route_short_name or (leg.route_id or "").split(":")[-1]
            parts.append(f"{name} {route}".strip())
        elif mode in ROAD_MODES:
            parts.append(mode_name(lang, mode))
    if not parts:
        parts.append(mode_name(lang, "walk"))
    label = " + ".join(parts)
    return label[:1].upper() + label[1:]


def _clock(minute_of_day: float) -> str:
    minutes = round(minute_of_day)
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def violation_values(lang: Language | str, v: Violation) -> dict[str, str]:
    """The value and limit of a violation as the user reads them."""
    if v.reason == "over_budget":
        return {"value": money(lang, v.value), "limit": money(lang, v.limit)}
    if v.reason == "too_late":
        return {"value": _clock(v.value), "limit": _clock(v.limit)}
    if v.reason == "over_walk_limit":
        return {"value": str(round(v.value)), "limit": str(round(v.limit))}
    return {"value": str(round(v.value * 100)), "limit": str(round(v.limit * 100))}


def cost_text(lang: Language | str, c: Candidate) -> str:
    """'Rs 55', or 'fare not known' when a paid leg has no price (never a made-up Rs 0)."""
    return money(lang, c.m.total_cost_inr) if c.cost_known else t(lang, "cost_unknown")


def _summary_facts(prefix: str, c: Candidate, lang: Language | str) -> list[Fact]:
    return [
        Fact(f"{prefix}.journey_id", c.id),
        Fact(f"{prefix}.label", journey_label(c.journey, lang)),
        Fact(f"{prefix}.cost_inr", c.m.total_cost_inr if c.cost_known else None),
        Fact(f"{prefix}.time_min", round(c.m.time_min_p50)),
        Fact(f"{prefix}.walk_m", c.m.walk_m),
        Fact(f"{prefix}.p_on_time_pct", round(c.m.p_on_time * 100)),
    ]


def _summary_text(key: str, c: Candidate, lang: Language | str) -> str:
    return t(
        lang,
        key,
        label=journey_label(c.journey, lang),
        cost=cost_text(lang, c),
        minutes=round(c.m.time_min_p50),
        walk_m=c.m.walk_m,
    )


def explain_ranked(
    best: Candidate,
    failed: Sequence[tuple[Candidate, list[Violation]]],
    arrive_by: datetime | None,
    lang: Language | str,
) -> tuple[str, list[Fact]]:
    facts = [Fact("status", "ok"), *_summary_facts("best", best, lang)]
    parts = [_summary_text("best", best, lang)]
    if arrive_by is not None:
        deadline = arrive_by.astimezone(IST).strftime("%H:%M")
        facts.append(Fact("deadline", deadline))
        parts.append(t(lang, "on_time", pct=round(best.m.p_on_time * 100), deadline=deadline))
    if failed:  # the nearest miss tells the user what their limits cost them
        cand, broken = min(failed, key=lambda cv: total_excess(cv[1]))
        first = broken[0]
        values = violation_values(lang, first)
        facts += [
            Fact("removed.label", journey_label(cand.journey, lang)),
            Fact("removed.reason", first.reason),
            Fact("removed.value", values["value"]),
            Fact("removed.limit", values["limit"]),
            Fact("removed.count", len(failed)),
        ]
        why = t(lang, f"why.{first.reason}", **values)
        parts.append(t(lang, "removed", label=journey_label(cand.journey, lang), why=why))
    return " ".join(parts), facts


def explain_nothing(
    closest: Candidate,
    closest_broken: Sequence[Violation],
    impossible: Sequence[Violation],
    lang: Language | str,
) -> tuple[str, list[Fact], str]:
    """(text, facts, notice) when no journey passes the limits.

    `impossible` holds, per limit that NO journey can meet, the best value any journey reaches
    ("Cheapest route is Rs 120, over your Rs 100 limit"). When every limit can be met on its own
    but no journey meets them all together, the closest option's own misses are named instead.
    """
    facts = [Fact("status", "nothing_passed"), *_summary_facts("closest", closest, lang)]
    if impossible:
        notes = [t(lang, f"impossible.{v.reason}", **violation_values(lang, v)) for v in impossible]
        for v in impossible:
            values = violation_values(lang, v)
            facts += [Fact(f"failed.{v.reason}.best", values["value"]),
                      Fact(f"failed.{v.reason}.limit", values["limit"])]  # fmt: skip
        notice = " ".join(notes)
    else:
        whys = [t(lang, f"why.{v.reason}", **violation_values(lang, v)) for v in closest_broken]
        for v in closest_broken:
            values = violation_values(lang, v)
            facts += [Fact(f"closest.{v.reason}.value", values["value"]),
                      Fact(f"closest.{v.reason}.limit", values["limit"])]  # fmt: skip
        notice = t(
            lang,
            "closest_why",
            label=journey_label(closest.journey, lang),
            why=t(lang, "join").join(whys),
        )
    text = " ".join([t(lang, "nothing"), notice, _summary_text("closest", closest, lang)])
    return text, facts, notice


def explain_empty(lang: Language | str) -> tuple[str, list[Fact]]:
    return t(lang, "none_found"), [Fact("status", "no_routes")]
