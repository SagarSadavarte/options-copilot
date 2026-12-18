"""Outbox relay worker entrypoint (design.md §10, T-023)."""

from __future__ import annotations

import asyncio

import structlog

from options_copilot.application.outbox_relay import sanitize_error
from options_copilot.bootstrap.container import build_container
from options_copilot.bootstrap.settings import Settings


async def run_relay(settings: Settings, *, max_cycles: int | None = None) -> None:
    """Poll the transactional outbox until cancelled or ``max_cycles`` completes."""
    container = build_container(settings)
    log = structlog.get_logger("options_copilot.relay")
    cycles = 0
    try:
        while max_cycles is None or cycles < max_cycles:
            cycles += 1
            try:
                processed = await container.outbox_relay.poll_once()
            except Exception as exc:
                log.error(
                    "outbox_relay_poll_failed",
                    error=sanitize_error(f"{type(exc).__name__}: {exc}"),
                )
                processed = 0
            if processed < settings.outbox_batch_size and (
                max_cycles is None or cycles < max_cycles
            ):
                await asyncio.sleep(settings.outbox_poll_interval_seconds)
    finally:
        await container.shutdown()


def main() -> None:
    asyncio.run(run_relay(Settings()))  # type: ignore[call-arg]


if __name__ == "__main__":
    main()
