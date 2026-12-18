"""Monthly partition maintenance job entrypoint (design.md §9, T-023)."""

from __future__ import annotations

import asyncio

import structlog

from options_copilot.bootstrap.container import build_container
from options_copilot.bootstrap.settings import Settings


async def run_partition_job(settings: Settings) -> list[str]:
    """Ensure current + future monthly partitions exist, then shut down cleanly."""
    container = build_container(settings)
    log = structlog.get_logger("options_copilot.partition_job")
    try:
        created = await container.partition_maintenance.execute()
        log.info("partition_maintenance_completed", created_partitions=created)
        return created
    finally:
        await container.shutdown()


def main() -> None:
    asyncio.run(run_partition_job(Settings()))  # type: ignore[call-arg]


if __name__ == "__main__":
    main()
