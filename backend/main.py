from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import re
import yfinance as yf
from fastapi import HTTPException
import pandas as pd
import math
from data_quality import validate_contract
from database import check_postgres, check_redis
from fastapi.responses import JSONResponse
from datetime import datetime
from fastapi import Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import engine
from models import Instrument, OptionContract, OptionQuote
from sqlalchemy import func
from datetime import date

CANDLE_PERIODS = {
    "1m": {"1d", "5d"},
    "5m": {"1d", "5d", "1mo"},
    "15m": {"1d", "5d", "1mo"},
    "1h": {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y"},
    "1d": {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"},
    "1wk": {"1mo", "3mo", "6mo", "1y", "2y", "5y"},
}

app = FastAPI(
    title="OTIS Trading API",
    description="Options Trading Intelligence System",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "application": "OTIS",
        "status": "online",
        "message": "OTIS Backend is running"
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "backend": "FastAPI",
        "version": "0.1.0"
    }

@app.get("/api/market/{symbol}")
def get_market_data(symbol: str):
    symbol = symbol.strip().upper()

    # Validate ticker symbols before requesting data
    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise HTTPException(
            status_code=400,
            detail="Invalid ticker symbol"
        )

    try:
        ticker = yf.Ticker(symbol)

        # Retrieve recent daily market data
        history = ticker.history(period="5d", interval="1d")

        if history.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No market data found for {symbol}"
            )

        latest = history.iloc[-1]

        return {
            "symbol": symbol,
            "price": round(float(latest["Close"]), 2),
            "open": round(float(latest["Open"]), 2),
            "high": round(float(latest["High"]), 2),
            "low": round(float(latest["Low"]), 2),
            "volume": int(latest["Volume"]),
            "date": history.index[-1].isoformat(),
            "currency": ticker.fast_info.currency,
            "source": "Yahoo Finance",
            "interval": "1d"
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Market data error for {symbol}: {error}")
        raise HTTPException(
            status_code=502,
            detail="Market data provider unavailable"
        )

@app.get("/api/options/{symbol}/expirations")
def get_option_expirations(symbol: str):
    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise HTTPException(
            status_code=400,
            detail="Invalid ticker symbol"
        )

    try:
        ticker = yf.Ticker(symbol)

        expirations = list(ticker.options)

        if not expirations:
            raise HTTPException(
                status_code=404,
                detail=f"No option expirations found for {symbol}"
            )

        return {
            "symbol": symbol,
            "expirations": expirations,
            "count": len(expirations),
            "source": "Yahoo Finance"
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Options expiration error for {symbol}: {error}")
        raise HTTPException(
            status_code=502,
            detail="Options data provider unavailable"
        )

@app.get("/api/market/{symbol}/candles")
def get_market_candles(
    symbol: str,
    period: str = "6mo",
    interval: str = "1d",
):
    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise HTTPException(
            status_code=400,
            detail="Invalid ticker symbol"
        )

    if period not in CANDLE_PERIODS.get(interval, set()):
        raise HTTPException(
            status_code=400,
            detail="Unsupported period and interval combination"
        )

    try:
        history = yf.Ticker(symbol).history(
            period=period,
            interval=interval
        )

        # Skip incomplete rows, which would break the chart and the JSON
        if not history.empty:
            history = history.dropna(
                subset=["Open", "High", "Low", "Close"]
            ).sort_index()

        if history.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No candle data found for {symbol}"
            )

        intraday = interval in {"1m", "5m", "15m", "1h"}
        candles = []

        for timestamp, row in history.iterrows():
            candles.append({
                # Lightweight Charts time: UNIX seconds or YYYY-MM-DD
                "time": (
                    int(timestamp.timestamp())
                    if intraday
                    else timestamp.date().isoformat()
                ),
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": (
                    int(row["Volume"])
                    if not pd.isna(row["Volume"])
                    else None
                ),
            })

        return {
            "symbol": symbol,
            "period": period,
            "interval": interval,
            "count": len(candles),
            "candles": candles,
            "source": "Yahoo Finance"
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Candle data error for {symbol}: {error}")
        raise HTTPException(
            status_code=502,
            detail="Market data provider unavailable"
        )

@app.get("/api/options/{symbol}/chain")
def get_options_chain(symbol: str, expiration: str):
    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise HTTPException(
            status_code=400,
            detail="Invalid ticker symbol"
        )

    try:
        expiration_date = date.fromisoformat(expiration)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Expiration must use YYYY-MM-DD format"
        )

    try:
        ticker = yf.Ticker(symbol)

        available_expirations = ticker.options

        if expiration_date.isoformat() not in available_expirations:
            raise HTTPException(
                status_code=404,
                detail="Expiration not available for this symbol"
            )

        chain = ticker.option_chain(expiration)

        def format_contracts(dataframe):
            contracts = []

            def safe_float(value):
                if pd.isna(value):
                    return None

                number = float(value)

                if not math.isfinite(number):
                    return None

                return number

            def safe_int(value):
                if pd.isna(value):
                    return None

                number = float(value)

                if not math.isfinite(number):
                    return None

                return int(number)

            for _, row in dataframe.iterrows():
                contract = {
                    "contractSymbol": str(row["contractSymbol"]),
                    "strike": safe_float(row["strike"]),
                    "lastPrice": safe_float(row["lastPrice"]),
                    "bid": safe_float(row["bid"]),
                    "ask": safe_float(row["ask"]),
                    "volume": safe_int(row["volume"]),
                    "openInterest": safe_int(row["openInterest"]),
                    "impliedVolatility": safe_float(
                        row["impliedVolatility"]
                    ),
                    "inTheMoney": (
                        bool(row["inTheMoney"])
                        if not pd.isna(row["inTheMoney"])
                        else None
                    )
                }

                # Run the OTIS data-quality engine.
                quality_report = validate_contract(contract)

                # Attach quality information to the contract.
                contract["quality"] = quality_report

                contracts.append(contract)

            return contracts

        return {
            "symbol": symbol,
            "expiration": expiration,
            "calls": format_contracts(chain.calls),
            "puts": format_contracts(chain.puts),
            "source": "Yahoo Finance"
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Options chain error for {symbol}: {error}")
        raise HTTPException(
            status_code=502,
            detail="Options data provider unavailable"
        )
    
@app.get("/api/database/health")
def database_health():
    services = {}

    try:
        services["postgresql"] = (
            "connected" if check_postgres() else "disconnected"
        )
    except Exception:
        services["postgresql"] = "disconnected"

    try:
        services["redis"] = (
            "connected" if check_redis() else "disconnected"
        )
    except Exception:
        services["redis"] = "disconnected"

    healthy = all(
        status == "connected"
        for status in services.values()
    )

    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "healthy" if healthy else "unhealthy",
            "services": services,
        },
    )

@app.get("/api/history/options/{symbol}")
def get_historical_options(
    symbol: str,
    contract_symbol: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
):
    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise HTTPException(
            status_code=400,
            detail="Invalid ticker symbol"
        )

    if start and end and start > end:
        raise HTTPException(
            status_code=400,
            detail="Start must be before end"
        )

    with Session(engine) as session:
        statement = (
            select(OptionQuote, OptionContract)
            .join(
                OptionContract,
                OptionQuote.contract_id == OptionContract.id
            )
            .join(
                Instrument,
                OptionContract.instrument_id == Instrument.id
            )
            .where(Instrument.symbol == symbol)
        )

        if contract_symbol:
            statement = statement.where(
                OptionContract.contract_symbol == contract_symbol
            )

        if start:
            statement = statement.where(
                OptionQuote.timestamp >= start
            )

        if end:
            statement = statement.where(
                OptionQuote.timestamp <= end
            )

        statement = (
            statement
            .order_by(
                OptionQuote.timestamp.desc(),
                OptionQuote.id.desc()
            )
            .limit(limit)
            .offset(offset)
        )

        results = session.execute(statement).all()

        quotes = []

        for quote, contract in results:
            quotes.append({
                "contractSymbol": contract.contract_symbol,
                "timestamp": quote.timestamp.isoformat(),
                "bid": float(quote.bid) if quote.bid is not None else None,
                "ask": float(quote.ask) if quote.ask is not None else None,
                "lastPrice": (
                    float(quote.last_price)
                    if quote.last_price is not None
                    else None
                ),
                "volume": quote.volume,
                "openInterest": quote.open_interest,
                "impliedVolatility": (
                    float(quote.implied_volatility)
                    if quote.implied_volatility is not None
                    else None
                ),
                "quoteQuality": quote.quote_quality,
                "source": quote.source,
                "collectionId": quote.collection_id,
            })

    return {
        "symbol": symbol,
        "count": len(quotes),
        "limit": limit,
        "offset": offset,
        "quotes": quotes,
    }

@app.get("/api/history/collections")
def get_collection_history(
    limit: int = Query(default=50, ge=1, le=500)
):
    with Session(engine) as session:
        statement = (
            select(
                OptionQuote.collection_id,
                OptionQuote.source,
                func.count(OptionQuote.id).label("quote_count"),
                func.min(OptionQuote.timestamp).label("started_at"),
                func.max(OptionQuote.timestamp).label("latest_at"),
            )
            .where(OptionQuote.collection_id.is_not(None))
            .group_by(
                OptionQuote.collection_id,
                OptionQuote.source,
            )
            .order_by(func.max(OptionQuote.timestamp).desc())
            .limit(limit)
        )

        rows = session.execute(statement).all()

        collections = [
            {
                "collectionId": row.collection_id,
                "source": row.source,
                "quoteCount": row.quote_count,
                "startedAt": row.started_at.isoformat(),
                "latestAt": row.latest_at.isoformat(),
            }
            for row in rows
        ]

    return {
        "count": len(collections),
        "collections": collections,
    }

@app.get("/api/history/options/{symbol}/latest")
def get_latest_stored_options(
    symbol: str,
    limit: int = Query(default=100, ge=1, le=1000),
):
    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise HTTPException(
            status_code=400,
            detail="Invalid ticker symbol"
        )

    with Session(engine) as session:
        ranked_quotes = (
            select(
                OptionQuote.id.label("quote_id"),
                OptionQuote.contract_id,
                func.row_number().over(
                    partition_by=OptionQuote.contract_id,
                    order_by=(
                        OptionQuote.timestamp.desc(),
                        OptionQuote.id.desc(),
                    ),
                ).label("row_number"),
            )
            .subquery()
        )

        statement = (
            select(OptionQuote, OptionContract)
            .join(
                ranked_quotes,
                OptionQuote.id == ranked_quotes.c.quote_id,
            )
            .join(
                OptionContract,
                OptionQuote.contract_id == OptionContract.id,
            )
            .join(
                Instrument,
                OptionContract.instrument_id == Instrument.id,
            )
            .where(
                Instrument.symbol == symbol,
                ranked_quotes.c.row_number == 1,
            )
            .order_by(
                OptionQuote.timestamp.desc(),
                OptionQuote.id.desc(),
            )
            .limit(limit)
        )

        rows = session.execute(statement).all()

        quotes = []

        for quote, contract in rows:
            quotes.append({
                "contractSymbol": contract.contract_symbol,
                "timestamp": quote.timestamp.isoformat(),
                "bid": float(quote.bid) if quote.bid is not None else None,
                "ask": float(quote.ask) if quote.ask is not None else None,
                "lastPrice": (
                    float(quote.last_price)
                    if quote.last_price is not None
                    else None
                ),
                "volume": quote.volume,
                "openInterest": quote.open_interest,
                "impliedVolatility": (
                    float(quote.implied_volatility)
                    if quote.implied_volatility is not None
                    else None
                ),
                "quoteQuality": quote.quote_quality,
                "source": quote.source,
                "collectionId": quote.collection_id,
            })

    return {
        "symbol": symbol,
        "count": len(quotes),
        "quotes": quotes,
    }