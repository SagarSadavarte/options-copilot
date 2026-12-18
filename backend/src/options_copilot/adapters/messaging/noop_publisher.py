"""No-op EventPublisher adapter used until an external broker adapter is wired (T-015)."""

from __future__ import annotations

from options_copilot.core.canonical.models import OutboxEvent


class NoopEventPublisher:
    """EventPublisher implementation that accepts and discards events without side effects."""

    async def publish(self, event: OutboxEvent) -> None:
        return None
