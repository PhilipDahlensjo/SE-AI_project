import sys
from datetime import datetime, time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app.override import cancel, clash, move

# one day of 15-minute slots, 100 KRW/kWh except 20:00-22:00 at 40
PRICES = pd.DataFrame({"start": pd.date_range("2026-11-16", periods=96, freq="15min"), "price": 100.0})
PRICES.loc[PRICES["start"].dt.hour.isin([20, 21]), "price"] = 40.0


def make_run(n=1, appliance="Washing machine", start="21:00", end="23:00", quiet=None):
    return {"#": n, "Appliance": appliance, "Start": start, "End": end, "Cost (KRW)": 0,
            "Reason": "agent text", "Status": "Planned", "Manual": "No",
            "slots": 8, "power": 1.0, "deadline": datetime(2026, 11, 16, 23, 45), "quiet": quiet}


def test_cancel_marks_the_run_as_manual():
    run = cancel(make_run())
    assert run["Status"] == "Cancelled"
    assert run["Manual"] == "Yes"
    assert run["Reason"] == "Changed by user: cancelled."


def test_move_gives_new_time_and_cost():
    run = make_run()
    moved, error = move(run, "2026-11-16 18:00", PRICES, [run])
    assert error is None
    assert (moved["Start"], moved["End"]) == ("18:00", "20:00")
    assert moved["Cost (KRW)"] == 200  # 8 slots x 100 x 0.25 h x 1 kW
    assert moved["Status"] == "Moved"
    assert moved["Manual"] == "Yes"
    assert moved["Reason"] == "Changed by user: moved from 21:00 to 18:00."
    assert run["Start"] == "21:00"  # the original dict is not changed


def test_move_past_the_deadline_is_refused():
    run = make_run()
    moved, error = move(run, "2026-11-16 22:00", PRICES, [run])
    assert moved is None
    assert "after the deadline 23:45" in error


def test_move_into_quiet_hours_is_refused():
    run = make_run(quiet=(time(22, 0), time(6, 0)))
    moved, error = move(run, "2026-11-16 05:00", PRICES, [run])
    assert moved is None
    assert "quiet hours" in error


def test_move_onto_the_same_appliance_is_refused():
    first, second = make_run(1, start="10:00", end="12:00"), make_run(2)
    moved, error = move(second, "2026-11-16 11:00", PRICES, [first, second])
    assert moved is None
    assert "already planned 10:00–12:00" in error


def test_cancelled_runs_do_not_block():
    first, second = cancel(make_run(1, start="10:00", end="12:00")), make_run(2)
    moved, error = move(second, "2026-11-16 11:00", PRICES, [first, second])
    assert error is None
    assert clash(make_run(3, start="10:00", end="12:00"), [first]) is None


def test_other_appliances_can_overlap():
    first, second = make_run(1, appliance="Dryer"), make_run(2)
    moved, error = move(second, "2026-11-16 21:00", PRICES, [first, second])
    assert error is None
