"""Unit tests for MarketGate visibility rules and SystemClock (REQ-006, REQ-008, AC-006)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, date, timedelta
from pathlib import Path

import pytest

from options_copilot.adapters.clock import SystemClock
from options_copilot.core.config.gate import MarketGate
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import MarketUnavailableError
from options_copilot.core.ports.clock import Clock

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"


def _make_profile(
    template: MarketProfile, *, code: str, enabled: bool, go_live: bool
) -> MarketProfile:
    return dataclasses.replace(template, market_code=code, enabled=enabled, go_live=go_live)


def _sample_registry(*, include_live: bool = False) -> MarketProfileRegistry:
    base = MarketProfileLoader.load_all(REAL_MARKETS_DIR).get("us")
    assert base is not None
    profiles: dict[str, MarketProfile] = {
        "us": _make_profile(base, code="us", enabled=True, go_live=False),
        "ca": _make_profile(base, code="ca", enabled=False, go_live=False),
    }
    if include_live:
        profiles["uk"] = _make_profile(base, code="uk", enabled=True, go_live=True)
    return MarketProfileRegistry(profiles)


def test_dev_lists_enabled_and_omits_disabled() -> None:
    gate = MarketGate(_sample_registry(), app_env="dev")
    codes = [p.market_code for p in gate.list_visible()]
    assert codes == ["us"]
    assert gate.require_visible("us").market_code == "us"


def test_prod_lists_only_enabled_and_go_live() -> None:
    gate_none = MarketGate(_sample_registry(include_live=False), app_env="prod")
    assert gate_none.list_visible() == ()

    gate_live = MarketGate(_sample_registry(include_live=True), app_env="prod")
    assert [p.market_code for p in gate_live.list_visible()] == ["uk"]
    assert gate_live.require_visible("uk").market_code == "uk"


def test_require_visible_raises_identical_error_in_dev() -> None:
    gate = MarketGate(_sample_registry(), app_env="dev")
    with pytest.raises(MarketUnavailableError) as disabled_exc:
        gate.require_visible("ca")
    with pytest.raises(MarketUnavailableError) as unknown_exc:
        gate.require_visible("zz")

    assert disabled_exc.value.code == unknown_exc.value.code == "MARKET_NOT_FOUND"
    assert disabled_exc.value.message == unknown_exc.value.message == "Market not found."
    assert str(disabled_exc.value) == str(unknown_exc.value)


def test_require_visible_raises_identical_error_in_prod() -> None:
    gate = MarketGate(_sample_registry(), app_env="prod")
    errors: list[MarketUnavailableError] = []
    for code in ("us", "ca", "zz"):
        with pytest.raises(MarketUnavailableError) as exc_info:
            gate.require_visible(code)
        errors.append(exc_info.value)

    assert len({(e.code, e.message, str(e)) for e in errors}) == 1
    assert errors[0].code == "MARKET_NOT_FOUND"


def test_system_clock_returns_utc_aware_datetime_and_date() -> None:
    clock: Clock = SystemClock()
    now = clock.now_utc()
    today = clock.today_utc()

    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)
    assert isinstance(today, date)
    assert now.astimezone(UTC).date() == today
