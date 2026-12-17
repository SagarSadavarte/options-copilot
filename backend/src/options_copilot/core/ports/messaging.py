"""Messaging / event publisher port interface."""

from __future__ import annotations

from typing import Protocol

from options_copilot.core.canonical.models import OutboxEvent


class EventPublisher(Protocol):
    async def publish(self, event: OutboxEvent) -> None: ...
