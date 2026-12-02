"""Load a daily KPX price forecast and any available actual prices (R3 and R4)."""
import pandas as pd

from ai.baseline import DAY, PRICES, load_hourly_prices, to_15min
from ai.chronos_2 import chronos_2


def current_time():
    """Return the time in Korea, in the same time format as KPX."""
    return pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)


def current_day():
    return current_time().normalize()


def load_forecast(day=None):
    """Return (prices, method) for the requested day, defaulting to today in Korea."""
    day = current_day() if day is None else pd.Timestamp(day).normalize()
    forecast_file = PRICES.with_name(f"forecast_{day:%Y-%m-%d}.csv")
    if forecast_file.exists():
        prices = pd.read_csv(forecast_file, parse_dates=["start"]).sort_values("start", ignore_index=True)
        slots = pd.date_range(day, periods=96, freq="15min")
        if prices["start"].tolist() == slots.tolist() and prices["price"].notna().all():
            return prices[["start", "price"]], "Chronos-2"

    history = load_hourly_prices(PRICES)
    history = history[history["start"] < day].dropna(subset=["price"]).sort_values("start").drop_duplicates("start")
    recent = history.tail(8192)
    if len(recent) >= 3:
        try:
            hourly = chronos_2(recent, day, allow_gap=True)
        except (ImportError, OSError, RuntimeError, ValueError):
            # Planning can still use the seasonal estimate if the model is unavailable.
            pass
        else:
            last_day = recent["start"].iloc[-1].normalize()
            return to_15min(hourly), f"Chronos-2 (KPX history through {last_day:%b %d, %Y})"

    counts = history.groupby(history["start"].dt.normalize()).size()
    complete_days = counts[counts == 24].index
    if complete_days.empty:
        raise ValueError("A daily forecast needs at least one complete day of KPX prices.")

    same_weekday = complete_days[complete_days.dayofweek == day.dayofweek]
    if len(same_weekday):
        source_day = same_weekday[-1]
        method = "same hour last week" if source_day == day - 7 * DAY else "same weekday"
    else:
        source_day = complete_days[-1]
        method = "latest complete day"
    source = history[history["start"].dt.normalize() == source_day]
    hourly = source.assign(start=source["start"] + (day - source_day))
    return to_15min(hourly), f"{method} ({source_day:%b %d, %Y})"


def load_actual(day=None):
    """Return the actual KPX prices available for the requested day."""
    day = current_day() if day is None else pd.Timestamp(day).normalize()
    prices = pd.read_csv(PRICES, parse_dates=["start"])
    in_day = (prices["start"] >= day) & (prices["start"] < day + DAY)
    return prices[in_day].dropna(subset=["price"]).sort_values("start").drop_duplicates("start", ignore_index=True)
