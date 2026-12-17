"""Architecture boundary tests for M00a-platform-core (AC-001, AC-016)."""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
SRC_ROOT = BACKEND_DIR / "src" / "options_copilot"
BACKEND_CI_PATH = REPO_ROOT / ".github" / "workflows" / "backend-ci.yml"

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
    """AC-001: All 9 import-linter boundary contracts (1-8 incl. 7b) pass with exit code 0."""
    lint_imports_bin = Path(sys.executable).with_name("lint-imports")
    if not lint_imports_bin.exists():
        lint_imports_bin = Path(sys.executable).with_name("lint-imports.exe")
    cmd = [str(lint_imports_bin)] if lint_imports_bin.exists() else ["lint-imports"]
    result = subprocess.run(
        cmd,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"lint-imports failed:\n{result.stdout}\n{result.stderr}"
    assert "9 kept, 0 broken" in result.stdout, f"Expected 9 kept contracts:\n{result.stdout}"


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
