import sys
from datetime import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app import forecast


@pytest.fixture(autouse=True)
def use_baseline(monkeypatch, tmp_path):
    # so the numbers below stay the same when the Chronos-2 file is added
    monkeypatch.setattr(forecast, "CHRONOS_FILE", tmp_path / "missing.csv")


def run_app():
    at = AppTest.from_file("../app.py", default_timeout=30)  # first import is slow
    at.run()
    return at


def test_plans_cheapest_start_in_the_forecast():
    at = run_app()  # Washing machine, 120 min, 0.8 kW, 17:00-23:45
    at.button[0].click().run()
    assert not at.exception
    # 21:00-23:45 is forecast at 124.93: 8 slots x 124.93 x 0.25 h x 0.8 kW = 200 KRW
    assert at.success[0].value == "Starts 21:00, costs 200 KRW"
    assert "same hour last week" in at.info[0].value
    # real prices: (121.66 + 112.32) x 0.8 = 187, and 17:00 (159.76 + 127.91) x 0.8 = 230
    assert any("cost 187 KRW" in c.value and "17:00 230 KRW" in c.value for c in at.caption)


def test_shows_error_when_nothing_fits():
    at = run_app()
    at.time_input[1].set_value(time(18, 0)).run()  # 2 hours don't fit in 17:00-18:00
    at.button[0].click().run()
    assert not at.exception
    assert len(at.error) == 1
    assert len(at.success) == 0


def test_quiet_hours_are_respected_on_the_page():
    at = run_app()
    at.checkbox[0].check().run()  # 22:00-06:00
    at.button[0].click().run()
    assert not at.exception
    # 21:00 would run into the quiet hours, 20:00 is done right at 22:00
    assert at.success[0].value.startswith("Starts 20:00")


def test_comparison_starts_outside_the_quiet_hours():
    at = run_app()
    at.time_input[0].set_value(time(3, 0))
    at.time_input[1].set_value(time(12, 0))
    at.checkbox[0].check().run()  # 22:00-06:00, so 06:00 is the first allowed start
    at.button[0].click().run()
    assert not at.exception
    assert any("tarting at 06:00" in m.value for m in at.markdown)
