from sqlalchemy import select
from sqlalchemy.orm import Session

from database import engine
from models import Instrument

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
        session.commit()
        session.refresh(instrument)

    print("Instrument ID:", instrument.id)
    print("Symbol:", instrument.symbol)
    print("Name:", instrument.name)
    print("Asset type:", instrument.asset_type)