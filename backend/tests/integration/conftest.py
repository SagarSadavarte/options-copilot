"""Shared testcontainers (Postgres 16 + Redis 7) fixtures for integration tests."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"
POSTGRES_IMAGE = "pgvector/pgvector:pg16"
REDIS_IMAGE = "redis:7-alpine"


def to_asyncpg_url(sync_or_raw_url: str) -> str:
    url = sync_or_raw_url
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgresql+psycopg2://")
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgresql://")
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgres://")
    return url


def run_alembic(db_url: str, action: str = "upgrade", revision: str = "head") -> None:
    """Run an Alembic command synchronously against an asyncpg database URL."""
    if not ALEMBIC_INI.is_file():
        raise FileNotFoundError(f"Missing Alembic config: {ALEMBIC_INI}")
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", to_asyncpg_url(db_url))
    if action == "upgrade":
        command.upgrade(cfg, revision)
    elif action == "downgrade":
        command.downgrade(cfg, revision)
    else:
        raise ValueError(f"Unsupported Alembic action: {action}")


@dataclass(frozen=True, slots=True)
class MemberLogins:
    api_url: str
    worker_url: str
    relay_url: str


async def _provision_member_logins(
    admin_url: str, host: str, port: int, dbname: str
) -> MemberLogins:
    engine = create_async_engine(to_asyncpg_url(admin_url))
    try:
        creds: dict[str, str] = {}
        async with engine.begin() as conn:
            for login_role, group_role in (
                ("svc_api_login", "app_api"),
                ("svc_worker_login", "app_worker"),
                ("svc_relay_login", "app_relay"),
            ):
                pwd = secrets.token_urlsafe(18)
                creds[login_role] = pwd
                # Roles are session-scoped test identities with generated random credentials.
                escaped_pwd = pwd.replace("'", "''")
                await conn.execute(
                    text(
                        "DO $$ BEGIN "
                        f"IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{login_role}') "
                        f"THEN CREATE ROLE {login_role} LOGIN INHERIT NOBYPASSRLS "
                        f"PASSWORD '{escaped_pwd}'; "
                        "END IF; END $$;"
                    )
                )
                await conn.execute(text(f"GRANT {group_role} TO {login_role};"))
                await conn.execute(text(f'GRANT CONNECT ON DATABASE "{dbname}" TO {login_role};'))
        return MemberLogins(
            api_url=f"postgresql+asyncpg://svc_api_login:{quote_plus(creds['svc_api_login'])}@{host}:{port}/{dbname}",
            worker_url=f"postgresql+asyncpg://svc_worker_login:{quote_plus(creds['svc_worker_login'])}@{host}:{port}/{dbname}",
            relay_url=f"postgresql+asyncpg://svc_relay_login:{quote_plus(creds['svc_relay_login'])}@{host}:{port}/{dbname}",
        )
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def postgres_container() -> Generator[PostgresContainer, None, None]:
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as pg:
        yield pg


@pytest.fixture(scope="session")
def postgres_admin_url(postgres_container: PostgresContainer) -> str:
    return to_asyncpg_url(postgres_container.get_connection_url())


@pytest.fixture(scope="session")
def redis_container() -> Generator[RedisContainer, None, None]:
    with RedisContainer(REDIS_IMAGE) as r:
        yield r


@pytest.fixture(scope="session")
def redis_url(redis_container: RedisContainer) -> str:
    host = redis_container.get_container_host_ip()
    port = redis_container.get_exposed_port(6379)
    return f"redis://{host}:{port}/0"


@pytest.fixture(scope="session")
def provision_member_logins_fn(postgres_container: PostgresContainer):  # type: ignore[no-untyped-def]
    cache: dict[str, MemberLogins] = {}

    def _call(admin_url: str) -> MemberLogins:
        if admin_url not in cache:
            cache[admin_url] = asyncio.run(
                _provision_member_logins(
                    admin_url,
                    postgres_container.get_container_host_ip(),
                    int(postgres_container.get_exposed_port(5432)),
                    postgres_container.dbname,
                )
            )
        return cache[admin_url]

    return _call
