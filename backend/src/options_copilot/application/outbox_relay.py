"""Outbox relay service: claim, publish, retry backoff, DLQ + audit (design.md §10, T-016).

Delivery semantics are **at-least-once** (never exactly-once message delivery). If the relay
crashes after ``publisher.publish(event)`` succeeds and before the transaction commits, the
row stays ``PENDING`` and its lock is released on rollback so a subsequent poll redelivers it;
downstream consumers achieve idempotent side-effect handling via ``DedupeRepository``.
"""

from __future__ import annotations

import asyncio
import math
import os
import random
import re
import socket
import time
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

import structlog

from options_copilot.core.canonical.enums import AuditCategory
from options_copilot.core.canonical.models import AuditEntry, ClaimedOutboxEvent, OutboxEvent
from options_copilot.core.ports.clock import Clock
from options_copilot.core.ports.messaging import EventPublisher
from options_copilot.core.ports.persistence import (
    AuditLogRepository,
    OutboxRepository,
    UnitOfWork,
)

BASE_BACKOFF_SECONDS = 2.0
MAX_BACKOFF_SECONDS = 300.0
DEFAULT_LEASE_DURATION_SECONDS = 30.0
MAX_ERROR_LENGTH = 2000


def _seconds_to_ms(value: float, name: str) -> int:
    if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive")
    try:
        scaled = Decimal(str(value)) * Decimal(1000)
    except InvalidOperation as exc:
        raise ValueError(f"{name} must be a valid finite number") from exc
    if scaled != scaled.to_integral_value():
        raise ValueError(f"{name} must specify exact milliseconds")
    ms = int(scaled)
    if ms < 1:
        raise ValueError(f"{name} must be at least 1 millisecond")
    return ms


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
        lease_duration_seconds: float = DEFAULT_LEASE_DURATION_SECONDS,
        outbox_lease_safety_margin_seconds: float = 2.0,
        claim_batch_size: int | None = None,
        worker_id: str | None = None,
        jitter_fn: Callable[[float, float], float] = random.uniform,
        id_factory: Callable[[], UUID] = uuid4,
        monotonic_fn: Callable[[], float] = time.monotonic,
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
            or lease_duration_seconds <= 0
        ):
            raise ValueError("All relay timeouts must be positive")
        publish_ms = _seconds_to_ms(publish_timeout_seconds, "publish_timeout_seconds")
        lock_ms = _seconds_to_ms(lock_timeout_seconds, "lock_timeout_seconds")
        idle_ms = _seconds_to_ms(
            idle_in_transaction_session_timeout_seconds,
            "idle_in_transaction_session_timeout_seconds",
        )
        lease_ms = _seconds_to_ms(lease_duration_seconds, "lease_duration_seconds")
        if (
            isinstance(outbox_lease_safety_margin_seconds, bool)
            or not math.isfinite(outbox_lease_safety_margin_seconds)
            or outbox_lease_safety_margin_seconds < 0
        ):
            raise ValueError("outbox_lease_safety_margin_seconds must be non-negative")
        try:
            safety_scaled = Decimal(str(outbox_lease_safety_margin_seconds)) * Decimal(1000)
        except InvalidOperation as exc:
            raise ValueError(
                "outbox_lease_safety_margin_seconds must specify exact milliseconds"
            ) from exc
        if safety_scaled != safety_scaled.to_integral_value():
            raise ValueError("outbox_lease_safety_margin_seconds must specify exact milliseconds")
        safety_ms = int(safety_scaled)
        if not (publish_ms < lock_ms):
            raise ValueError(
                "publish_timeout_seconds must be strictly less than lock_timeout_seconds"
            )
        if not (lock_ms < idle_ms):
            raise ValueError(
                "lock_timeout_seconds must be strictly less than "
                "idle_in_transaction_session_timeout_seconds"
            )
        if not (publish_ms < lease_ms):
            raise ValueError(
                "publish_timeout_seconds must be strictly less than lease_duration_seconds"
            )
        if not (publish_ms + safety_ms < lease_ms):
            raise ValueError(
                "publish_timeout_ms + outbox_lease_safety_margin_ms must be strictly less "
                "than lease_duration_ms"
            )

        if claim_batch_size is not None:
            if claim_batch_size < 1:
                raise ValueError("claim_batch_size must be >= 1")
            if claim_batch_size * publish_ms >= lease_ms:
                raise ValueError(
                    "claim_batch_size * publish_timeout_ms must be strictly less than "
                    "lease_duration_ms"
                )
            max_claim_size = claim_batch_size
        else:
            # Bound sequential sub-batch size so queued events cannot starve their lease.
            max_claim_size = max(1, (lease_ms // publish_ms) - 1)

        self._uow_factory = uow_factory
        self._outbox_repo_factory = outbox_repo_factory
        self._audit_repo_factory = audit_repo_factory
        self._publisher = publisher
        self._clock = clock
        self._batch_size = batch_size
        self._max_claim_size = max_claim_size
        self._max_attempts = max_attempts
        self._publish_timeout_seconds = publish_timeout_seconds
        self._lease_duration = timedelta(milliseconds=lease_ms)
        self._lease_duration_ms = lease_ms
        self._publish_timeout_ms = publish_ms
        self._safety_margin_ms = safety_ms
        self._worker_id = (
            worker_id
            if worker_id is not None and worker_id.strip()
            else f"relay-{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:8]}"
        )
        self._jitter_fn = jitter_fn
        self._id_factory = id_factory
        self._monotonic_fn = monotonic_fn
        self._on_metric = on_metric
        self._log = structlog.get_logger("options_copilot.outbox_relay")

    def _emit_metric(self, name: str, value: float) -> None:
        if self._on_metric is not None:
            self._on_metric(name, value)

    async def poll_once(self) -> int:
        """Execute two-phase lease-based claim, publish (no tx), and per-event finalize.

        Claims bounded sequential sub-batches of at most ``max_claim_size`` until
        ``batch_size`` events are processed or ``claim_pending`` returns empty.
        """
        total_processed = 0
        while total_processed < self._batch_size:
            remaining = self._batch_size - total_processed
            sub_limit = min(remaining, self._max_claim_size)
            claim_started_mono = self._monotonic_fn()
            # Tx 1: atomic lease claim and immediate commit (no lock held during publish).
            async with self._uow_factory() as claim_uow:
                outbox_repo = self._outbox_repo_factory(claim_uow)
                claim_now = self._clock.now_utc()
                claimed = await outbox_repo.claim_pending(
                    claim_now,
                    sub_limit,
                    worker_id=self._worker_id,
                    lease_duration=self._lease_duration,
                )
                if not claimed:
                    return total_processed
                await claim_uow.commit()

            self._emit_metric("claimed", len(claimed))

            for item in claimed:
                await self._process_claimed_event(item, claim_started_mono)
                total_processed += 1

            if len(claimed) < sub_limit:
                break
        return total_processed

    async def _process_claimed_event(
        self,
        claimed: ClaimedOutboxEvent,
        claim_started_mono: float,
    ) -> None:
        event = claimed.event
        lease_token = claimed.lease_token
        elapsed_ms = max(
            0,
            int((self._monotonic_fn() - claim_started_mono) * 1000),
        )
        remaining_budget_ms = self._lease_duration_ms - elapsed_ms
        required_ms = self._publish_timeout_ms + self._safety_margin_ms
        if remaining_budget_ms <= required_ms:
            self._emit_metric("outbox.publish.skipped_lease_budget", 1)
            self._log.warning(
                "outbox_publish_skipped_insufficient_lease",
                event_id=str(event.event_id),
                remaining_budget_ms=remaining_budget_ms,
                required_ms=required_ms,
            )
            return

        # External publish executes OUTSIDE any database transaction or row lock.
        publish_exc: Exception | None = None
        try:
            await asyncio.wait_for(
                self._publisher.publish(event),
                timeout=self._publish_timeout_seconds,
            )
        except Exception as exc:
            publish_exc = exc

        # Sample clock per event after publish() completes (F10).
        now_utc = self._clock.now_utc()

        # Tx 2: per-event fenced finalization.
        async with self._uow_factory() as finalize_uow:
            outbox_repo = self._outbox_repo_factory(finalize_uow)
            audit_repo = self._audit_repo_factory(finalize_uow)

            if publish_exc is None:
                updated = await outbox_repo.mark_published(
                    event.event_id, now_utc, lease_token=lease_token
                )
                await finalize_uow.commit()
                if not updated:
                    self._log.warning(
                        "outbox_lease_lost", event_id=str(event.event_id), action="publish"
                    )
                    return
                self._emit_metric("published", 1)
                lag = max(0.0, (now_utc - event.occurred_at_utc).total_seconds())
                self._emit_metric("lag_seconds", lag)
                return

            next_attempts = event.attempts + 1
            last_error = _format_exception(publish_exc)
            if next_attempts < self._max_attempts:
                delay = compute_backoff_seconds(next_attempts, jitter_fn=self._jitter_fn)
                next_attempt_at = now_utc + timedelta(seconds=delay)
                updated = await outbox_repo.mark_retry(
                    event.event_id,
                    next_attempts,
                    next_attempt_at,
                    last_error,
                    lease_token=lease_token,
                )
                await finalize_uow.commit()
                if not updated:
                    self._log.warning(
                        "outbox_lease_lost", event_id=str(event.event_id), action="retry"
                    )
                    return
                self._emit_metric("retried", 1)
                return

            updated = await outbox_repo.mark_dead_letter(
                event.event_id, next_attempts, last_error, lease_token=lease_token
            )
            if not updated:
                await finalize_uow.commit()
                self._log.warning(
                    "outbox_lease_lost", event_id=str(event.event_id), action="dead_letter"
                )
                return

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
            try:
                await audit_repo.append(entry)
                await finalize_uow.commit()
            except Exception as audit_exc:
                # Preserve strict audit atomicity; row remains PROCESSING until lease expires.
                await finalize_uow.rollback()
                self._emit_metric("dead_letter_audit_failure", 1)
                self._log.error(
                    "outbox_dead_letter_audit_failed",
                    event_id=str(event.event_id),
                    attempts=next_attempts,
                    lease_token=str(lease_token),
                    error_type=type(audit_exc).__name__,
                    error=sanitize_error(str(audit_exc)),
                )
                return
            self._emit_metric("dead_lettered", 1)
