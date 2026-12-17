"""Create lifecycle audit triggers and idempotent monthly partition maintenance.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Underlying lifecycle trigger (rejects non-increasing known_at_ts_utc & records history)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION shared.trg_underlyings_lifecycle()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, shared
        AS $$
        BEGIN
          IF NEW.known_at_ts_utc IS NULL OR NEW.known_at_ts_utc <= OLD.known_at_ts_utc THEN
            RAISE EXCEPTION
              'known_at_ts_utc must strictly increase on lifecycle update (old=%, new=%)',
              OLD.known_at_ts_utc, NEW.known_at_ts_utc
              USING ERRCODE = '23514';
          END IF;

          INSERT INTO shared.underlyings_lifecycle_history (
            history_id, underlying_id,
            old_status, new_status,
            old_effective_end, new_effective_end,
            old_predecessor_id, new_predecessor_id,
            old_known_at_ts_utc, new_known_at_ts_utc
          ) VALUES (
            pg_catalog.gen_random_uuid(), OLD.underlying_id,
            OLD.status, NEW.status,
            OLD.effective_end_date, NEW.effective_end_date,
            OLD.predecessor_id, NEW.predecessor_id,
            OLD.known_at_ts_utc, NEW.known_at_ts_utc
          );
          RETURN NEW;
        END $$;
        """
    )
    op.execute("ALTER FUNCTION shared.trg_underlyings_lifecycle() OWNER TO app_schema_owner;")
    op.execute(
        """
        CREATE TRIGGER underlyings_lifecycle_audit
          BEFORE UPDATE ON shared.underlyings
          FOR EACH ROW
          EXECUTE FUNCTION shared.trg_underlyings_lifecycle();
        """
    )

    # 2. Option contract lifecycle trigger
    op.execute(
        """
        CREATE OR REPLACE FUNCTION shared.trg_option_contracts_lifecycle()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, shared
        AS $$
        BEGIN
          IF NEW.known_at_ts_utc IS NULL OR NEW.known_at_ts_utc <= OLD.known_at_ts_utc THEN
            RAISE EXCEPTION
              'known_at_ts_utc must strictly increase on lifecycle update (old=%, new=%)',
              OLD.known_at_ts_utc, NEW.known_at_ts_utc
              USING ERRCODE = '23514';
          END IF;

          INSERT INTO shared.option_contracts_lifecycle_history (
            history_id, contract_id,
            old_status, new_status,
            old_is_standard, new_is_standard,
            old_known_at_ts_utc, new_known_at_ts_utc
          ) VALUES (
            pg_catalog.gen_random_uuid(), OLD.contract_id,
            OLD.status, NEW.status,
            OLD.is_standard, NEW.is_standard,
            OLD.known_at_ts_utc, NEW.known_at_ts_utc
          );
          RETURN NEW;
        END $$;
        """
    )
    op.execute("ALTER FUNCTION shared.trg_option_contracts_lifecycle() OWNER TO app_schema_owner;")
    op.execute(
        """
        CREATE TRIGGER option_contracts_lifecycle_audit
          BEFORE UPDATE ON shared.option_contracts
          FOR EACH ROW
          EXECUTE FUNCTION shared.trg_option_contracts_lifecycle();
        """
    )

    # 3. Idempotent monthly partition maintenance (current month + months_ahead)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION system.ensure_monthly_partitions(
          ref_date DATE,
          months_ahead INT DEFAULT 3
        )
        RETURNS TEXT[]
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, system, shared
        AS $$
        DECLARE
          i INT;
          m_start DATE;
          m_end DATE;
          suffix TEXT;
          p_chain TEXT;
          p_audit TEXT;
          created TEXT[] := ARRAY[]::TEXT[];
        BEGIN
          FOR i IN 0..months_ahead LOOP
            m_start := (date_trunc('month', ref_date)::date + make_interval(months => i))::date;
            m_end   := (m_start + INTERVAL '1 month')::date;
            suffix  := to_char(m_start, 'YYYY_MM');

            p_chain := format('chain_snapshots_%s', suffix);
            IF to_regclass(format('shared.%I', p_chain)) IS NULL THEN
              EXECUTE format(
                'CREATE TABLE shared.%I PARTITION OF shared.chain_snapshots '
                'FOR VALUES FROM (%L) TO (%L)',
                p_chain, m_start, m_end
              );
              created := array_append(created, 'shared.' || p_chain);
            END IF;

            p_audit := format('audit_log_%s', suffix);
            IF to_regclass(format('system.%I', p_audit)) IS NULL THEN
              EXECUTE format(
                'CREATE TABLE system.%I PARTITION OF system.audit_log '
                'FOR VALUES FROM (%L) TO (%L)',
                p_audit,
                (m_start::timestamp AT TIME ZONE 'UTC'),
                (m_end::timestamp AT TIME ZONE 'UTC')
              );
              created := array_append(created, 'system.' || p_audit);
            END IF;
          END LOOP;
          RETURN created;
        END $$;
        """
    )
    op.execute(
        "ALTER FUNCTION system.ensure_monthly_partitions(DATE, INT) OWNER TO app_schema_owner;"
    )

    # Seed initial partitions at migration time
    op.execute("SELECT system.ensure_monthly_partitions(CURRENT_DATE, 3);")


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS option_contracts_lifecycle_audit ON shared.option_contracts;"
    )
    op.execute("DROP TRIGGER IF EXISTS underlyings_lifecycle_audit ON shared.underlyings;")
    op.execute("DROP FUNCTION IF EXISTS system.ensure_monthly_partitions(DATE, INT);")
    op.execute("DROP FUNCTION IF EXISTS shared.trg_option_contracts_lifecycle();")
    op.execute("DROP FUNCTION IF EXISTS shared.trg_underlyings_lifecycle();")
