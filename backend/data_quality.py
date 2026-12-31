import math
from typing import Optional


def safe_number(value) -> Optional[float]:
    """Convert a value to a finite float, or return None."""
    try:
        if value is None:
            return None

        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError, OverflowError):
        return None


def classify_quote(bid, ask, max_spread_pct=10.0):
    """
    Classify an options quote using bid/ask prices.

    Spread percentage = (ask - bid) / midpoint * 100
    """

    bid = safe_number(bid)
    ask = safe_number(ask)

    if bid is None or ask is None:
        return {
            "quality": "Missing",
            "spreadPercent": None,
            "reason": "Bid or ask is missing or non-finite"
        }

    if bid < 0 or ask < 0 or ask < bid:
        return {
            "quality": "Invalid",
            "spreadPercent": None,
            "reason": "Negative or crossed bid/ask quote"
        }

    if bid == 0 or ask == 0:
        return {
            "quality": "Missing",
            "spreadPercent": None,
            "reason": "No usable two-sided quote"
        }

    midpoint = (bid + ask) / 2
    spread_pct = ((ask - bid) / midpoint) * 100

    if spread_pct > max_spread_pct:
        return {
            "quality": "Wide Spread",
            "spreadPercent": round(spread_pct, 2),
            "reason": "Bid/ask spread exceeds threshold"
        }

    return {
        "quality": "Potentially Usable",
        "spreadPercent": round(spread_pct, 2),
        "reason": "Basic bid/ask checks passed"
    }


def validate_contract(contract: dict):
    """
    Validate an options contract and return its quality report.
    """

    quote = classify_quote(
        contract.get("bid"),
        contract.get("ask")
    )

    iv = safe_number(contract.get("impliedVolatility"))
    volume = safe_number(contract.get("volume"))
    open_interest = safe_number(contract.get("openInterest"))

    warnings = []

    # Initial IV screening bounds, not universal market rules.
    if iv is None:
        warnings.append("Missing implied volatility")
    elif iv <= 0.01:
        warnings.append("Suspiciously low implied volatility")
    elif iv > 5.0:
        warnings.append("Extremely high implied volatility")

    if volume is None:
        warnings.append("Missing trading volume")
    elif volume < 0:
        warnings.append("Invalid negative trading volume")

    if open_interest is None:
        warnings.append("Missing open interest")
    elif open_interest < 0:
        warnings.append("Invalid negative open interest")

    return {
        "contractSymbol": contract.get("contractSymbol"),
        "quoteQuality": quote["quality"],
        "spreadPercent": quote["spreadPercent"],
        "quoteReason": quote["reason"],
        "warnings": warnings,
        "eligibleForStrategy": (
            quote["quality"] == "Potentially Usable"
            and len(warnings) == 0
        )
    }


if __name__ == "__main__":
    test_contracts = [
        {
            "contractSymbol": "OTIS_TEST_MISSING",
            "bid": 0,
            "ask": 0,
            "impliedVolatility": 0.00001,
            "volume": 1000,
            "openInterest": 500
        },
        {
            "contractSymbol": "OTIS_TEST_WIDE",
            "bid": 2.00,
            "ask": 2.50,
            "impliedVolatility": 0.25,
            "volume": 1000,
            "openInterest": 500
        },
        {
            "contractSymbol": "OTIS_TEST_USABLE",
            "bid": 2.00,
            "ask": 2.10,
            "impliedVolatility": 0.25,
            "volume": 1000,
            "openInterest": 500
        }
    ]

    for contract in test_contracts:
        result = validate_contract(contract)
        print(result)