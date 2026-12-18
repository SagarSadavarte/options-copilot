"""Unit tests for OutboxRelayService backoff, redaction, and timeout enforcement (T-016)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
import structlog

from options_copilot.application.outbox_relay import (
    MAX_ERROR_LENGTH,
    OutboxRelayService,
    compute_backoff_seconds,
    sanitize_error,
)
from options_copilot.core.canonical.enums import OutboxStatus
from options_copilot.core.canonical.models import AuditEntry, ClaimedOutboxEvent, OutboxEvent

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
    def __init__(self, events: list[OutboxEvent], *, lose_lease: bool = False) -> None:
        self._events = list(events)
        self._lose_lease = lose_lease
        self.claim_sizes: list[int] = []
        self.published: list[tuple[UUID, datetime, UUID]] = []
        self.retried: list[tuple[UUID, int, datetime, str, UUID]] = []
        self.dead_lettered: list[tuple[UUID, int, str, UUID]] = []

    async def add(self, event: OutboxEvent) -> UUID:
        return event.event_id

    async def claim_pending(
        self,
        now_utc: datetime,
        batch_size: int,
        *,
        worker_id: str,
        lease_duration: timedelta,
    ) -> list[ClaimedOutboxEvent]:
        self.claim_sizes.append(batch_size)
        taken = self._events[:batch_size]
        self._events = self._events[batch_size:]
        return [
            ClaimedOutboxEvent(
                event=ev,
                lease_token=uuid4(),
                locked_by=worker_id,
                locked_until_utc=now_utc + lease_duration,
            )
            for ev in taken
        ]

    async def mark_published(
        self, event_id: UUID, published_at_utc: datetime, *, lease_token: UUID
    ) -> bool:
        if self._lose_lease:
            return False
        self.published.append((event_id, published_at_utc, lease_token))
        return True

    async def mark_retry(
        self,
        event_id: UUID,
        attempts: int,
        next_attempt_at_utc: datetime,
        last_error: str,
        *,
        lease_token: UUID,
    ) -> bool:
        if self._lose_lease:
            return False
        self.retried.append((event_id, attempts, next_attempt_at_utc, last_error, lease_token))
        return True

    async def mark_dead_letter(
        self, event_id: UUID, attempts: int, last_error: str, *, lease_token: UUID
    ) -> bool:
        if self._lose_lease:
            return False
        self.dead_lettered.append((event_id, attempts, last_error, lease_token))
        return True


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
    _, attempts, _, last_error, _ = repo.retried[0]
    assert attempts == 1
    assert "TimeoutError" in last_error


def test_poll_once_bounds_sequential_claim_sub_batches() -> None:
    """AC-018: batch_size=50, lease=30s, publish_timeout=5s -> max_claim_size=5 (25s < 30s)."""
    events = [_make_event() for _ in range(12)]
    repo = _FakeOutboxRepo(events)

    class _OkPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            return None

    service = OutboxRelayService(
        uow_factory=_FakeUow,
        outbox_repo_factory=lambda _uow: repo,
        audit_repo_factory=lambda _uow: _FakeAuditRepo(),
        publisher=_OkPublisher(),
        clock=_FixedClock(NOW),
        batch_size=50,
        lease_duration_seconds=30.0,
        publish_timeout_seconds=5.0,
    )
    processed = asyncio.run(service.poll_once())
    assert processed == 12
    # Each sub-batch is bounded to 5 events so leases never expire waiting in the queue.
    assert repo.claim_sizes == [5, 5, 5]
    assert len(repo.published) == 12


def test_stale_lease_skips_audit_and_published_metrics() -> None:
    """Stale worker losing its lease (mark_* returns False) skips audit insertion & metrics."""
    events = [_make_event(attempts=0), _make_event(attempts=4)]
    repo = _FakeOutboxRepo(events, lose_lease=True)
    audit = _FakeAuditRepo()
    metrics: list[tuple[str, float]] = []
    calls = {"n": 0}

    class _MixedPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("boom")

    service = OutboxRelayService(
        uow_factory=_FakeUow,
        outbox_repo_factory=lambda _uow: repo,
        audit_repo_factory=lambda _uow: audit,
        publisher=_MixedPublisher(),
        clock=_FixedClock(NOW),
        max_attempts=5,
        on_metric=lambda name, val: metrics.append((name, val)),
    )
    processed = asyncio.run(service.poll_once())
    assert processed == 2
    assert audit.entries == []
    assert [m[0] for m in metrics] == ["claimed"]


def test_dead_letter_audit_failure_emits_metric_and_sanitized_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-018: Audit append failure rolls back Tx 2, increments metric, logs sanitized error."""
    import structlog.testing

    event = _make_event(attempts=4)
    repo = _FakeOutboxRepo([event])
    uows: list[_FakeUow] = []
    metrics: list[tuple[str, float]] = []

    def _make_uow() -> _FakeUow:
        u = _FakeUow()
        uows.append(u)
        return u

    class _FailPublisher:
        async def publish(self, ev: OutboxEvent) -> None:
            raise RuntimeError("down")

    class _FailAuditRepo:
        async def append(self, entry: AuditEntry) -> UUID:
            raise RuntimeError("no partition found password=supersecret")

    service = OutboxRelayService(
        uow_factory=_make_uow,
        outbox_repo_factory=lambda _uow: repo,
        audit_repo_factory=lambda _uow: _FailAuditRepo(),
        publisher=_FailPublisher(),
        clock=_FixedClock(NOW),
        max_attempts=5,
        on_metric=lambda name, val: metrics.append((name, val)),
    )
    with structlog.testing.capture_logs() as logs:
        processed = asyncio.run(service.poll_once())

    assert processed == 1
    assert uows[0].committed is True  # Tx 1 claim committed
    assert uows[1].committed is False and uows[1].rolled_back is True  # Tx 2 rolled back
    assert ("dead_letter_audit_failure", 1) in metrics
    assert any(
        log.get("event") == "outbox_dead_letter_audit_failed"
        and log.get("log_level") == "error"
        and "supersecret" not in str(log.get("error", ""))
        and log.get("event_id") == str(event.event_id)
        for log in logs
    )


def test_insufficient_remaining_lease_budget_skips_publish_on_exact_equality() -> None:
    event = _make_event(attempts=0)
    repo = _FakeOutboxRepo([event])
    published_calls: list[UUID] = []
    metrics: list[tuple[str, float]] = []

    class _Publisher:
        async def publish(self, ev: OutboxEvent) -> None:
            published_calls.append(ev.event_id)

    samples = iter((100.0, 123.0))

    service = OutboxRelayService(
        uow_factory=_FakeUow,
        outbox_repo_factory=lambda _uow: repo,
        audit_repo_factory=lambda _uow: _FakeAuditRepo(),
        publisher=_Publisher(),
        clock=_FixedClock(NOW),
        lease_duration_seconds=30.0,
        publish_timeout_seconds=5.0,
        outbox_lease_safety_margin_seconds=2.0,
        monotonic_fn=lambda: next(samples),
        on_metric=lambda name, val: metrics.append((name, val)),
    )

    with structlog.testing.capture_logs() as logs:
        processed = asyncio.run(service.poll_once())

    assert processed == 1
    assert published_calls == []
    assert repo.published == []
    assert ("outbox.publish.skipped_lease_budget", 1) in metrics
    assert any(log.get("event") == "outbox_publish_skipped_insufficient_lease" for log in logs)


def test_remaining_lease_budget_greater_than_required_publishes() -> None:
    event = _make_event(attempts=0)
    repo = _FakeOutboxRepo([event])
    audit = _FakeAuditRepo()
    published_calls: list[UUID] = []

    class _Publisher:
        async def publish(self, ev: OutboxEvent) -> None:
            published_calls.append(ev.event_id)

    samples = iter((100.0, 122.999))

    service = OutboxRelayService(
        uow_factory=_FakeUow,
        outbox_repo_factory=lambda _uow: repo,
        audit_repo_factory=lambda _uow: audit,
        publisher=_Publisher(),
        clock=_FixedClock(NOW),
        lease_duration_seconds=30.0,
        publish_timeout_seconds=5.0,
        outbox_lease_safety_margin_seconds=2.0,
        monotonic_fn=lambda: next(samples),
    )

    processed = asyncio.run(service.poll_once())

    assert processed == 1
    assert published_calls == [event.event_id]
    assert len(repo.published) == 1


def test_relay_rejects_invalid_lease_and_claim_batch_size() -> None:
    base_kwargs = {
        "uow_factory": _FakeUow,
        "outbox_repo_factory": lambda _uow: _FakeOutboxRepo([]),
        "audit_repo_factory": lambda _uow: _FakeAuditRepo(),
        "publisher": object(),
        "clock": _FixedClock(NOW),
    }
    with pytest.raises(ValueError, match="lease_duration"):
        OutboxRelayService(
            **base_kwargs,  # type: ignore[arg-type]
            publish_timeout_seconds=5.0,
            lease_duration_seconds=5.0,
        )
    with pytest.raises(ValueError, match="claim_batch_size"):
        OutboxRelayService(
            **base_kwargs,  # type: ignore[arg-type]
            publish_timeout_seconds=5.0,
            lease_duration_seconds=30.0,
            claim_batch_size=6,
        )


def test_outbox_repo_validates_timeout_ordering() -> None:
    from options_copilot.adapters.persistence.outbox_repo import PostgresOutboxRepository

    with pytest.raises(ValueError, match="lock_timeout_ms"):
        PostgresOutboxRepository(
            object(),  # type: ignore[arg-type]
            lock_timeout_ms=15_000,
            idle_in_transaction_session_timeout_ms=15_000,
        )
    with pytest.raises(ValueError, match="statement_timeout_ms"):
        PostgresOutboxRepository(
            object(),  # type: ignore[arg-type]
            statement_timeout_ms=15_000,
            idle_in_transaction_session_timeout_ms=15_000,
        )
    with pytest.raises(ValueError, match="lease_duration_ms"):
        PostgresOutboxRepository(
            object(),  # type: ignore[arg-type]
            publish_timeout_ms=5_000,
            lease_duration_ms=5_000,
        )
