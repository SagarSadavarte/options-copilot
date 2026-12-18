"""PostgreSQL monthly partition maintainer adapter (REQ-019, design.md §9, T-017)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_COUNT_FUTURE_PARTITIONS_SQL = text(
    """
    SELECT COUNT(*)
    FROM pg_inherits i
    JOIN pg_class c ON c.oid = i.inhrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = CAST(:schema_name AS text)
      AND i.inhparent = format(
            '%I.%I',
            CAST(:schema_name AS text),
            CAST(:table_name AS text)
          )::regclass
      AND c.relname ~ '^[a-z_]+_[0-9]{4}_[0-9]{2}$'
      AND to_date(right(c.relname, 7), 'YYYY_MM')
          > date_trunc('month', CAST(:ref_date AS date))::date
    """
)


class PostgresPartitionMaintainer:
    """Async PostgreSQL implementation of core.ports.persistence.PartitionMaintainer."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def ensure_future_partitions(self, ref_date: date, months_ahead: int = 3) -> list[str]:
        """Create current month + ``months_ahead`` monthly partitions (idempotent)."""
        if isinstance(months_ahead, bool) or not isinstance(months_ahead, int) or months_ahead < 0:
            raise ValueError("months_ahead must be a non-negative integer")
        result = await self._session.execute(
            text(
                "SELECT system.ensure_monthly_partitions("
                "CAST(:ref_date AS date), CAST(:months_ahead AS integer))"
            ),
            {"ref_date": ref_date, "months_ahead": months_ahead},
        )
        created = result.scalar_one()
        return list(created or [])

    async def ensure_partition_range(self, start_date: date, end_date: date) -> list[str]:
        """Create monthly partitions across the inclusive ``start_date..end_date`` range."""
        result = await self._session.execute(
            text(
                "SELECT system.ensure_partition_range("
                "CAST(:start_date AS date), CAST(:end_date AS date))"
            ),
            {"start_date": start_date, "end_date": end_date},
        )
        created = result.scalar_one()
        return [str(name) for name in (created or ())]

    async def count_future_partitions(
        self, table_schema: str, table_name: str, ref_date: date
    ) -> int:
        """Count child monthly partitions strictly after ``ref_date``'s month."""
        result = await self._session.execute(
            _COUNT_FUTURE_PARTITIONS_SQL,
            {
                "schema_name": table_schema,
                "table_name": table_name,
                "ref_date": ref_date,
            },
        )
        return int(result.scalar_one() or 0)
