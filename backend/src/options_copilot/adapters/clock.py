"""System UTC clock adapter implementing core.ports.clock.Clock."""

from __future__ import annotations

from datetime import UTC, date, datetime


class SystemClock:
    """Production clock returning timezone-aware UTC timestamps."""

    def now_utc(self) -> datetime:
        return datetime.now(UTC)

    def today_utc(self) -> date:
        return datetime.now(UTC).date()
