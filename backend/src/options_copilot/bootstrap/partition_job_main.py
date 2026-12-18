"""Monthly partition maintenance job entrypoint (design.md §9, T-023)."""

from __future__ import annotations

import asyncio
import os

import structlog

from options_copilot.bootstrap.container import build_container
from options_copilot.bootstrap.settings import Settings


async def run_partition_job(
    settings: Settings,
    *,
    set_global_otel: bool = False,
) -> list[str]:
    """Ensure current + future monthly partitions exist, then shut down cleanly."""
    container = build_container(settings, set_global_otel=set_global_otel)
    log = structlog.get_logger("options_copilot.partition_job")
    try:
        created = await container.partition_maintenance.execute()
        log.info("partition_maintenance_completed", created_partitions=created)
        return created
    finally:
        await container.shutdown()


def main() -> None:
    os.environ.setdefault("SERVICE_NAME", "options-copilot-partition-job")
    asyncio.run(run_partition_job(Settings(), set_global_otel=True))  # type: ignore[call-arg]


if __name__ == "__main__":
    main()
