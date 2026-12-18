"""Integration tests for PIT immutability, unique keys & lifecycle triggers (REQ-012, AC-009)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import MemberLogins, run_alembic

AS_OF = date(2026, 6, 15)
T0 = datetime(2026, 6, 15, 20, 0, tzinfo=UTC)
T1 = datetime(2026, 6, 15, 21, 0, tzinfo=UTC)
T2 = datetime(2026, 6, 16, 12, 0, tzinfo=UTC)
T_EARLIER = datetime(2026, 6, 15, 19, 0, tzinfo=UTC)

PIT_TABLES = (
    "chain_snapshots",
    "corporate_actions",
    "corporate_events",
    "dividends",
    "risk_free_curves",
)


def _sqlstate(exc: DBAPIError) -> str | None:
    orig = exc.orig
    if orig is None:
        return None
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(state) if state is not None else None


async def _exec(url: str, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            res = await conn.execute(text(sql), params or {})
            return list(res.fetchall()) if res.returns_rows else []
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def pit_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins, UUID, str]:
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)

    underlying_id = uuid4()
    contract_id = f"PIT   260717C00100{uuid4().hex[:3].upper()}"

    async def _seed() -> None:
        await _exec(
            logins.worker_url,
            "SELECT system.ensure_monthly_partitions(:d, 0)",
            {"d": AS_OF},
        )
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.underlyings "
            "(underlying_id, market_code, ticker, instrument_class, currency, status, "
            "effective_start_date, known_at_ts_utc) "
            "VALUES (:uid, 'xx', :ticker, 'equity', 'USD', 'active', :d, :ts)",
            {"uid": underlying_id, "ticker": f"P{uuid4().hex[:4].upper()}", "d": AS_OF, "ts": T0},
        )
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.option_contracts "
            "(contract_id, underlying_id, market_code, option_type, strike, expiry_date, "
            "exercise_style, settlement_type, settlement_timing, multiplier, status, "
            "is_standard, known_at_ts_utc) "
            "VALUES (:cid, :uid, 'xx', 'call', 100.0000, :exp, 'american', 'physical', "
            "'PM', 100.0000, 'active', TRUE, :ts)",
            {"cid": contract_id, "uid": underlying_id, "exp": date(2026, 7, 17), "ts": T0},
        )

    asyncio.run(_seed())
    return postgres_admin_url, logins, underlying_id, contract_id


def _pit_insert_spec(
    table: str,
    *,
    uid: UUID,
    cid: str,
    row_id: UUID,
    known_at: datetime,
    key_tag: str,
) -> tuple[str, dict[str, Any]]:
    if table == "chain_snapshots":
        return (
            "INSERT INTO shared.chain_snapshots "
            "(snapshot_id, contract_id, underlying_id, market_code, as_of_date, "
            "as_of_ts_utc, known_at_ts_utc, underlying_price, iv_status, data_source, "
            "delay_minutes, market_data_hash) "
            "VALUES (:id, :cid, :uid, 'xx', :d, :asof_ts, :ts, 100.0, 'VALID', 'fix', 0, 'h')",
            {"id": row_id, "cid": cid, "uid": uid, "d": AS_OF, "asof_ts": T1, "ts": known_at},
        )
    if table == "corporate_actions":
        return (
            "INSERT INTO shared.corporate_actions "
            "(action_id, underlying_id, market_code, corporate_action_key, action_type, "
            "effective_date, known_at_ts_utc) "
            "VALUES (:id, :uid, 'xx', :ckey, 'split', :d, :ts)",
            {
                "id": row_id,
                "uid": uid,
                "ckey": f"canonical:split:{key_tag}",
                "d": AS_OF,
                "ts": known_at,
            },
        )
    if table == "corporate_events":
        return (
            "INSERT INTO shared.corporate_events "
            "(event_id, underlying_id, market_code, event_type, fiscal_period, "
            "event_date, status, known_at_ts_utc) "
            "VALUES (:id, :uid, 'xx', 'earnings', :tag, :d, 'scheduled', :ts)",
            {"id": row_id, "uid": uid, "tag": f"2026Q2_{key_tag}", "d": AS_OF, "ts": known_at},
        )
    if table == "dividends":
        return (
            "INSERT INTO shared.dividends "
            "(dividend_id, underlying_id, market_code, declaration_id, ex_date, "
            "dividend_type, status, amount, currency, known_at_ts_utc) "
            "VALUES (:id, :uid, 'xx', :tag, :d, 'regular', 'declared', :amt, 'USD', :ts)",
            {
                "id": row_id,
                "uid": uid,
                "tag": f"decl_{key_tag}",
                "d": AS_OF,
                "amt": Decimal("0.25"),
                "ts": known_at,
            },
        )
    if table == "risk_free_curves":
        return (
            "INSERT INTO shared.risk_free_curves "
            "(curve_point_id, market_code, as_of_date, tenor, rate, source, "
            "day_count_convention, known_at_ts_utc) "
            "VALUES (:id, 'xx', :d, :tag, 0.045, 'src', 'ACT/365F', :ts)",
            {"id": row_id, "d": AS_OF, "tag": f"3M_{key_tag}", "ts": known_at},
        )
    raise AssertionError(f"Unexpected PIT table: {table}")


@pytest.mark.parametrize("table", PIT_TABLES)
def test_pit_table_append_only_and_unique_revision_key(
    pit_env: tuple[str, MemberLogins, UUID, str],
    table: str,
) -> None:
    """AC-009: Worker INSERT succeeds; duplicate raises 23505; UPDATE/DELETE & API writes 42501."""
    _, logins, uid, cid = pit_env
    tag = uuid4().hex[:6]

    async def _verify() -> None:
        sql1, params1 = _pit_insert_spec(
            table, uid=uid, cid=cid, row_id=uuid4(), known_at=T1, key_tag=tag
        )
        # 1. Worker INSERT rev1 succeeds.
        await _exec(logins.worker_url, sql1, params1)

        # 2. Duplicate (natural_key, known_at_ts_utc) with new PK fails with 23505.
        sql_dup, params_dup = _pit_insert_spec(
            table, uid=uid, cid=cid, row_id=uuid4(), known_at=T1, key_tag=tag
        )
        with pytest.raises(IntegrityError) as dup_exc:
            await _exec(logins.worker_url, sql_dup, params_dup)
        assert _sqlstate(dup_exc.value) == "23505"

        # 3. Newer revision (T2 > T1) succeeds (append-only).
        sql2, params2 = _pit_insert_spec(
            table, uid=uid, cid=cid, row_id=uuid4(), known_at=T2, key_tag=tag
        )
        await _exec(logins.worker_url, sql2, params2)

        # 4. Worker UPDATE and DELETE denied (42501).
        with pytest.raises(ProgrammingError) as w_upd:
            await _exec(
                logins.worker_url,
                f"UPDATE shared.{table} SET market_code = 'yy' WHERE FALSE",
            )
        assert _sqlstate(w_upd.value) == "42501"
        with pytest.raises(ProgrammingError) as w_del:
            await _exec(logins.worker_url, f"DELETE FROM shared.{table} WHERE FALSE")
        assert _sqlstate(w_del.value) == "42501"

        # 5. API INSERT, UPDATE, and DELETE denied (42501).
        sql_api, params_api = _pit_insert_spec(
            table, uid=uid, cid=cid, row_id=uuid4(), known_at=T0, key_tag=f"api_{tag}"
        )
        with pytest.raises(ProgrammingError) as a_ins:
            await _exec(logins.api_url, sql_api, params_api)
        assert _sqlstate(a_ins.value) == "42501"
        with pytest.raises(ProgrammingError) as a_upd:
            await _exec(
                logins.api_url,
                f"UPDATE shared.{table} SET market_code = 'yy' WHERE FALSE",
            )
        assert _sqlstate(a_upd.value) == "42501"
        with pytest.raises(ProgrammingError) as a_del:
            await _exec(logins.api_url, f"DELETE FROM shared.{table} WHERE FALSE")
        assert _sqlstate(a_del.value) == "42501"

    asyncio.run(_verify())


def test_underlyings_lifecycle_update_rules_and_history_trigger(
    pit_env: tuple[str, MemberLogins, UUID, str],
) -> None:
    """AC-009: Allowed lifecycle update writes history; immutable cols & bad known_at rejected."""
    _, logins, _, _ = pit_env
    uid = uuid4()

    async def _verify() -> None:
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.underlyings "
            "(underlying_id, market_code, ticker, instrument_class, currency, status, "
            "effective_start_date, known_at_ts_utc) "
            "VALUES (:uid, 'xx', :t, 'equity', 'USD', 'active', :d, :ts)",
            {"uid": uid, "t": f"LC{uuid4().hex[:3].upper()}", "d": AS_OF, "ts": T1},
        )

        # Immutable columns denied (42501).
        for col, val in (("ticker", "NEW"), ("market_code", "yy")):
            with pytest.raises(ProgrammingError) as exc_info:
                await _exec(
                    logins.worker_url,
                    f"UPDATE shared.underlyings SET {col} = :v, known_at_ts_utc = :ts "
                    "WHERE underlying_id = :uid",
                    {"v": val, "ts": T2, "uid": uid},
                )
            assert _sqlstate(exc_info.value) == "42501"

        # Non-increasing known_at_ts_utc (== OLD, < OLD, omitted) rejected with 23514.
        for bad_ts in (T1, T_EARLIER):
            with pytest.raises(IntegrityError) as exc_info:
                await _exec(
                    logins.worker_url,
                    "UPDATE shared.underlyings SET status = 'delisted', known_at_ts_utc = :ts "
                    "WHERE underlying_id = :uid",
                    {"ts": bad_ts, "uid": uid},
                )
            assert _sqlstate(exc_info.value) == "23514"

        with pytest.raises(IntegrityError) as omit_exc:
            await _exec(
                logins.worker_url,
                "UPDATE shared.underlyings SET status = 'delisted' WHERE underlying_id = :uid",
                {"uid": uid},
            )
        assert _sqlstate(omit_exc.value) == "23514"

        # NULL known_at_ts_utc rejected (23514 from trigger or 23502 from NOT NULL).
        with pytest.raises(IntegrityError) as null_exc:
            await _exec(
                logins.worker_url,
                "UPDATE shared.underlyings SET status = 'delisted', known_at_ts_utc = NULL "
                "WHERE underlying_id = :uid",
                {"uid": uid},
            )
        assert _sqlstate(null_exc.value) in {"23514", "23502"}

        # Valid lifecycle update succeeds and appends history row.
        end_d = date(2026, 6, 30)
        await _exec(
            logins.worker_url,
            "UPDATE shared.underlyings "
            "SET status = 'delisted', effective_end_date = :end_d, known_at_ts_utc = :ts "
            "WHERE underlying_id = :uid",
            {"end_d": end_d, "ts": T2, "uid": uid},
        )
        hist = await _exec(
            logins.worker_url,
            "SELECT old_status, new_status, old_effective_end, new_effective_end, "
            "old_known_at_ts_utc, new_known_at_ts_utc "
            "FROM shared.underlyings_lifecycle_history WHERE underlying_id = :uid",
            {"uid": uid},
        )
        assert len(hist) == 1
        assert hist[0] == ("active", "delisted", None, end_d, T1, T2)

    asyncio.run(_verify())


def test_option_contracts_lifecycle_update_rules_and_history_trigger(
    pit_env: tuple[str, MemberLogins, UUID, str],
) -> None:
    """AC-009: Allowed contract lifecycle update writes history; immutable cols rejected."""
    _, logins, uid, _ = pit_env
    cid = f"LCC   260717P00090{uuid4().hex[:3].upper()}"

    async def _verify() -> None:
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.option_contracts "
            "(contract_id, underlying_id, market_code, option_type, strike, expiry_date, "
            "exercise_style, settlement_type, settlement_timing, multiplier, status, "
            "is_standard, known_at_ts_utc) "
            "VALUES (:cid, :uid, 'xx', 'put', 90.0000, :exp, 'american', 'physical', "
            "'PM', 100.0000, 'active', TRUE, :ts)",
            {"cid": cid, "uid": uid, "exp": date(2026, 7, 17), "ts": T1},
        )

        # Immutable columns denied (42501).
        for col, val in (("strike", Decimal("95.0")), ("expiry_date", date(2026, 8, 21))):
            with pytest.raises(ProgrammingError) as exc_info:
                await _exec(
                    logins.worker_url,
                    f"UPDATE shared.option_contracts SET {col} = :v, known_at_ts_utc = :ts "
                    "WHERE contract_id = :cid",
                    {"v": val, "ts": T2, "cid": cid},
                )
            assert _sqlstate(exc_info.value) == "42501"

        # Non-increasing known_at_ts_utc rejected (23514).
        with pytest.raises(IntegrityError) as exc_info:
            await _exec(
                logins.worker_url,
                "UPDATE shared.option_contracts "
                "SET status = 'adjusted', is_standard = FALSE, known_at_ts_utc = :ts "
                "WHERE contract_id = :cid",
                {"ts": T1, "cid": cid},
            )
        assert _sqlstate(exc_info.value) == "23514"

        # NULL known_at_ts_utc rejected.
        with pytest.raises(IntegrityError) as null_exc:
            await _exec(
                logins.worker_url,
                "UPDATE shared.option_contracts "
                "SET status = 'adjusted', known_at_ts_utc = NULL WHERE contract_id = :cid",
                {"cid": cid},
            )
        assert _sqlstate(null_exc.value) in {"23514", "23502"}

        # Valid lifecycle update succeeds and writes history row.
        await _exec(
            logins.worker_url,
            "UPDATE shared.option_contracts "
            "SET status = 'adjusted', is_standard = FALSE, known_at_ts_utc = :ts "
            "WHERE contract_id = :cid",
            {"ts": T2, "cid": cid},
        )
        hist = await _exec(
            logins.worker_url,
            "SELECT old_status, new_status, old_is_standard, new_is_standard, "
            "old_known_at_ts_utc, new_known_at_ts_utc "
            "FROM shared.option_contracts_lifecycle_history WHERE contract_id = :cid",
            {"cid": cid},
        )
        assert len(hist) == 1
        assert hist[0] == ("active", "adjusted", True, False, T1, T2)

    asyncio.run(_verify())


@pytest.mark.parametrize("role_key", ["worker", "api"])
@pytest.mark.parametrize(
    "hist_table",
    ["underlyings_lifecycle_history", "option_contracts_lifecycle_history"],
)
def test_direct_modifications_to_lifecycle_history_are_denied(
    pit_env: tuple[str, MemberLogins, UUID, str],
    role_key: str,
    hist_table: str,
) -> None:
    """AC-009: Neither app_worker nor app_api can INSERT/UPDATE/DELETE lifecycle history."""
    _, logins, uid, cid = pit_env
    url = logins.worker_url if role_key == "worker" else logins.api_url

    async def _verify() -> None:
        if hist_table == "underlyings_lifecycle_history":
            ins_sql = (
                "INSERT INTO shared.underlyings_lifecycle_history "
                "(history_id, underlying_id, old_status, new_status, "
                "old_known_at_ts_utc, new_known_at_ts_utc) "
                "VALUES (:hid, :uid, 'active', 'delisted', :t1, :t2)"
            )
            ins_params: dict[str, Any] = {"hid": uuid4(), "uid": uid, "t1": T1, "t2": T2}
        else:
            ins_sql = (
                "INSERT INTO shared.option_contracts_lifecycle_history "
                "(history_id, contract_id, old_status, new_status, "
                "old_is_standard, new_is_standard, old_known_at_ts_utc, new_known_at_ts_utc) "
                "VALUES (:hid, :cid, 'active', 'adjusted', TRUE, FALSE, :t1, :t2)"
            )
            ins_params = {"hid": uuid4(), "cid": cid, "t1": T1, "t2": T2}

        with pytest.raises(ProgrammingError) as ins_exc:
            await _exec(url, ins_sql, ins_params)
        assert _sqlstate(ins_exc.value) == "42501"

        with pytest.raises(ProgrammingError) as upd_exc:
            await _exec(url, f"UPDATE shared.{hist_table} SET new_status = 'x' WHERE FALSE")
        assert _sqlstate(upd_exc.value) == "42501"

        with pytest.raises(ProgrammingError) as del_exc:
            await _exec(url, f"DELETE FROM shared.{hist_table} WHERE FALSE")
        assert _sqlstate(del_exc.value) == "42501"

    asyncio.run(_verify())


def test_lifecycle_pit_reconstruction_underlyings_and_contracts(
    pit_env: tuple[str, MemberLogins, UUID, str],
) -> None:
    """AC-020: Full PIT lifecycle reconstruction across revisions without look-ahead leakage."""
    from datetime import timedelta, timezone

    from options_copilot.adapters.persistence.engine import (
        create_async_db_engine,
        create_session_factory,
    )
    from options_copilot.adapters.persistence.market_data_repo import PostgresMarketDataRepository
    from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
    from options_copilot.core.canonical.enums import ContractStatus, UnderlyingStatus

    _, logins, _, _ = pit_env
    pred_id = uuid4()
    u_id = uuid4()
    u_never_updated = uuid4()
    c_id = f"US:PIT:2026-06-19:C:100.0000:{uuid4().hex[:6]}"

    t_init = datetime(2026, 1, 10, 14, 0, tzinfo=UTC)
    t_upd1 = datetime(2026, 2, 10, 14, 0, tzinfo=UTC)
    t_upd2 = datetime(2026, 3, 10, 14, 0, tzinfo=UTC)

    async def _run() -> None:
        # Seed predecessor + underlying with 2 lifecycle updates + never-updated underlying.
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.underlyings "
            "(underlying_id, market_code, ticker, instrument_class, currency, status, "
            "effective_start_date, known_at_ts_utc) "
            "VALUES (:id, 'xx', :tk, 'equity', 'USD', 'active', '2020-01-01', :ts)",
            {"id": pred_id, "tk": f"P{pred_id.hex[:4]}", "ts": t_init},
        )
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.underlyings "
            "(underlying_id, market_code, ticker, instrument_class, currency, status, "
            "effective_start_date, known_at_ts_utc) "
            "VALUES (:id, 'xx', :tk, 'equity', 'USD', 'active', '2025-01-01', :ts)",
            {"id": u_id, "tk": f"U{u_id.hex[:4]}", "ts": t_init},
        )
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.underlyings "
            "(underlying_id, market_code, ticker, instrument_class, currency, status, "
            "effective_start_date, known_at_ts_utc) "
            "VALUES (:id, 'xx', :tk, 'equity', 'USD', 'active', '2025-01-01', :ts)",
            {"id": u_never_updated, "tk": f"N{u_never_updated.hex[:4]}", "ts": t_upd1},
        )
        # Update 1: active -> renamed (sets predecessor_id)
        await _exec(
            logins.worker_url,
            "UPDATE shared.underlyings "
            "SET status = 'renamed', predecessor_id = :pred, known_at_ts_utc = :ts "
            "WHERE underlying_id = :id",
            {"id": u_id, "pred": pred_id, "ts": t_upd1},
        )
        # Update 2: renamed -> delisted (sets effective_end_date)
        await _exec(
            logins.worker_url,
            "UPDATE shared.underlyings "
            "SET status = 'delisted', effective_end_date = '2026-03-09', known_at_ts_utc = :ts "
            "WHERE underlying_id = :id",
            {"id": u_id, "ts": t_upd2},
        )

        # Seed option contract: active/standard -> adjusted/non-standard -> expired/non-standard.
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.option_contracts "
            "(contract_id, underlying_id, market_code, option_type, strike, expiry_date, "
            "exercise_style, settlement_type, settlement_timing, multiplier, status, "
            "is_standard, known_at_ts_utc) "
            "VALUES (:cid, :uid, 'xx', 'call', 100.0, '2026-06-19', 'american', 'physical', "
            "'PM', 100.0, 'active', TRUE, :ts)",
            {"cid": c_id, "uid": u_id, "ts": t_init},
        )
        await _exec(
            logins.worker_url,
            "UPDATE shared.option_contracts "
            "SET status = 'adjusted', is_standard = FALSE, known_at_ts_utc = :ts "
            "WHERE contract_id = :cid",
            {"cid": c_id, "ts": t_upd1},
        )
        await _exec(
            logins.worker_url,
            "UPDATE shared.option_contracts "
            "SET status = 'expired', known_at_ts_utc = :ts "
            "WHERE contract_id = :cid",
            {"cid": c_id, "ts": t_upd2},
        )

        api_eng = create_async_db_engine(logins.api_url)
        factory = create_session_factory(api_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(factory) as uow:
                repo = PostgresMarketDataRepository(uow.session)

                # Missing entity returns None.
                assert await repo.get_underlying_as_of(uuid4(), t_upd2) is None
                assert await repo.get_contract_as_of("US:NONE:2026-01-01:C:1.0000", t_upd2) is None

                # Before initial known_at -> None (both updated and never-updated entities).
                assert await repo.get_underlying_as_of(u_id, t_init - timedelta(seconds=1)) is None
                assert (
                    await repo.get_underlying_as_of(u_never_updated, t_upd1 - timedelta(seconds=1))
                    is None
                )
                assert await repo.get_contract_as_of(c_id, t_init - timedelta(seconds=1)) is None

                # Never-updated entity at/after initial known_at -> base row.
                nu = await repo.get_underlying_as_of(u_never_updated, t_upd1)
                assert nu is not None and nu.status is UnderlyingStatus.ACTIVE

                # Before first update (exact t_init and strictly before t_upd1).
                for cutoff in (t_init, t_upd1 - timedelta(seconds=1)):
                    u = await repo.get_underlying_as_of(u_id, cutoff)
                    assert u is not None
                    assert u.status is UnderlyingStatus.ACTIVE
                    assert u.predecessor_id is None
                    assert u.effective_end_date is None
                    assert u.known_at_ts_utc == t_init

                    c = await repo.get_contract_as_of(c_id, cutoff)
                    assert c is not None
                    assert c.status is ContractStatus.ACTIVE
                    assert c.is_standard is True
                    assert c.known_at_ts_utc == t_init

                # Between updates (exact t_upd1 and strictly before t_upd2).
                for cutoff in (t_upd1, t_upd2 - timedelta(seconds=1)):
                    u = await repo.get_underlying_as_of(u_id, cutoff)
                    assert u is not None
                    assert u.status is UnderlyingStatus.RENAMED
                    assert u.predecessor_id == pred_id
                    assert u.effective_end_date is None
                    assert u.known_at_ts_utc == t_upd1

                    c = await repo.get_contract_as_of(c_id, cutoff)
                    assert c is not None
                    assert c.status is ContractStatus.ADJUSTED
                    assert c.is_standard is False
                    assert c.known_at_ts_utc == t_upd1

                # At / after latest update.
                for cutoff in (t_upd2, t_upd2 + timedelta(days=30)):
                    u = await repo.get_underlying_as_of(u_id, cutoff)
                    assert u is not None
                    assert u.status is UnderlyingStatus.DELISTED
                    assert u.predecessor_id == pred_id
                    assert u.effective_end_date == date(2026, 3, 9)
                    assert u.known_at_ts_utc == t_upd2

                    c = await repo.get_contract_as_of(c_id, cutoff)
                    assert c is not None
                    assert c.status is ContractStatus.EXPIRED
                    assert c.is_standard is False
                    assert c.known_at_ts_utc == t_upd2

                # Non-UTC session timezone & non-UTC aware cutoff still return UTC models.
                await uow.session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
                est = timezone(timedelta(hours=-5))
                u_ny = await repo.get_underlying_as_of(u_id, t_upd1.astimezone(est))
                assert u_ny is not None
                assert u_ny.known_at_ts_utc.utcoffset() == timedelta(0)
                c_ny = await repo.get_contract_as_of(c_id, t_upd1.astimezone(est))
                assert c_ny is not None
                assert c_ny.known_at_ts_utc.utcoffset() == timedelta(0)

                # Naive cutoff raises ValueError on all get_*_as_of methods.
                naive = datetime(2026, 2, 10, 14, 0)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_underlying_as_of(u_id, naive)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_contract_as_of(c_id, naive)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_chain_snapshots_as_of("xx", AS_OF, naive)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_corporate_events_as_of(u_id, AS_OF, AS_OF, naive)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_dividends_as_of(u_id, AS_OF, AS_OF, naive)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_corporate_actions_as_of(u_id, AS_OF, AS_OF, naive)
                with pytest.raises(ValueError, match="timezone"):
                    await repo.get_risk_free_curve_as_of("xx", AS_OF, naive)

                # start_date > end_date raises ValueError.
                d_hi = date(2026, 6, 20)
                d_lo = date(2026, 6, 10)
                with pytest.raises(ValueError, match="start_date"):
                    await repo.get_corporate_events_as_of(u_id, d_hi, d_lo, t_upd2)
                with pytest.raises(ValueError, match="start_date"):
                    await repo.get_dividends_as_of(u_id, d_hi, d_lo, t_upd2)
                with pytest.raises(ValueError, match="start_date"):
                    await repo.get_corporate_actions_as_of(u_id, d_hi, d_lo, t_upd2)
        finally:
            await api_eng.dispose()

        # Invalid effective_end_date < effective_start_date rejected with SQLSTATE 23514.
        with pytest.raises(IntegrityError) as bad_eff:
            await _exec(
                logins.worker_url,
                "INSERT INTO shared.underlyings "
                "(underlying_id, market_code, ticker, instrument_class, currency, status, "
                "effective_start_date, effective_end_date, known_at_ts_utc) "
                "VALUES (:id, 'xx', :tk, 'equity', 'USD', 'delisted', "
                "'2026-05-01', '2026-04-30', :ts)",
                {"id": uuid4(), "tk": f"B{uuid4().hex[:4]}", "ts": t_init},
            )
        assert _sqlstate(bad_eff.value) == "23514"

    asyncio.run(_run())


def test_corporate_action_revisions_postponement_cancellation_and_constraints(
    pit_env: tuple[str, MemberLogins, UUID, str],
) -> None:
    """AC-021: Stable key across revisions, date moves, cancellation, and DB check/unique gates."""
    from options_copilot.adapters.persistence.engine import (
        create_async_db_engine,
        create_session_factory,
    )
    from options_copilot.adapters.persistence.market_data_repo import PostgresMarketDataRepository
    from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
    from options_copilot.core.canonical.enums import CorporateActionStatus, CorporateActionType
    from options_copilot.core.canonical.models import (
        CorporateAction,
        make_canonical_corporate_action_key,
        make_vendor_corporate_action_key,
    )

    _, logins, _, _ = pit_env
    u_id = uuid4()
    t1 = datetime(2026, 4, 1, 12, 0, tzinfo=UTC)
    t2 = datetime(2026, 4, 5, 12, 0, tzinfo=UTC)
    t3 = datetime(2026, 4, 10, 12, 0, tzinfo=UTC)
    t4 = datetime(2026, 4, 15, 12, 0, tzinfo=UTC)

    split_key = make_vendor_corporate_action_key("polygon", "evt-split-99")
    canon_a = make_canonical_corporate_action_key(
        CorporateActionType.SPECIAL_DIVIDEND, date(2026, 5, 1), disambiguator="tranche-a"
    )
    canon_b = make_canonical_corporate_action_key(
        CorporateActionType.SPECIAL_DIVIDEND, date(2026, 5, 1), disambiguator="tranche-b"
    )

    async def _run() -> None:
        await _exec(
            logins.worker_url,
            "INSERT INTO shared.underlyings "
            "(underlying_id, market_code, ticker, instrument_class, currency, status, "
            "effective_start_date, known_at_ts_utc) "
            "VALUES (:id, 'xx', :tk, 'equity', 'USD', 'active', '2025-01-01', :ts)",
            {"id": u_id, "tk": f"CA{u_id.hex[:4]}", "ts": t1},
        )

        w_eng = create_async_db_engine(logins.worker_url)
        a_eng = create_async_db_engine(logins.api_url)
        w_sf = create_session_factory(w_eng)
        a_sf = create_session_factory(a_eng)
        try:
            async with AsyncSqlAlchemyUnitOfWork(w_sf) as uow:
                w_repo = PostgresMarketDataRepository(uow.session)
                # Rev 1: announced for May 10.
                rev1 = CorporateAction(
                    action_id=uuid4(),
                    underlying_id=u_id,
                    market_code="xx",
                    corporate_action_key=split_key,
                    action_type=CorporateActionType.SPLIT,
                    effective_date=date(2026, 5, 10),
                    ratio_numerator=Decimal("2"),
                    ratio_denominator=Decimal("1"),
                    status=CorporateActionStatus.ANNOUNCED,
                    details={"rev": 1},
                    known_at_ts_utc=t1,
                )
                # Rev 2: confirmed and postponed within window to May 20.
                rev2 = CorporateAction(
                    action_id=uuid4(),
                    underlying_id=u_id,
                    market_code="xx",
                    corporate_action_key=split_key,
                    action_type=CorporateActionType.SPLIT,
                    effective_date=date(2026, 5, 20),
                    ratio_numerator=Decimal("2"),
                    ratio_denominator=Decimal("1"),
                    status=CorporateActionStatus.CONFIRMED,
                    details={"rev": 2},
                    known_at_ts_utc=t2,
                )
                # Rev 3: postponed OUTSIDE May window to June 5.
                rev3 = CorporateAction(
                    action_id=uuid4(),
                    underlying_id=u_id,
                    market_code="xx",
                    corporate_action_key=split_key,
                    action_type=CorporateActionType.SPLIT,
                    effective_date=date(2026, 6, 5),
                    ratio_numerator=Decimal("2"),
                    ratio_denominator=Decimal("1"),
                    status=CorporateActionStatus.CONFIRMED,
                    details={"rev": 3},
                    known_at_ts_utc=t3,
                )
                # Rev 4: cancelled at t4.
                rev4 = CorporateAction(
                    action_id=uuid4(),
                    underlying_id=u_id,
                    market_code="xx",
                    corporate_action_key=split_key,
                    action_type=CorporateActionType.SPLIT,
                    effective_date=date(2026, 6, 5),
                    ratio_numerator=Decimal("2"),
                    ratio_denominator=Decimal("1"),
                    status=CorporateActionStatus.CANCELLED,
                    details={"rev": 4},
                    known_at_ts_utc=t4,
                )
                # Two distinct disambiguated actions on the exact same type/date/known_at.
                sd_a = CorporateAction(
                    action_id=uuid4(),
                    underlying_id=u_id,
                    market_code="xx",
                    corporate_action_key=canon_a,
                    action_type=CorporateActionType.SPECIAL_DIVIDEND,
                    effective_date=date(2026, 5, 1),
                    ratio_numerator=None,
                    ratio_denominator=None,
                    status=CorporateActionStatus.ANNOUNCED,
                    details={"tranche": "a"},
                    known_at_ts_utc=t1,
                )
                sd_b = CorporateAction(
                    action_id=uuid4(),
                    underlying_id=u_id,
                    market_code="xx",
                    corporate_action_key=canon_b,
                    action_type=CorporateActionType.SPECIAL_DIVIDEND,
                    effective_date=date(2026, 5, 1),
                    ratio_numerator=None,
                    ratio_denominator=None,
                    status=CorporateActionStatus.ANNOUNCED,
                    details={"tranche": "b"},
                    known_at_ts_utc=t1,
                )
                await w_repo.append_corporate_actions([rev1, rev2, rev3, rev4, sd_a, sd_b])
                await uow.commit()

            may_start, may_end = date(2026, 5, 1), date(2026, 5, 31)
            jun_start, jun_end = date(2026, 6, 1), date(2026, 6, 30)

            async with AsyncSqlAlchemyUnitOfWork(a_sf) as uow:
                a_repo = PostgresMarketDataRepository(uow.session)

                # At t1: May window has split (May 10, announced) + 2 disambiguated special divs.
                at_t1 = await a_repo.get_corporate_actions_as_of(u_id, may_start, may_end, t1)
                assert len(at_t1) == 3
                splits_t1 = [a for a in at_t1 if a.corporate_action_key == split_key]
                assert len(splits_t1) == 1
                assert splits_t1[0].effective_date == date(2026, 5, 10)
                assert splits_t1[0].status is CorporateActionStatus.ANNOUNCED
                assert splits_t1[0].is_active is True

                # At t2: split moved to May 20 (confirmed); stale May 10 row NOT duplicated.
                at_t2 = await a_repo.get_corporate_actions_as_of(u_id, may_start, may_end, t2)
                splits_t2 = [a for a in at_t2 if a.corporate_action_key == split_key]
                assert len(splits_t2) == 1
                assert splits_t2[0].effective_date == date(2026, 5, 20)
                assert splits_t2[0].status is CorporateActionStatus.CONFIRMED

                # At t3: split moved OUT of May window to June 5 (does NOT resurrect May rows).
                at_t3_may = await a_repo.get_corporate_actions_as_of(u_id, may_start, may_end, t3)
                assert [a for a in at_t3_may if a.corporate_action_key == split_key] == []
                at_t3_jun = await a_repo.get_corporate_actions_as_of(u_id, jun_start, jun_end, t3)
                assert len(at_t3_jun) == 1
                assert at_t3_jun[0].effective_date == date(2026, 6, 5)
                assert at_t3_jun[0].is_active is True

                # At t4: cancelled revision preserved for PIT history, excluded from is_active.
                at_t4_jun = await a_repo.get_corporate_actions_as_of(u_id, jun_start, jun_end, t4)
                assert len(at_t4_jun) == 1
                assert at_t4_jun[0].status is CorporateActionStatus.CANCELLED
                assert at_t4_jun[0].is_active is False

            # Duplicate (underlying_id, corporate_action_key, known_at_ts_utc) -> 23505.
            with pytest.raises(IntegrityError) as dup_exc:
                async with AsyncSqlAlchemyUnitOfWork(w_sf) as uow:
                    await PostgresMarketDataRepository(uow.session).append_corporate_actions(
                        [
                            CorporateAction(
                                action_id=uuid4(),
                                underlying_id=u_id,
                                market_code="xx",
                                corporate_action_key=split_key,
                                action_type=CorporateActionType.SPLIT,
                                effective_date=date(2026, 5, 10),
                                ratio_numerator=Decimal("2"),
                                ratio_denominator=Decimal("1"),
                                status=CorporateActionStatus.ANNOUNCED,
                                details={},
                                known_at_ts_utc=t1,
                            )
                        ]
                    )
                    await uow.commit()
            assert _sqlstate(dup_exc.value) == "23505"
        finally:
            await w_eng.dispose()
            await a_eng.dispose()

        # DB CHECK constraints reject blank key, invalid action_type/status, non-positive ratios.
        bad_cases = [
            ("   ", "split", "announced", Decimal("2"), Decimal("1")),
            ("canonical:bad:2026-05-01", "bogus_type", "announced", Decimal("2"), Decimal("1")),
            ("canonical:split:2026-05-02", "split", "bogus_status", Decimal("2"), Decimal("1")),
            ("canonical:split:2026-05-03", "split", "announced", Decimal("0"), Decimal("1")),
            ("canonical:split:2026-05-04", "split", "announced", Decimal("2"), Decimal("-1")),
        ]
        for ckey, atype, st, rnum, rden in bad_cases:
            with pytest.raises(IntegrityError) as chk_exc:
                await _exec(
                    logins.worker_url,
                    "INSERT INTO shared.corporate_actions "
                    "(action_id, underlying_id, market_code, corporate_action_key, action_type, "
                    "effective_date, ratio_numerator, ratio_denominator, status, known_at_ts_utc) "
                    "VALUES (:id, :uid, 'xx', :ckey, :atype, '2026-05-01', :rn, :rd, :st, :ts)",
                    {
                        "id": uuid4(),
                        "uid": u_id,
                        "ckey": ckey,
                        "atype": atype,
                        "rn": rnum,
                        "rd": rden,
                        "st": st,
                        "ts": t1,
                    },
                )
            assert _sqlstate(chk_exc.value) == "23514"

    asyncio.run(_run())
