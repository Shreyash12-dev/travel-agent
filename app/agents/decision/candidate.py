"""A journey with its scores: what every Decision step works on."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.schemas.journey import Journey
from app.schemas.scoring import Metrics, ScoredJourney


@dataclass(frozen=True)
class Candidate:
    journey: Journey
    scored: ScoredJourney

    @property
    def id(self) -> str:
        return self.journey.journey_id

    @property
    def m(self) -> Metrics:
        return self.scored.metrics

    @property
    def arrival_p50(self) -> datetime:
        """Typical arrival: departure plus the typical door-to-door time."""
        return self.journey.depart + timedelta(minutes=self.m.time_min_p50)
