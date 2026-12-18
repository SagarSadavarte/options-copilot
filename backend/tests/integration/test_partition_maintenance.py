"""Integration tests for PostgresPartitionMaintainer and PartitionMaintenanceUseCase (T-017)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine

from options_copilot.adapters.persistence.audit_repo import PostgresAuditLogRepository
from options_copilot.adapters.persistence.engine import (
    create_async_db_engine,
    create_session_factory,
)
from options_copilot.adapters.persistence.market_data_repo import PostgresMarketDataRepository
from options_copilot.adapters.persistence.partition_repo import PostgresPartitionMaintainer
from options_copilot.adapters.persistence.uow import AsyncSqlAlchemyUnitOfWork
from options_copilot.application.partitions import PartitionMaintenanceUseCase
from options_copilot.core.canonical.enums import (
    AuditCategory,
    ContractStatus,
    ExerciseStyle,
    InstrumentClass,
    IvStatus,
    OptionType,
    SettlementTiming,
    SettlementType,
    UnderlyingStatus,
)
from options_copilot.core.canonical.models import (
    AuditEntry,
    ChainSnapshot,
    OptionContract,
    Underlying,
)
from tests.integration.conftest import MemberLogins, run_alembic

REF_NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
REF_DATE = date(2026, 1, 15)
SCRATCH_DB = "test_partitions_t017"


class _FixedClock:
    def __init__(self, current: datetime) -> None:
        self._current = current

    def now_utc(self) -> datetime:
        return self._current

    def today_utc(self) -> date:
        return self._current.date()


def _replace_db(url: str, dbname: str) -> str:
    base, _sep, _old = url.rpartition("/")
    return f"{base}/{dbname}"


def _sqlstate(exc: ProgrammingError) -> str | None:
    orig = exc.orig
    if orig is None:
        return None
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(state) if state is not None else None


@pytest.fixture(scope="module")
def partition_env(
    postgres_admin_url: str,
    provision_member_logins_fn: object,
) -> tuple[str, MemberLogins]:
    """Create an isolated migrated DB with all pre-seeded child partitions cleared."""
    run_alembic(postgres_admin_url, "upgrade", "head")
    assert callable(provision_member_logins_fn)
    base_logins: MemberLogins = provision_member_logins_fn(postgres_admin_url)
    scratch_admin_url = _replace_db(postgres_admin_url, SCRATCH_DB)

    async def _recreate_db() -> None:
        eng = create_async_engine(postgres_admin_url, isolation_level="AUTOCOMMIT")
        try:
            async with eng.connect() as conn:
                await conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :db AND pid <> pg_backend_pid()"
                    ),
                    {"db": SCRATCH_DB},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}"'))
                await conn.execute(text(f'CREATE DATABASE "{SCRATCH_DB}"'))
                for role in ("svc_api_login", "svc_worker_login", "svc_relay_login"):
                    await conn.execute(text(f'GRANT CONNECT ON DATABASE "{SCRATCH_DB}" TO {role}'))
        finally:
            await eng.dispose()

    asyncio.run(_recreate_db())
    run_alembic(scratch_admin_url, "upgrade", "head")

    async def _drop_existing_partitions() -> None:
        eng = create_async_engine(scratch_admin_url)
        try:
            async with eng.begin() as conn:
                rows = (
                    await conn.execute(
                        text(
                            "SELECT n.nspname, c.relname "
                            "FROM pg_inherits i "
                            "JOIN pg_class c ON c.oid = i.inhrelid "
                            "JOIN pg_namespace n ON n.oid = c.relnamespace "
                            "WHERE i.inhparent IN ("
                            "  'shared.chain_snapshots'::regclass, "
                            "  'system.audit_log'::regclass"
                            ")"
                        )
                    )
                ).all()
                for schema_name, rel_name in rows:
                    await conn.execute(text(f'DROP TABLE "{schema_name}"."{rel_name}"'))
        finally:
            await eng.dispose()

    asyncio.run(_drop_existing_partitions())
    scratch_logins = MemberLogins(
        api_url=_replace_db(base_logins.api_url, SCRATCH_DB),
        worker_url=_replace_db(base_logins.worker_url, SCRATCH_DB),
        relay_url=_replace_db(base_logins.relay_url, SCRATCH_DB),
    )
    return scratch_admin_url, scratch_logins


def test_partition_maintenance_creates_idempotent_partitions_and_routes_rows(
    partition_env: tuple[str, MemberLogins],
) -> None:
    """AC-015: Creates current + 3 months, idempotent, routes boundary rows, counts future."""
    admin_url, logins = partition_env

    async def _run() -> None:
        w_eng = create_async_db_engine(logins.worker_url)
        a_api_eng = create_async_db_engine(logins.api_url)
        adm_eng = create_async_engine(admin_url)
        w_factory = create_session_factory(w_eng)
        api_factory = create_session_factory(a_api_eng)
        try:
            use_case = PartitionMaintenanceUseCase(
                uow_factory=lambda: AsyncSqlAlchemyUnitOfWork(w_factory),
                maintainer_factory=lambda uow: PostgresPartitionMaintainer(uow.session),
                clock=_FixedClock(REF_NOW),
                months_ahead=3,
            )

            created = await use_case.execute()
            expected = [
                "shared.chain_snapshots_2026_01",
                "system.audit_log_2026_01",
                "shared.chain_snapshots_2026_02",
                "system.audit_log_2026_02",
                "shared.chain_snapshots_2026_03",
                "system.audit_log_2026_03",
                "shared.chain_snapshots_2026_04",
                "system.audit_log_2026_04",
            ]
            assert created == expected

            # Second execution is an idempotent no-op.
            assert await use_case.execute() == []

            # Verify ownership by app_schema_owner and exact partition boundaries.
            async with adm_eng.connect() as conn:
                owners = (
                    await conn.execute(
                        text(
                            "SELECT n.nspname || '.' || c.relname, pg_get_userbyid(c.relowner), "
                            "pg_get_expr(c.relpartbound, c.oid) "
                            "FROM pg_class c "
                            "JOIN pg_namespace n ON n.oid = c.relnamespace "
                            "WHERE (n.nspname = 'shared' "
                            "AND c.relname = 'chain_snapshots_2026_01') "
                            "OR (n.nspname = 'system' AND c.relname = 'audit_log_2026_01')"
                        )
                    )
                ).all()
                bound_map = {name: (owner, expr) for name, owner, expr in owners}
                assert bound_map["shared.chain_snapshots_2026_01"][0] == "app_schema_owner"
                assert "2026-01-01" in bound_map["shared.chain_snapshots_2026_01"][1]
                assert "2026-02-01" in bound_map["shared.chain_snapshots_2026_01"][1]
                assert bound_map["system.audit_log_2026_01"][0] == "app_schema_owner"
                assert "2026-01-01" in bound_map["system.audit_log_2026_01"][1]
                assert "2026-02-01" in bound_map["system.audit_log_2026_01"][1]

            # Insert month-boundary rows for audit_log and chain_snapshots.
            uid = uuid4()
            cid = f"US:AAPL:2026-03-20:C:200.0000:{uuid4().hex[:6]}"
            audit_jan_id = uuid4()
            audit_feb_id = uuid4()
            snap_jan_id = uuid4()
            snap_feb_id = uuid4()

            async with AsyncSqlAlchemyUnitOfWork(w_factory) as uow:
                md = PostgresMarketDataRepository(uow.session)
                audit = PostgresAuditLogRepository(uow.session)
                await md.insert_underlying(
                    Underlying(
                        underlying_id=uid,
                        market_code="us",
                        ticker="AAPL",
                        instrument_class=InstrumentClass.EQUITY,
                        currency="USD",
                        status=UnderlyingStatus.ACTIVE,
                        effective_start_date=date(2020, 1, 1),
                        effective_end_date=None,
                        predecessor_id=None,
                        known_at_ts_utc=REF_NOW,
                    )
                )
                await md.insert_contract(
                    OptionContract(
                        contract_id=cid,
                        underlying_id=uid,
                        market_code="us",
                        option_type=OptionType.CALL,
                        strike=Decimal("200.0000"),
                        expiry_date=date(2026, 3, 20),
                        exercise_style=ExerciseStyle.AMERICAN,
                        settlement_type=SettlementType.PHYSICAL,
                        settlement_timing=SettlementTiming.PM,
                        multiplier=Decimal("100.0000"),
                        status=ContractStatus.ACTIVE,
                        is_standard=True,
                        known_at_ts_utc=REF_NOW,
                    )
                )
                await md.append_chain_snapshots(
                    [
                        ChainSnapshot(
                            snapshot_id=snap_jan_id,
                            contract_id=cid,
                            underlying_id=uid,
                            market_code="us",
                            as_of_date=date(2026, 1, 31),
                            as_of_ts_utc=datetime(2026, 1, 31, 21, 0, tzinfo=UTC),
                            known_at_ts_utc=datetime(2026, 1, 31, 21, 0, tzinfo=UTC),
                            bid=Decimal("5.00"),
                            ask=Decimal("5.20"),
                            last=Decimal("5.10"),
                            close=Decimal("5.10"),
                            mark=Decimal("5.10"),
                            volume=100,
                            open_interest=500,
                            underlying_price=Decimal("201.00"),
                            iv=Decimal("0.25"),
                            iv_status=IvStatus.VALID,
                            delta=Decimal("0.50"),
                            gamma=Decimal("0.02"),
                            theta=Decimal("-0.05"),
                            vega=Decimal("0.15"),
                            rho=Decimal("0.01"),
                            pricing_model_version="bsm-1",
                            data_source="test",
                            delay_minutes=0,
                            market_data_hash="h-jan",
                        ),
                        ChainSnapshot(
                            snapshot_id=snap_feb_id,
                            contract_id=cid,
                            underlying_id=uid,
                            market_code="us",
                            as_of_date=date(2026, 2, 1),
                            as_of_ts_utc=datetime(2026, 2, 1, 21, 0, tzinfo=UTC),
                            known_at_ts_utc=datetime(2026, 2, 1, 21, 0, tzinfo=UTC),
                            bid=Decimal("5.10"),
                            ask=Decimal("5.30"),
                            last=Decimal("5.20"),
                            close=Decimal("5.20"),
                            mark=Decimal("5.20"),
                            volume=120,
                            open_interest=510,
                            underlying_price=Decimal("202.00"),
                            iv=Decimal("0.25"),
                            iv_status=IvStatus.VALID,
                            delta=Decimal("0.52"),
                            gamma=Decimal("0.02"),
                            theta=Decimal("-0.05"),
                            vega=Decimal("0.15"),
                            rho=Decimal("0.01"),
                            pricing_model_version="bsm-1",
                            data_source="test",
                            delay_minutes=0,
                            market_data_hash="h-feb",
                        ),
                    ]
                )
                await audit.append(
                    AuditEntry(
                        audit_id=audit_jan_id,
                        timestamp_utc=datetime(2026, 1, 31, 23, 59, 59, tzinfo=UTC),
                        category=AuditCategory.SYSTEM,
                        details={"boundary": "jan-end"},
                    )
                )
                await audit.append(
                    AuditEntry(
                        audit_id=audit_feb_id,
                        timestamp_utc=datetime(2026, 2, 1, 0, 0, 0, tzinfo=UTC),
                        category=AuditCategory.SYSTEM,
                        details={"boundary": "feb-start"},
                    )
                )
                await uow.commit()

            async with adm_eng.connect() as conn:
                chain_parts = dict(
                    (
                        await conn.execute(
                            text(
                                "SELECT snapshot_id, tableoid::regclass::text "
                                "FROM shared.chain_snapshots "
                                "WHERE snapshot_id IN (:j, :f)"
                            ),
                            {"j": snap_jan_id, "f": snap_feb_id},
                        )
                    ).all()
                )
                assert chain_parts[snap_jan_id] == "shared.chain_snapshots_2026_01"
                assert chain_parts[snap_feb_id] == "shared.chain_snapshots_2026_02"

                audit_parts = dict(
                    (
                        await conn.execute(
                            text(
                                "SELECT audit_id, tableoid::regclass::text "
                                "FROM system.audit_log "
                                "WHERE audit_id IN (:j, :f)"
                            ),
                            {"j": audit_jan_id, "f": audit_feb_id},
                        )
                    ).all()
                )
                assert audit_parts[audit_jan_id] == "system.audit_log_2026_01"
                assert audit_parts[audit_feb_id] == "system.audit_log_2026_02"

            # count_future_partitions returns strictly > 2026-01 (i.e. 3: Feb, Mar, Apr).
            async with AsyncSqlAlchemyUnitOfWork(w_factory) as uow:
                maint = PostgresPartitionMaintainer(uow.session)
                assert (
                    await maint.count_future_partitions("shared", "chain_snapshots", REF_DATE) == 3
                )
                assert await maint.count_future_partitions("system", "audit_log", REF_DATE) == 3

            # svc_api_login can perform the readiness count without SELECT on audit_log rows.
            async with AsyncSqlAlchemyUnitOfWork(api_factory) as uow:
                api_maint = PostgresPartitionMaintainer(uow.session)
                assert (
                    await api_maint.count_future_partitions("shared", "chain_snapshots", REF_DATE)
                    == 3
                )
                assert await api_maint.count_future_partitions("system", "audit_log", REF_DATE) == 3

            # svc_api_login cannot execute ensure_future_partitions.
            with pytest.raises(ProgrammingError) as exc_info:
                async with AsyncSqlAlchemyUnitOfWork(api_factory) as uow:
                    await PostgresPartitionMaintainer(uow.session).ensure_future_partitions(
                        REF_DATE, 3
                    )
            assert _sqlstate(exc_info.value) == "42501"
        finally:
            await w_eng.dispose()
            await a_api_eng.dispose()
            await adm_eng.dispose()

    asyncio.run(_run())
