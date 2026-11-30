import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app import forecast


def test_baseline_is_used_without_a_chronos_file(monkeypatch, tmp_path):
    monkeypatch.setattr(forecast, "CHRONOS_FILE", tmp_path / "missing.csv")
    prices, method = forecast.load_forecast()
    assert method == "same hour last week"
    assert list(prices.columns) == ["start", "price"]
    assert len(prices) == 96
    # 10:00 on Nov. 9 was 174.95
    assert prices.loc[prices["start"] == "2026-11-16 10:15", "price"].item() == pytest.approx(174.95)


def test_forecast_cannot_see_the_demo_day(monkeypatch, tmp_path):
    monkeypatch.setattr(forecast, "CHRONOS_FILE", tmp_path / "missing.csv")
    before, _ = forecast.load_forecast()
    cheat = forecast.load_hourly_prices()
    cheat.loc[cheat["start"] >= forecast.DEMO_DAY, "price"] = -999
    monkeypatch.setattr(forecast, "load_hourly_prices", lambda: cheat)
    after, _ = forecast.load_forecast()
    pd.testing.assert_frame_equal(before, after)


def test_chronos_file_is_used_when_it_exists(monkeypatch, tmp_path):
    path = tmp_path / "f.csv"
    starts = pd.date_range(forecast.DEMO_DAY, periods=96, freq="15min")
    pd.DataFrame({"start": starts, "price": 50.0}).to_csv(path, index=False)
    monkeypatch.setattr(forecast, "CHRONOS_FILE", path)
    prices, method = forecast.load_forecast()
    assert method == "Chronos-2"
    assert prices["start"].tolist() == list(starts)


def test_actual_prices_are_the_demo_day():
    actual = forecast.load_actual()
    assert len(actual) == 96
    assert actual["start"].dt.normalize().eq(forecast.DEMO_DAY).all()
