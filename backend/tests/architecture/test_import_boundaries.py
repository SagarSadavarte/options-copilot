"""Architecture boundary tests for M00a-platform-core (AC-001, AC-002, AC-016)."""

from __future__ import annotations

import ast
import importlib
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
SRC_ROOT = BACKEND_DIR / "src" / "options_copilot"
BACKEND_CI_PATH = REPO_ROOT / ".github" / "workflows" / "backend-ci.yml"

FORBIDDEN_MARKET_LITERALS = frozenset({"us", "ca", "in"})
MARKET_AGNOSTIC_LAYERS = ("core", "engines", "compliance", "ai")

REQUIRED_PACKAGES = (
    "options_copilot",
    "options_copilot.bootstrap",
    "options_copilot.core",
    "options_copilot.core.canonical",
    "options_copilot.core.ports",
    "options_copilot.core.config",
    "options_copilot.core.pricing",
    "options_copilot.engines",
    "options_copilot.compliance",
    "options_copilot.ai",
    "options_copilot.adapters",
    "options_copilot.adapters.markets",
    "options_copilot.adapters.markets.us",
    "options_copilot.adapters.markets.ca",
    "options_copilot.adapters.markets.india",
    "options_copilot.adapters.persistence",
    "options_copilot.adapters.cache",
    "options_copilot.adapters.messaging",
    "options_copilot.adapters.observability",
    "options_copilot.application",
    "options_copilot.api",
)


def _run_lint_imports(*, no_cache: bool = False) -> subprocess.CompletedProcess[str]:
    lint_imports_bin = Path(sys.executable).with_name("lint-imports")
    if not lint_imports_bin.exists():
        lint_imports_bin = Path(sys.executable).with_name("lint-imports.exe")
    cmd = [str(lint_imports_bin)] if lint_imports_bin.exists() else ["lint-imports"]
    if no_cache:
        cmd.append("--no-cache")
    return subprocess.run(
        cmd,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=False,
    )


@contextmanager
def _temporary_source_file(relative_path: str, content: str) -> Iterator[Path]:
    target = SRC_ROOT / relative_path
    assert not target.exists(), f"Refusing to overwrite existing file: {target}"
    try:
        target.write_text(content, encoding="utf-8")
        yield target
    finally:
        if target.exists():
            target.unlink()


def _is_market_code_ref(node: ast.expr) -> bool:
    if isinstance(node, ast.Name) and node.id == "market_code":
        return True
    return isinstance(node, ast.Attribute) and node.attr == "market_code"


def _extract_forbidden_literals(node: ast.expr) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value] if node.value in FORBIDDEN_MARKET_LITERALS else []
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        found: list[str] = []
        for elt in node.elts:
            found.extend(_extract_forbidden_literals(elt))
        return found
    return []


def _extract_forbidden_pattern_literals(pattern: ast.pattern) -> list[str]:
    if isinstance(pattern, ast.MatchValue):
        return _extract_forbidden_literals(pattern.value)
    if isinstance(pattern, (ast.MatchOr, ast.MatchSequence)):
        found: list[str] = []
        for sub in pattern.patterns:
            found.extend(_extract_forbidden_pattern_literals(sub))
        return found
    if isinstance(pattern, ast.MatchAs) and pattern.pattern is not None:
        return _extract_forbidden_pattern_literals(pattern.pattern)
    return []


def find_market_code_literal_violations(root: Path = SRC_ROOT) -> list[str]:
    """Contract #9 AST check: forbid market_code literal branching/lookups in shared layers."""
    violations: list[str] = []
    for layer in MARKET_AGNOSTIC_LAYERS:
        layer_dir = root / layer
        if not layer_dir.is_dir():
            continue
        for py_file in sorted(layer_dir.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            rel = py_file.relative_to(root).as_posix()
            for node in ast.walk(tree):
                if isinstance(node, ast.Compare):
                    operands = [node.left, *node.comparators]
                    if not any(_is_market_code_ref(op) for op in operands):
                        continue
                    for op in operands:
                        for literal in _extract_forbidden_literals(op):
                            violations.append(
                                f"Contract #9 violation at {rel}:{node.lineno}: "
                                f'market_code compared against "{literal}"'
                            )
                elif isinstance(node, ast.Match) and _is_market_code_ref(node.subject):
                    for case in node.cases:
                        for literal in _extract_forbidden_pattern_literals(case.pattern):
                            violations.append(
                                f"Contract #9 violation at {rel}:{case.pattern.lineno}: "
                                f'match market_code case "{literal}"'
                            )
                elif isinstance(node, ast.Dict):
                    for key in node.keys:
                        if key is None:
                            continue
                        for literal in _extract_forbidden_literals(key):
                            violations.append(
                                f'Contract #9 violation at {rel}:{key.lineno}: dict key "{literal}"'
                            )
                elif (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get"
                ):
                    key_args: list[ast.expr] = []
                    if node.args:
                        key_args.append(node.args[0])
                    for kw in node.keywords:
                        if kw.arg == "key":
                            key_args.append(kw.value)
                    for arg in key_args:
                        for literal in _extract_forbidden_literals(arg):
                            violations.append(
                                f'Contract #9 violation at {rel}:{arg.lineno}: .get("{literal}")'
                            )
    return violations


def test_required_packages_exist_and_are_importable() -> None:
    """AC-001: Every M00a skeleton package exists and imports cleanly."""
    for pkg in REQUIRED_PACKAGES:
        rel_dir = Path(*pkg.split("."))
        init_file = BACKEND_DIR / "src" / rel_dir / "__init__.py"
        assert init_file.is_file(), f"Missing package file: {init_file}"
        importlib.import_module(pkg)


def test_india_adapter_package_avoids_python_keyword() -> None:
    """AC-001: India adapter lives under adapters/markets/india/, not 'in/'."""
    assert (SRC_ROOT / "adapters" / "markets" / "india" / "__init__.py").is_file()
    assert not (SRC_ROOT / "adapters" / "markets" / "in").exists()


def test_import_linter_contracts_pass() -> None:
    """AC-001: All 10 import-linter boundary contracts (1-8 incl. 1b, 7b) pass with exit code 0."""
    result = _run_lint_imports()
    assert result.returncode == 0, f"lint-imports failed:\n{result.stdout}\n{result.stderr}"
    assert "10 kept, 0 broken" in result.stdout, f"Expected 10 kept contracts:\n{result.stdout}"


@pytest.mark.parametrize(
    ("rel_path", "import_stmt", "expected_contract"),
    [
        (
            "core/_tmp_violation_c1.py",
            "import fastapi\n",
            "1. Core has no outward dependencies",
        ),
        (
            "core/canonical/_tmp_violation_c1b_yaml.py",
            "import yaml\n",
            "1b. Only core.config imports yaml or jsonschema",
        ),
        (
            "core/ports/_tmp_violation_c1b_js.py",
            "import jsonschema\n",
            "1b. Only core.config imports yaml or jsonschema",
        ),
        (
            "adapters/_tmp_violation_c7b.py",
            "import options_copilot.application\n",
            "7b. Adapters depend only on core",
        ),
        (
            "api/_tmp_violation_c8.py",
            "import options_copilot.adapters\n",
            "8. Only bootstrap imports adapters",
        ),
    ],
)
def test_import_linter_rejects_boundary_violations(
    rel_path: str,
    import_stmt: str,
    expected_contract: str,
) -> None:
    """AC-002: Temporary forbidden imports fail lint-imports and identify the violated contract."""
    with _temporary_source_file(rel_path, import_stmt):
        result = _run_lint_imports(no_cache=True)
    assert result.returncode != 0, f"Expected failure for {rel_path}, got:\n{result.stdout}"
    assert f"{expected_contract} BROKEN" in result.stdout, (
        f"Expected '{expected_contract} BROKEN' in:\n{result.stdout}"
    )


def test_contract_9_clean_skeleton_has_no_market_code_literals() -> None:
    """AC-001 / AC-002: Shared layers contain no hardcoded market_code comparisons."""
    assert find_market_code_literal_violations() == []


@pytest.mark.parametrize("layer", MARKET_AGNOSTIC_LAYERS)
@pytest.mark.parametrize("code", sorted(FORBIDDEN_MARKET_LITERALS))
@pytest.mark.parametrize(
    ("kind", "template"),
    [
        ("compare", 'def check(market_code: str) -> bool:\n    return market_code == "{code}"\n'),
        (
            "match_case",
            "def check(market_code: str) -> int:\n"
            "    match market_code:\n"
            '        case "{code}":\n'
            "            return 1\n"
            "        case _:\n"
            "            return 0\n",
        ),
        ("dict_key", 'TABLE = {{"{code}": 1}}\n'),
        (
            "dict_get",
            'def check(mapping: dict[str, int]) -> int | None:\n    return mapping.get("{code}")\n',
        ),
    ],
)
def test_contract_9_rejects_market_code_literals(
    layer: str, code: str, kind: str, template: str
) -> None:
    """AC-002: AST contract #9 flags market-code literals in compare, match, dict keys, and .get."""
    snippet = template.format(code=code)
    rel_path = f"{layer}/_tmp_violation_c9_{kind}_{code}.py"
    with _temporary_source_file(rel_path, snippet):
        violations = find_market_code_literal_violations()
    assert violations, f"Expected contract #9 violation for {rel_path}"
    assert any(rel_path in v.replace("\\", "/") and f'"{code}"' in v for v in violations)


def test_backend_ci_workflow_is_valid() -> None:
    """AC-016: Minimal GitHub Actions backend CI workflow runs required checks."""
    assert BACKEND_CI_PATH.is_file(), f"Missing {BACKEND_CI_PATH}"
    raw = BACKEND_CI_PATH.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    assert isinstance(data, dict)
    assert data.get("permissions") == {"contents": "read"}
    concurrency = data.get("concurrency")
    assert isinstance(concurrency, dict)
    assert concurrency.get("group") == "backend-ci-${{ github.ref }}"
    assert concurrency.get("cancel-in-progress") is True
    assert "jobs" in data
    assert data["jobs"]["backend-checks"].get("timeout-minutes") == 20
    for tool in ("lint-imports", "ruff", "mypy", "pytest"):
        assert tool in raw, f"Expected '{tool}' in {BACKEND_CI_PATH}"
