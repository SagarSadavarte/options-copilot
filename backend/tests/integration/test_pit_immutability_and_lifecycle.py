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
