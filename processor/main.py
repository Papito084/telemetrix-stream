"""
Telemetrix Processor — entry point.

Starts the ProcessorService and wires up graceful shutdown on SIGTERM/SIGINT.
"""
from __future__ import annotations

import asyncio
import signal

from loguru import logger

from processor.consumer import ProcessorService


async def _async_main() -> None:
    service = ProcessorService()
    loop = asyncio.get_running_loop()

    def _handle_signal() -> None:
        logger.info("Shutdown signal received.")
        service.request_shutdown()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _handle_signal)
        except NotImplementedError:
            signal.signal(sig, lambda _s, _f: _handle_signal())

    await service.start()


if __name__ == "__main__":
    asyncio.run(_async_main())
