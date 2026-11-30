"""Forecast prices for the demo (issue #24, R3 and R4).

The KPX file ends on Nov. 16, so the demo replays that day: the forecast only
uses earlier prices, and the real prices are there to compare with afterwards.
"""
import pandas as pd

from ai.baseline import DAY, PRICES, load_hourly_prices, same_hour_last_week, to_15min

DEMO_DAY = pd.Timestamp("2026-11-16")
CHRONOS_FILE = PRICES.with_name("forecast_2026-11-16.csv")


def load_forecast():
    """Return (prices, method) for DEMO_DAY, 96 slots in the shared price format."""
    # I read Chronos-2 from a file so the demo doesn't have to run the model live
    if CHRONOS_FILE.exists():
        return pd.read_csv(CHRONOS_FILE, parse_dates=["start"]), "Chronos-2"
    history = load_hourly_prices()
    history = history[history["start"] < DEMO_DAY]
    return to_15min(same_hour_last_week(history, DEMO_DAY)), "same hour last week"


def load_actual():
    """Return the real KPX prices for DEMO_DAY, only used to check the plan."""
    prices = pd.read_csv(PRICES, parse_dates=["start"])
    in_day = (prices["start"] >= DEMO_DAY) & (prices["start"] < DEMO_DAY + DAY)
    return prices[in_day].reset_index(drop=True)
