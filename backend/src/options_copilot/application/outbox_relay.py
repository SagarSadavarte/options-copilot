"""Outbox relay service: claim, publish, retry backoff, DLQ + audit (design.md §10, T-016).

Delivery semantics are **at-least-once** (never exactly-once message delivery). If the relay
crashes after ``publisher.publish(event)`` succeeds and before the transaction commits, the
row stays ``PENDING`` and its lock is released on rollback so a subsequent poll redelivers it;
downstream consumers achieve idempotent side-effect handling via ``DedupeRepository``.
"""

from __future__ import annotations

import asyncio
import random
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from options_copilot.core.canonical.enums import AuditCategory
from options_copilot.core.canonical.models import AuditEntry, OutboxEvent
from options_copilot.core.ports.clock import Clock
from options_copilot.core.ports.messaging import EventPublisher
from options_copilot.core.ports.persistence import (
    AuditLogRepository,
    OutboxRepository,
    UnitOfWork,
)

BASE_BACKOFF_SECONDS = 2.0
MAX_BACKOFF_SECONDS = 300.0
MAX_ERROR_LENGTH = 2000

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"://([^/\s:@]+):([^/\s@]+)@"),
        "://[REDACTED]@",
    ),
    (
        re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE),
        r"\1 [REDACTED]",
    ),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
        "[REDACTED_JWT]",
    ),
    (
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"\b(password|passwd|secret|token|api[_-]?key|access[_-]?key|"
            r"authorization|x-api-key)\s*([=:])\s*(?:'[^']*'|\"[^\"]*\"|[^\s,;]+)",
            re.IGNORECASE,
        ),
        r"\1\2[REDACTED]",
    ),
)


def compute_backoff_seconds(
    attempt: int,
    *,
    base_delay: float = BASE_BACKOFF_SECONDS,
    max_delay: float = MAX_BACKOFF_SECONDS,
    jitter_fn: Callable[[float, float], float] = random.uniform,
) -> float:
    """Return exponential backoff delay in seconds with bounded jitter (design.md §10).

    ``attempt`` is 1-indexed (``event.attempts + 1``).
    ``raw_delay = min(base_delay * (2 ** (attempt - 1)), max_delay)`` → 2s, 4s, 8s, 16s, ..., 300s.
    ``jitter = jitter_fn(0.0, min(1.0, raw_delay * 0.1))``.
    """
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
        raise ValueError("attempt must be an integer >= 1")
    raw_delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
    jitter = jitter_fn(0.0, min(1.0, raw_delay * 0.1))
    return raw_delay + jitter


def sanitize_error(message: str, *, max_length: int = MAX_ERROR_LENGTH) -> str:
    """Redact common secret patterns and truncate error text to ``max_length`` characters."""
    redacted = message
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    if len(redacted) > max_length:
        return redacted[:max_length]
    return redacted


def _format_exception(exc: Exception) -> str:
    detail = str(exc).strip()
    raw = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
    return sanitize_error(raw)


def _extract_correlation_id(event: OutboxEvent) -> str | None:
    value = event.headers.get("correlation_id")
    if value is None:
        return None
    return str(value)


class OutboxRelayService[TUow: UnitOfWork]:
    """Claims pending outbox events, publishes them, and updates state (at-least-once)."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], TUow],
        outbox_repo_factory: Callable[[TUow], OutboxRepository],
        audit_repo_factory: Callable[[TUow], AuditLogRepository],
        publisher: EventPublisher,
        clock: Clock,
        batch_size: int = 50,
        max_attempts: int = 5,
        publish_timeout_seconds: float = 5.0,
        lock_timeout_seconds: float = 10.0,
        idle_in_transaction_session_timeout_seconds: float = 15.0,
        jitter_fn: Callable[[float, float], float] = random.uniform,
        id_factory: Callable[[], UUID] = uuid4,
        on_metric: Callable[[str, float], None] | None = None,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if (
            publish_timeout_seconds <= 0
            or lock_timeout_seconds <= 0
            or idle_in_transaction_session_timeout_seconds <= 0
        ):
            raise ValueError("All relay timeouts must be positive")
        if not (publish_timeout_seconds < lock_timeout_seconds):
            raise ValueError(
                "publish_timeout_seconds must be strictly less than lock_timeout_seconds"
            )
        if not (lock_timeout_seconds < idle_in_transaction_session_timeout_seconds):
            raise ValueError(
                "lock_timeout_seconds must be strictly less than "
                "idle_in_transaction_session_timeout_seconds"
            )

        self._uow_factory = uow_factory
        self._outbox_repo_factory = outbox_repo_factory
        self._audit_repo_factory = audit_repo_factory
        self._publisher = publisher
        self._clock = clock
        self._batch_size = batch_size
        self._max_attempts = max_attempts
        self._publish_timeout_seconds = publish_timeout_seconds
        self._jitter_fn = jitter_fn
        self._id_factory = id_factory
        self._on_metric = on_metric

    def _emit_metric(self, name: str, value: float) -> None:
        if self._on_metric is not None:
            self._on_metric(name, value)

    async def poll_once(self) -> int:
        """Execute one claim-publish-update cycle in a single unit of work.

        Returns the number of claimed events processed in this cycle.
        """
        async with self._uow_factory() as uow:
            outbox_repo = self._outbox_repo_factory(uow)
            audit_repo = self._audit_repo_factory(uow)
            now_utc = self._clock.now_utc()
            events = await outbox_repo.claim_pending(now_utc, self._batch_size)
            if not events:
                return 0
            self._emit_metric("claimed", len(events))

            for event in events:
                await self._process_event(event, now_utc, outbox_repo, audit_repo)

            await uow.commit()
            return len(events)

    async def _process_event(
        self,
        event: OutboxEvent,
        now_utc: datetime,
        outbox_repo: OutboxRepository,
        audit_repo: AuditLogRepository,
    ) -> None:
        try:
            await asyncio.wait_for(
                self._publisher.publish(event),
                timeout=self._publish_timeout_seconds,
            )
        except Exception as exc:
            next_attempts = event.attempts + 1
            last_error = _format_exception(exc)
            if next_attempts < self._max_attempts:
                delay = compute_backoff_seconds(next_attempts, jitter_fn=self._jitter_fn)
                next_attempt_at = now_utc + timedelta(seconds=delay)
                await outbox_repo.mark_retry(
                    event.event_id, next_attempts, next_attempt_at, last_error
                )
                self._emit_metric("retried", 1)
            else:
                await outbox_repo.mark_dead_letter(event.event_id, next_attempts, last_error)
                entry = AuditEntry(
                    audit_id=self._id_factory(),
                    timestamp_utc=now_utc,
                    category=AuditCategory.OUTBOX_DEAD_LETTER,
                    tenant_id=event.tenant_id,
                    correlation_id=_extract_correlation_id(event),
                    status="DEAD_LETTER",
                    details={
                        "event_id": str(event.event_id),
                        "event_type": event.event_type,
                        "aggregate_type": event.aggregate_type,
                        "aggregate_id": event.aggregate_id,
                        "attempts": next_attempts,
                        "last_error": last_error,
                    },
                )
                await audit_repo.append(entry)
                self._emit_metric("dead_lettered", 1)
            return

        await outbox_repo.mark_published(event.event_id, now_utc)
        self._emit_metric("published", 1)
        lag = max(0.0, (now_utc - event.occurred_at_utc).total_seconds())
        self._emit_metric("lag_seconds", lag)
