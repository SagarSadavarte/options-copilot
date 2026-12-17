#!/usr/bin/env python3
"""Validate all market profile YAMLs against market-profile.schema.json.

Kept under agentkit/project/scripts/ so agentkit/core/** remains untouched
(per AGENTS.md §4).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    import yaml
    from jsonschema import Draft202012Validator
except ImportError as exc:  # pragma: no cover
    print(
        f"[FAIL] Missing dependency for market validation: {exc}. "
        "Install with: pip install pyyaml jsonschema",
        file=sys.stderr,
    )
    sys.exit(2)


def main() -> int:
    repo_root = Path(__file__).resolve().parents[3]
    markets_dir = repo_root / "agentkit" / "project" / "config" / "markets"
    schema_path = markets_dir / "market-profile.schema.json"

    if not schema_path.is_file():
        print(f"[FAIL] Missing schema file: {schema_path}", file=sys.stderr)
        return 1

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    yaml_files = sorted(markets_dir.glob("*.yaml"))
    if not yaml_files:
        print(f"[FAIL] No market YAML files found in {markets_dir}", file=sys.stderr)
        return 1

    errors: list[str] = []
    enabled_markets: list[str] = []

    for yaml_path in yaml_files:
        rel = yaml_path.relative_to(repo_root).as_posix()
        try:
            data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{rel}: YAML parse error: {exc}")
            continue

        schema_errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        for err in schema_errors:
            loc = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"{rel} [{loc}]: {err.message}")

        if isinstance(data, dict):
            code = data.get("market_code")
            if code and code != yaml_path.stem:
                errors.append(
                    f"{rel}: market_code '{code}' does not match filename stem '{yaml_path.stem}'"
                )

            if data.get("enabled") is True and isinstance(code, str):
                enabled_markets.append(code)

            cm = data.get("contract_multiplier")
            if isinstance(cm, dict):
                mode = cm.get("mode")
                default_val = cm.get("default_value")
                if mode == "fixed" and not (isinstance(default_val, int) and default_val >= 1):
                    errors.append(f"{rel}: contract_multiplier.default_value must be >= 1 when mode='fixed'")
                if mode == "per_underlying_lot_size" and default_val is not None:
                    errors.append(
                        f"{rel}: contract_multiplier.default_value must be null when mode='per_underlying_lot_size'"
                    )

            tf = data.get("ticker_format")
            if isinstance(tf, dict) and isinstance(tf.get("underlying_pattern"), str):
                try:
                    re.compile(tf["underlying_pattern"])
                except re.error as exc:
                    errors.append(f"{rel}: invalid ticker_format.underlying_pattern regex: {exc}")

    if not enabled_markets:
        errors.append("At least one market profile must have enabled: true")

    if errors:
        print(f"  [FAIL] Market profile validation ({len(errors)} error(s))")
        for msg in errors:
            print(f"    x {msg}")
        return 1

    print(
        f"  [PASS] Market profile schema validation "
        f"({len(yaml_files)} checked; enabled: {', '.join(enabled_markets)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
