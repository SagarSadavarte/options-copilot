"""Unit tests for US split-vendor facade and CA/India market adapter stubs (REQ-009, AC-007)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from options_copilot.adapters.markets.ca.adapter import CaMarketDataAdapter
from options_copilot.adapters.markets.india.adapter import IndiaMarketDataAdapter
from options_copilot.adapters.markets.us.adapter import UsMarketDataAdapter
from options_copilot.adapters.markets.us.fixtures import (
    SAMPLE_AAPL_ID,
    FixtureUsCorporateEventsClient,
    FixtureUsHistoricalClient,
    FixtureUsPrimaryClient,
)
from options_copilot.core.canonical.enums import (
    CorporateActionType,
    CorporateEventType,
    DividendStatus,
)
from options_copilot.core.canonical.models import ChainSnapshot
from options_copilot.core.errors import UnderlyingNotFoundError
from options_copilot.core.ports.market_data import MarketDataAdapter

AS_OF = date(2025, 1, 15)
CUTOFF_BEFORE_REV1 = datetime(2025, 1, 15, 20, 0, tzinfo=UTC)
CUTOFF_BETWEEN = datetime(2025, 1, 15, 22, 0, tzinfo=UTC)
CUTOFF_AFTER_REV2 = datetime(2025, 1, 16, 15, 0, tzinfo=UTC)


def _make_us_adapter() -> UsMarketDataAdapter:
    return UsMarketDataAdapter(
        primary_client=FixtureUsPrimaryClient(),
        historical_client=FixtureUsHistoricalClient(),
        corporate_events_client=FixtureUsCorporateEventsClient(),
    )


async def test_us_adapter_conforms_and_strips_vendor_prefix() -> None:
    adapter: MarketDataAdapter = _make_us_adapter()
    assert adapter.market_code == "us"

    latest = await adapter.get_latest_chain("AAPL")
    assert len(latest) >= 1
    for snap in latest:
        assert isinstance(snap, ChainSnapshot)
        assert not snap.contract_id.startswith("O:")
        assert "CE" not in snap.contract_id
        assert "PE" not in snap.contract_id
        assert snap.market_code == "us"


async def test_us_adapter_resolve_underlying_point_in_time() -> None:
    adapter = _make_us_adapter()
    underlying = await adapter.resolve_underlying("us", "AAPL", AS_OF, CUTOFF_AFTER_REV2)
    assert underlying.underlying_id == SAMPLE_AAPL_ID
    assert underlying.ticker == "AAPL"
    assert underlying.market_code == "us"
    assert underlying.known_at_ts_utc <= CUTOFF_AFTER_REV2

    with pytest.raises(UnderlyingNotFoundError) as exc_info:
        await adapter.resolve_underlying("us", "AAPL", AS_OF, CUTOFF_BEFORE_REV1)
    assert "AAPL" not in str(exc_info.value)
    assert "aapl" not in str(exc_info.value).lower()
    assert exc_info.value.code == "UNDERLYING_NOT_FOUND"


async def test_us_adapter_filters_history_by_cutoff() -> None:
    adapter = _make_us_adapter()

    none_yet = await adapter.get_history(SAMPLE_AAPL_ID, AS_OF, CUTOFF_BEFORE_REV1)
    assert list(none_yet) == []

    mid = await adapter.get_history(SAMPLE_AAPL_ID, AS_OF, CUTOFF_BETWEEN)
    assert len(mid) == 1
    assert mid[0].close == Decimal("5.00")
    assert not mid[0].contract_id.startswith("O:")

    after = await adapter.get_history(SAMPLE_AAPL_ID, AS_OF, CUTOFF_AFTER_REV2)
    assert len(after) == 2
    assert {s.close for s in after} == {Decimal("5.00"), Decimal("5.10")}


async def test_us_adapter_delegates_other_historical_methods_with_cutoff() -> None:
    adapter = _make_us_adapter()

    bars = await adapter.get_underlying_history(SAMPLE_AAPL_ID, AS_OF, AS_OF, CUTOFF_AFTER_REV2)
    assert len(bars) == 1
    assert bars[0].market_code == "us"
    assert (
        await adapter.get_underlying_history(SAMPLE_AAPL_ID, AS_OF, AS_OF, CUTOFF_BEFORE_REV1) == ()
    )

    cal = await adapter.get_calendar(AS_OF, AS_OF, CUTOFF_AFTER_REV2)
    assert list(cal) == [AS_OF]

    curve = await adapter.get_risk_free_curve(AS_OF, CUTOFF_AFTER_REV2)
    assert len(curve) == 1
    assert curve[0].tenor == "3M"

    events = await adapter.get_corporate_events(
        SAMPLE_AAPL_ID, date(2025, 1, 1), date(2025, 3, 31), CUTOFF_AFTER_REV2
    )
    assert len(events) == 1
    assert events[0].event_type is CorporateEventType.EARNINGS

    actions = await adapter.get_corporate_actions(
        SAMPLE_AAPL_ID, date(2025, 1, 1), date(2025, 3, 31), CUTOFF_AFTER_REV2
    )
    assert len(actions) == 1
    assert actions[0].action_type is CorporateActionType.SPLIT

    divs = await adapter.get_dividends(
        SAMPLE_AAPL_ID, date(2025, 1, 1), date(2025, 3, 31), CUTOFF_AFTER_REV2
    )
    assert len(divs) == 1
    assert divs[0].status is DividendStatus.DECLARED


@pytest.mark.parametrize(
    ("adapter", "expected_code"),
    [
        (CaMarketDataAdapter(), "ca"),
        (IndiaMarketDataAdapter(), "in"),
    ],
)
async def test_disabled_market_stubs_raise_not_implemented(
    adapter: MarketDataAdapter,
    expected_code: str,
) -> None:
    assert adapter.market_code == expected_code
    uid = uuid4()

    with pytest.raises(NotImplementedError):
        await adapter.resolve_underlying(expected_code, "FOO", AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_latest_chain("FOO")
    with pytest.raises(NotImplementedError):
        await adapter.get_history(uid, AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_underlying_history(uid, AS_OF, AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_calendar(AS_OF, AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_risk_free_curve(AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_corporate_events(uid, AS_OF, AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_corporate_actions(uid, AS_OF, AS_OF, CUTOFF_AFTER_REV2)
    with pytest.raises(NotImplementedError):
        await adapter.get_dividends(uid, AS_OF, AS_OF, CUTOFF_AFTER_REV2)


async def test_us_adapter_rejects_wrong_market_code_and_currency() -> None:
    from dataclasses import replace

    class _BadPrimary(FixtureUsPrimaryClient):
        async def fetch_latest_chain(self, underlying_ticker: str) -> list[ChainSnapshot]:
            snaps = await super().fetch_latest_chain(underlying_ticker)
            return [replace(snaps[0], market_code="ca")]

    class _BadEvents(FixtureUsCorporateEventsClient):
        async def fetch_dividends(self, underlying_id, start_date, end_date, cutoff):  # type: ignore[no-untyped-def]
            divs = await super().fetch_dividends(underlying_id, start_date, end_date, cutoff)
            return [replace(divs[0], currency="CAD")]

    bad_market_adapter = UsMarketDataAdapter(
        primary_client=_BadPrimary(),
        historical_client=FixtureUsHistoricalClient(),
        corporate_events_client=FixtureUsCorporateEventsClient(),
    )
    with pytest.raises(ValueError, match="market_code"):
        await bad_market_adapter.get_latest_chain("AAPL")

    bad_currency_adapter = UsMarketDataAdapter(
        primary_client=FixtureUsPrimaryClient(),
        historical_client=FixtureUsHistoricalClient(),
        corporate_events_client=_BadEvents(),
    )
    with pytest.raises(ValueError, match="currency"):
        await bad_currency_adapter.get_dividends(
            SAMPLE_AAPL_ID, date(2025, 1, 1), date(2025, 3, 31), CUTOFF_AFTER_REV2
        )
