"""Validating startup loader for declarative market profile YAMLs (REQ-004, REQ-005)."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from jsonschema import Draft202012Validator

from options_copilot.core.canonical.enums import (
    DataDelayMode,
    DayCountConvention,
    ExerciseStyle,
    RegulatoryMode,
    SettlementTiming,
    SettlementType,
)
from options_copilot.core.config.market_profile import (
    ComplianceProfileConfig,
    ComplianceRulesConfig,
    ContractMultiplierConfig,
    DataDelayPolicyConfig,
    DataVendorConfig,
    DividendHandlingConfig,
    ExerciseStyleByClass,
    ExpiryScheduleConfig,
    MarketProfile,
    MarketProfileRegistry,
    RiskFreeRateSourceConfig,
    SettlementTimingByClass,
    SettlementTypeByClass,
    TickerFormatConfig,
)
from options_copilot.core.errors import MarketProfileValidationError

_RULE_CATEGORIES = (
    "recommendation_patterns",
    "certainty_claims",
    "target_and_timing_claims",
)
_TODO_LEGAL_MARKER = "TODO-legal"


def _find_todo_legal(obj: object, path: str = "compliance_profile") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, str):
        if _TODO_LEGAL_MARKER in obj:
            hits.append(path)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            hits.extend(_find_todo_legal(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(_find_todo_legal(item, f"{path}[{idx}]"))
    return hits


def _compile_regex(pattern: str, *, file_name: str, field: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise MarketProfileValidationError(
            file_name=file_name,
            field=field,
            reason=f"invalid regular expression: {exc.msg}",
        ) from exc


def _build_profile(raw: dict[str, Any], *, file_name: str) -> MarketProfile:
    tf = raw["ticker_format"]
    underlying_pattern = _compile_regex(
        tf["underlying_pattern"],
        file_name=file_name,
        field="ticker_format.underlying_pattern",
    )

    cp = raw["compliance_profile"]
    rules_raw = cp["rules"]
    compiled_rules: dict[str, tuple[re.Pattern[str], ...]] = {}
    for category in _RULE_CATEGORIES:
        compiled_rules[category] = tuple(
            _compile_regex(
                pat,
                file_name=file_name,
                field=f"compliance_profile.rules.{category}[{idx}]",
            )
            for idx, pat in enumerate(rules_raw[category])
        )

    es = raw["exercise_style"]
    st = raw["settlement_type"]
    stm = raw["settlement_timing"]
    cm = raw["contract_multiplier"]
    exp = raw["expiry_schedule"]
    rf = raw["risk_free_rate_source"]
    div = raw["dividend_handling"]
    dv = raw["data_vendor"]
    ddp = raw["data_delay_policy"]

    return MarketProfile(
        market_code=str(raw["market_code"]),
        name=str(raw["name"]),
        profile_version=str(raw["profile_version"]),
        effective_date=date.fromisoformat(str(raw["effective_date"])),
        enabled=bool(raw["enabled"]),
        go_live=bool(raw["go_live"]),
        regulatory_mode=RegulatoryMode(raw["regulatory_mode"]),
        exercise_style=ExerciseStyleByClass(
            equity=ExerciseStyle(es["equity"]),
            etf=ExerciseStyle(es["etf"]),
            index=ExerciseStyle(es["index"]),
        ),
        settlement_type=SettlementTypeByClass(
            equity=SettlementType(st["equity"]),
            etf=SettlementType(st["etf"]),
            index=SettlementType(st["index"]),
        ),
        settlement_timing=SettlementTimingByClass(
            equity=SettlementTiming(stm["equity"]),
            etf=SettlementTiming(stm["etf"]),
            index=SettlementTiming(stm["index"]),
        ),
        contract_multiplier=ContractMultiplierConfig(
            mode=str(cm["mode"]),
            default_value=cm.get("default_value"),
            source=str(cm["source"]),
        ),
        currency=str(raw["currency"]),
        timezone=str(raw["timezone"]),
        trading_calendar=str(raw["trading_calendar"]),
        expiry_schedule=ExpiryScheduleConfig(
            monthly=str(exp["monthly"]),
            holiday_rule=str(exp["holiday_rule"]),
            daily=exp.get("daily"),
            weekly=exp.get("weekly"),
        ),
        risk_free_rate_source=RiskFreeRateSourceConfig(
            name=str(rf["name"]),
            day_count_convention=DayCountConvention(rf["day_count_convention"]),
            tenors=tuple(str(t) for t in rf.get("tenors", ())),
        ),
        dividend_handling=DividendHandlingConfig(
            equity=str(div["equity"]),
            etf=str(div["etf"]),
            index=str(div["index"]),
        ),
        data_vendor=DataVendorConfig(
            primary=str(dv["primary"]),
            status=str(dv["status"]),
            historical_backfill=dv.get("historical_backfill"),
            corporate_events=dv.get("corporate_events"),
        ),
        data_delay_policy=DataDelayPolicyConfig(
            mode=DataDelayMode(ddp["mode"]),
            min_delay_minutes=int(ddp["min_delay_minutes"]),
            min_lag_days=int(ddp["min_lag_days"]),
            applies_when_regulatory_mode=tuple(
                RegulatoryMode(m) for m in ddp.get("applies_when_regulatory_mode", ())
            ),
        ),
        compliance_profile=ComplianceProfileConfig(
            jurisdiction=str(cp["jurisdiction"]),
            legal_review_status=str(cp["legal_review_status"]),
            disclaimer_text=str(cp["disclaimer_text"]),
            rules=ComplianceRulesConfig(
                recommendation_patterns=compiled_rules["recommendation_patterns"],
                certainty_claims=compiled_rules["certainty_claims"],
                target_and_timing_claims=compiled_rules["target_and_timing_claims"],
            ),
            required_labels=tuple(str(lbl) for lbl in cp["required_labels"]),
            allowed_features={str(k): bool(v) for k, v in cp["allowed_features"].items()},
        ),
        ticker_format=TickerFormatConfig(
            underlying_pattern=underlying_pattern,
            option_contract_standard=str(tf["option_contract_standard"]),
            examples=tuple(str(ex) for ex in tf["examples"]),
        ),
    )


class MarketProfileLoader:
    """Loads and validates all top-level *.yaml files in a markets config directory."""

    @staticmethod
    def load_all(
        markets_dir: Path,
        schema_path: Path | None = None,
    ) -> MarketProfileRegistry:
        resolved_schema = (
            schema_path if schema_path is not None else markets_dir / "market-profile.schema.json"
        )
        if not resolved_schema.is_file():
            raise MarketProfileValidationError(
                file_name=resolved_schema.name,
                field="$schema",
                reason="market profile JSON schema file does not exist",
            )
        if not markets_dir.is_dir():
            raise MarketProfileValidationError(
                file_name=str(markets_dir.name),
                field="$dir",
                reason="markets configuration directory does not exist",
            )

        schema = json.loads(resolved_schema.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)

        profiles: dict[str, MarketProfile] = {}
        # Non-recursive glob excludes subdirectories such as fixtures/.
        for yaml_path in sorted(markets_dir.glob("*.yaml")):
            profile = MarketProfileLoader._load_one(yaml_path, validator)
            profiles[profile.market_code] = profile

        return MarketProfileRegistry(profiles)

    @staticmethod
    def _load_one(yaml_path: Path, validator: Draft202012Validator) -> MarketProfile:
        file_name = yaml_path.name
        try:
            raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise MarketProfileValidationError(
                file_name=file_name,
                field="$yaml",
                reason="failed to parse YAML",
            ) from exc

        if not isinstance(raw, dict):
            raise MarketProfileValidationError(
                file_name=file_name,
                field="$root",
                reason="market profile must be a YAML mapping",
            )

        errors = sorted(validator.iter_errors(raw), key=lambda e: list(e.absolute_path))
        if errors:
            first = errors[0]
            field_path = ".".join(str(p) for p in first.absolute_path) or "$root"
            raise MarketProfileValidationError(
                file_name=file_name,
                field=field_path,
                reason=first.message,
            )

        market_code = str(raw["market_code"])
        if market_code != yaml_path.stem:
            raise MarketProfileValidationError(
                file_name=file_name,
                field="market_code",
                reason=f"market_code '{market_code}' must match filename stem '{yaml_path.stem}'",
            )

        cm = raw["contract_multiplier"]
        if cm["mode"] == "fixed" and cm.get("default_value") is None:
            raise MarketProfileValidationError(
                file_name=file_name,
                field="contract_multiplier.default_value",
                reason="default_value is required when contract_multiplier.mode is 'fixed'",
            )

        tz_name = str(raw["timezone"])
        try:
            ZoneInfo(tz_name)
        except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
            raise MarketProfileValidationError(
                file_name=file_name,
                field="timezone",
                reason=f"invalid IANA timezone '{tz_name}'",
            ) from exc

        enabled = bool(raw["enabled"])
        go_live = bool(raw["go_live"])
        if go_live:
            if not enabled:
                raise MarketProfileValidationError(
                    file_name=file_name,
                    field="go_live",
                    reason="go_live cannot be true when enabled is false",
                )
            cp = raw["compliance_profile"]
            if cp["legal_review_status"] != "approved":
                raise MarketProfileValidationError(
                    file_name=file_name,
                    field="compliance_profile.legal_review_status",
                    reason="go_live requires compliance_profile.legal_review_status == 'approved'",
                )
            todo_hits = _find_todo_legal(cp)
            if todo_hits:
                raise MarketProfileValidationError(
                    file_name=file_name,
                    field=todo_hits[0],
                    reason=f"go_live cannot be true while '{_TODO_LEGAL_MARKER}' markers remain",
                )

        try:
            return _build_profile(raw, file_name=file_name)
        except MarketProfileValidationError:
            raise
        except (ValueError, KeyError, TypeError) as exc:
            field_name = str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else "$root"
            raise MarketProfileValidationError(
                file_name=file_name,
                field=field_name,
                reason=str(exc),
            ) from exc
