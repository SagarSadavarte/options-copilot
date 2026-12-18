"""Unit tests for OutboxRelayService backoff, redaction, and timeout enforcement (T-016)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest

from options_copilot.application.outbox_relay import (
    MAX_ERROR_LENGTH,
    OutboxRelayService,
    compute_backoff_seconds,
    sanitize_error,
)
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import AuditEntry, OutboxEvent

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


class _FixedClock:
    def __init__(self, current: datetime) -> None:
        self._current = current

    def now_utc(self) -> datetime:
        return self._current

    def today_utc(self) -> date:
        return self._current.date()


class _FakeUow:
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    async def __aenter__(self) -> _FakeUow:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        if exc_type is not None or not self.committed:
            self.rolled_back = True

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True


class _FakeOutboxRepo:
    def __init__(self, events: list[OutboxEvent]) -> None:
        self._events = events
        self.published: list[tuple[UUID, datetime]] = []
        self.retried: list[tuple[UUID, int, datetime, str]] = []
        self.dead_lettered: list[tuple[UUID, int, str]] = []

    async def add(self, event: OutboxEvent) -> UUID:
        return event.event_id

    async def claim_pending(self, now_utc: datetime, batch_size: int) -> list[OutboxEvent]:
        return list(self._events[:batch_size])

    async def mark_published(self, event_id: UUID, published_at_utc: datetime) -> None:
        self.published.append((event_id, published_at_utc))

    async def mark_retry(
        self, event_id: UUID, attempts: int, next_attempt_at_utc: datetime, last_error: str
    ) -> None:
        self.retried.append((event_id, attempts, next_attempt_at_utc, last_error))

    async def mark_dead_letter(self, event_id: UUID, attempts: int, last_error: str) -> None:
        self.dead_lettered.append((event_id, attempts, last_error))


class _FakeAuditRepo:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def append(self, entry: AuditEntry) -> UUID:
        self.entries.append(entry)
        return entry.audit_id


def _make_event(attempts: int = 0) -> OutboxEvent:
    return OutboxEvent(
        event_id=uuid4(),
        tenant_id=None,
        aggregate_type="Underlying",
        aggregate_id=str(uuid4()),
        event_type="UnderlyingUpdated",
        event_version=1,
        payload={"k": "v"},
        headers={"correlation_id": "corr-unit"},
        occurred_at_utc=NOW,
        status=OutboxStatus.PENDING,
        attempts=attempts,
        next_attempt_at_utc=NOW,
        published_at_utc=None,
        last_error=None,
    )


def test_compute_backoff_exponential_and_capped_zero_jitter() -> None:
    expected = [2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0, 256.0, 300.0, 300.0]
    actual = [compute_backoff_seconds(k, jitter_fn=lambda lo, hi: lo) for k in range(1, 11)]
    assert actual == expected


def test_compute_backoff_upper_jitter_bound() -> None:
    observed_bounds: list[tuple[float, float]] = []

    def _upper(lo: float, hi: float) -> float:
        observed_bounds.append((lo, hi))
        return hi

    assert compute_backoff_seconds(1, jitter_fn=_upper) == pytest.approx(2.2)
    assert compute_backoff_seconds(2, jitter_fn=_upper) == pytest.approx(4.4)
    assert compute_backoff_seconds(3, jitter_fn=_upper) == pytest.approx(8.8)
    assert compute_backoff_seconds(4, jitter_fn=_upper) == pytest.approx(17.0)
    assert compute_backoff_seconds(9, jitter_fn=_upper) == pytest.approx(301.0)
    assert observed_bounds == [
        (0.0, 0.2),
        (0.0, 0.4),
        (0.0, 0.8),
        (0.0, 1.0),
        (0.0, 1.0),
    ]


def test_compute_backoff_rejects_non_positive_attempt() -> None:
    with pytest.raises(ValueError, match="attempt"):
        compute_backoff_seconds(0)


def test_sanitize_error_truncates_and_redacts_secrets() -> None:
    raw = (
        "Failed connecting to postgresql://svc_relay:super_secret_pw@db:5432/app "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig12345 "
        "api_key=sk-1234567890abcdefghij password='myPassword!' "
        "token: tok_val_999"
    )
    cleaned = sanitize_error(raw)
    for leaked in (
        "super_secret_pw",
        "eyJhbGciOiJIUzI1NiJ9",
        "sig12345",
        "sk-1234567890abcdefghij",
        "myPassword!",
        "tok_val_999",
    ):
        assert leaked not in cleaned
    assert "[REDACTED]" in cleaned

    huge = "x" * (MAX_ERROR_LENGTH + 500)
    truncated = sanitize_error(huge)
    assert len(truncated) == MAX_ERROR_LENGTH == 2000


def test_timeout_ordering_invariant_validated() -> None:
    base_kwargs = {
        "uow_factory": _FakeUow,
        "outbox_repo_factory": lambda _uow: _FakeOutboxRepo([]),
        "audit_repo_factory": lambda _uow: _FakeAuditRepo(),
        "publisher": object(),
        "clock": _FixedClock(NOW),
    }
    with pytest.raises(ValueError, match="publish_timeout"):
        OutboxRelayService(
            **base_kwargs,  # type: ignore[arg-type]
            publish_timeout_seconds=10.0,
            lock_timeout_seconds=10.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )
    with pytest.raises(ValueError, match="lock_timeout"):
        OutboxRelayService(
            **base_kwargs,  # type: ignore[arg-type]
            publish_timeout_seconds=5.0,
            lock_timeout_seconds=15.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )
    with pytest.raises(ValueError, match="positive"):
        OutboxRelayService(
            **base_kwargs,  # type: ignore[arg-type]
            publish_timeout_seconds=0.0,
            lock_timeout_seconds=10.0,
            idle_in_transaction_session_timeout_seconds=15.0,
        )


def test_publish_timeout_enforced_via_wait_for(monkeypatch: pytest.MonkeyPatch) -> None:
    event = _make_event(attempts=0)
    repo = _FakeOutboxRepo([event])
    audit = _FakeAuditRepo()
    uow = _FakeUow()
    captured_timeouts: list[float | None] = []

    async def _fake_wait_for(awaitable: object, timeout: float | None) -> object:
        captured_timeouts.append(timeout)
        close = getattr(awaitable, "close", None)
        if callable(close):
            close()
        raise TimeoutError

    class _HangingPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            await asyncio.Future()

    monkeypatch.setattr(asyncio, "wait_for", _fake_wait_for)
    service = OutboxRelayService(
        uow_factory=lambda: uow,
        outbox_repo_factory=lambda _uow: repo,
        audit_repo_factory=lambda _uow: audit,
        publisher=_HangingPublisher(),
        clock=_FixedClock(NOW),
        publish_timeout_seconds=5.0,
        jitter_fn=lambda lo, _hi: lo,
    )

    processed = asyncio.run(service.poll_once())
    assert processed == 1
    assert captured_timeouts == [5.0]
    assert uow.committed is True
    assert len(repo.retried) == 1
    _, attempts, _, last_error = repo.retried[0]
    assert attempts == 1
    assert "TimeoutError" in last_error
