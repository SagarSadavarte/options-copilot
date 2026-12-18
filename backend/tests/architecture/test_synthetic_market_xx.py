"""Basic synthetic market 'xx' fitness test (REQ-003, AC-003, contract #10 foundation).

Proves that a brand-new market 'xx' loads from config YAML, passes MarketGate, and is
served through an in-memory MarketDataAdapter stub with zero changes to production code
(core/, engines/, compliance/, ai/, application/, api/). Extended via bootstrap/ in T-025.
"""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
import yaml
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from options_copilot.bootstrap.container import build_container
from options_copilot.bootstrap.settings import Settings
from options_copilot.core.canonical.enums import InstrumentClass, IvStatus, UnderlyingStatus
from options_copilot.core.canonical.models import (
    ChainSnapshot,
    CorporateAction,
    CorporateEvent,
    Dividend,
    RiskFreeRatePoint,
    Underlying,
    UnderlyingBar,
)
from options_copilot.core.config.gate import AppEnv, MarketGate
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.errors import MarketUnavailableError, UnderlyingNotFoundError
from options_copilot.core.ports.market_data import MarketDataAdapter

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
SRC_ROOT = BACKEND_DIR / "src" / "options_copilot"
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
REAL_SCHEMA_PATH = REAL_MARKETS_DIR / "market-profile.schema.json"

XX_UNDERLYING_ID = UUID("00000000-0000-0000-0000-000000000999")
AS_OF = date(2026, 6, 15)
KNOWN_AT = datetime(2026, 6, 15, 21, 0, tzinfo=UTC)
CUTOFF = datetime(2026, 6, 15, 22, 0, tzinfo=UTC)


class _FixedClock:
    def __init__(self, today: date) -> None:
        self._today = today

    def now_utc(self) -> datetime:
        return datetime(self._today.year, self._today.month, self._today.day, 12, 0, tzinfo=UTC)

    def today_utc(self) -> date:
        return self._today


class _InMemoryXxAdapter:
    """In-memory MarketDataAdapter stub for synthetic market 'xx'."""

    @property
    def market_code(self) -> str:
        return "xx"

    def _snapshot(self) -> ChainSnapshot:
        return ChainSnapshot(
            snapshot_id=UUID("00000000-0000-0000-0000-000000000901"),
            contract_id="SYNTH 260717C00050000",
            underlying_id=XX_UNDERLYING_ID,
            market_code="xx",
            as_of_date=AS_OF,
            as_of_ts_utc=KNOWN_AT,
            known_at_ts_utc=KNOWN_AT,
            bid=Decimal("2.40"),
            ask=Decimal("2.60"),
            last=Decimal("2.50"),
            close=Decimal("2.50"),
            mark=Decimal("2.50"),
            volume=100,
            open_interest=500,
            underlying_price=Decimal("51.00"),
            iv=Decimal("0.300000"),
            iv_status=IvStatus.VALID,
            delta=Decimal("0.520000"),
            gamma=Decimal("0.04000000"),
            theta=Decimal("-0.030000"),
            vega=Decimal("0.080000"),
            rho=Decimal("0.010000"),
            pricing_model_version=None,
            data_source="xx-memory",
            delay_minutes=0,
            market_data_hash="sha256:xx",
        )

    async def resolve_underlying(
        self, market_code: str, ticker: str, as_of_date: date, cutoff: datetime
    ) -> Underlying:
        if cutoff < KNOWN_AT or market_code != "xx" or ticker != "SYNTH":
            raise UnderlyingNotFoundError
        return Underlying(
            underlying_id=XX_UNDERLYING_ID,
            market_code=market_code,
            ticker=ticker,
            instrument_class=InstrumentClass.EQUITY,
            currency="EUR",
            status=UnderlyingStatus.ACTIVE,
            effective_start_date=date(2020, 1, 1),
            effective_end_date=None,
            predecessor_id=None,
            known_at_ts_utc=KNOWN_AT,
        )

    async def get_latest_chain(self, underlying_ticker: str) -> Sequence[ChainSnapshot]:
        return (self._snapshot(),) if underlying_ticker == "SYNTH" else ()

    async def get_history(
        self, underlying_id: UUID, as_of_date: date, cutoff: datetime
    ) -> Sequence[ChainSnapshot]:
        if underlying_id == XX_UNDERLYING_ID and as_of_date == AS_OF and cutoff >= KNOWN_AT:
            return (self._snapshot(),)
        return ()

    async def get_underlying_history(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[UnderlyingBar]:
        return ()

    async def get_calendar(
        self, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[date]:
        return (AS_OF,)

    async def get_risk_free_curve(
        self, as_of_date: date, cutoff: datetime
    ) -> Sequence[RiskFreeRatePoint]:
        return ()

    async def get_corporate_events(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateEvent]:
        return ()

    async def get_corporate_actions(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[CorporateAction]:
        return ()

    async def get_dividends(
        self, underlying_id: UUID, start_date: date, end_date: date, cutoff: datetime
    ) -> Sequence[Dividend]:
        return ()


def _write_xx_profile(tmp_path: Path) -> Path:
    shutil.copyfile(REAL_SCHEMA_PATH, tmp_path / "market-profile.schema.json")
    raw = yaml.safe_load((REAL_MARKETS_DIR / "us.yaml").read_text(encoding="utf-8"))
    raw["market_code"] = "xx"
    raw["name"] = "Synthetic Market XX"
    raw["enabled"] = True
    raw["go_live"] = False
    raw["effective_date"] = AS_OF.isoformat()
    raw["currency"] = "EUR"
    raw["timezone"] = "UTC"
    raw["trading_calendar"] = "XXXX"
    raw["compliance_profile"]["jurisdiction"] = "XX"
    (tmp_path / "xx.yaml").write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return tmp_path


def test_production_code_has_zero_references_to_synthetic_market_xx() -> None:
    """Confirm no production source file mentions synthetic market code 'xx'."""
    for py_file in sorted(SRC_ROOT.rglob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        assert '"xx"' not in text and "'xx'" not in text, f"Unexpected 'xx' in {py_file}"


async def test_synthetic_market_xx_loads_passes_gate_and_serves_data(tmp_path: Path) -> None:
    """AC-003: Synthetic market xx loads via config, passes dev gate, and serves canonical data."""
    markets_dir = _write_xx_profile(tmp_path)
    registry = MarketProfileLoader.load_all(markets_dir)
    profile = registry.get("xx")
    assert profile is not None
    assert profile.market_code == "xx"
    assert profile.enabled is True
    assert profile.go_live is False

    clock = _FixedClock(AS_OF)
    dev_gate = MarketGate(registry, app_env=AppEnv.DEV, clock=clock)
    assert [p.market_code for p in dev_gate.list_visible()] == ["xx"]
    assert dev_gate.require_visible("xx") == profile

    prod_gate = MarketGate(registry, app_env=AppEnv.PROD, clock=clock)
    assert prod_gate.list_visible() == ()
    with pytest.raises(MarketUnavailableError):
        prod_gate.require_visible("xx")

    adapter: MarketDataAdapter = _InMemoryXxAdapter()
    assert adapter.market_code == "xx"

    underlying = await adapter.resolve_underlying("xx", "SYNTH", AS_OF, CUTOFF)
    assert underlying.underlying_id == XX_UNDERLYING_ID

    latest = await adapter.get_latest_chain("SYNTH")
    assert len(latest) == 1
    assert isinstance(latest[0], ChainSnapshot)
    assert latest[0].market_code == "xx"

    history = await adapter.get_history(XX_UNDERLYING_ID, AS_OF, CUTOFF)
    assert len(history) == 1
    assert history[0].market_code == "xx"


def _strip_todo_legal(obj: object) -> object:
    if isinstance(obj, str):
        return obj.replace("TODO-legal", "Approved legal text")
    if isinstance(obj, dict):
        return {k: _strip_todo_legal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_todo_legal(v) for v in obj]
    return obj


def test_synthetic_market_xx_prod_go_live_is_exposed(tmp_path: Path) -> None:
    """AC-003: Approved go_live=true synthetic market xx is exposed by prod MarketGate."""
    shutil.copyfile(REAL_SCHEMA_PATH, tmp_path / "market-profile.schema.json")
    raw = yaml.safe_load((REAL_MARKETS_DIR / "us.yaml").read_text(encoding="utf-8"))
    raw["market_code"] = "xx"
    raw["name"] = "Synthetic Market XX"
    raw["enabled"] = True
    raw["go_live"] = True
    raw["effective_date"] = AS_OF.isoformat()
    raw["currency"] = "EUR"
    raw["timezone"] = "UTC"
    raw["trading_calendar"] = "XXXX"
    cleaned_cp = _strip_todo_legal(raw["compliance_profile"])
    assert isinstance(cleaned_cp, dict)
    cleaned_cp["jurisdiction"] = "XX"
    cleaned_cp["legal_review_status"] = "approved"
    raw["compliance_profile"] = cleaned_cp
    (tmp_path / "xx.yaml").write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    registry = MarketProfileLoader.load_all(tmp_path)
    prod_gate = MarketGate(registry, app_env=AppEnv.PROD, clock=_FixedClock(AS_OF))
    assert [p.market_code for p in prod_gate.list_visible()] == ["xx"]
    assert prod_gate.require_visible("xx").market_code == "xx"


async def test_synthetic_market_xx_stub_resolve_underlying_respects_cutoff() -> None:
    adapter = _InMemoryXxAdapter()
    before_known = datetime(2026, 6, 15, 20, 0, tzinfo=UTC)
    with pytest.raises(UnderlyingNotFoundError):
        await adapter.resolve_underlying("xx", "SYNTH", AS_OF, before_known)


async def test_synthetic_market_xx_wired_via_bootstrap_container(tmp_path: Path) -> None:
    """Contract #10 (AC-003): Register xx via bootstrap/container with zero core/app/api edits."""
    markets_dir = _write_xx_profile(tmp_path)
    settings = Settings(
        app_env=AppEnv.DEV,
        database_url="postgresql+asyncpg://user@127.0.0.1:5432/app",
        redis_url="redis://127.0.0.1:6379/0",
        markets_dir=markets_dir,
    )
    container = build_container(
        settings,
        clock=_FixedClock(AS_OF),
        market_adapters={"xx": _InMemoryXxAdapter()},
        span_exporter=InMemorySpanExporter(),
        set_global_otel=False,
    )
    try:
        assert "xx" in container.registry
        profile = container.registry.get("xx")
        assert profile is not None
        assert profile.market_code == "xx"

        assert [p.market_code for p in container.gate.list_visible()] == ["xx"]
        assert [p.market_code for p in await container.list_markets.execute()] == ["xx"]
        assert (await container.get_market.execute("xx")).market_code == "xx"

        adapter = container.market_adapters["xx"]
        latest = await adapter.get_latest_chain("SYNTH")
        assert len(latest) == 1
        snap = latest[0]
        assert isinstance(snap, ChainSnapshot)
        assert snap.market_code == "xx"
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.market_code = "yy"  # type: ignore[misc]

        history = await adapter.get_history(XX_UNDERLYING_ID, AS_OF, CUTOFF)
        assert len(history) == 1
        assert isinstance(history[0], ChainSnapshot)

        before_known = datetime(2026, 6, 15, 20, 0, tzinfo=UTC)
        assert await adapter.get_history(XX_UNDERLYING_ID, AS_OF, before_known) == ()
    finally:
        await container.shutdown()
