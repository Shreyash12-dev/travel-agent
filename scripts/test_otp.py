"""Smoke test for the OTP service: plan Hinjewadi -> Swargate and print walking and car durations.

Run (OTP must be serving the Pune graph, see routing/README.md):
    docker compose up -d otp
    python scripts/test_otp.py

Exit code 1 when OTP is down or neither mode produced an itinerary.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.clients.routing_client import RoutingClient  # noqa: E402
from app.core.errors import UpstreamDownError  # noqa: E402
from app.schemas.common import Coordinates  # noqa: E402

HINJEWADI = Coordinates(lat=18.5913, lon=73.7389)
SWARGATE = Coordinates(lat=18.5018, lon=73.8636)


def main() -> int:
    found = 0
    with RoutingClient() as otp:
        try:
            print(f"OTP {otp.server_version()} at {otp.base_url}")
        except UpstreamDownError as exc:
            print(f"OTP down: {exc}")
            return 1
        for mode in ("WALK", "CAR"):
            try:
                result = otp.plan(HINJEWADI, SWARGATE, [mode])
            except UpstreamDownError as exc:
                print(f"{mode}: OTP down: {exc}")
                return 1
            best = result.fastest
            if best is None:
                codes = ", ".join(result.routing_errors) or "no routing error code"
                print(f"{mode:4} no itinerary ({codes})")
                continue
            found += 1
            print(
                f"{mode:4} {best.duration_min:6.1f} min  {best.distance_m / 1000:5.1f} km  "
                f"{len(best.legs)} leg(s)  {best.start_time:%H:%M} -> {best.end_time:%H:%M}  "
                f"otp {result.latency_ms} ms"
            )
    return 0 if found else 1


if __name__ == "__main__":
    raise SystemExit(main())
