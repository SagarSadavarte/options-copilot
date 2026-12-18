"""Integration tests for direct member LOGIN INHERIT role grants & ownership (REQ-018, AC-012)."""

from __future__ import annotations

import asyncio
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import MemberLogins, run_alembic

SHARED_TABLES = (
    "underlyings",
    "underlyings_lifecycle_history",
    "option_contracts",
    "option_contracts_lifecycle_history",
    "chain_snapshots",
    "corporate_actions",
    "corporate_events",
    "dividends",
    "risk_free_curves",
)
SYSTEM_TABLES = ("outbox_events", "processed_events", "audit_log")


def _sqlstate(exc: ProgrammingError) -> str | None:
    orig = exc.orig
    if orig is None:
        return None
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(state) if state is not None else None


async def _exec_as(url: str, sql: str, params: dict[str, object] | None = None) -> object:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            result = await conn.execute(text(sql), params or {})
            return result.fetchall() if result.returns_rows else None
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def migrated_member_logins(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins]:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    return postgres_admin_url, logins


def test_runtime_connections_identify_as_direct_member_logins_without_set_role(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    _, logins = migrated_member_logins

    async def _verify() -> None:
        for url, expected in (
            (logins.api_url, "svc_api_login"),
            (logins.worker_url, "svc_worker_login"),
            (logins.relay_url, "svc_relay_login"),
        ):
            rows = await _exec_as(url, "SELECT session_user::text, current_user::text")
            assert rows == [(expected, expected)]

    asyncio.run(_verify())


def test_all_group_and_member_roles_cannot_bypass_rls(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    admin_url, _ = migrated_member_logins

    async def _verify() -> None:
        rows = await _exec_as(
            admin_url,
            "SELECT rolname, rolbypassrls FROM pg_roles "
            "WHERE rolname IN ("
            "'app_schema_owner', 'app_api', 'app_worker', 'app_relay', "
            "'svc_api_login', 'svc_worker_login', 'svc_relay_login'"
            ") ORDER BY rolname",
        )
        assert isinstance(rows, list)
        assert len(rows) == 7
        for row in rows:
            assert row.rolbypassrls is False, f"{row.rolname} has BYPASSRLS"

    asyncio.run(_verify())


def test_app_relay_denied_shared_schema_access(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    _, logins = migrated_member_logins

    async def _verify() -> None:
        for tbl in SHARED_TABLES:
            with pytest.raises(ProgrammingError) as exc_info:
                await _exec_as(logins.relay_url, f"SELECT 1 FROM shared.{tbl} LIMIT 1")
            assert _sqlstate(exc_info.value) == "42501"

    asyncio.run(_verify())


def test_app_api_is_read_only_on_shared_tables(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    _, logins = migrated_member_logins

    async def _verify() -> None:
        for tbl in SHARED_TABLES:
            # SELECT must succeed.
            await _exec_as(logins.api_url, f"SELECT 1 FROM shared.{tbl} LIMIT 1")

            # UPDATE and DELETE must raise 42501.
            with pytest.raises(ProgrammingError) as upd_exc:
                await _exec_as(logins.api_url, f"DELETE FROM shared.{tbl} WHERE FALSE")
            assert _sqlstate(upd_exc.value) == "42501"

            # Privilege check for INSERT and UPDATE on shared tables.
            has_ins = await _exec_as(
                logins.api_url,
                "SELECT has_table_privilege(current_user, :t, 'INSERT')",
                {"t": f"shared.{tbl}"},
            )
            has_upd = await _exec_as(
                logins.api_url,
                "SELECT has_table_privilege(current_user, :t, 'UPDATE')",
                {"t": f"shared.{tbl}"},
            )
            assert has_ins == [(False,)], f"app_api has INSERT on shared.{tbl}"
            assert has_upd == [(False,)], f"app_api has UPDATE on shared.{tbl}"

        # Also attempt a concrete INSERT into shared.risk_free_curves.
        with pytest.raises(ProgrammingError) as ins_exc:
            await _exec_as(
                logins.api_url,
                "INSERT INTO shared.risk_free_curves "
                "(curve_point_id, market_code, as_of_date, tenor, rate, source, "
                "day_count_convention, known_at_ts_utc) "
                "VALUES (:id, 'xx', '2026-01-15', '1M', 0.04, 'src', 'ACT/365F', now())",
                {"id": uuid4()},
            )
        assert _sqlstate(ins_exc.value) == "42501"

    asyncio.run(_verify())


def test_app_worker_has_only_approved_write_permissions(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    _, logins = migrated_member_logins

    async def _verify() -> None:
        # Can SELECT on all shared tables.
        for tbl in SHARED_TABLES:
            await _exec_as(logins.worker_url, f"SELECT 1 FROM shared.{tbl} LIMIT 1")
            with pytest.raises(ProgrammingError) as del_exc:
                await _exec_as(logins.worker_url, f"DELETE FROM shared.{tbl} WHERE FALSE")
            assert _sqlstate(del_exc.value) == "42501"

        # Denied table-wide UPDATE on all 5 PIT tables and 2 history tables.
        for tbl in (
            "chain_snapshots",
            "corporate_actions",
            "corporate_events",
            "dividends",
            "risk_free_curves",
            "underlyings_lifecycle_history",
            "option_contracts_lifecycle_history",
        ):
            has_upd = await _exec_as(
                logins.worker_url,
                "SELECT has_table_privilege(current_user, :t, 'UPDATE')",
                {"t": f"shared.{tbl}"},
            )
            assert has_upd == [(False,)], f"app_worker has UPDATE on shared.{tbl}"

    asyncio.run(_verify())


def test_all_shared_and_system_objects_owned_by_app_schema_owner(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    admin_url, _ = migrated_member_logins

    async def _verify() -> None:
        # Tables, partitioned tables, partitions, and sequences.
        rel_rows = await _exec_as(
            admin_url,
            "SELECT n.nspname || '.' || c.relname AS fqname, "
            "c.relkind::text, pg_get_userbyid(c.relowner) AS owner "
            "FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname IN ('shared', 'system') "
            "AND c.relkind IN ('r', 'p', 'S')",
        )
        assert isinstance(rel_rows, list) and len(rel_rows) >= 20
        for row in rel_rows:
            assert row.owner == "app_schema_owner", f"{row.fqname} owned by {row.owner}"

        # Functions in shared and system.
        fn_rows = await _exec_as(
            admin_url,
            "SELECT n.nspname || '.' || p.proname AS fqname, "
            "pg_get_userbyid(p.proowner) AS owner "
            "FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname IN ('shared', 'system')",
        )
        assert isinstance(fn_rows, list) and len(fn_rows) == 4
        for row in fn_rows:
            assert row.owner == "app_schema_owner", f"{row.fqname} owned by {row.owner}"

    asyncio.run(_verify())


def test_public_has_no_unintended_privileges(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    admin_url, _ = migrated_member_logins

    async def _verify() -> None:
        for schema in ("public", "shared", "system"):
            for priv in ("USAGE", "CREATE"):
                res = await _exec_as(
                    admin_url,
                    "SELECT has_schema_privilege('public', :s, :p)",
                    {"s": schema, "p": priv},
                )
                assert res == [(False,)], f"PUBLIC has {priv} on schema {schema}"

        for schema, tables in (("shared", SHARED_TABLES), ("system", SYSTEM_TABLES)):
            for tbl in tables:
                for priv in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                    res = await _exec_as(
                        admin_url,
                        "SELECT has_table_privilege('public', :t, :p)",
                        {"t": f"{schema}.{tbl}", "p": priv},
                    )
                    assert res == [(False,)], f"PUBLIC has {priv} on {schema}.{tbl}"

    asyncio.run(_verify())


def test_default_privileges_apply_to_future_tables_created_by_schema_owner(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    admin_url, logins = migrated_member_logins
    suffix = uuid4().hex[:8]
    shared_dummy = f"shared._tmp_defpriv_{suffix}"
    system_dummy = f"system._tmp_defpriv_{suffix}"

    async def _verify() -> None:
        engine = create_async_engine(admin_url)
        try:
            async with engine.begin() as conn:
                await conn.execute(text("SET LOCAL ROLE app_schema_owner"))
                await conn.execute(text(f"CREATE TABLE {shared_dummy} (id INT PRIMARY KEY)"))
                await conn.execute(text(f"CREATE TABLE {system_dummy} (id INT PRIMARY KEY)"))

            # shared dummy: PUBLIC denied; app_api SELECT-only; app_worker SELECT+INSERT.
            assert await _exec_as(
                admin_url,
                "SELECT has_table_privilege('public', :t, 'SELECT')",
                {"t": shared_dummy},
            ) == [(False,)]
            await _exec_as(logins.api_url, f"SELECT * FROM {shared_dummy}")
            with pytest.raises(ProgrammingError) as api_ins:
                await _exec_as(logins.api_url, f"INSERT INTO {shared_dummy} VALUES (1)")
            assert _sqlstate(api_ins.value) == "42501"

            # After 0006 (F7): app_worker has SELECT by default on shared, NOT INSERT.
            with pytest.raises(ProgrammingError) as wrk_ins:
                await _exec_as(logins.worker_url, f"INSERT INTO {shared_dummy} VALUES (1)")
            assert _sqlstate(wrk_ins.value) == "42501"
            await _exec_as(logins.worker_url, f"SELECT id FROM {shared_dummy}")
            with pytest.raises(ProgrammingError) as wrk_upd:
                await _exec_as(logins.worker_url, f"UPDATE {shared_dummy} SET id = 2")
            assert _sqlstate(wrk_upd.value) == "42501"

            # system dummy: default-deny for PUBLIC, app_api, app_worker, and app_relay.
            for url in (logins.api_url, logins.worker_url, logins.relay_url):
                with pytest.raises(ProgrammingError) as sys_sel:
                    await _exec_as(url, f"SELECT * FROM {system_dummy}")
                assert _sqlstate(sys_sel.value) == "42501"
                with pytest.raises(ProgrammingError) as sys_ins:
                    await _exec_as(url, f"INSERT INTO {system_dummy} VALUES (1)")
                assert _sqlstate(sys_ins.value) == "42501"
        finally:
            async with engine.begin() as conn:
                await conn.execute(text(f"DROP TABLE IF EXISTS {shared_dummy}"))
                await conn.execute(text(f"DROP TABLE IF EXISTS {system_dummy}"))
            await engine.dispose()

    asyncio.run(_verify())


def test_only_app_worker_can_execute_ensure_monthly_partitions(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    _, logins = migrated_member_logins

    async def _verify() -> None:
        # svc_worker_login succeeds (idempotent call for CURRENT_DATE).
        await _exec_as(
            logins.worker_url,
            "SELECT system.ensure_monthly_partitions(:d, 0)",
            {"d": date(2026, 12, 17)},
        )

        # svc_api_login and svc_relay_login are denied with 42501.
        for url in (logins.api_url, logins.relay_url):
            with pytest.raises(ProgrammingError) as exc_info:
                await _exec_as(
                    url,
                    "SELECT system.ensure_monthly_partitions(:d, 0)",
                    {"d": date(2026, 12, 17)},
                )
            assert _sqlstate(exc_info.value) == "42501"

    asyncio.run(_verify())


def test_relay_outbox_update_restricted_to_delivery_and_lease_columns(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    """AC-022 (F6): svc_relay_login can UPDATE only delivery/lease columns; others raise 42501."""
    _, logins = migrated_member_logins
    allowed_cols = (
        "status",
        "attempts",
        "next_attempt_at_utc",
        "published_at_utc",
        "last_error",
        "lease_token",
        "locked_by",
        "locked_until_utc",
    )
    immutable_updates = (
        ("event_id", "gen_random_uuid()"),
        ("tenant_id", "NULL"),
        ("aggregate_type", "'Tampered'"),
        ("aggregate_id", "'tampered-id'"),
        ("event_type", "'TamperedEvent'"),
        ("event_version", "99"),
        ("payload", "'{}'::jsonb"),
        ("headers", "'{}'::jsonb"),
        ("occurred_at_utc", "now()"),
    )

    async def _verify() -> None:
        has_tbl_upd = await _exec_as(
            logins.relay_url,
            "SELECT has_table_privilege(current_user, 'system.outbox_events', 'UPDATE')",
        )
        assert has_tbl_upd == [(False,)]

        for col in allowed_cols:
            has_col = await _exec_as(
                logins.relay_url,
                "SELECT has_column_privilege(current_user, 'system.outbox_events', :c, 'UPDATE')",
                {"c": col},
            )
            assert has_col == [(True,)], f"app_relay missing UPDATE on {col}"

        for col, expr in immutable_updates:
            has_col = await _exec_as(
                logins.relay_url,
                "SELECT has_column_privilege(current_user, 'system.outbox_events', :c, 'UPDATE')",
                {"c": col},
            )
            assert has_col == [(False,)], f"app_relay unexpectedly has UPDATE on {col}"
            with pytest.raises(ProgrammingError) as exc_info:
                await _exec_as(
                    logins.relay_url,
                    f"UPDATE system.outbox_events SET {col} = {expr} WHERE FALSE",
                )
            assert _sqlstate(exc_info.value) == "42501", f"Expected 42501 updating {col}"

        with pytest.raises(ProgrammingError) as del_exc:
            await _exec_as(logins.relay_url, "DELETE FROM system.outbox_events WHERE FALSE")
        assert _sqlstate(del_exc.value) == "42501"
        has_ins = await _exec_as(
            logins.relay_url,
            "SELECT has_table_privilege(current_user, 'system.outbox_events', 'INSERT')",
        )
        assert has_ins == [(False,)]

    asyncio.run(_verify())


def test_worker_explicit_inserts_and_function_execute_hardening(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    """AC-023/AC-025 (F7/F9): Existing shared INSERT grants retained; PUBLIC revoked on all fns."""
    admin_url, logins = migrated_member_logins

    async def _verify() -> None:
        for tbl in (
            "chain_snapshots",
            "corporate_actions",
            "corporate_events",
            "dividends",
            "risk_free_curves",
            "underlyings",
            "option_contracts",
        ):
            assert await _exec_as(
                logins.worker_url,
                "SELECT has_table_privilege(current_user, :t, 'INSERT')",
                {"t": f"shared.{tbl}"},
            ) == [(True,)], f"app_worker lost INSERT on shared.{tbl}"

        for hist in ("underlyings_lifecycle_history", "option_contracts_lifecycle_history"):
            assert await _exec_as(
                logins.worker_url,
                "SELECT has_table_privilege(current_user, :t, 'INSERT')",
                {"t": f"shared.{hist}"},
            ) == [(False,)], f"app_worker has INSERT on shared.{hist}"

        for fn in (
            "shared.trg_underlyings_lifecycle()",
            "shared.trg_option_contracts_lifecycle()",
            "system.ensure_monthly_partitions(date, integer)",
            "system.ensure_partition_range(date, date)",
        ):
            assert await _exec_as(
                admin_url,
                "SELECT has_function_privilege('public', :fn, 'EXECUTE')",
                {"fn": fn},
            ) == [(False,)], f"PUBLIC still has EXECUTE on {fn}"

        assert await _exec_as(
            logins.worker_url,
            "SELECT has_function_privilege(current_user, "
            "'system.ensure_partition_range(date, date)', 'EXECUTE')",
        ) == [(True,)]
        for url in (logins.api_url, logins.relay_url):
            with pytest.raises(ProgrammingError) as exc_info:
                await _exec_as(
                    url,
                    "SELECT system.ensure_partition_range(:s, :e)",
                    {"s": date(2026, 12, 1), "e": date(2026, 12, 31)},
                )
            assert _sqlstate(exc_info.value) == "42501"

    asyncio.run(_verify())


def test_relay_state_transition_guards_reject_stale_lease_and_non_processing(
    migrated_member_logins: tuple[str, MemberLogins],
) -> None:
    """AC-022 (F6): mark_published/mark_retry/mark_dead_letter return False on stale lease."""
    from datetime import UTC, datetime, timedelta

    from options_copilot.adapters.persistence.engine import (
        create_async_db_engine,
        create_session_factory,
    )
    from options_copilot.adapters.persistence.outbox_repo import PostgresOutboxRepository
    from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
    from options_copilot.core.canonical.enums import OutboxStatus
    from options_copilot.core.canonical.models import OutboxEvent

    _, logins = migrated_member_logins
    now = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    ev = OutboxEvent(
        event_id=uuid4(),
        tenant_id=None,
        aggregate_type="Underlying",
        aggregate_id="guard-1",
        event_type="GuardEvent",
        event_version=1,
        payload={"ok": True},
        headers={},
        occurred_at_utc=now,
        status=OutboxStatus.PENDING,
        attempts=0,
        next_attempt_at_utc=now,
        published_at_utc=None,
        last_error=None,
    )
    wrong_token = uuid4()

    async def _verify() -> None:
        w_eng = create_async_db_engine(logins.worker_url)
        r_eng = create_async_db_engine(logins.relay_url)
        try:
            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(w_eng)) as uow:
                await PostgresOutboxRepository(uow.session).add(ev)
                await uow.commit()

            async with AsyncSqlAlchemyUnitOfWork(create_session_factory(r_eng)) as uow:
                repo = PostgresOutboxRepository(uow.session)
                assert await repo.mark_published(ev.event_id, now, lease_token=wrong_token) is False
                assert (
                    await repo.mark_retry(
                        ev.event_id,
                        1,
                        now + timedelta(seconds=2),
                        "err",
                        lease_token=wrong_token,
                    )
                    is False
                )
                assert (
                    await repo.mark_dead_letter(ev.event_id, 5, "err", lease_token=wrong_token)
                    is False
                )

                claimed = await repo.claim_pending(
                    now, 10, worker_id="w-guard", lease_duration=timedelta(seconds=30)
                )
                assert any(c.event.event_id == ev.event_id for c in claimed)
                assert await repo.mark_published(ev.event_id, now, lease_token=wrong_token) is False
                assert (
                    await repo.mark_retry(
                        ev.event_id,
                        1,
                        now + timedelta(seconds=2),
                        "err",
                        lease_token=wrong_token,
                    )
                    is False
                )
                assert (
                    await repo.mark_dead_letter(ev.event_id, 5, "err", lease_token=wrong_token)
                    is False
                )
        finally:
            await w_eng.dispose()
            await r_eng.dispose()

    asyncio.run(_verify())
