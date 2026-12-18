"""Unit tests for canonical enums, immutable models, and domain errors (REQ-007, AC-007)."""

from __future__ import annotations

import dataclasses
import importlib
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from types import MappingProxyType
from uuid import uuid4

import pytest

from options_copilot.core.canonical import enums, models
from options_copilot.core.errors import (
    ConfigurationError,
    MarketProfileValidationError,
    MarketUnavailableError,
    OptionsCopilotError,
)

UTC_TS = datetime(2026, 1, 15, 21, 0, tzinfo=UTC)
NAIVE_TS = datetime(2026, 1, 15, 21, 0)
SAMPLE_DATE = date(2026, 1, 15)


def test_domain_errors_hierarchy_and_fields() -> None:
    assert issubclass(MarketProfileValidationError, OptionsCopilotError)
    assert issubclass(MarketUnavailableError, OptionsCopilotError)
    assert issubclass(ConfigurationError, OptionsCopilotError)

    err = MarketProfileValidationError(
        file_name="bad.yaml",
        field="market_code",
        reason="must match filename stem",
    )
    assert err.file_name == "bad.yaml"
    assert err.field == "market_code"
    assert "bad.yaml" in str(err)
    assert "market_code" in str(err)

    unavail_a = MarketUnavailableError()
    unavail_b = MarketUnavailableError()
    assert unavail_a.code == "MARKET_NOT_FOUND"
    assert unavail_a.message == "Market not found."
    assert str(unavail_a) == str(unavail_b)


def test_enum_values_match_design_ddl_check_constraints() -> None:
    assert {e.value for e in enums.OptionType} == {"call", "put"}
    assert {e.value for e in enums.ExerciseStyle} == {"american", "european"}
    assert {e.value for e in enums.SettlementType} == {"cash", "physical"}
    assert {e.value for e in enums.SettlementTiming} == {"AM", "PM"}
    assert {e.value for e in enums.IvStatus} == {
        "PENDING",
        "VALID",
        "INVALID",
        "BELOW_INTRINSIC",
        "NO_CONVERGENCE",
    }
    assert {e.value for e in enums.UnderlyingStatus} == {"active", "delisted", "merged", "renamed"}
    assert {e.value for e in enums.ContractStatus} == {"active", "expired", "adjusted", "delisted"}
    assert {e.value for e in enums.InstrumentClass} == {"equity", "etf", "index"}
    assert {e.value for e in enums.CorporateEventType} == {"earnings", "ex_dividend"}
    assert {e.value for e in enums.EventStatus} == {"scheduled", "confirmed", "cancelled"}
    assert {e.value for e in enums.EventTiming} == {"BMO", "AMC", "INTRADAY", "UNKNOWN"}
    assert {e.value for e in enums.DividendType} == {"regular", "special"}
    assert {e.value for e in enums.DividendStatus} == {"declared", "cancelled"}
    assert {e.value for e in enums.DayCountConvention} == {
        "ACT/365F",
        "ACT/360",
        "ACT/ACT",
        "ACT/252",
    }
    assert {e.value for e in enums.OutboxStatus} == {
        "PENDING",
        "PROCESSING",
        "PUBLISHED",
        "DEAD_LETTER",
    }
    assert {e.value for e in enums.RegulatoryMode} == {"education_only", "licensed_ra_ia"}
    assert {e.value for e in enums.DataDelayMode} == {
        "realtime",
        "delayed",
        "eod",
        "lagged_education",
    }
    assert enums.AuditCategory.SYSTEM == "SYSTEM"
    assert enums.AuditCategory.OUTBOX_DEAD_LETTER == "OUTBOX_DEAD_LETTER"
    assert enums.CorporateActionType.SPLIT == "split"
    assert enums.CorporateActionType.REVERSE_SPLIT == "reverse_split"


def _sample_underlying(known_at: datetime = UTC_TS) -> models.Underlying:
    return models.Underlying(
        underlying_id=uuid4(),
        market_code="xx",
        ticker="ACME",
        instrument_class=enums.InstrumentClass.EQUITY,
        currency="USD",
        status=enums.UnderlyingStatus.ACTIVE,
        effective_start_date=SAMPLE_DATE,
        effective_end_date=None,
        predecessor_id=None,
        known_at_ts_utc=known_at,
    )


def _sample_bar(known_at: datetime = UTC_TS) -> models.UnderlyingBar:
    return models.UnderlyingBar(
        underlying_id=uuid4(),
        market_code="xx",
        as_of_date=SAMPLE_DATE,
        open=Decimal("100.00"),
        high=Decimal("105.00"),
        low=Decimal("99.50"),
        close=Decimal("104.25"),
        volume=1_000_000,
        known_at_ts_utc=known_at,
        data_source="fixture",
    )


def _sample_contract(known_at: datetime = UTC_TS) -> models.OptionContract:
    return models.OptionContract(
        contract_id="ACME  260220C00105000",
        underlying_id=uuid4(),
        market_code="xx",
        option_type=enums.OptionType.CALL,
        strike=Decimal("105.0000"),
        expiry_date=date(2026, 2, 20),
        exercise_style=enums.ExerciseStyle.AMERICAN,
        settlement_type=enums.SettlementType.PHYSICAL,
        settlement_timing=enums.SettlementTiming.PM,
        multiplier=Decimal("100.0000"),
        status=enums.ContractStatus.ACTIVE,
        is_standard=True,
        known_at_ts_utc=known_at,
    )


def _sample_snapshot(
    as_of_ts: datetime = UTC_TS,
    known_at: datetime = UTC_TS,
) -> models.ChainSnapshot:
    return models.ChainSnapshot(
        snapshot_id=uuid4(),
        contract_id="ACME  260220C00105000",
        underlying_id=uuid4(),
        market_code="xx",
        as_of_date=SAMPLE_DATE,
        as_of_ts_utc=as_of_ts,
        known_at_ts_utc=known_at,
        bid=Decimal("4.90"),
        ask=Decimal("5.10"),
        last=Decimal("5.00"),
        close=Decimal("5.00"),
        mark=Decimal("5.00"),
        volume=250,
        open_interest=1200,
        underlying_price=Decimal("104.25"),
        iv=Decimal("0.320000"),
        iv_status=enums.IvStatus.VALID,
        delta=Decimal("0.480000"),
        gamma=Decimal("0.04200000"),
        theta=Decimal("-0.080000"),
        vega=Decimal("0.120000"),
        rho=Decimal("0.030000"),
        pricing_model_version="m00c-v1",
        data_source="fixture",
        delay_minutes=15,
        market_data_hash="sha256:abc",
    )


def test_chain_snapshot_rejects_as_of_after_known_at() -> None:
    with pytest.raises(ValueError, match="as_of_ts_utc"):
        _sample_snapshot(
            as_of_ts=UTC_TS + timedelta(hours=1),
            known_at=UTC_TS,
        )


def test_chain_snapshot_accepts_observation_before_or_equal_to_knowledge() -> None:
    assert _sample_snapshot(as_of_ts=UTC_TS, known_at=UTC_TS).as_of_ts_utc == UTC_TS
    assert _sample_snapshot(
        as_of_ts=UTC_TS - timedelta(minutes=15),
        known_at=UTC_TS,
    ).as_of_ts_utc == UTC_TS - timedelta(minutes=15)


def test_all_models_are_frozen_dataclasses() -> None:
    instances = [
        _sample_underlying(),
        _sample_bar(),
        _sample_contract(),
        _sample_snapshot(),
        models.CorporateAction(
            action_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            corporate_action_key="canonical:split:2026-06-15",
            action_type=enums.CorporateActionType.SPLIT,
            effective_date=SAMPLE_DATE,
            ratio_numerator=Decimal("2"),
            ratio_denominator=Decimal("1"),
            status=enums.CorporateActionStatus.ANNOUNCED,
            details={},
            known_at_ts_utc=UTC_TS,
        ),
        models.CorporateEvent(
            event_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            event_type=enums.CorporateEventType.EARNINGS,
            fiscal_period="2026Q1",
            event_date=SAMPLE_DATE,
            status=enums.EventStatus.SCHEDULED,
            timing=enums.EventTiming.AMC,
            details={},
            known_at_ts_utc=UTC_TS,
        ),
        models.Dividend(
            dividend_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            declaration_id="regular:2026Q1",
            ex_date=SAMPLE_DATE,
            dividend_type=enums.DividendType.REGULAR,
            status=enums.DividendStatus.DECLARED,
            pay_date=date(2026, 2, 1),
            amount=Decimal("0.25"),
            currency="USD",
            known_at_ts_utc=UTC_TS,
        ),
        models.RiskFreeRatePoint(
            curve_point_id=uuid4(),
            market_code="xx",
            as_of_date=SAMPLE_DATE,
            tenor="3M",
            rate=Decimal("0.045000"),
            source="treasury",
            day_count_convention=enums.DayCountConvention.ACT_365F,
            known_at_ts_utc=UTC_TS,
        ),
        models.OutboxEvent(
            event_id=uuid4(),
            tenant_id=None,
            aggregate_type="Underlying",
            aggregate_id="1",
            event_type="UnderlyingCreated",
            event_version=1,
            payload={"ticker": "ACME"},
            headers={"correlation_id": "c-1"},
            occurred_at_utc=UTC_TS,
            status=enums.OutboxStatus.PENDING,
            attempts=0,
            next_attempt_at_utc=UTC_TS,
            published_at_utc=None,
            last_error=None,
        ),
        models.AuditEntry(
            audit_id=uuid4(),
            timestamp_utc=UTC_TS,
            category=enums.AuditCategory.SYSTEM,
            details={"ok": True},
        ),
    ]
    assert len(instances) == 10
    for inst in instances:
        assert dataclasses.is_dataclass(inst)
        assert isinstance(hash(inst), int)
        first_field = dataclasses.fields(inst)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(inst, first_field, "mutated")


def test_underlying_exposes_survivorship_fields() -> None:
    pred = uuid4()
    u = dataclasses.replace(
        _sample_underlying(),
        status=enums.UnderlyingStatus.DELISTED,
        effective_end_date=date(2026, 6, 1),
        predecessor_id=pred,
    )
    assert u.status is enums.UnderlyingStatus.DELISTED
    assert u.effective_start_date == SAMPLE_DATE
    assert u.effective_end_date == date(2026, 6, 1)
    assert u.predecessor_id == pred
    assert u.known_at_ts_utc == UTC_TS


@pytest.mark.parametrize(
    "factory",
    [
        lambda: _sample_underlying(known_at=NAIVE_TS),
        lambda: _sample_bar(known_at=NAIVE_TS),
        lambda: _sample_contract(known_at=NAIVE_TS),
        lambda: _sample_snapshot(as_of_ts=NAIVE_TS),
        lambda: _sample_snapshot(known_at=NAIVE_TS),
        lambda: models.CorporateAction(
            action_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            corporate_action_key="canonical:split:2026-06-15",
            action_type=enums.CorporateActionType.SPLIT,
            effective_date=SAMPLE_DATE,
            ratio_numerator=None,
            ratio_denominator=None,
            status=enums.CorporateActionStatus.ANNOUNCED,
            details={},
            known_at_ts_utc=NAIVE_TS,
        ),
        lambda: models.CorporateEvent(
            event_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            event_type=enums.CorporateEventType.EARNINGS,
            fiscal_period="2026Q1",
            event_date=SAMPLE_DATE,
            status=enums.EventStatus.CONFIRMED,
            timing=None,
            details={},
            known_at_ts_utc=NAIVE_TS,
        ),
        lambda: models.Dividend(
            dividend_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            declaration_id="regular:2026Q1",
            ex_date=SAMPLE_DATE,
            dividend_type=enums.DividendType.REGULAR,
            status=enums.DividendStatus.DECLARED,
            pay_date=None,
            amount=Decimal("0.10"),
            currency="USD",
            known_at_ts_utc=NAIVE_TS,
        ),
        lambda: models.RiskFreeRatePoint(
            curve_point_id=uuid4(),
            market_code="xx",
            as_of_date=SAMPLE_DATE,
            tenor="1M",
            rate=Decimal("0.04"),
            source="treasury",
            day_count_convention=enums.DayCountConvention.ACT_360,
            known_at_ts_utc=NAIVE_TS,
        ),
        lambda: models.OutboxEvent(
            event_id=uuid4(),
            tenant_id=None,
            aggregate_type="Underlying",
            aggregate_id="1",
            event_type="Evt",
            event_version=1,
            payload={},
            headers={},
            occurred_at_utc=NAIVE_TS,
            status=enums.OutboxStatus.PENDING,
            attempts=0,
            next_attempt_at_utc=UTC_TS,
            published_at_utc=None,
            last_error=None,
        ),
        lambda: models.OutboxEvent(
            event_id=uuid4(),
            tenant_id=None,
            aggregate_type="Underlying",
            aggregate_id="1",
            event_type="Evt",
            event_version=1,
            payload={},
            headers={},
            occurred_at_utc=UTC_TS,
            status=enums.OutboxStatus.PENDING,
            attempts=0,
            next_attempt_at_utc=NAIVE_TS,
            published_at_utc=None,
            last_error=None,
        ),
        lambda: models.OutboxEvent(
            event_id=uuid4(),
            tenant_id=None,
            aggregate_type="Underlying",
            aggregate_id="1",
            event_type="Evt",
            event_version=1,
            payload={},
            headers={},
            occurred_at_utc=UTC_TS,
            status=enums.OutboxStatus.PUBLISHED,
            attempts=1,
            next_attempt_at_utc=UTC_TS,
            published_at_utc=NAIVE_TS,
            last_error=None,
        ),
        lambda: models.AuditEntry(
            audit_id=uuid4(),
            timestamp_utc=NAIVE_TS,
            category=enums.AuditCategory.SYSTEM,
        ),
    ],
)
def test_naive_datetimes_are_rejected(factory: object) -> None:
    assert callable(factory)
    with pytest.raises(ValueError, match="timezone-aware"):
        factory()


def test_core_canonical_has_no_framework_or_vendor_fields() -> None:
    mod = importlib.import_module("options_copilot.core.canonical.models")
    forbidden_field_names = {"occ_symbol", "opra_code", "polygon_ticker", "ce_pe", "nse_token"}
    for name in dir(mod):
        obj = getattr(mod, name)
        if isinstance(obj, type) and dataclasses.is_dataclass(obj):
            field_names = {f.name for f in dataclasses.fields(obj)}
            assert field_names.isdisjoint(forbidden_field_names), (
                f"{name} contains forbidden vendor field(s): {field_names & forbidden_field_names}"
            )


def test_mapping_and_sequence_fields_are_deep_frozen_and_hashable() -> None:
    src_payload: dict[str, object] = {"nested": {"a": 1}, "items": [1, 2]}
    src_rules = ["rule-1", "rule-2"]
    evt = models.OutboxEvent(
        event_id=uuid4(),
        tenant_id=None,
        aggregate_type="Underlying",
        aggregate_id="1",
        event_type="Evt",
        event_version=1,
        payload=src_payload,
        headers={"k": "v"},
        occurred_at_utc=UTC_TS,
        status=enums.OutboxStatus.PENDING,
        attempts=0,
        next_attempt_at_utc=UTC_TS,
        published_at_utc=None,
        last_error=None,
    )
    entry = models.AuditEntry(
        audit_id=uuid4(),
        timestamp_utc=UTC_TS,
        category=enums.AuditCategory.SYSTEM,
        triggered_rules=src_rules,
        details={"x": {"y": 2}},
    )

    assert isinstance(evt.payload, MappingProxyType)
    assert isinstance(evt.payload["nested"], MappingProxyType)
    assert isinstance(evt.payload["items"], tuple)
    assert isinstance(entry.triggered_rules, tuple)

    # Mutating source containers must not affect the frozen models.
    nested = src_payload["nested"]
    items = src_payload["items"]
    assert isinstance(nested, dict) and isinstance(items, list)
    nested["a"] = 999
    items.append(3)
    src_payload["extra"] = True
    src_rules.append("rule-3")

    assert evt.payload == {"nested": {"a": 1}, "items": (1, 2)}
    assert entry.triggered_rules == ("rule-1", "rule-2")

    # hash() must succeed and be consistent for equal models with different dict key order.
    evt_same = dataclasses.replace(evt, payload={"items": [1, 2], "nested": {"a": 1}})
    assert evt == evt_same
    assert hash(evt) == hash(evt_same)
    assert isinstance(hash(entry), int)


@pytest.mark.parametrize(
    "offset",
    [timedelta(hours=2), timedelta(hours=-5), timedelta(minutes=30)],
)
def test_non_utc_offset_datetimes_are_rejected(offset: timedelta) -> None:
    non_utc = datetime(2026, 1, 15, 21, 0, tzinfo=timezone(offset))
    with pytest.raises(ValueError, match="UTC offset"):
        _sample_underlying(known_at=non_utc)
    with pytest.raises(ValueError, match="UTC offset"):
        models.AuditEntry(
            audit_id=uuid4(),
            timestamp_utc=non_utc,
            category=enums.AuditCategory.SYSTEM,
        )


def test_zero_utc_offset_is_accepted() -> None:
    zero_offset = datetime(2026, 1, 15, 21, 0, tzinfo=timezone(timedelta(0)))
    assert _sample_underlying(known_at=zero_offset).known_at_ts_utc == zero_offset


@pytest.mark.parametrize("bad_strike", [Decimal("0"), Decimal("-1.5")])
def test_option_contract_rejects_non_positive_strike(bad_strike: Decimal) -> None:
    with pytest.raises(ValueError, match="strike"):
        dataclasses.replace(_sample_contract(), strike=bad_strike)


@pytest.mark.parametrize("bad_mult", [Decimal("0"), Decimal("-100")])
def test_option_contract_rejects_non_positive_multiplier(bad_mult: Decimal) -> None:
    with pytest.raises(ValueError, match="multiplier"):
        dataclasses.replace(_sample_contract(), multiplier=bad_mult)


@pytest.mark.parametrize("bad_currency", ["usd", "US", "USDD", "12A"])
def test_rejects_invalid_currency(bad_currency: str) -> None:
    with pytest.raises(ValueError, match="currency"):
        dataclasses.replace(_sample_underlying(), currency=bad_currency)
    with pytest.raises(ValueError, match="currency"):
        models.Dividend(
            dividend_id=uuid4(),
            underlying_id=uuid4(),
            market_code="xx",
            declaration_id="regular:2026Q1",
            ex_date=SAMPLE_DATE,
            dividend_type=enums.DividendType.REGULAR,
            status=enums.DividendStatus.DECLARED,
            pay_date=None,
            amount=Decimal("0.25"),
            currency=bad_currency,
            known_at_ts_utc=UTC_TS,
        )


@pytest.mark.parametrize("good_code", ["us", "abc", "abcd"])
def test_accepts_two_to_four_letter_market_code(good_code: str) -> None:
    u = dataclasses.replace(_sample_underlying(), market_code=good_code)
    assert u.market_code == good_code
    s = dataclasses.replace(_sample_snapshot(), market_code=good_code)
    assert s.market_code == good_code


@pytest.mark.parametrize("bad_code", ["US", "XX", "a", "abcde", "12", "ab_c"])
def test_rejects_invalid_market_code(bad_code: str) -> None:
    with pytest.raises(ValueError, match="market_code"):
        dataclasses.replace(_sample_underlying(), market_code=bad_code)
    with pytest.raises(ValueError, match="market_code"):
        models.AuditEntry(
            audit_id=uuid4(),
            timestamp_utc=UTC_TS,
            category=enums.AuditCategory.SYSTEM,
            market_code=bad_code,
        )


def test_chain_snapshot_rejects_bid_greater_than_ask() -> None:
    with pytest.raises(ValueError, match="bid"):
        dataclasses.replace(_sample_snapshot(), bid=Decimal("5.20"), ask=Decimal("5.10"))
    # None on either side is allowed.
    assert dataclasses.replace(_sample_snapshot(), bid=None, ask=Decimal("5.10")).bid is None
    assert dataclasses.replace(_sample_snapshot(), bid=Decimal("5.10"), ask=None).ask is None


@pytest.mark.parametrize(
    ("o", "h", "low", "c"),
    [
        ("106", "105", "99", "104"),  # open > high
        ("100", "105", "99", "106"),  # close > high
        ("98", "105", "99", "104"),  # open < low
        ("100", "105", "99", "98"),  # close < low
        ("100", "99", "101", "100"),  # low > high
    ],
)
def test_underlying_bar_ohlc_sanity(o: str, h: str, low: str, c: str) -> None:
    with pytest.raises(ValueError, match="OHLC"):
        dataclasses.replace(
            _sample_bar(),
            open=Decimal(o),
            high=Decimal(h),
            low=Decimal(low),
            close=Decimal(c),
        )


def test_corporate_action_status_identity_and_validation() -> None:
    assert {s.value for s in enums.CorporateActionStatus} == {
        "announced",
        "confirmed",
        "cancelled",
    }
    assert models.make_vendor_corporate_action_key("polygon", "evt-123") == "vendor:polygon:evt-123"
    assert (
        models.make_canonical_corporate_action_key(enums.CorporateActionType.SPLIT, SAMPLE_DATE)
        == "canonical:split:2026-01-15"
    )
    assert (
        models.make_canonical_corporate_action_key(
            enums.CorporateActionType.SPLIT, SAMPLE_DATE, disambiguator="b"
        )
        == "canonical:split:2026-01-15:b"
    )

    aid = uuid4()
    for bad_key in ("", "   ", " canonical:split:2026-06-15", "bare-key", "vendor:only", str(aid)):
        with pytest.raises(ValueError, match="corporate_action_key"):
            models.CorporateAction(
                action_id=aid,
                underlying_id=uuid4(),
                market_code="xx",
                corporate_action_key=bad_key,
                action_type=enums.CorporateActionType.SPLIT,
                effective_date=SAMPLE_DATE,
                ratio_numerator=Decimal("2"),
                ratio_denominator=Decimal("1"),
                status=enums.CorporateActionStatus.ANNOUNCED,
                details={},
                known_at_ts_utc=UTC_TS,
            )

    for bad_num, bad_den in ((Decimal("0"), Decimal("1")), (Decimal("2"), Decimal("-1"))):
        with pytest.raises(ValueError, match="ratio"):
            models.CorporateAction(
                action_id=uuid4(),
                underlying_id=uuid4(),
                market_code="xx",
                corporate_action_key="canonical:split:2026-06-15",
                action_type=enums.CorporateActionType.SPLIT,
                effective_date=SAMPLE_DATE,
                ratio_numerator=bad_num,
                ratio_denominator=bad_den,
                status=enums.CorporateActionStatus.ANNOUNCED,
                details={},
                known_at_ts_utc=UTC_TS,
            )

    cancelled = models.CorporateAction(
        action_id=uuid4(),
        underlying_id=uuid4(),
        market_code="xx",
        corporate_action_key="vendor:v:1",
        action_type=enums.CorporateActionType.SPLIT,
        effective_date=SAMPLE_DATE,
        ratio_numerator=None,
        ratio_denominator=None,
        status=enums.CorporateActionStatus.CANCELLED,
        details={},
        known_at_ts_utc=UTC_TS,
    )
    assert cancelled.is_active is False
    assert (
        dataclasses.replace(cancelled, status=enums.CorporateActionStatus.CONFIRMED).is_active
        is True
    )

    with pytest.raises(ValueError, match="vendor_name"):
        models.make_vendor_corporate_action_key("bad:name", "evt-1")
    with pytest.raises(ValueError, match="vendor_event_id"):
        models.make_vendor_corporate_action_key("polygon", "   ")
    with pytest.raises(ValueError, match="disambiguator"):
        models.make_canonical_corporate_action_key(
            enums.CorporateActionType.SPLIT, SAMPLE_DATE, disambiguator="  "
        )
    with pytest.raises(ValueError, match="action_type"):
        dataclasses.replace(cancelled, action_type="bogus")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="status"):
        dataclasses.replace(cancelled, status="bogus")  # type: ignore[arg-type]

    outbox_ev = models.OutboxEvent(
        event_id=uuid4(),
        tenant_id=None,
        aggregate_type="A",
        aggregate_id="1",
        event_type="E",
        event_version=1,
        payload={},
        headers={},
        occurred_at_utc=UTC_TS,
        status=enums.OutboxStatus.PROCESSING,
        attempts=0,
        next_attempt_at_utc=UTC_TS,
        published_at_utc=None,
        last_error=None,
    )
    with pytest.raises(ValueError, match="locked_by"):
        models.ClaimedOutboxEvent(
            event=outbox_ev, lease_token=uuid4(), locked_by="   ", locked_until_utc=UTC_TS
        )
