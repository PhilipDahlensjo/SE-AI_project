"""Tests for the phone version of the demo (mobile.py).

Same setup as test_app.py: the clock is Nov. 16, 2026 at 10:07, the model is
off (so the forecast is the same hour last week) and each test has its own
database with the three demo appliances.
"""
import math
import sys
from datetime import datetime, time
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parents[1]))
from app import db, forecast
from app.report import total_savings
from app.scheduler import cheapest_start

DAY = pd.Timestamp("2026-11-16")


@pytest.fixture(scope="module")
def kpx_prices(tmp_path_factory):
    path = tmp_path_factory.mktemp("kpx") / forecast.PRICES.name
    # only prices up to Nov 16, so the tests don't change when newer prices are added
    prices = pd.read_csv(forecast.PRICES)
    prices[prices["start"] < "2026-11-17"].to_csv(path, index=False)
    return path


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch, kpx_prices, tmp_path):
    monkeypatch.setattr(forecast, "current_time", lambda: pd.Timestamp("2026-11-16 10:07"))
    monkeypatch.setattr(forecast, "PRICES", kpx_prices)

    def model_unavailable(*args, **kwargs):
        raise OSError("Cannot load the model")

    monkeypatch.setattr(forecast, "chronos_2", model_unavailable)
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "test.db")


def open_plan(appliance="Washing machine"):
    at = AppTest.from_file(str(Path(__file__).parents[1] / "mobile.py"), default_timeout=30)
    at.run()
    at.button(key=f"plan_{appliance}").click().run()
    assert not at.exception
    return at


def html(at):
    return " ".join(h.proto.body for h in at.get("html"))


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def accept(at):
    click(at, "Accept plan")
    return db.list_runs()


def test_home_shows_price_now_and_appliances():
    at = AppTest.from_file(str(Path(__file__).parents[1] / "mobile.py"), default_timeout=30)
    at.run()
    assert not at.exception
    page = html(at)
    assert "Price now" in page and "Cheapest 2 hours in the next 12" in page
    assert all(name in page for name in ["Washing machine", "Dryer", "Dishwasher"])
    assert any("same hour last week" in c.value for c in at.caption)
    charts = at.get("vega_lite_chart")
    assert len(charts) == 1  # the price bars
    assert "tooltip" in charts[0].proto.spec  # hover shows time and price


def test_default_times_are_next_quarter_and_8_hours_later():
    at = open_plan()
    assert at.selectbox(key="earliest").value == time(10, 15)
    assert at.selectbox(key="deadline").value == time(18, 15)


def test_proposal_is_the_cheapest_start_in_the_window():
    at = open_plan()
    prices, _ = forecast.load_forecast(DAY)
    allowed = prices[prices["start"] >= pd.Timestamp("2026-11-16 10:15")].reset_index(drop=True)
    start, cost_1kw = cheapest_start(allowed, 8, pd.Timestamp("2026-11-16 18:15"))
    assert f"{start:%H:%M} <span" in html(at)
    assert f"{cost_1kw * 0.8:.0f} KRW" in html(at)
    assert len(at.get("vega_lite_chart")) == 1


def test_real_prices_are_shown_when_they_exist():
    at = open_plan()
    assert any(c.value.startswith("With the real prices: this run") for c in at.caption)


def test_no_real_price_line_when_there_are_none(monkeypatch):
    # no real prices at all, so the test doesn't depend on where the KPX file ends
    monkeypatch.setattr(forecast, "load_actual", lambda day=None: pd.DataFrame({"start": pd.to_datetime([]), "price": pd.Series(dtype=float)}))
    at = open_plan()
    assert not any("real" in c.value.lower() for c in at.caption)


def test_done_by_before_start_means_the_next_day():
    at = open_plan()
    at.selectbox(key="earliest").set_value(time(23, 0))
    at.selectbox(key="deadline").set_value(time(7, 0)).run()
    assert any("done by Tuesday 07:00" in c.value for c in at.caption)
    log = accept(at)
    assert log[0]["deadline"] == datetime(2026, 11, 17, 7, 0)


def test_start_time_that_has_passed_starts_from_now():
    at = open_plan()
    at.selectbox(key="earliest").set_value(time(9, 0)).run()  # it is 10:07
    assert "09:00 has passed, so it can start from 10:15." in [c.value for c in at.caption]
    assert not at.error


def dryer_overnight(monkeypatch, quiet=False):
    # the case Filip found: just after 22:45, a 2 hour dryer run from 22:45, done by 06:15
    monkeypatch.setattr(forecast, "current_time", lambda: pd.Timestamp("2026-11-16 22:46"))
    at = open_plan("Dryer")
    at.number_input(key="minutes_Dryer").set_value(120)
    at.selectbox(key="earliest").set_value(time(22, 45))
    at.selectbox(key="deadline").set_value(time(6, 15)).run()
    if quiet:
        at.toggle[0].set_value(True).run()  # 22:00-06:00
    return at


def test_start_just_passed_still_plans_for_tonight(monkeypatch):
    at = dryer_overnight(monkeypatch)
    assert not at.error
    assert "From 23:00, done by Tuesday 06:15." in [c.value for c in at.caption]


def test_nothing_fits_shows_an_error():
    at = open_plan()
    at.number_input(key="minutes_Washing machine").set_value(600).run()  # 10 hours in an 8 hour window
    assert len(at.error) == 1
    assert "480 free minutes" in at.error[0].value and "needs 600 in a row" in at.error[0].value
    assert "Accept plan" not in [b.label for b in at.button]


def test_nothing_fits_names_the_quiet_hours(monkeypatch):
    at = dryer_overnight(monkeypatch, quiet=True)
    assert "15 free minutes outside your quiet hours (22:00–06:00)" in at.error[0].value


def test_quiet_hours_with_the_same_start_and_end_warn():
    at = open_plan()
    at.toggle[0].set_value(True).run()
    at.selectbox(key="quiet_until").set_value(time(22, 0)).run()
    assert any("start and end at the same time" in w.value for w in at.warning)


def test_accept_adds_the_run_and_the_savings_summary():
    at = open_plan()
    log = accept(at)
    assert len(log) == 1 and log[0]["Status"] == "Planned"
    total = total_savings([{"cost": r["Cost (KRW)"], "base_cost": r["base_cost"]} for r in log])
    page = html(at)
    assert "Decision log" in page
    assert f'{total["saving_pct"]:.0f} %' in page
    assert f'{total["cost"]} KRW instead of {total["base_cost"]} KRW' in page


def test_same_appliance_cannot_be_planned_twice_at_once():
    at = open_plan()
    accept(at)
    at.button(key="tab_plan").click().run()
    assert any("already planned" in w.value for w in at.warning)
    assert next(b for b in at.button if b.label == "Accept plan").disabled


def test_cancel_hides_the_run_but_keeps_it_in_the_database():
    at = open_plan()
    accept(at)
    click(at, "Cancel")
    assert [r["Status"] for r in db.list_runs()] == ["Cancelled"]
    assert "Washing machine</b>" not in html(at)
    assert "Runs you accept show up here." in html(at)


def test_move_shows_the_new_cost_first_and_then_moves():
    at = open_plan()
    run = accept(at)[0]
    at.selectbox(key=f"move_{run['#']}").set_value(time(10, 15)).run()
    assert any(c.value.startswith("Moving to 10:15:") for c in at.caption)
    click(at, "Move")
    moved = db.list_runs()[0]
    assert (moved["Start"], moved["Status"], moved["Manual"]) == ("10:15", "Moved", "Yes")


def test_move_to_a_time_that_has_passed_is_refused():
    at = open_plan()
    run = accept(at)[0]
    at.selectbox(key=f"move_{run['#']}").set_value(time(8, 0)).run()  # it is 10:07
    assert any("already passed" in c.value for c in at.caption)
    assert next(b for b in at.button if b.label == "Move").disabled


def test_add_an_appliance_on_home():
    at = AppTest.from_file(str(Path(__file__).parents[1] / "mobile.py"), default_timeout=30)
    at.run()
    at.text_input[0].set_value("Heater")
    at.number_input[0].set_value(1500)
    click(at, "Add")
    assert "Heater" in html(at)
    assert math.isclose(db.list_devices()["Heater"][1], 1.5)



def test_log_is_still_there_after_a_reload():
    accept(open_plan())
    at = AppTest.from_file(str(Path(__file__).parents[1] / "mobile.py"), default_timeout=30)
    at.run()  # a new session, like reloading the page
    assert "Planned " in html(at)  # the washing machine card shows its planned start
    at.button(key="tab_log").click().run()
    assert "Washing machine</b>" in html(at)


def test_removing_an_appliance_cancels_its_planned_runs():
    at = open_plan()
    accept(at)
    at.button(key="tab_home").click().run()
    at.selectbox(key="remove_name").set_value("Washing machine").run()
    assert any("cancels 1 planned run" in c.value for c in at.caption)
    at.button(key="remove").click().run()
    assert not at.exception
    assert "Washing machine" not in db.list_devices()
    assert db.list_runs()[0]["Status"] == "Cancelled"
    assert "Washing machine was removed" in db.list_runs()[0]["Why"]


def test_the_last_appliance_cannot_be_removed():
    db.delete_device("Dryer")
    db.delete_device("Dishwasher")
    at = AppTest.from_file(str(Path(__file__).parents[1] / "mobile.py"), default_timeout=30)
    at.run()
    at.button(key="remove").click().run()
    assert "Keep at least one appliance." in [e.value for e in at.error]


def test_cheapest_2_hours_looks_12_hours_ahead_past_midnight(monkeypatch):
    monkeypatch.setattr(forecast, "current_time", lambda: pd.Timestamp("2026-11-16 22:50"))
    at = AppTest.from_file(str(Path(__file__).parents[1] / "mobile.py"), default_timeout=30)
    at.run()
    both = pd.concat([forecast.load_forecast(DAY)[0], forecast.load_forecast(DAY + pd.Timedelta(days=1))[0]],
                     ignore_index=True)
    ahead = both[both["start"] >= pd.Timestamp("2026-11-16 23:00")].reset_index(drop=True)
    start, _ = cheapest_start(ahead, 8, pd.Timestamp("2026-11-17 11:00"))
    label = f"{start:%H:%M}" if start.date() == DAY.date() else f"{start:%a %H:%M}"
    assert f"<b>{label} –" in html(at)
