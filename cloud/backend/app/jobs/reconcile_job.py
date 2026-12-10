"""Scheduled webhook-reconciliation worker (spec part 16).

Run on a timer, e.g. every minute:

    python -m app.jobs.reconcile_job

It drains pending webhook events in bounded batches. Reconciliation is
idempotent and order-tolerant, so this is safe to run concurrently with the API
and safe to re-run. It is the catch-up path for events the API accepted but has
not yet processed, and for transient failures that need a retry.
"""

from __future__ import annotations

import asyncio
import logging
import sys

from app.config import get_settings
from app.db import get_engine, get_sessionmaker
from app.services.reconcile import ProcessOutcome, process_pending_events

logger = logging.getLogger("zipagent.jobs.reconcile")


async def run_once() -> ProcessOutcome:
    settings = get_settings()
    try:
        async with get_sessionmaker()() as session:
            try:
                outcome = await process_pending_events(
                    session, max_attempts=settings.webhook_max_attempts
                )
                await session.commit()
            except Exception:
                await session.rollback()
                raise
    finally:
        # Dispose the engine so asyncpg connections close cleanly on exit.
        await get_engine().dispose()
    logger.info(
        "reconcile pass: processed=%d failed=%d dead_lettered=%d",
        outcome.processed,
        outcome.failed,
        outcome.dead_lettered,
    )
    return outcome


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    outcome = asyncio.run(run_once())
    # Non-zero exit when events dead-lettered this pass, so cron/K8s can alert.
    if outcome.dead_lettered > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
