"""M00a-R2 integrity, lease-based outbox, partition range, and security hardening.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-18

Additive migration covering design.md §10.3-10.4 (F1-F7, F9). Migrations 0001-0005
are intentionally left untouched.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRIOR_ENSURE_MONTHLY_PARTITIONS = """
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


def upgrade() -> None:
    # 1. F1/F2: Outbox lease columns, status CHECK, lease invariant, and reclaim partial index.
    op.execute(
        """
        ALTER TABLE system.outbox_events
          ADD COLUMN lease_token UUID NULL,
          ADD COLUMN locked_by TEXT NULL,
          ADD COLUMN locked_until_utc TIMESTAMPTZ NULL;
        """
    )
    op.execute(
        """
        ALTER TABLE system.outbox_events
          DROP CONSTRAINT IF EXISTS outbox_events_status_check;
        """
    )
    op.execute(
        """
        ALTER TABLE system.outbox_events
          ADD CONSTRAINT chk_outbox_events_status
            CHECK (status IN ('PENDING', 'PROCESSING', 'PUBLISHED', 'DEAD_LETTER')),
          ADD CONSTRAINT chk_outbox_events_lease
            CHECK (
              (status = 'PROCESSING' AND lease_token IS NOT NULL AND locked_until_utc IS NOT NULL)
              OR (status <> 'PROCESSING' AND lease_token IS NULL AND locked_until_utc IS NULL)
            );
        """
    )
    op.execute(
        """
        CREATE INDEX idx_outbox_processing_lease
          ON system.outbox_events (locked_until_utc)
          WHERE status = 'PROCESSING';
        """
    )

    # 2. F6: Column-level UPDATE grants for app_relay (payload/headers/identity stay immutable).
    op.execute("REVOKE UPDATE ON system.outbox_events FROM app_relay;")
    op.execute(
        """
        GRANT UPDATE (
          status, attempts, next_attempt_at_utc, published_at_utc,
          last_error, lease_token, locked_by, locked_until_utc
        ) ON system.outbox_events TO app_relay;
        """
    )

    # 3. F7: Default-privilege hardening — future shared.* tables require explicit GRANT INSERT.
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
          REVOKE INSERT ON TABLES FROM app_worker;
        """
    )

    # 4. F9: SECURITY DEFINER bounds on ensure_monthly_partitions + revoke PUBLIC on trigger fns.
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
          IF ref_date IS NULL OR months_ahead IS NULL THEN
            RAISE EXCEPTION 'ref_date and months_ahead must not be NULL'
              USING ERRCODE = '22023';
          END IF;
          IF months_ahead < 0 OR months_ahead > 36 THEN
            RAISE EXCEPTION 'months_ahead (%) must be between 0 and 36', months_ahead
              USING ERRCODE = '22023';
          END IF;
          IF ref_date < DATE '1990-01-01' OR ref_date > DATE '2100-12-31' THEN
            RAISE EXCEPTION 'ref_date (%) must be between 1990-01-01 and 2100-12-31', ref_date
              USING ERRCODE = '22023';
          END IF;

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
    op.execute("REVOKE ALL ON FUNCTION system.ensure_monthly_partitions(DATE, INT) FROM PUBLIC;")
    op.execute(
        "GRANT EXECUTE ON FUNCTION system.ensure_monthly_partitions(DATE, INT) TO app_worker;"
    )
    op.execute("REVOKE ALL ON FUNCTION shared.trg_underlyings_lifecycle() FROM PUBLIC;")
    op.execute("REVOKE ALL ON FUNCTION shared.trg_option_contracts_lifecycle() FROM PUBLIC;")

    # 5. F3: Bounded historical partition-range helper (max 36-month span, 1990-01-01..2100-12-31).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION system.ensure_partition_range(
          start_date DATE,
          end_date DATE
        )
        RETURNS TEXT[]
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, system, shared
        AS $$
        DECLARE
          cur_month DATE;
          end_month DATE;
          next_month DATE;
          span_months INT;
          suffix TEXT;
          p_chain TEXT;
          p_audit TEXT;
          created TEXT[] := ARRAY[]::TEXT[];
        BEGIN
          IF start_date IS NULL OR end_date IS NULL THEN
            RAISE EXCEPTION 'start_date and end_date must not be NULL'
              USING ERRCODE = '22023';
          END IF;
          IF start_date > end_date THEN
            RAISE EXCEPTION 'start_date (%) must be <= end_date (%)', start_date, end_date
              USING ERRCODE = '22023';
          END IF;
          IF start_date < DATE '1990-01-01' OR end_date > DATE '2100-12-31' THEN
            RAISE EXCEPTION
              'partition range (% .. %) must fall within 1990-01-01..2100-12-31',
              start_date, end_date
              USING ERRCODE = '22023';
          END IF;

          cur_month := date_trunc('month', start_date)::date;
          end_month := date_trunc('month', end_date)::date;
          span_months := (
            EXTRACT(YEAR FROM age(end_month, cur_month))::int * 12
            + EXTRACT(MONTH FROM age(end_month, cur_month))::int
          );
          IF span_months > 36 THEN
            RAISE EXCEPTION 'partition range span (% months) exceeds maximum of 36', span_months
              USING ERRCODE = '22023';
          END IF;

          WHILE cur_month <= end_month LOOP
            next_month := (cur_month + INTERVAL '1 month')::date;
            suffix     := to_char(cur_month, 'YYYY_MM');

            p_chain := format('chain_snapshots_%s', suffix);
            IF to_regclass(format('shared.%I', p_chain)) IS NULL THEN
              EXECUTE format(
                'CREATE TABLE shared.%I PARTITION OF shared.chain_snapshots '
                'FOR VALUES FROM (%L) TO (%L)',
                p_chain, cur_month, next_month
              );
              created := array_append(created, 'shared.' || p_chain);
            END IF;

            p_audit := format('audit_log_%s', suffix);
            IF to_regclass(format('system.%I', p_audit)) IS NULL THEN
              EXECUTE format(
                'CREATE TABLE system.%I PARTITION OF system.audit_log '
                'FOR VALUES FROM (%L) TO (%L)',
                p_audit,
                (cur_month::timestamp AT TIME ZONE 'UTC'),
                (next_month::timestamp AT TIME ZONE 'UTC')
              );
              created := array_append(created, 'system.' || p_audit);
            END IF;

            cur_month := next_month;
          END LOOP;
          RETURN created;
        END $$;
        """
    )
    op.execute(
        "ALTER FUNCTION system.ensure_partition_range(DATE, DATE) OWNER TO app_schema_owner;"
    )
    op.execute("REVOKE ALL ON FUNCTION system.ensure_partition_range(DATE, DATE) FROM PUBLIC;")
    op.execute("GRANT EXECUTE ON FUNCTION system.ensure_partition_range(DATE, DATE) TO app_worker;")

    # 6. F4: Lifecycle PIT effective-date invariant and history lookup indexes.
    op.execute(
        """
        ALTER TABLE shared.underlyings
          ADD CONSTRAINT chk_underlyings_effective_dates
            CHECK (effective_end_date IS NULL OR effective_end_date >= effective_start_date);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_underlyings_hist_lookup
          ON shared.underlyings_lifecycle_history (underlying_id, new_known_at_ts_utc ASC);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_option_contracts_hist_lookup
          ON shared.option_contracts_lifecycle_history (contract_id, new_known_at_ts_utc ASC);
        """
    )

    # 7. F5: Corporate action stable identity, status, backfill, and checks.
    op.execute(
        """
        ALTER TABLE shared.corporate_actions
          ADD COLUMN corporate_action_key TEXT NULL,
          ADD COLUMN status TEXT NOT NULL DEFAULT 'announced';
        """
    )
    op.execute(
        """
        UPDATE shared.corporate_actions
        SET corporate_action_key = format(
          'legacy:%s:%s:%s',
          underlying_id,
          action_type,
          to_char(effective_date, 'YYYY-MM-DD')
        )
        WHERE corporate_action_key IS NULL;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM shared.corporate_actions
            WHERE corporate_action_key IS NULL OR btrim(corporate_action_key) = ''
          ) THEN
            RAISE EXCEPTION '0006 backfill failed: NULL or blank corporate_action_key found';
          END IF;

          IF EXISTS (
            SELECT 1 FROM shared.corporate_actions
            GROUP BY underlying_id, corporate_action_key, known_at_ts_utc
            HAVING COUNT(*) > 1
          ) THEN
            RAISE EXCEPTION
              '0006 backfill failed: duplicate (underlying_id, corporate_action_key, '
              'known_at_ts_utc)';
          END IF;
        END $$;
        """
    )
    op.execute(
        """
        ALTER TABLE shared.corporate_actions
          ALTER COLUMN corporate_action_key SET NOT NULL,
          ADD CONSTRAINT chk_corporate_actions_key_nonempty
            CHECK (btrim(corporate_action_key) <> ''),
          ADD CONSTRAINT chk_corporate_actions_status
            CHECK (status IN ('announced', 'confirmed', 'cancelled')),
          ADD CONSTRAINT chk_corporate_actions_action_type
            CHECK (action_type IN (
              'split', 'reverse_split', 'merger', 'spinoff', 'name_change',
              'ticker_change', 'special_dividend', 'delisting', 'symbol_adjustment', 'other'
            )),
          ADD CONSTRAINT chk_corporate_actions_ratio_num
            CHECK (ratio_numerator IS NULL OR ratio_numerator > 0),
          ADD CONSTRAINT chk_corporate_actions_ratio_den
            CHECK (ratio_denominator IS NULL OR ratio_denominator > 0);
        """
    )
    # Drop the prior 0002 unique constraint (name may be truncated at 63 chars by PostgreSQL).
    op.execute(
        """
        DO $$
        DECLARE
          cname TEXT;
        BEGIN
          SELECT conname INTO cname
          FROM pg_constraint
          WHERE conrelid = 'shared.corporate_actions'::regclass
            AND contype = 'u'
          LIMIT 1;
          IF cname IS NOT NULL THEN
            EXECUTE format('ALTER TABLE shared.corporate_actions DROP CONSTRAINT %I', cname);
          END IF;
        END $$;
        """
    )
    op.execute(
        """
        ALTER TABLE shared.corporate_actions
          ADD CONSTRAINT uq_corporate_actions_key_known
            UNIQUE (underlying_id, corporate_action_key, known_at_ts_utc);
        """
    )


def downgrade() -> None:
    # Safety guard 1: abort if any active outbox lease exists.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM system.outbox_events
            WHERE status = 'PROCESSING' AND locked_until_utc > now()
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade 0006: active outbox leases exist. '
              'Stop all relay workers and wait for in-flight publishes to finish.';
          END IF;
        END $$;
        """
    )
    # Safely reset expired PROCESSING rows to PENDING before removing lease columns.
    op.execute(
        """
        UPDATE system.outbox_events
        SET status = 'PENDING', lease_token = NULL, locked_by = NULL, locked_until_utc = NULL
        WHERE status = 'PROCESSING' AND locked_until_utc <= now();
        """
    )

    # Safety guard 2: abort if corporate-action revision/cancellation history would be lost.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM shared.corporate_actions WHERE status <> 'announced'
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade 0006: corporate-action status history (non-announced rows) '
              'would be lost.';
          END IF;

          IF EXISTS (
            SELECT 1 FROM shared.corporate_actions
            GROUP BY underlying_id, corporate_action_key
            HAVING COUNT(DISTINCT effective_date) > 1
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade 0006: corporate-action effective_date revision history '
              'would be lost.';
          END IF;

          IF EXISTS (
            SELECT 1 FROM shared.corporate_actions
            GROUP BY underlying_id, action_type, effective_date, known_at_ts_utc
            HAVING COUNT(*) > 1
          ) THEN
            RAISE EXCEPTION
              'Cannot downgrade 0006: duplicate corporate-action rows prevent restoring prior '
              'UNIQUE key.';
          END IF;
        END $$;
        """
    )

    # Restore corporate_actions.
    op.execute(
        """
        ALTER TABLE shared.corporate_actions
          DROP CONSTRAINT IF EXISTS uq_corporate_actions_key_known,
          DROP CONSTRAINT IF EXISTS chk_corporate_actions_ratio_den,
          DROP CONSTRAINT IF EXISTS chk_corporate_actions_ratio_num,
          DROP CONSTRAINT IF EXISTS chk_corporate_actions_action_type,
          DROP CONSTRAINT IF EXISTS chk_corporate_actions_status,
          DROP CONSTRAINT IF EXISTS chk_corporate_actions_key_nonempty,
          DROP COLUMN corporate_action_key,
          DROP COLUMN status,
          ADD UNIQUE (underlying_id, action_type, effective_date, known_at_ts_utc);
        """
    )

    # Restore F4.
    op.execute("DROP INDEX IF EXISTS shared.idx_option_contracts_hist_lookup;")
    op.execute("DROP INDEX IF EXISTS shared.idx_underlyings_hist_lookup;")
    op.execute(
        """
        ALTER TABLE shared.underlyings
          DROP CONSTRAINT IF EXISTS chk_underlyings_effective_dates;
        """
    )

    # Restore F3 & F9.
    op.execute("DROP FUNCTION IF EXISTS system.ensure_partition_range(DATE, DATE);")
    op.execute(_PRIOR_ENSURE_MONTHLY_PARTITIONS)
    op.execute(
        "ALTER FUNCTION system.ensure_monthly_partitions(DATE, INT) OWNER TO app_schema_owner;"
    )
    op.execute("REVOKE ALL ON FUNCTION system.ensure_monthly_partitions(DATE, INT) FROM PUBLIC;")
    op.execute(
        "GRANT EXECUTE ON FUNCTION system.ensure_monthly_partitions(DATE, INT) TO app_worker;"
    )

    # Restore F7 & F6.
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES FOR ROLE app_schema_owner IN SCHEMA shared
          GRANT SELECT, INSERT ON TABLES TO app_worker;
        """
    )
    op.execute("GRANT UPDATE ON system.outbox_events TO app_relay;")

    # Restore F1/F2.
    op.execute("DROP INDEX IF EXISTS system.idx_outbox_processing_lease;")
    op.execute(
        """
        ALTER TABLE system.outbox_events
          DROP CONSTRAINT IF EXISTS chk_outbox_events_lease,
          DROP CONSTRAINT IF EXISTS chk_outbox_events_status,
          DROP COLUMN lease_token,
          DROP COLUMN locked_by,
          DROP COLUMN locked_until_utc,
          ADD CONSTRAINT outbox_events_status_check
            CHECK (status IN ('PENDING', 'PUBLISHED', 'DEAD_LETTER'));
        """
    )
