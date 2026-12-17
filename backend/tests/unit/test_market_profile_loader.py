"""Unit tests for MarketProfile model and startup loader (REQ-004, REQ-005, AC-004, AC-005)."""

from __future__ import annotations

import copy
import dataclasses
import shutil
from datetime import date
from pathlib import Path
from types import MappingProxyType

import pytest
import yaml

from options_copilot.core.canonical.enums import DataDelayMode, RegulatoryMode
from options_copilot.core.config.loader import MarketProfileLoader
from options_copilot.core.config.market_profile import MarketProfile, MarketProfileRegistry
from options_copilot.core.errors import MarketProfileValidationError

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MARKETS_DIR = REPO_ROOT / "agentkit" / "project" / "config" / "markets"
REAL_SCHEMA_PATH = REAL_MARKETS_DIR / "market-profile.schema.json"


def _copy_schema(tmp_path: Path) -> Path:
    dest = tmp_path / "market-profile.schema.json"
    shutil.copyfile(REAL_SCHEMA_PATH, dest)
    return dest


def _load_us_raw() -> dict[str, object]:
    data = yaml.safe_load((REAL_MARKETS_DIR / "us.yaml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _strip_todo_legal(obj: object) -> object:
    if isinstance(obj, str):
        return obj.replace("TODO-legal", "Approved legal text")
    if isinstance(obj, dict):
        return {k: _strip_todo_legal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_todo_legal(v) for v in obj]
    return obj


def _write_yaml(path: Path, data: object) -> None:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_loads_real_markets_directory_and_ignores_fixtures() -> None:
    """AC-004: Loads real us/ca/in YAMLs (ignoring fixtures/) into immutable typed profiles."""
    registry = MarketProfileLoader.load_all(REAL_MARKETS_DIR)
    assert isinstance(registry, MarketProfileRegistry)
    assert set(registry.codes()) == {"us", "ca", "in"}

    us = registry.get("us")
    assert isinstance(us, MarketProfile)
    assert us.market_code == "us"
    assert us.profile_version == "0.1.0"
    assert us.effective_date == date(2026, 12, 17)
    assert us.enabled is True
    assert us.go_live is False
    assert us.regulatory_mode is RegulatoryMode.EDUCATION_ONLY
    assert us.data_delay_policy.mode is DataDelayMode.DELAYED
    assert isinstance(us.compliance_profile.allowed_features, MappingProxyType)

    with pytest.raises(dataclasses.FrozenInstanceError):
        us.enabled = False  # type: ignore[misc]

    with pytest.raises(TypeError):
        us.compliance_profile.allowed_features["historical_similarity"] = False  # type: ignore[index]


def test_rejects_missing_required_schema_field(tmp_path: Path) -> None:
    """AC-005: Missing required field raises MarketProfileValidationError naming file and field."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    del raw["currency"]
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "currency" in exc_info.value.field or "currency" in str(exc_info.value)


def test_rejects_market_code_mismatch_with_filename(tmp_path: Path) -> None:
    """AC-005: bad.yaml with market_code 'other' fails startup."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    raw["market_code"] = "xx"
    _write_yaml(tmp_path / "bad.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "bad.yaml"
    assert exc_info.value.field == "market_code"


def test_rejects_invalid_regex_in_compliance_rules(tmp_path: Path) -> None:
    """AC-005: Uncompilable regex in compliance_profile.rules fails startup."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    cp = raw["compliance_profile"]
    assert isinstance(cp, dict)
    rules = cp["rules"]
    assert isinstance(rules, dict)
    rules["recommendation_patterns"] = ["[unclosed"]
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "recommendation_patterns" in exc_info.value.field


def test_rejects_invalid_regex_in_ticker_pattern(tmp_path: Path) -> None:
    """AC-005: Uncompilable regex in ticker_format.underlying_pattern fails startup."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    tf = raw["ticker_format"]
    assert isinstance(tf, dict)
    tf["underlying_pattern"] = "(?P<bad"
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "underlying_pattern" in exc_info.value.field


def test_rejects_go_live_when_disabled(tmp_path: Path) -> None:
    """AC-005: enabled=false and go_live=true fails startup."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    raw["enabled"] = False
    raw["go_live"] = True
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "go_live" in exc_info.value.field


def test_rejects_go_live_with_unapproved_legal_review_status(tmp_path: Path) -> None:
    """AC-005: go_live=true with legal_review_status='TODO-legal' fails startup."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    raw["enabled"] = True
    raw["go_live"] = True
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "legal_review_status" in exc_info.value.field


def test_rejects_go_live_with_todo_legal_inside_compliance_profile(tmp_path: Path) -> None:
    """AC-005: go_live=true with legal_review_status='approved' but TODO-legal in disclaimer."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    raw["enabled"] = True
    raw["go_live"] = True
    cp = copy.deepcopy(raw["compliance_profile"])
    assert isinstance(cp, dict)
    cleaned = _strip_todo_legal(cp)
    assert isinstance(cleaned, dict)
    cleaned["legal_review_status"] = "approved"
    cleaned["disclaimer_text"] = "Pending TODO-legal review"
    raw["compliance_profile"] = cleaned
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "compliance_profile.disclaimer_text" in exc_info.value.field


def test_accepts_go_live_when_enabled_approved_and_no_todo_legal(tmp_path: Path) -> None:
    """AC-005: Clean approved profile with enabled=true and go_live=true loads."""
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    raw["enabled"] = True
    raw["go_live"] = True
    cleaned = _strip_todo_legal(raw["compliance_profile"])
    assert isinstance(cleaned, dict)
    cleaned["legal_review_status"] = "approved"
    raw["compliance_profile"] = cleaned
    _write_yaml(tmp_path / "us.yaml", raw)

    registry = MarketProfileLoader.load_all(tmp_path)
    us = registry.get("us")
    assert us is not None
    assert us.enabled is True
    assert us.go_live is True
    assert us.compliance_profile.legal_review_status == "approved"


def test_rejects_fixed_multiplier_without_default_value(tmp_path: Path) -> None:
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    cm = raw["contract_multiplier"]
    assert isinstance(cm, dict)
    cm["mode"] = "fixed"
    cm["default_value"] = None
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert "contract_multiplier" in exc_info.value.field


def test_rejects_invalid_iana_timezone(tmp_path: Path) -> None:
    _copy_schema(tmp_path)
    raw = _load_us_raw()
    raw["timezone"] = "Mars/Olympus_Mons"
    _write_yaml(tmp_path / "us.yaml", raw)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert exc_info.value.field == "timezone"


@pytest.mark.parametrize(
    "exc",
    [ValueError("bad value"), KeyError("missing_key"), TypeError("wrong type")],
)
def test_build_profile_errors_are_wrapped_as_validation_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exc: Exception,
) -> None:
    from options_copilot.core.config import loader as loader_mod

    _copy_schema(tmp_path)
    _write_yaml(tmp_path / "us.yaml", _load_us_raw())

    def _boom(raw: object, *, file_name: str) -> object:
        raise exc

    monkeypatch.setattr(loader_mod, "_build_profile", _boom)

    with pytest.raises(MarketProfileValidationError) as exc_info:
        MarketProfileLoader.load_all(tmp_path)
    assert exc_info.value.file_name == "us.yaml"
    assert exc_info.value.field


def test_allowed_features_is_deep_frozen() -> None:
    from options_copilot.core.config.market_profile import (
        ComplianceProfileConfig,
        ComplianceRulesConfig,
    )

    source: dict[str, object] = {"flag": True, "nested": {"k": "v"}}
    cp = ComplianceProfileConfig(
        jurisdiction="XX",
        legal_review_status="TODO-legal",
        disclaimer_text="text",
        rules=ComplianceRulesConfig((), (), ()),
        required_labels=(),
        allowed_features=source,  # type: ignore[arg-type]
    )
    assert isinstance(cp.allowed_features, MappingProxyType)
    assert isinstance(cp.allowed_features["nested"], MappingProxyType)

    source["flag"] = False
    nested_src = source["nested"]
    assert isinstance(nested_src, dict)
    nested_src["k"] = "mutated"

    assert cp.allowed_features["flag"] is True
    nested_frozen = cp.allowed_features["nested"]
    assert isinstance(nested_frozen, MappingProxyType)
    assert nested_frozen["k"] == "v"
    with pytest.raises(TypeError):
        cp.allowed_features["flag"] = False  # type: ignore[index]
    with pytest.raises(TypeError):
        nested_frozen["k"] = "nope"  # type: ignore[index]
