"""Async Alembic migration environment (design.md §8, T-008)."""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from alembic.runtime.migration import MigrationContext
from alembic.script.revision import _GetRevArg
from sqlalchemy import Connection, pool, text
from sqlalchemy.ext.asyncio import async_engine_from_config

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = None
_SCHEMA_OWNER_ROLE = "app_schema_owner"


def _get_url() -> str:
    url = config.get_main_option("sqlalchemy.url") or os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "Database URL is required via sqlalchemy.url or DATABASE_URL environment variable."
        )
    return url


def _role_exists(connection: Connection, role_name: str) -> bool:
    result = connection.scalar(
        text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :role)"),
        {"role": role_name},
    )
    return bool(result)


def _current_revisions(connection: Connection) -> list[str]:
    has_table = connection.scalar(
        text("SELECT to_regclass('public.alembic_version') IS NOT NULL"),
    )
    if not has_table:
        return []
    rows = (
        connection.execute(text("SELECT version_num FROM public.alembic_version")).scalars().all()
    )
    return [str(r) for r in rows]


def _is_revision_ge_0001(revisions: list[str]) -> bool:
    return any(rev >= "0001" for rev in revisions)


def _ensure_schema_owner_role(connection: Connection) -> None:
    """Switch to app_schema_owner when present; fail loudly if revision >= 0001 and role missing."""
    revisions = _current_revisions(connection)
    owner_exists = _role_exists(connection, _SCHEMA_OWNER_ROLE)
    if _is_revision_ge_0001(revisions) and not owner_exists:
        raise RuntimeError(
            f"Alembic revision is >= 0001 ({revisions}) but role '{_SCHEMA_OWNER_ROLE}' "
            "does not exist."
        )
    if owner_exists:
        connection.execute(text(f"SET ROLE {_SCHEMA_OWNER_ROLE}"))


def _on_version_apply(
    ctx: MigrationContext,
    step: object,
    heads: _GetRevArg,
    run_args: dict[str, object],
) -> None:
    """Ensure migrations 0002+ run as app_schema_owner inside a single upgrade-head invocation."""
    is_upgrade = getattr(step, "is_upgrade", False)
    up_rev = getattr(step, "up_revision_id", None)
    if is_upgrade and up_rev == "0001" and ctx.connection is not None:
        if not _role_exists(ctx.connection, _SCHEMA_OWNER_ROLE):
            raise RuntimeError(
                f"Migration 0001 completed but role '{_SCHEMA_OWNER_ROLE}' does not exist."
            )
        ctx.connection.execute(text(f"SET ROLE {_SCHEMA_OWNER_ROLE}"))


def run_migrations_offline() -> None:
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    _ensure_schema_owner_role(connection)
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        on_version_apply=_on_version_apply,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _get_url()
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    try:
        async with connectable.begin() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
