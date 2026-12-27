from datetime import datetime, timezone
from decimal import Decimal
import math

import yfinance as yf

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import engine
from models import Instrument, OptionContract, OptionQuote


def clean_decimal(value):
    try:
        if value is None:
            return None
        number = float(value)
        return Decimal(str(number)) if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def clean_integer(value):
    try:
        if value is None:
            return None
        number = float(value)
        return int(number) if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def ingest_options(symbol="SPY", limit=50):
    symbol = symbol.upper()
    ticker = yf.Ticker(symbol)

    expiration = ticker.options[0]
    chain = ticker.option_chain(expiration)

    calls = chain.calls.head(limit)
    snapshot_time = datetime.now(timezone.utc)

    symbols = calls["contractSymbol"].tolist()

    with Session(engine) as session:
        instrument = session.scalar(
            select(Instrument).where(Instrument.symbol == symbol)
        )

        if instrument is None:
            instrument = Instrument(
                symbol=symbol,
                asset_type="etf",
            )
            session.add(instrument)
            session.flush()

        existing_contracts = session.scalars(
            select(OptionContract).where(
                OptionContract.contract_symbol.in_(symbols)
            )
        ).all()

        contract_map = {
            contract.contract_symbol: contract
            for contract in existing_contracts
        }

        new_contracts = []

        for _, row in calls.iterrows():
            contract_symbol = str(row["contractSymbol"])

            if contract_symbol not in contract_map:
                contract = OptionContract(
                    instrument_id=instrument.id,
                    contract_symbol=contract_symbol,
                    expiration=datetime.strptime(
                        expiration, "%Y-%m-%d"
                    ).date(),
                    option_type="call",
                    strike=clean_decimal(row["strike"]),
                )

                new_contracts.append(contract)
                contract_map[contract_symbol] = contract

        if new_contracts:
            session.add_all(new_contracts)
            session.flush()

        quotes = []

        for _, row in calls.iterrows():
            contract = contract_map[str(row["contractSymbol"])]

            bid = clean_decimal(row.get("bid"))
            ask = clean_decimal(row.get("ask"))

            if bid is not None and ask is not None and bid > 0 and ask >= bid:
                quality = "Valid"
            elif ask is not None and ask > 0:
                quality = "Partial"
            else:
                quality = "Missing"

            quotes.append(
                OptionQuote(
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
                )
            )

        session.add_all(quotes)
        session.commit()

    print("Symbol:", symbol)
    print("Expiration:", expiration)
    print("Contracts processed:", len(symbols))
    print("New contracts:", len(new_contracts))
    print("Quotes inserted:", len(quotes))
    print("Snapshot time:", snapshot_time.isoformat())


if __name__ == "__main__":
    ingest_options(symbol="SPY", limit=50)
    