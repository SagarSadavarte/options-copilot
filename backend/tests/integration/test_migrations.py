"""Integration tests for Alembic migrations against real PostgreSQL 16 (REQ-010, REQ-018)."""

from __future__ import annotations

import asyncio
import re
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.postgres import PostgresContainer

from tests.integration.conftest import BACKEND_DIR, POSTGRES_IMAGE, run_alembic, to_asyncpg_url

MIGRATION_0001 = BACKEND_DIR / "migrations" / "versions" / "0001_schemas_and_roles.py"


@pytest.fixture(scope="module")
def migrations_db_url(
    postgres_admin_url: str,
    postgres_container: PostgresContainer,
) -> str:
    """Isolated scratch database so migration tests are independent of other modules' order."""
    db_name = f"scratch_mig_{uuid4().hex[:8]}"

    async def _create_db() -> None:
        engine = create_async_engine(postgres_admin_url, isolation_level="AUTOCOMMIT")
        try:
            async with engine.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
        finally:
            await engine.dispose()

    asyncio.run(_create_db())
    base = to_asyncpg_url(postgres_container.get_connection_url()).rsplit("/", 1)[0]
    return f"{base}/{db_name}"


def test_0001_migration_contains_zero_passwords() -> None:
    assert MIGRATION_0001.is_file(), f"Missing {MIGRATION_0001}"
    source = MIGRATION_0001.read_text(encoding="utf-8")
    assert re.search(r"\bPASSWORD\b", source, re.IGNORECASE) is None


def test_0001_schemas_and_roles_upgrade_and_idempotency(migrations_db_url: str) -> None:
    run_alembic(migrations_db_url, "upgrade", "0001")
    # Re-running upgrade to 0001 must be a safe no-op.
    run_alembic(migrations_db_url, "upgrade", "0001")

    async def _verify() -> None:
        engine = create_async_engine(migrations_db_url)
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


EXPECTED_SHARED_TABLES = frozenset(
    {
        "underlyings",
        "underlyings_lifecycle_history",
        "option_contracts",
        "option_contracts_lifecycle_history",
        "chain_snapshots",
        "corporate_actions",
        "corporate_events",
        "dividends",
        "risk_free_curves",
    }
)
EXPECTED_PIT_TABLES = frozenset(
    {
        "chain_snapshots",
        "corporate_actions",
        "corporate_events",
        "dividends",
        "risk_free_curves",
    }
)
EXPECTED_SYSTEM_TABLES = frozenset({"outbox_events", "processed_events", "audit_log"})
EXPECTED_INDEXES = frozenset(
    {
        "idx_chain_snapshots_mkt_und_date",
        "idx_chain_snapshots_contract_date_known",
        "idx_outbox_pending_poll",
        "idx_audit_log_feature_version",
    }
)


def test_0002_and_0003_tables_partitions_keys_indexes_and_ownership(
    migrations_db_url: str,
) -> None:
    """T-009: Upgrade to 0003 verifies all 9 shared + 3 system tables, ownership, and indexes."""
    run_alembic(migrations_db_url, "upgrade", "0003")
    # Re-running completed migration must be a safe no-op.
    run_alembic(migrations_db_url, "upgrade", "0003")

    async def _verify() -> None:
        engine = create_async_engine(migrations_db_url)
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(
                        text(
                            "SELECT n.nspname, c.relname, c.relkind::text, "
                            "pg_get_userbyid(c.relowner) AS owner "
                            "FROM pg_class c "
                            "JOIN pg_namespace n ON n.oid = c.relnamespace "
                            "WHERE n.nspname IN ('shared', 'system') "
                            "AND c.relkind IN ('r', 'p')"
                        )
                    )
                ).all()

                shared = {r.relname: (r.relkind, r.owner) for r in rows if r.nspname == "shared"}
                system = {r.relname: (r.relkind, r.owner) for r in rows if r.nspname == "system"}

                assert set(shared) == EXPECTED_SHARED_TABLES
                assert set(system) == EXPECTED_SYSTEM_TABLES

                # Every table created by 0002 and 0003 must be owned by app_schema_owner.
                for name, (_kind, owner) in {**shared, **system}.items():
                    assert owner == "app_schema_owner", f"{name} owned by {owner}"

                # Partitioned parents (relkind = 'p').
                assert shared["chain_snapshots"][0] == "p"
                assert system["audit_log"][0] == "p"

                # All 5 PIT tables have non-null TIMESTAMPTZ known_at_ts_utc.
                for pit in EXPECTED_PIT_TABLES:
                    col = (
                        await conn.execute(
                            text(
                                "SELECT data_type, is_nullable "
                                "FROM information_schema.columns "
                                "WHERE table_schema = 'shared' "
                                "AND table_name = :t AND column_name = 'known_at_ts_utc'"
                            ),
                            {"t": pit},
                        )
                    ).one()
                    assert col.data_type == "timestamp with time zone"
                    assert col.is_nullable == "NO"

                # Drift-free natural keys on corporate_events and dividends.
                ce_fp = await conn.scalar(
                    text(
                        "SELECT is_nullable FROM information_schema.columns "
                        "WHERE table_schema = 'shared' AND table_name = 'corporate_events' "
                        "AND column_name = 'fiscal_period'"
                    )
                )
                assert ce_fp == "NO"
                div_decl = await conn.scalar(
                    text(
                        "SELECT is_nullable FROM information_schema.columns "
                        "WHERE table_schema = 'shared' AND table_name = 'dividends' "
                        "AND column_name = 'declaration_id'"
                    )
                )
                assert div_decl == "NO"

                # Required indexes exist and are owned by app_schema_owner.
                idx_rows = (
                    await conn.execute(
                        text(
                            "SELECT c.relname, pg_get_userbyid(c.relowner) AS owner "
                            "FROM pg_class c "
                            "JOIN pg_namespace n ON n.oid = c.relnamespace "
                            "WHERE n.nspname IN ('shared', 'system') "
                            "AND c.relkind IN ('i', 'I')"
                        )
                    )
                ).all()
                idx_map = {r.relname: r.owner for r in idx_rows}
                assert EXPECTED_INDEXES.issubset(idx_map)
                for idx_name in EXPECTED_INDEXES:
                    assert idx_map[idx_name] == "app_schema_owner"

                # Verify partial index predicate on idx_outbox_pending_poll.
                idx_def = await conn.scalar(
                    text(
                        "SELECT indexdef FROM pg_indexes "
                        "WHERE schemaname = 'system' AND indexname = 'idx_outbox_pending_poll'"
                    )
                )
                assert idx_def is not None and "PENDING" in idx_def
        finally:
            await engine.dispose()

    asyncio.run(_verify())


def test_failed_migration_0003_rolls_back_atomically(
    postgres_admin_url: str,
    postgres_container: PostgresContainer,
) -> None:
    """T-009: A failure mid-migration in 0003 rolls back earlier tables in 0003."""
    from uuid import uuid4

    db_name = f"scratch_rb_{uuid4().hex[:8]}"

    async def _create_db() -> None:
        engine = create_async_engine(postgres_admin_url, isolation_level="AUTOCOMMIT")
        try:
            async with engine.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
        finally:
            await engine.dispose()

    asyncio.run(_create_db())
    scratch_url = to_asyncpg_url(postgres_container.get_connection_url()).rsplit("/", 1)[0]
    scratch_url = f"{scratch_url}/{db_name}"

    # Upgrade to 0002, then plant a conflicting system.audit_log table so 0003 fails after
    # creating system.outbox_events and system.processed_events.
    run_alembic(scratch_url, "upgrade", "0002")

    async def _plant_conflict() -> None:
        engine = create_async_engine(scratch_url)
        try:
            async with engine.begin() as conn:
                await conn.execute(text("CREATE TABLE system.audit_log (id INT)"))
        finally:
            await engine.dispose()

    asyncio.run(_plant_conflict())

    with pytest.raises(Exception):  # noqa: B017
        run_alembic(scratch_url, "upgrade", "0003")

    async def _verify_rolled_back() -> None:
        engine = create_async_engine(scratch_url)
        try:
            async with engine.connect() as conn:
                outbox = await conn.scalar(text("SELECT to_regclass('system.outbox_events')"))
                dedupe = await conn.scalar(text("SELECT to_regclass('system.processed_events')"))
                rev = await conn.scalar(text("SELECT version_num FROM public.alembic_version"))
                assert outbox is None, "system.outbox_events was not rolled back"
                assert dedupe is None, "system.processed_events was not rolled back"
                assert rev == "0002"
        finally:
            await engine.dispose()

    asyncio.run(_verify_rolled_back())


def test_0004_and_0005_triggers_functions_partitions_and_grants(
    migrations_db_url: str,
) -> None:
    """T-010: Upgrade head verifies triggers, SECURITY DEFINER functions, partitions, and grants."""
    run_alembic(migrations_db_url, "upgrade", "head")

    async def _verify() -> None:
        engine = create_async_engine(migrations_db_url)
        try:
            async with engine.connect() as conn:
                rev = await conn.scalar(text("SELECT version_num FROM public.alembic_version"))
                assert rev == "0005"

                # 1. pgcrypto must NOT be installed.
                has_pgcrypto = await conn.scalar(
                    text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto')")
                )
                assert has_pgcrypto is False

                # 2. Triggers exist on underlyings and option_contracts.
                triggers = set(
                    (
                        await conn.execute(
                            text(
                                "SELECT tgname FROM pg_trigger "
                                "WHERE NOT tgisinternal "
                                "AND tgname IN ("
                                "'underlyings_lifecycle_audit', 'option_contracts_lifecycle_audit'"
                                ")"
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert triggers == {
                    "underlyings_lifecycle_audit",
                    "option_contracts_lifecycle_audit",
                }

                # 3. SECURITY DEFINER functions owned by app_schema_owner with pg_catalog first.
                fn_rows = (
                    await conn.execute(
                        text(
                            "SELECT n.nspname || '.' || p.proname AS fqname, "
                            "p.prosecdef, pg_get_userbyid(p.proowner) AS owner, p.proconfig "
                            "FROM pg_proc p "
                            "JOIN pg_namespace n ON n.oid = p.pronamespace "
                            "WHERE (n.nspname = 'shared' AND p.proname IN ("
                            "'trg_underlyings_lifecycle', 'trg_option_contracts_lifecycle'"
                            ")) OR (n.nspname = 'system' "
                            "AND p.proname = 'ensure_monthly_partitions')"
                        )
                    )
                ).all()
                fn_map = {r.fqname: (r.prosecdef, r.owner, r.proconfig or []) for r in fn_rows}
                expected_fns = {
                    "shared.trg_underlyings_lifecycle",
                    "shared.trg_option_contracts_lifecycle",
                    "system.ensure_monthly_partitions",
                }
                assert set(fn_map) == expected_fns
                for fqname, (is_secdef, owner, cfg) in fn_map.items():
                    assert is_secdef is True, f"{fqname} is not SECURITY DEFINER"
                    assert owner == "app_schema_owner", f"{fqname} owned by {owner}"
                    sp = [c for c in cfg if c.startswith("search_path=")]
                    assert sp and sp[0].startswith("search_path=pg_catalog,"), (
                        f"{fqname} missing pg_catalog-first search_path: {cfg}"
                    )

                # 4. Initial partitions (current + 3 months ahead = 4) and ownership.
                for parent in ("shared.chain_snapshots", "system.audit_log"):
                    parts = (
                        await conn.execute(
                            text(
                                "SELECT c.relname, pg_get_userbyid(c.relowner) AS owner, "
                                "pg_get_expr(c.relpartbound, c.oid) AS bound "
                                "FROM pg_inherits i "
                                "JOIN pg_class c ON c.oid = i.inhrelid "
                                "WHERE i.inhparent = CAST(:parent AS regclass) "
                                "ORDER BY c.relname"
                            ),
                            {"parent": parent},
                        )
                    ).all()
                    assert len(parts) == 4, f"Expected 4 initial partitions for {parent}: {parts}"
                    for p in parts:
                        assert p.owner == "app_schema_owner"
                        assert "FOR VALUES FROM" in p.bound

                # 5. Re-calling ensure_monthly_partitions(CURRENT_DATE, 3) is idempotent.
                created_again = await conn.scalar(
                    text("SELECT system.ensure_monthly_partitions(CURRENT_DATE, 3)")
                )
                assert created_again == []

                # 6. No PUBLIC EXECUTE on ensure_monthly_partitions; only app_worker has EXECUTE.
                fn_sig = "system.ensure_monthly_partitions(date, integer)"
                assert (
                    await conn.scalar(
                        text("SELECT has_function_privilege('public', :fn, 'EXECUTE')"),
                        {"fn": fn_sig},
                    )
                    is False
                )
                assert (
                    await conn.scalar(
                        text("SELECT has_function_privilege('app_api', :fn, 'EXECUTE')"),
                        {"fn": fn_sig},
                    )
                    is False
                )
                assert (
                    await conn.scalar(
                        text("SELECT has_function_privilege('app_relay', :fn, 'EXECUTE')"),
                        {"fn": fn_sig},
                    )
                    is False
                )
                assert (
                    await conn.scalar(
                        text("SELECT has_function_privilege('app_worker', :fn, 'EXECUTE')"),
                        {"fn": fn_sig},
                    )
                    is True
                )
        finally:
            await engine.dispose()

    asyncio.run(_verify())
