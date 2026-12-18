"""Partition maintenance use case (REQ-019, design.md §9, T-017)."""

from __future__ import annotations

from collections.abc import Callable

from options_copilot.core.ports.clock import Clock
from options_copilot.core.ports.persistence import PartitionMaintainer, UnitOfWork


class PartitionMaintenanceUseCase[TUow: UnitOfWork]:
    """Ensures current + future monthly partitions exist using an injected Clock."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], TUow],
        maintainer_factory: Callable[[TUow], PartitionMaintainer],
        clock: Clock,
        months_ahead: int = 3,
        on_partition_count: Callable[[str, int], None] | None = None,
    ) -> None:
        if isinstance(months_ahead, bool) or not isinstance(months_ahead, int) or months_ahead < 0:
            raise ValueError("months_ahead must be a non-negative integer")
        self._uow_factory = uow_factory
        self._maintainer_factory = maintainer_factory
        self._clock = clock
        self._months_ahead = months_ahead
        self._on_partition_count = on_partition_count

    async def execute(self, *, months_ahead: int | None = None) -> list[str]:
        """Run idempotent monthly partition creation and commit the unit of work."""
        horizon = self._months_ahead if months_ahead is None else months_ahead
        if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 0:
            raise ValueError("months_ahead must be a non-negative integer")

        ref_date = self._clock.today_utc()
        async with self._uow_factory() as uow:
            maintainer = self._maintainer_factory(uow)
            created = await maintainer.ensure_future_partitions(ref_date, horizon)
            await uow.commit()
            if self._on_partition_count is not None:
                for schema_name, table_name in (
                    ("shared", "chain_snapshots"),
                    ("system", "audit_log"),
                ):
                    count = await maintainer.count_future_partitions(
                        schema_name, table_name, ref_date
                    )
                    self._on_partition_count(table_name, count)
            return created
