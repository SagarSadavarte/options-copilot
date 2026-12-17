"""Unit tests for MarketGate visibility rules and SystemClock (REQ-006, REQ-008, AC-006)."""

from __future__ import annotations

import ast
import dataclasses
import inspect
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from options_copilot.adapters.clock import SystemClock
from options_copilot.core.config import gate as gate_module
from options_copilot.core.config.gate import AppEnv, MarketGate, parse_app_env
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import (
    ConfigurationError,
    MarketProfileValidationError,
    MarketUnavailableError,
)
from options_copilot.core.ports.clock import Clock

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
REAL_SCHEMA_PATH = REAL_MARKETS_DIR / "market-profile.schema.json"

EFFECTIVE_DATE = date(2026, 6, 15)
DAY_BEFORE = date(2026, 6, 14)
SAME_DAY = date(2026, 6, 15)


class _FixedClock:
    def __init__(self, today: date) -> None:
        self._today = today

    def now_utc(self) -> datetime:
        return datetime(self._today.year, self._today.month, self._today.day, 12, 0, tzinfo=UTC)

    def today_utc(self) -> date:
        return self._today


def _make_profile(
    template: MarketProfile,
    *,
    code: str,
    enabled: bool,
    go_live: bool,
    effective_date: date = EFFECTIVE_DATE,
) -> MarketProfile:
    return dataclasses.replace(
        template,
        market_code=code,
        enabled=enabled,
        go_live=go_live,
        effective_date=effective_date,
    )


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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("dev", AppEnv.DEV),
        ("staging", AppEnv.STAGING),
        ("prod", AppEnv.PROD),
        ("PROD", AppEnv.PROD),
        ("  Staging ", AppEnv.STAGING),
        (AppEnv.DEV, AppEnv.DEV),
    ],
)
def test_parse_app_env_valid(raw: str | AppEnv, expected: AppEnv) -> None:
    assert parse_app_env(raw) is expected


@pytest.mark.parametrize("bad", ["", "   ", "production", "local", "test", "qa", "dev2"])
def test_parse_app_env_invalid_fails_closed(bad: str) -> None:
    with pytest.raises(ConfigurationError):
        parse_app_env(bad)
    with pytest.raises(ConfigurationError):
        MarketGate(_sample_registry(), app_env=bad, clock=_FixedClock(SAME_DAY))


def test_market_gate_has_no_direct_datetime_now() -> None:
    tree = ast.parse(inspect.getsource(gate_module))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr != "now", "MarketGate must use injected Clock, not datetime.now()"


@pytest.mark.parametrize(
    ("today", "go_live", "expected_visible"),
    [
        (DAY_BEFORE, True, False),
        (SAME_DAY, True, True),
        (SAME_DAY, False, False),
        (DAY_BEFORE, False, False),
    ],
)
def test_prod_go_live_effective_date_boundaries(
    today: date,
    go_live: bool,
    expected_visible: bool,
) -> None:
    base = MarketProfileLoader.load_all(REAL_MARKETS_DIR).get("us")
    assert base is not None
    profile = _make_profile(
        base, code="uk", enabled=True, go_live=go_live, effective_date=EFFECTIVE_DATE
    )
    gate = MarketGate(
        MarketProfileRegistry({"uk": profile}), app_env=AppEnv.PROD, clock=_FixedClock(today)
    )
    assert gate.is_visible(profile) is expected_visible
    if expected_visible:
        assert gate.require_visible("uk") == profile
    else:
        with pytest.raises(MarketUnavailableError):
            gate.require_visible("uk")


def test_loader_rejects_missing_go_live_key(tmp_path: Path) -> None:
    shutil.copyfile(REAL_SCHEMA_PATH, tmp_path / "market-profile.schema.json")
    raw = yaml.safe_load((REAL_MARKETS_DIR / "us.yaml").read_text(encoding="utf-8"))
    del raw["go_live"]
    (tmp_path / "us.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert "go_live" in str(exc_info.value)


@pytest.mark.parametrize("env", [AppEnv.DEV, AppEnv.STAGING, AppEnv.PROD])
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize(
    ("go_live_state", "go_live", "today"),
    [
        ("missing_or_false", False, SAME_DAY),
        ("before_effective_date", True, DAY_BEFORE),
        ("on_effective_date", True, SAME_DAY),
    ],
)
def test_visibility_matrix_env_enabled_go_live(
    env: AppEnv,
    enabled: bool,
    go_live_state: str,
    go_live: bool,
    today: date,
) -> None:
    base = MarketProfileLoader.load_all(REAL_MARKETS_DIR).get("us")
    assert base is not None
    profile = _make_profile(
        base, code="xx", enabled=enabled, go_live=go_live, effective_date=EFFECTIVE_DATE
    )
    gate = MarketGate(MarketProfileRegistry({"xx": profile}), app_env=env, clock=_FixedClock(today))

    if not enabled:
        expected = False
    elif env is AppEnv.PROD:
        expected = go_live and go_live_state == "on_effective_date"
    else:
        expected = True

    assert gate.is_visible(profile) is expected
    assert (len(gate.list_visible()) == 1) is expected


def test_prod_with_zero_live_markets_returns_empty_tuple() -> None:
    gate = MarketGate(
        _sample_registry(include_live=False), app_env=AppEnv.PROD, clock=_FixedClock(SAME_DAY)
    )
    assert gate.list_visible() == ()


@pytest.mark.parametrize("env", [AppEnv.DEV, AppEnv.STAGING, AppEnv.PROD])
def test_anti_enumeration_errors_identical_and_omit_market_code(env: AppEnv) -> None:
    gate = MarketGate(
        _sample_registry(include_live=False), app_env=env, clock=_FixedClock(SAME_DAY)
    )
    hidden_codes = ("ca", "zz") if env is not AppEnv.PROD else ("us", "ca", "zz")
    captured: list[tuple[str, MarketUnavailableError]] = []
    for code in hidden_codes:
        with pytest.raises(MarketUnavailableError) as exc_info:
            gate.require_visible(code)
        captured.append((code, exc_info.value))

    first_err = captured[0][1]
    for code, err in captured:
        assert type(err) is type(first_err)
        assert str(err) == str(first_err)
        assert err.args == first_err.args
        assert code.lower() not in str(err).lower()
        assert err.code == "MARKET_NOT_FOUND"


def test_system_clock_returns_utc_aware_datetime_and_date() -> None:
    clock: Clock = SystemClock()
    now = clock.now_utc()
    today = clock.today_utc()

    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)
    assert isinstance(today, date)
    assert now.astimezone(UTC).date() == today


class _InstantClock:
    def __init__(self, instant_utc: datetime) -> None:
        self._instant = instant_utc

    def now_utc(self) -> datetime:
        return self._instant

    def today_utc(self) -> date:
        return self._instant.date()


@pytest.mark.parametrize(
    ("tz_name", "utc_instant", "expected_visible"),
    [
        # 2026-06-15T02:00Z is 2026-06-14 22:00 EDT (day before effective_date 2026-06-15)
        ("America/New_York", datetime(2026, 6, 15, 2, 0, tzinfo=UTC), False),
        # 2026-06-15T04:00Z is 2026-06-15 00:00 EDT (same day as effective_date)
        ("America/New_York", datetime(2026, 6, 15, 4, 0, tzinfo=UTC), True),
        # 2026-06-14T16:00Z is 2026-06-15 01:00 JST (already effective_date in Tokyo)
        ("Asia/Tokyo", datetime(2026, 6, 14, 16, 0, tzinfo=UTC), True),
        # 2026-06-14T14:59Z is 2026-06-14 23:59 JST (still day before in Tokyo)
        ("Asia/Tokyo", datetime(2026, 6, 14, 14, 59, tzinfo=UTC), False),
    ],
)
def test_prod_effective_date_uses_market_local_date(
    tz_name: str,
    utc_instant: datetime,
    expected_visible: bool,
) -> None:
    base = MarketProfileLoader.load_all(REAL_MARKETS_DIR).get("us")
    assert base is not None
    profile = dataclasses.replace(
        base,
        market_code="uk",
        enabled=True,
        go_live=True,
        effective_date=EFFECTIVE_DATE,
        timezone=tz_name,
    )
    gate = MarketGate(
        MarketProfileRegistry({"uk": profile}),
        app_env=AppEnv.PROD,
        clock=_InstantClock(utc_instant),
    )
    assert gate.is_visible(profile) is expected_visible


def test_staging_follows_dev_visibility_rules_per_design() -> None:
    """design.md §6 & deployment.md: STAGING allows go_live=False (same as DEV)."""
    reg = _sample_registry(include_live=False)
    dev_gate = MarketGate(reg, app_env=AppEnv.DEV, clock=_FixedClock(DAY_BEFORE))
    staging_gate = MarketGate(reg, app_env=AppEnv.STAGING, clock=_FixedClock(DAY_BEFORE))
    assert dev_gate.list_visible() == staging_gate.list_visible()
    assert [p.market_code for p in staging_gate.list_visible()] == ["us"]
