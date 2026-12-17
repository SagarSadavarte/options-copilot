"""Create shared/system schemas and NOLOGIN NOBYPASSRLS base group roles.

Revision ID: 0001
Revises:
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS shared;")
    op.execute("CREATE SCHEMA IF NOT EXISTS system;")

    op.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC;")
    op.execute("REVOKE ALL ON SCHEMA shared FROM PUBLIC;")
    op.execute("REVOKE ALL ON SCHEMA system FROM PUBLIC;")

    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_schema_owner') THEN
            CREATE ROLE app_schema_owner NOLOGIN NOINHERIT NOBYPASSRLS;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_api') THEN
            CREATE ROLE app_api NOLOGIN INHERIT NOBYPASSRLS;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_worker') THEN
            CREATE ROLE app_worker NOLOGIN INHERIT NOBYPASSRLS;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_relay') THEN
            CREATE ROLE app_relay NOLOGIN INHERIT NOBYPASSRLS;
          END IF;
        END $$;
        """
    )

    op.execute("ALTER SCHEMA shared OWNER TO app_schema_owner;")
    op.execute("ALTER SCHEMA system OWNER TO app_schema_owner;")

    # Allow app_schema_owner (NOLOGIN NOINHERIT) to update alembic_version in 0002+
    # after REVOKE ALL ON SCHEMA public FROM PUBLIC.
    op.execute("GRANT USAGE ON SCHEMA public TO app_schema_owner;")
    op.execute("ALTER TABLE IF EXISTS public.alembic_version OWNER TO app_schema_owner;")

    # Documentation / reference defaults on the NOLOGIN group role (NOTE: PostgreSQL does NOT
    # inherit ALTER ROLE ... SET settings onto member login roles; M00e MUST apply these same
    # ALTER ROLE settings to svc_relay_login, AND the relay enforces SET LOCAL in every claim tx).
    op.execute("ALTER ROLE app_relay SET lock_timeout = '10s';")
    op.execute("ALTER ROLE app_relay SET statement_timeout = '10s';")
    op.execute("ALTER ROLE app_relay SET idle_in_transaction_session_timeout = '15s';")


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS system CASCADE;")
    op.execute("DROP SCHEMA IF EXISTS shared CASCADE;")
