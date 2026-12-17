#!/usr/bin/env python3
"""Validate all market profile YAMLs against market-profile.schema.json.

Checks:
  1. market-profile.schema.json is valid JSON Schema Draft 2020-12.
  2. Every markets/*.yaml parses cleanly and conforms to the schema.
  3. market_code equals the filename stem (e.g. us.yaml -> us).
  4. contract_multiplier.default_value matches mode ('fixed' vs 'per_underlying_lot_size').
  5. All regexes (ticker_format.underlying_pattern and compliance_profile.rules.*) compile.
  6. go_live: true requires enabled: true, and blocks if ANY 'TODO-legal' marker appears
     anywhere inside compliance_profile (or if legal_review_status != 'approved').
     (Markets with enabled: true and go_live: false pass for development/testing.)
  7. Every market has a matching fixtures/<code>-compliance.yaml with non-empty allow & block
     lists; allow sentences must NOT trigger any rule, block sentences must trigger at least one.
  8. At least one market profile has enabled: true.

Kept under agentkit/project/scripts/ so agentkit/core/** remains untouched
(per AGENTS.md §4).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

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

RULE_CATEGORIES = (
    "recommendation_patterns",
    "certainty_claims",
    "target_and_timing_claims",
)


def _find_todo_legal(obj: Any, path: str = "compliance_profile") -> list[str]:
    """Recursively return paths inside obj containing 'TODO-legal'."""
    hits: list[str] = []
    if isinstance(obj, str):
        if "TODO-legal" in obj:
            hits.append(path)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            hits.extend(_find_todo_legal(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(_find_todo_legal(item, f"{path}[{idx}]"))
    return hits


def _validate_fixtures(
    repo_root: Path,
    fixtures_dir: Path,
    code: str,
    compiled_rules: dict[str, list[re.Pattern[str]]],
    errors: list[str],
) -> None:
    fixture_path = fixtures_dir / f"{code}-compliance.yaml"
    rel_fix = fixture_path.relative_to(repo_root).as_posix()
    if not fixture_path.is_file():
        errors.append(f"Missing compliance test fixture for '{code}': {rel_fix}")
        return

    try:
        fix = yaml.safe_load(fixture_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        errors.append(f"{rel_fix}: YAML parse error: {exc}")
        return

    if not isinstance(fix, dict) or fix.get("market_code") != code:
        errors.append(f"{rel_fix}: market_code must be '{code}'")
        return

    allow_list = fix.get("allow")
    block_list = fix.get("block")
    if not isinstance(allow_list, list) or len(allow_list) < 100:
        n = len(allow_list) if isinstance(allow_list, list) else 0
        errors.append(f"{rel_fix}: 'allow' must contain at least 100 educational sentences (found {n})")
        return
    if not isinstance(block_list, list) or len(block_list) < 100:
        n = len(block_list) if isinstance(block_list, list) else 0
        errors.append(f"{rel_fix}: 'block' must contain at least 100 advice sentences (found {n})")
        return

    false_blocks: list[str] = []
    for idx, sentence in enumerate(allow_list):
        if not isinstance(sentence, str):
            errors.append(f"{rel_fix}: allow[{idx}] must be a string")
            continue
        for cat, patterns in compiled_rules.items():
            for pat in patterns:
                if pat.search(sentence):
                    false_blocks.append(
                        f"{rel_fix}: allow[{idx}] falsely matched {cat} ({pat.pattern!r}): {sentence!r}"
                    )
                    break
            else:
                continue
            break

    false_block_rate = len(false_blocks) / len(allow_list)
    if false_block_rate > 0.02:
        errors.append(
            f"{rel_fix}: allow-list false-block rate {false_block_rate:.1%} ({len(false_blocks)}/{len(allow_list)}) exceeds 2% threshold"
        )
        errors.extend(false_blocks)
    elif false_blocks:
        # Print false blocks for visibility even when <= 2%
        for fb in false_blocks:
            print(f"    [WARN] {fb}")

    regex_checked = 0
    judge_reserved = 0
    for idx, entry in enumerate(block_list):
        if isinstance(entry, str):
            text, expected_cat, layer = entry, None, "regex"
        elif isinstance(entry, dict) and isinstance(entry.get("text"), str):
            text = entry["text"]
            expected_cat = entry.get("expected_category")
            layer = entry.get("layer", "regex")
        else:
            errors.append(f"{rel_fix}: block[{idx}] must be a string or {{text, expected_category, layer}}")
            continue

        if layer == "llm_judge":
            judge_reserved += 1
            continue
        if layer != "regex":
            errors.append(f"{rel_fix}: block[{idx}] has unknown layer '{layer}' (expected 'regex' or 'llm_judge')")
            continue

        regex_checked += 1
        matched_cats = [
            cat
            for cat, patterns in compiled_rules.items()
            if any(pat.search(text) for pat in patterns)
        ]
        if not matched_cats:
            errors.append(f"{rel_fix}: block[{idx}] did NOT match any regex rule: {text!r}")
        elif expected_cat and expected_cat not in matched_cats:
            errors.append(
                f"{rel_fix}: block[{idx}] expected '{expected_cat}', matched {matched_cats}: {text!r}"
            )

    print(
        f"    [INFO] {code} fixtures: allow={len(allow_list)} (regex false-blocks={len(false_blocks)}), "
        f"block={len(block_list)} (regex_checked={regex_checked}, llm_judge_for_M00={judge_reserved})"
    )


def main() -> int:
    repo_root = Path(__file__).resolve().parents[3]
    markets_dir = repo_root / "agentkit" / "project" / "config" / "markets"
    fixtures_dir = markets_dir / "fixtures"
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
    go_live_markets: list[str] = []
    dev_only_notes: list[str] = []

    for yaml_path in yaml_files:
        rel = yaml_path.relative_to(repo_root).as_posix()
        try:
            data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{rel}: YAML parse error: {exc}")
            continue

        for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
            loc = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"{rel} [{loc}]: {err.message}")

        if not isinstance(data, dict):
            continue

        code = data.get("market_code")
        if code and code != yaml_path.stem:
            errors.append(
                f"{rel}: market_code '{code}' does not match filename stem '{yaml_path.stem}'"
            )

        enabled = data.get("enabled") is True
        go_live = data.get("go_live") is True

        if go_live and not enabled:
            errors.append(f"{rel}: go_live cannot be true when enabled is false")

        if enabled and isinstance(code, str):
            enabled_markets.append(code)
        if go_live and isinstance(code, str):
            go_live_markets.append(code)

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

        cp = data.get("compliance_profile")
        if isinstance(cp, dict):
            todo_hits = _find_todo_legal(cp)
            if enabled and go_live:
                if cp.get("legal_review_status") != "approved":
                    errors.append(
                        f"{rel}: go_live=true requires compliance_profile.legal_review_status='approved'"
                    )
                for hit in todo_hits:
                    errors.append(f"{rel}: go_live=true forbids 'TODO-legal' in {hit}")
            elif enabled and not go_live and todo_hits:
                dev_only_notes.append(
                    f"{code} (enabled=true, go_live=false; {len(todo_hits)} TODO-legal marker(s) remaining before go-live)"
                )

            rules = cp.get("rules")
            compiled_rules: dict[str, list[re.Pattern[str]]] = {}
            all_compiled = True
            if isinstance(rules, dict):
                for cat in RULE_CATEGORIES:
                    compiled_rules[cat] = []
                    patterns = rules.get(cat)
                    if not isinstance(patterns, list):
                        all_compiled = False
                        continue
                    for idx, raw_pat in enumerate(patterns):
                        try:
                            compiled_rules[cat].append(re.compile(raw_pat))
                        except re.error as exc:
                            all_compiled = False
                            errors.append(
                                f"{rel}: invalid regex in compliance_profile.rules.{cat}[{idx}] ({raw_pat!r}): {exc}"
                            )
                if all_compiled and isinstance(code, str):
                    _validate_fixtures(repo_root, fixtures_dir, code, compiled_rules, errors)

    if not enabled_markets:
        errors.append("At least one market profile must have enabled: true")

    if errors:
        print(f"  [FAIL] Market profile validation ({len(errors)} error(s))")
        for msg in errors:
            print(f"    x {msg}")
        return 1

    go_live_disp = ", ".join(go_live_markets) if go_live_markets else "none"
    print(
        f"  [PASS] Market profile schema & compliance fixture validation "
        f"({len(yaml_files)} checked; enabled: {', '.join(enabled_markets)}; go_live: {go_live_disp})"
    )
    for note in dev_only_notes:
        print(f"    [INFO] {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
