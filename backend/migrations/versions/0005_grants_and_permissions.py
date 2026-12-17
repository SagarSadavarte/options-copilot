"""Apply least-privilege grants and ALTER DEFAULT PRIVILEGES for app_schema_owner.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Schema usage
    op.execute("GRANT USAGE ON SCHEMA shared TO app_api, app_worker;")
    op.execute("GRANT USAGE ON SCHEMA system TO app_api, app_worker, app_relay;")

    # shared.* for app_api (read-only)
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA shared TO app_api;")

    # shared.* for app_worker: SELECT + INSERT on all 5 PIT tables (NO UPDATE, NO DELETE)
    op.execute(
        """
        GRANT SELECT, INSERT ON
          shared.chain_snapshots,
          shared.corporate_actions,
          shared.corporate_events,
          shared.dividends,
          shared.risk_free_curves
        TO app_worker;
        """
    )

    # shared.* reference entities: column-level UPDATE on lifecycle columns ONLY
    op.execute("GRANT SELECT, INSERT ON shared.underlyings TO app_worker;")
    op.execute(
        """
        GRANT UPDATE (status, effective_end_date, predecessor_id, known_at_ts_utc)
          ON shared.underlyings TO app_worker;
        """
    )

    op.execute("GRANT SELECT, INSERT ON shared.option_contracts TO app_worker;")
    op.execute(
        """
        GRANT UPDATE (status, is_standard, known_at_ts_utc)
          ON shared.option_contracts TO app_worker;
        """
    )

    # Lifecycle history tables: read-only for app_worker (populated strictly by triggers)
    op.execute(
        """
        GRANT SELECT ON
          shared.underlyings_lifecycle_history,
          shared.option_contracts_lifecycle_history
        TO app_worker;
        """
    )

    # system.audit_log: INSERT-only (NO SELECT, UPDATE, DELETE) -> client UUID & NO RETURNING
    op.execute("GRANT INSERT ON system.audit_log TO app_api, app_worker, app_relay;")

    # system.outbox_events: INSERT-only for app_api & app_worker; SELECT/UPDATE for app_relay
    op.execute("GRANT INSERT ON system.outbox_events TO app_api, app_worker;")
    op.execute("GRANT SELECT, UPDATE ON system.outbox_events TO app_relay;")

    # system.processed_events: used by idempotent consumers
    op.execute("GRANT SELECT, INSERT ON system.processed_events TO app_relay, app_worker;")

    # Partition maintenance function callable by app_worker (owned by NOLOGIN app_schema_owner)
    op.execute(
        "ALTER FUNCTION system.ensure_monthly_partitions(DATE, INT) OWNER TO app_schema_owner;"
    )
    op.execute("REVOKE ALL ON FUNCTION system.ensure_monthly_partitions(DATE, INT) FROM PUBLIC;")
    op.execute(
        "GRANT EXECUTE ON FUNCTION system.ensure_monthly_partitions(DATE, INT) TO app_worker;"
    )

    # Default privileges for future tables created by app_schema_owner
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
          REVOKE ALL ON TABLES FROM PUBLIC;
        """
    )
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
          GRANT SELECT ON TABLES TO app_api;
        """
    )
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
          GRANT SELECT, INSERT ON TABLES TO app_worker;
        """
    )

    # system schema stays default-deny; every new system table requires explicit GRANTs
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA system
          REVOKE ALL ON TABLES FROM PUBLIC;
        """
    )


def downgrade() -> None:
    op.execute(
        "REVOKE EXECUTE ON FUNCTION system.ensure_monthly_partitions(DATE, INT) FROM app_worker;"
    )
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA system FROM app_api, app_worker, app_relay;")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA shared FROM app_api, app_worker;")
    op.execute("REVOKE USAGE ON SCHEMA system FROM app_api, app_worker, app_relay;")
    op.execute("REVOKE USAGE ON SCHEMA shared FROM app_api, app_worker;")
