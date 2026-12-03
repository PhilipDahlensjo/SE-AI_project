import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app import forecast

MONDAY = pd.Timestamp("2026-11-16")


@pytest.fixture
def prices_until_monday(monkeypatch, tmp_path):
    """The real KPX file cut after Nov 16, so the tests don't change when newer prices are added."""
    path = tmp_path / "prices_15min.csv"
    prices = pd.read_csv(forecast.PRICES)
    prices[prices["start"] < "2026-11-17"].to_csv(path, index=False)
    monkeypatch.setattr(forecast, "PRICES", path)


def test_forecast_uses_the_latest_matching_weekday(monkeypatch, prices_until_monday):
    day = pd.Timestamp("2026-12-02")
    monkeypatch.setattr(forecast, "current_day", lambda: day)

    def model_unavailable(*args, **kwargs):
        raise OSError("Cannot load the model")

    monkeypatch.setattr(forecast, "chronos_2", model_unavailable)
    prices, method = forecast.load_forecast()
    assert method == "same weekday (Nov 11, 2026)"
    assert list(prices.columns) == ["start", "price"]
    assert prices["start"].tolist() == list(pd.date_range(day, periods=96, freq="15min"))
    assert prices["price"].tolist() == forecast.load_actual("2026-11-11")["price"].tolist()


def test_forecast_cannot_see_the_target_day(monkeypatch, tmp_path):
    cheat = forecast.load_hourly_prices()
    monkeypatch.setattr(forecast, "PRICES", tmp_path / "prices_15min.csv")
    monkeypatch.setattr(forecast, "load_hourly_prices", lambda path: cheat)

    def predict(history, day, *, allow_gap):
        assert allow_gap
        assert history["start"].lt(day).all()
        return history.tail(24).assign(start=pd.date_range(day, periods=24, freq="h"))

    monkeypatch.setattr(forecast, "chronos_2", predict)
    before, method = forecast.load_forecast(MONDAY)
    assert method == "Chronos-2 (KPX history through Nov 15, 2026)"
    cheat.loc[cheat["start"] >= MONDAY, "price"] = -999
    after, _ = forecast.load_forecast(MONDAY)
    pd.testing.assert_frame_equal(before, after)


def test_chronos_file_is_used_when_it_exists(monkeypatch, tmp_path):
    path = tmp_path / f"forecast_{MONDAY:%Y-%m-%d}.csv"
    starts = pd.date_range(MONDAY, periods=96, freq="15min")
    pd.DataFrame({"start": starts, "price": 50.0}).to_csv(path, index=False)
    monkeypatch.setattr(forecast, "PRICES", tmp_path / "prices_15min.csv")
    prices, method = forecast.load_forecast(MONDAY)
    assert method == "Chronos-2"
    assert prices["start"].tolist() == list(starts)


def test_actual_prices_are_for_the_requested_day(prices_until_monday):
    actual = forecast.load_actual(MONDAY)
    assert len(actual) == 96
    assert actual["start"].dt.normalize().eq(MONDAY).all()
    assert forecast.load_actual("2026-12-02").empty
