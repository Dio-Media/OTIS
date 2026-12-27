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

from datetime import date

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