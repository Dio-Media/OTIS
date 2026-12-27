from datetime import datetime, timezone
from decimal import Decimal
import math

import yfinance as yf

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import engine
from models import Instrument, OptionContract, OptionQuote
from uuid import uuid4


def clean_decimal(value):
    if value is None:
        return None

    try:
        value = float(value)
        if not math.isfinite(value):
            return None
        return Decimal(str(value))
    except (ValueError, TypeError):
        return None


def clean_integer(value):
    if value is None:
        return None

    try:
        value = float(value)
        if not math.isfinite(value):
            return None
        return int(value)
    except (ValueError, TypeError):
        return None


def ingest_spy_options(limit=10):
    ticker = yf.Ticker("SPY")

    expiration = ticker.options[0]
    chain = ticker.option_chain(expiration)

    calls = chain.calls.head(limit)

    snapshot_time = datetime.now(timezone.utc)
    collection_id = str(uuid4())

    with Session(engine) as session:
        instrument = session.scalar(
            select(Instrument).where(Instrument.symbol == "SPY")
        )

        if instrument is None:
            instrument = Instrument(
                symbol="SPY",
                name="SPDR S&P 500 ETF Trust",
                asset_type="etf",
            )
            session.add(instrument)
            session.flush()

        inserted_quotes = 0

        for _, row in calls.iterrows():
            contract_symbol = str(row["contractSymbol"])

            contract = session.scalar(
                select(OptionContract).where(
                    OptionContract.contract_symbol == contract_symbol
                )
            )

            if contract is None:
                contract = OptionContract(
                    instrument_id=instrument.id,
                    contract_symbol=contract_symbol,
                    expiration=datetime.strptime(
                        expiration, "%Y-%m-%d"
                    ).date(),
                    option_type="call",
                    strike=clean_decimal(row["strike"]),
                )

                session.add(contract)
                session.flush()

            bid = clean_decimal(row.get("bid"))
            ask = clean_decimal(row.get("ask"))

            if bid is not None and ask is not None and bid > 0 and ask >= bid:
                quality = "Valid"
            elif ask is not None and ask > 0:
                quality = "Partial"
            else:
                quality = "Missing"

            quote = OptionQuote(
                contract_id=contract.id,
                timestamp=snapshot_time,
                bid=bid,
                ask=ask,
                last_price=clean_decimal(row.get("lastPrice")),
                volume=clean_integer(row.get("volume")),
                open_interest=clean_integer(row.get("openInterest")),
                implied_volatility=clean_decimal(
                    row.get("impliedVolatility")
                ),
                quote_quality=quality,
                source="Yahoo Finance",
                collection_id=collection_id,
            )

            session.add(quote)
            inserted_quotes += 1

        session.commit()

    print("Expiration:", expiration)
    print("Quotes inserted:", inserted_quotes)
    print("Snapshot time (UTC):", snapshot_time.isoformat())
    print("Collection ID:", collection_id)


if __name__ == "__main__":
    ingest_spy_options(limit=10)