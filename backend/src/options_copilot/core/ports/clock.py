"""Clock port interface for deterministic UTC time injection."""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol


class Clock(Protocol):
    def now_utc(self) -> datetime: ...

    def today_utc(self) -> date: ...
