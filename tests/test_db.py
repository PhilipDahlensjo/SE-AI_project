import sys
from datetime import datetime, time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app import db
from app.db import add_device, delete_device, list_devices, list_runs, save_run


@pytest.fixture(autouse=True)
def test_db(monkeypatch, tmp_path):
    # never touch the real database file
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "test.db")


def test_new_database_has_the_demo_appliances():
    assert list_devices() == {"Washing machine": (120, 0.8), "Dryer": (90, 2.0), "Dishwasher": (150, 1.0)}


def test_added_appliance_is_listed_last_in_kw():
    add_device("Heater", "Climate", 1500, 60)
    devices = list_devices()
    assert list(devices)[-1] == "Heater"
    assert devices["Heater"] == (60, 1.5)


def test_appliances_are_still_there_after_reconnecting():
    add_device("Heater", "Climate", 1500, 60)
    # every call opens a new connection, like a page reload
    assert "Heater" in list_devices()
    assert "Heater" in list_devices()


@pytest.mark.parametrize("name, power_w, cycle_min, message", [
    ("Heater", 0, 60, "more than 0 W"),
    ("Heater", 1500, 10, "at least 15 minutes"),
    ("  ", 1500, 60, "name"),
    ("Dryer", 1500, 60, "already an appliance called Dryer"),
])
def test_invalid_appliances_are_refused(name, power_w, cycle_min, message):
    with pytest.raises(ValueError, match=message):
        add_device(name, "Other", power_w, cycle_min)
    assert len(list_devices()) == 3


def test_removed_appliance_is_gone():
    delete_device("Dryer")
    assert list(list_devices()) == ["Washing machine", "Dishwasher"]


def test_removing_an_unknown_appliance_is_refused():
    with pytest.raises(ValueError, match="no appliance called Heater"):
        delete_device("Heater")
    assert len(list_devices()) == 3


def test_last_appliance_cannot_be_removed():
    delete_device("Dryer")
    delete_device("Dishwasher")
    with pytest.raises(ValueError, match="at least one"):
        delete_device("Washing machine")
    # the defaults don't come back while one appliance is left
    assert list(list_devices()) == ["Washing machine"]


def make_run(n=1, status="Planned", quiet=None):
    return {"#": n, "Appliance": "Dryer", "Start": "21:00", "End": "22:30", "Cost (KRW)": 300,
            "Why": "agent text", "Status": status, "Manual": "No", "slots": 6, "power": 2.0,
            "deadline": datetime(2026, 11, 16, 23, 45), "quiet": quiet, "base_cost": 400}


def test_new_database_has_no_runs():
    assert list_runs() == []


def test_saved_runs_come_back_the_same():
    first, second = make_run(1), make_run(2, quiet=(time(22, 0), time(6, 0)))
    save_run(first)
    save_run(second)
    assert list_runs() == [first, second]


def test_saving_a_run_again_replaces_it():
    save_run(make_run(1))
    save_run(make_run(1, status="Cancelled"))
    assert [r["Status"] for r in list_runs()] == ["Cancelled"]
