"""Integration tests for Alembic migrations against real PostgreSQL 16 (REQ-010, REQ-018)."""

from __future__ import annotations

import asyncio
import re

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.postgres import PostgresContainer

from tests.integration.conftest import BACKEND_DIR, POSTGRES_IMAGE, run_alembic, to_asyncpg_url

MIGRATION_0001 = BACKEND_DIR / "migrations" / "versions" / "0001_schemas_and_roles.py"


def test_0001_migration_contains_zero_passwords() -> None:
    assert MIGRATION_0001.is_file(), f"Missing {MIGRATION_0001}"
    source = MIGRATION_0001.read_text(encoding="utf-8")
    assert re.search(r"\bPASSWORD\b", source, re.IGNORECASE) is None


def test_0001_schemas_and_roles_upgrade_and_idempotency(postgres_admin_url: str) -> None:
    run_alembic(postgres_admin_url, "upgrade", "0001")
    # Re-running upgrade to 0001 must be a safe no-op.
    run_alembic(postgres_admin_url, "upgrade", "0001")

    async def _verify() -> None:
        engine = create_async_engine(postgres_admin_url)
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(
                        text(
                            "SELECT n.nspname, pg_get_userbyid(n.nspowner) AS owner "
                            "FROM pg_namespace n WHERE n.nspname IN ('shared', 'system') "
                            "ORDER BY n.nspname"
                        )
                    )
                ).all()
                assert rows == [("shared", "app_schema_owner"), ("system", "app_schema_owner")]

                roles = {
                    r.rolname: (r.rolcanlogin, r.rolinherit, r.rolbypassrls)
                    for r in (
                        await conn.execute(
                            text(
                                "SELECT rolname, rolcanlogin, rolinherit, rolbypassrls "
                                "FROM pg_roles "
                                "WHERE rolname IN ("
                                "'app_schema_owner', 'app_api', 'app_worker', 'app_relay'"
                                ")"
                            )
                        )
                    ).all()
                }
                assert roles == {
                    "app_schema_owner": (False, False, False),
                    "app_api": (False, True, False),
                    "app_worker": (False, True, False),
                    "app_relay": (False, True, False),
                }

                for schema in ("public", "shared", "system"):
                    has_usage = await conn.scalar(
                        text("SELECT has_schema_privilege('public', :s, 'USAGE')"),
                        {"s": schema},
                    )
                    has_create = await conn.scalar(
                        text("SELECT has_schema_privilege('public', :s, 'CREATE')"),
                        {"s": schema},
                    )
                    assert has_usage is False, f"PUBLIC still has USAGE on {schema}"
                    assert has_create is False, f"PUBLIC still has CREATE on {schema}"
        finally:
            await engine.dispose()

    asyncio.run(_verify())


def test_env_fails_when_revision_ge_0001_and_schema_owner_missing() -> None:
    """T-008: env.py must raise RuntimeError if alembic_version >= 0001 and owner is absent."""
    # Fresh PostgresContainer so app_schema_owner (cluster-global role) truly does not exist.
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as clean_pg:
        clean_url = to_asyncpg_url(clean_pg.get_connection_url())

        async def _seed_clean() -> None:
            engine = create_async_engine(clean_url)
            try:
                async with engine.begin() as conn:
                    await conn.execute(
                        text(
                            "CREATE TABLE alembic_version "
                            "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
                        )
                    )
                    await conn.execute(
                        text("INSERT INTO alembic_version (version_num) VALUES ('0001')")
                    )
            finally:
                await engine.dispose()

        asyncio.run(_seed_clean())
        with pytest.raises(RuntimeError, match="app_schema_owner"):
            run_alembic(clean_url, "upgrade", "head")
