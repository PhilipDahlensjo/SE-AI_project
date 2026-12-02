"""Appliances saved in a SQLite database (issue #44, R1).

The user registers an appliance with its name, type, power in watts and cycle length
in minutes. A new database starts with the three appliances of the demo.
"""
import sqlite3
from contextlib import closing
from pathlib import Path

DB_FILE = Path(__file__).parents[1] / "energypilot.db"

# name, type, power (W), cycle (min)
DEFAULTS = [
    ("Washing machine", "Washing machine", 800, 120),
    ("Dryer", "Dryer", 2000, 90),
    ("Dishwasher", "Dishwasher", 1000, 150),
]


def _connect():
    """Open the database, and create the device table with the defaults if it is new."""
    con = sqlite3.connect(DB_FILE)
    con.execute("CREATE TABLE IF NOT EXISTS device (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, "
                "type TEXT NOT NULL, power_w INTEGER NOT NULL, cycle_min INTEGER NOT NULL)")
    if con.execute("SELECT COUNT(*) FROM device").fetchone()[0] == 0:
        con.executemany("INSERT INTO device (name, type, power_w, cycle_min) VALUES (?, ?, ?, ?)", DEFAULTS)
        con.commit()
    return con


def add_device(name, type, power_w, cycle_min):
    """Save an appliance, or raise ValueError with a message for the user."""
    name = name.strip()
    if not name:
        raise ValueError("Give the appliance a name.")
    if power_w <= 0:
        raise ValueError("The power must be more than 0 W.")
    if cycle_min < 15:
        raise ValueError("The cycle must be at least 15 minutes.")
    with closing(_connect()) as con:
        try:
            con.execute("INSERT INTO device (name, type, power_w, cycle_min) VALUES (?, ?, ?, ?)",
                        (name, type, power_w, cycle_min))
        except sqlite3.IntegrityError:
            raise ValueError(f"There is already an appliance called {name}.")
        con.commit()


def list_devices():
    """Return {name: (cycle in minutes, power in kW)} in the order they were added."""
    with closing(_connect()) as con:
        rows = con.execute("SELECT name, cycle_min, power_w FROM device ORDER BY id").fetchall()
    return {name: (cycle, power_w / 1000) for name, cycle, power_w in rows}
