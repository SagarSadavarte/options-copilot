"""Create shared canonical reference, lifecycle history, and append-only PIT tables.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Reference entities (lifecycle-column-only UPDATE via grant + trigger)
    op.execute(
        """
        CREATE TABLE shared.underlyings (
          underlying_id        UUID PRIMARY KEY,
          market_code          TEXT NOT NULL,
          ticker               TEXT NOT NULL,
          instrument_class     TEXT NOT NULL CHECK (instrument_class IN ('equity', 'etf', 'index')),
          currency             CHAR(3) NOT NULL,
          status               TEXT NOT NULL
                               CHECK (status IN ('active', 'delisted', 'merged', 'renamed')),
          effective_start_date DATE NOT NULL,
          effective_end_date   DATE NULL,
          predecessor_id       UUID NULL REFERENCES shared.underlyings(underlying_id),
          known_at_ts_utc      TIMESTAMPTZ NOT NULL,
          UNIQUE (market_code, ticker, effective_start_date)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE shared.underlyings_lifecycle_history (
          history_id           UUID PRIMARY KEY,
          underlying_id        UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
          old_status           TEXT NOT NULL,
          new_status           TEXT NOT NULL,
          old_effective_end    DATE NULL,
          new_effective_end    DATE NULL,
          old_predecessor_id   UUID NULL,
          new_predecessor_id   UUID NULL,
          old_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
          new_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
          recorded_at_ts_utc   TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE shared.option_contracts (
          contract_id          TEXT PRIMARY KEY,
          underlying_id        UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
          market_code          TEXT NOT NULL,
          option_type          TEXT NOT NULL CHECK (option_type IN ('call', 'put')),
          strike               NUMERIC(14, 4) NOT NULL CHECK (strike > 0),
          expiry_date          DATE NOT NULL,
          exercise_style       TEXT NOT NULL CHECK (exercise_style IN ('american', 'european')),
          settlement_type      TEXT NOT NULL CHECK (settlement_type IN ('cash', 'physical')),
          settlement_timing    TEXT NOT NULL CHECK (settlement_timing IN ('AM', 'PM')),
          multiplier           NUMERIC(12, 4) NOT NULL CHECK (multiplier > 0),
          status               TEXT NOT NULL
                               CHECK (status IN ('active', 'expired', 'adjusted', 'delisted')),
          is_standard          BOOLEAN NOT NULL DEFAULT TRUE,
          known_at_ts_utc      TIMESTAMPTZ NOT NULL
        );
        """
    )

    op.execute(
        """
        CREATE TABLE shared.option_contracts_lifecycle_history (
          history_id           UUID PRIMARY KEY,
          contract_id          TEXT NOT NULL REFERENCES shared.option_contracts(contract_id),
          old_status           TEXT NOT NULL,
          new_status           TEXT NOT NULL,
          old_is_standard      BOOLEAN NOT NULL,
          new_is_standard      BOOLEAN NOT NULL,
          old_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
          new_known_at_ts_utc  TIMESTAMPTZ NOT NULL,
          recorded_at_ts_utc   TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    # 2. Five append-only PIT tables (all carry known_at_ts_utc + UNIQUE(natural_key, known_at))
    op.execute(
        """
        CREATE TABLE shared.chain_snapshots (
          snapshot_id           UUID NOT NULL,
          contract_id           TEXT NOT NULL REFERENCES shared.option_contracts(contract_id),
          underlying_id         UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
          market_code           TEXT NOT NULL,
          as_of_date            DATE NOT NULL,
          as_of_ts_utc          TIMESTAMPTZ NOT NULL,
          known_at_ts_utc       TIMESTAMPTZ NOT NULL,
          bid                   NUMERIC(14, 6) NULL,
          ask                   NUMERIC(14, 6) NULL,
          last                  NUMERIC(14, 6) NULL,
          close                 NUMERIC(14, 6) NULL,
          mark                  NUMERIC(14, 6) NULL,
          volume                BIGINT NULL CHECK (volume >= 0),
          open_interest         BIGINT NULL CHECK (open_interest >= 0),
          underlying_price      NUMERIC(14, 6) NOT NULL CHECK (underlying_price > 0),
          iv                    NUMERIC(10, 6) NULL,
          iv_status             TEXT NOT NULL CHECK (
                                  iv_status IN (
                                    'PENDING', 'VALID', 'INVALID',
                                    'BELOW_INTRINSIC', 'NO_CONVERGENCE'
                                  )
                                ),
          delta                 NUMERIC(10, 6) NULL,
          gamma                 NUMERIC(12, 8) NULL,
          theta                 NUMERIC(12, 6) NULL,
          vega                  NUMERIC(12, 6) NULL,
          rho                   NUMERIC(12, 6) NULL,
          pricing_model_version TEXT NULL,
          data_source           TEXT NOT NULL,
          delay_minutes         INTEGER NOT NULL CHECK (delay_minutes >= 0),
          market_data_hash      TEXT NOT NULL,
          PRIMARY KEY (snapshot_id, as_of_date),
          UNIQUE (contract_id, as_of_date, known_at_ts_utc)
        ) PARTITION BY RANGE (as_of_date);
        """
    )

    op.execute(
        """
        CREATE INDEX idx_chain_snapshots_mkt_und_date
          ON shared.chain_snapshots (market_code, underlying_id, as_of_date);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_chain_snapshots_contract_date_known
          ON shared.chain_snapshots (contract_id, as_of_date, known_at_ts_utc DESC);
        """
    )

    op.execute(
        """
        CREATE TABLE shared.corporate_actions (
          action_id          UUID PRIMARY KEY,
          underlying_id      UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
          market_code        TEXT NOT NULL,
          action_type        TEXT NOT NULL,
          effective_date     DATE NOT NULL,
          ratio_numerator    NUMERIC(18, 6) NULL,
          ratio_denominator  NUMERIC(18, 6) NULL,
          details            JSONB NOT NULL DEFAULT '{}'::jsonb,
          known_at_ts_utc    TIMESTAMPTZ NOT NULL,
          UNIQUE (underlying_id, action_type, effective_date, known_at_ts_utc)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE shared.corporate_events (
          event_id           UUID PRIMARY KEY,
          underlying_id      UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
          market_code        TEXT NOT NULL,
          event_type         TEXT NOT NULL CHECK (event_type IN ('earnings', 'ex_dividend')),
          fiscal_period      TEXT NOT NULL,
          event_date         DATE NOT NULL,
          status             TEXT NOT NULL
                             CHECK (status IN ('scheduled', 'confirmed', 'cancelled')),
          timing             TEXT NULL CHECK (timing IN ('BMO', 'AMC', 'INTRADAY', 'UNKNOWN')),
          details            JSONB NOT NULL DEFAULT '{}'::jsonb,
          known_at_ts_utc    TIMESTAMPTZ NOT NULL,
          UNIQUE (underlying_id, event_type, fiscal_period, known_at_ts_utc)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE shared.dividends (
          dividend_id        UUID PRIMARY KEY,
          underlying_id      UUID NOT NULL REFERENCES shared.underlyings(underlying_id),
          market_code        TEXT NOT NULL,
          declaration_id     TEXT NOT NULL,
          ex_date            DATE NOT NULL,
          dividend_type      TEXT NOT NULL CHECK (dividend_type IN ('regular', 'special')),
          status             TEXT NOT NULL CHECK (status IN ('declared', 'cancelled')),
          pay_date           DATE NULL,
          amount             NUMERIC(14, 6) NOT NULL CHECK (amount >= 0),
          currency           CHAR(3) NOT NULL,
          known_at_ts_utc    TIMESTAMPTZ NOT NULL,
          UNIQUE (underlying_id, declaration_id, known_at_ts_utc)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE shared.risk_free_curves (
          curve_point_id       UUID PRIMARY KEY,
          market_code          TEXT NOT NULL,
          as_of_date           DATE NOT NULL,
          tenor                TEXT NOT NULL,
          rate                 NUMERIC(10, 6) NOT NULL,
          source               TEXT NOT NULL,
          day_count_convention TEXT NOT NULL CHECK (
                                 day_count_convention IN (
                                   'ACT/365F', 'ACT/360', 'ACT/ACT', 'ACT/252'
                                 )
                               ),
          known_at_ts_utc      TIMESTAMPTZ NOT NULL,
          UNIQUE (market_code, as_of_date, tenor, source, known_at_ts_utc)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS shared.risk_free_curves;")
    op.execute("DROP TABLE IF EXISTS shared.dividends;")
    op.execute("DROP TABLE IF EXISTS shared.corporate_events;")
    op.execute("DROP TABLE IF EXISTS shared.corporate_actions;")
    op.execute("DROP TABLE IF EXISTS shared.chain_snapshots CASCADE;")
    op.execute("DROP TABLE IF EXISTS shared.option_contracts_lifecycle_history;")
    op.execute("DROP TABLE IF EXISTS shared.option_contracts;")
    op.execute("DROP TABLE IF EXISTS shared.underlyings_lifecycle_history;")
    op.execute("DROP TABLE IF EXISTS shared.underlyings;")
