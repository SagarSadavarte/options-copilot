"""Create system outbox_events, processed_events, and partitioned audit_log tables.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE system.outbox_events (
          event_id            UUID PRIMARY KEY,
          tenant_id           UUID NULL,
          aggregate_type      TEXT NOT NULL,
          aggregate_id        TEXT NOT NULL,
          event_type          TEXT NOT NULL,
          event_version       INTEGER NOT NULL CHECK (event_version >= 1),
          payload             JSONB NOT NULL,
          headers             JSONB NOT NULL DEFAULT '{}'::jsonb,
          occurred_at_utc     TIMESTAMPTZ NOT NULL,
          status              TEXT NOT NULL
                              CHECK (status IN ('PENDING', 'PUBLISHED', 'DEAD_LETTER')),
          attempts            INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
          next_attempt_at_utc TIMESTAMPTZ NOT NULL,
          published_at_utc    TIMESTAMPTZ NULL,
          last_error          TEXT NULL
        );
        """
    )

    op.execute(
        """
        CREATE INDEX idx_outbox_pending_poll
          ON system.outbox_events (next_attempt_at_utc, occurred_at_utc)
          WHERE status = 'PENDING';
        """
    )

    op.execute(
        """
        CREATE TABLE system.processed_events (
          event_id          UUID NOT NULL,
          consumer_name     TEXT NOT NULL,
          processed_at_utc  TIMESTAMPTZ NOT NULL,
          PRIMARY KEY (event_id, consumer_name)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE system.audit_log (
          audit_id                UUID NOT NULL,
          timestamp_utc           TIMESTAMPTZ NOT NULL,
          category                TEXT NOT NULL,
          tenant_id               UUID NULL,
          user_sub                TEXT NULL,
          correlation_id          TEXT NULL,
          market_code             TEXT NULL,
          profile_version         TEXT NULL,
          feature_version         TEXT NULL,
          agent_name              TEXT NULL,
          provider                TEXT NULL,
          model_id                TEXT NULL,
          model_version           TEXT NULL,
          provider_request_id     TEXT NULL,
          prompt_template_id      TEXT NULL,
          prompt_version          TEXT NULL,
          prompt_hash             TEXT NULL,
          rubric_version          TEXT NULL,
          deterministic_input_ref TEXT NULL,
          output_hash             TEXT NULL,
          verdict                 TEXT NULL,
          triggered_rules         JSONB NULL,
          usage_tokens            JSONB NULL,
          latency_ms              INTEGER NULL,
          status                  TEXT NULL,
          details                 JSONB NOT NULL DEFAULT '{}'::jsonb,
          PRIMARY KEY (audit_id, timestamp_utc)
        ) PARTITION BY RANGE (timestamp_utc);
        """
    )

    op.execute(
        """
        CREATE INDEX idx_audit_log_feature_version
          ON system.audit_log (feature_version)
          WHERE feature_version IS NOT NULL;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS system.audit_log CASCADE;")
    op.execute("DROP TABLE IF EXISTS system.processed_events;")
    op.execute("DROP TABLE IF EXISTS system.outbox_events;")
