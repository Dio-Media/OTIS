import json
from datetime import datetime, timezone

import yfinance as yf

from database import redis_client


CACHE_TTL_SECONDS = 60


def get_options_chain(symbol="SPY", expiration=None):
    symbol = symbol.upper()
    ticker = yf.Ticker(symbol)

    if expiration is None:
        expiration = ticker.options[0]

    cache_key = f"otis:options:{symbol}:{expiration}"

    cached = redis_client.get(cache_key)

    if cached is not None:
        print("CACHE HIT")
        return json.loads(cached)

    print("CACHE MISS - Fetching Yahoo Finance")

    chain = ticker.option_chain(expiration)

    calls = chain.calls.where(chain.calls.notna(), None)
    puts = chain.puts.where(chain.puts.notna(), None)

    result = {
        "symbol": symbol,
        "expiration": expiration,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "calls": calls.to_dict(orient="records"),
        "puts": puts.to_dict(orient="records"),
    }

    redis_client.setex(
        cache_key,
        CACHE_TTL_SECONDS,
        json.dumps(result, default=str),
    )

    return result


if __name__ == "__main__":
    first = get_options_chain("SPY")
    print("First request:", len(first["calls"]), "calls")

    second = get_options_chain("SPY")
    print("Second request:", len(second["calls"]), "calls")