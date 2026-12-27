from datetime import datetime, timezone
import logging

import exchange_calendars as xcals
from apscheduler.schedulers.blocking import BlockingScheduler

from batch_ingestion import ingest_options


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("OTIS.Scheduler")

calendar = xcals.get_calendar("XNYS")


def market_is_open():
    """Check whether NYSE is currently in a trading session."""
    now = datetime.now(timezone.utc)

    return calendar.is_open_on_minute(
        now,
        ignore_breaks=False,
    )


def collect_market_data():
    """Collect options data only when the market is open."""

    if not market_is_open():
        logger.info("NYSE closed. Skipping collection.")
        return

    logger.info("NYSE open. Starting SPY collection.")

    try:
        ingest_options(symbol="SPY", limit=50)
        logger.info("SPY collection completed successfully.")

    except Exception:
        logger.exception("SPY collection failed.")


def main():
    scheduler = BlockingScheduler(timezone="America/New_York")

    scheduler.add_job(
        collect_market_data,
        trigger="interval",
        minutes=5,
        id="otis_spy_collection",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
    )

    logger.info("OTIS collection scheduler initialized.")
    logger.info("Collection interval: 5 minutes.")
    logger.info("Market calendar: NYSE (XNYS).")

    scheduler.start()


if __name__ == "__main__":
    main()