import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app import db
from app.db import add_device, list_devices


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
