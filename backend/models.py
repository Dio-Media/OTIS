from datetime import datetime
from decimal import Decimal
from sqlalchemy import Identity

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Instrument(Base):
    __tablename__ = "instruments"

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    asset_type: Mapped[str] = mapped_column(String(30), default="stock")


class PriceBar(Base):
    __tablename__ = "price_bars"

    id: Mapped[int] = mapped_column(
    BigInteger,
    Identity(),
    primary_key=True,
)
    instrument_id: Mapped[int] = mapped_column(
        ForeignKey("instruments.id"), index=True
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    timeframe: Mapped[str] = mapped_column(String(10))

    open: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    high: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    low: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    volume: Mapped[int | None] = mapped_column(BigInteger)
    
    __table_args__ = (
    UniqueConstraint(
        "instrument_id",
        "timestamp",
        "timeframe",
        name="uq_price_bar",
    ),
)



class OptionContract(Base):
    __tablename__ = "option_contracts"

    id: Mapped[int] = mapped_column(
    BigInteger,
    Identity(),
    primary_key=True,
)

    instrument_id: Mapped[int] = mapped_column(
        ForeignKey("instruments.id"), index=True
    )

    contract_symbol: Mapped[str] = mapped_column(
        String(40), unique=True, index=True
    )

    expiration: Mapped[datetime] = mapped_column(Date)
    option_type: Mapped[str] = mapped_column(String(4))
    strike: Mapped[Decimal] = mapped_column(Numeric(18, 6))


class OptionQuote(Base):
    __tablename__ = "option_quotes"

    id: Mapped[int] = mapped_column(
    BigInteger,
    Identity(),
    primary_key=True,
)

    contract_id: Mapped[int] = mapped_column(
        ForeignKey("option_contracts.id"), index=True
    )

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    bid: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    ask: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    last_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))

    volume: Mapped[int | None] = mapped_column(BigInteger)
    open_interest: Mapped[int | None] = mapped_column(BigInteger)

    implied_volatility: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 8)
    )

    quote_quality: Mapped[str | None] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default="Yahoo Finance",
    )

    collection_id: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
    )

    __table_args__ = (
        Index(
            "ix_option_quotes_contract_time",
            "contract_id",
            "timestamp",
        ),
        UniqueConstraint(
            "contract_id",
            "collection_id",
            name="uq_option_quote_collection",
        ),
    )