"""Unit tests for OpenAPI v1 contract and Pydantic API DTOs (T-020)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel, ValidationError

from options_copilot.api.schemas import (
    ErrorResponse,
    HealthStatus,
    MarketsResponse,
    MarketSummary,
    ReadinessChecks,
    ReadinessStatus,
)
from options_copilot.core.canonical.enums import DataDelayMode, RegulatoryMode

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENAPI_PATH = REPO_ROOT / "contracts" / "openapi-v1.yaml"


def _sample_market() -> MarketSummary:
    return MarketSummary(
        market_code="us",
        name="United States",
        profile_version="1.0.0",
        effective_date=date(2026, 1, 1),
        currency="USD",
        timezone="America/New_York",
        trading_calendar="XNYS",
        regulatory_mode=RegulatoryMode.EDUCATION_ONLY,
        data_delay_mode=DataDelayMode.DELAYED,
        allowed_features={"options_chain": True, "live_orders": False},
    )


def test_openapi_v1_yaml_valid_and_matches_design_paths() -> None:
    assert OPENAPI_PATH.is_file(), f"Missing {OPENAPI_PATH}"
    spec = yaml.safe_load(OPENAPI_PATH.read_text(encoding="utf-8"))
    assert spec["openapi"] == "3.1.0"
    assert spec["info"]["title"] == "Options Copilot API"
    assert spec["info"]["version"] == "1.0.0"

    paths = spec["paths"]
    assert set(paths.keys()) == {
        "/health/live",
        "/health/ready",
        "/api/v1/markets",
        "/api/v1/markets/{code}",
    }
    assert "get" in paths["/health/live"]
    assert "200" in paths["/health/live"]["get"]["responses"]
    assert set(paths["/health/ready"]["get"]["responses"].keys()) == {"200", "503"}
    assert "200" in paths["/api/v1/markets"]["get"]["responses"]
    assert set(paths["/api/v1/markets/{code}"]["get"]["responses"].keys()) == {
        "200",
        "404",
        "422",
    }

    markets_schema = paths["/api/v1/markets"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert markets_schema["required"] == ["markets"]
    assert markets_schema["additionalProperties"] is False

    schemas = spec["components"]["schemas"]
    assert set(schemas.keys()) == {
        "HealthStatus",
        "ReadinessStatus",
        "MarketSummary",
        "ErrorResponse",
    }
    for name in ("HealthStatus", "ReadinessStatus", "MarketSummary", "ErrorResponse"):
        assert schemas[name]["additionalProperties"] is False
    assert schemas["ReadinessStatus"]["properties"]["checks"]["additionalProperties"] is False


@pytest.mark.parametrize(
    "model_cls",
    [
        HealthStatus,
        ReadinessChecks,
        ReadinessStatus,
        MarketsResponse,
        MarketSummary,
        ErrorResponse,
    ],
)
def test_all_dtos_forbid_extra_and_are_frozen(model_cls: type[BaseModel]) -> None:
    assert model_cls.model_config.get("extra") == "forbid"
    assert model_cls.model_config.get("frozen") is True
    json_schema = model_cls.model_json_schema()
    assert json_schema.get("additionalProperties") is False


def test_dto_validation_required_fields_enums_and_immutability() -> None:
    health = HealthStatus(status="ok")
    assert health.model_dump() == {"status": "ok"}
    with pytest.raises(ValidationError):
        HealthStatus(status="bad")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        HealthStatus(status="ok", extra_field=1)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        health.status = "ok"  # type: ignore[misc]

    checks = ReadinessChecks(
        database=True,
        redis=True,
        market_profiles=True,
        partitions=True,
        live_markets=True,
    )
    ready = ReadinessStatus(status="ready", checks=checks)
    assert ready.status == "ready"
    with pytest.raises(ValidationError):
        ReadinessStatus(status="degraded", checks=checks)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ReadinessChecks(database=True)  # type: ignore[call-arg]

    market = _sample_market()
    envelope = MarketsResponse(markets=[market])
    assert len(envelope.markets) == 1
    assert envelope.markets[0].regulatory_mode is RegulatoryMode.EDUCATION_ONLY
    assert envelope.markets[0].data_delay_mode is DataDelayMode.DELAYED

    # Ensure internal fields are not exposed and are rejected if supplied.
    with pytest.raises(ValidationError):
        MarketSummary(**market.model_dump(), legal_review_status="approved")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        MarketSummary(**market.model_dump(), vendor_config={})  # type: ignore[call-arg]

    err = ErrorResponse(code="MARKET_NOT_FOUND", message="Market not found.")
    assert err.model_dump() == {"code": "MARKET_NOT_FOUND", "message": "Market not found."}
