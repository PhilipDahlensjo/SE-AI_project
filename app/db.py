"""Appliances and accepted runs saved in a SQLite database (issue #44, R1 and R6).

The user registers an appliance with its name, type, power in watts and cycle length
in minutes. A new database starts with the three appliances of the demo.
Accepted runs are saved too, so the decision log is still there after a page reload.
"""
import sqlite3
from contextlib import closing
from datetime import datetime, time
from pathlib import Path

DB_FILE = Path(__file__).parents[1] / "energypilot.db"

COST = "Cost (KRW)"  # the cost column of the decision log, as on the page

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
    # one row per run in the decision log, with the same fields as the run dicts on the page
    con.execute("CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY, appliance TEXT NOT NULL, "
                "start TEXT NOT NULL, end TEXT NOT NULL, cost INTEGER NOT NULL, why TEXT NOT NULL, "
                "status TEXT NOT NULL, manual TEXT NOT NULL, slots INTEGER NOT NULL, power REAL NOT NULL, "
                "deadline TEXT NOT NULL, quiet_from TEXT, quiet_until TEXT, base_cost INTEGER NOT NULL)")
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


def delete_device(name):
    """Remove an appliance, or raise ValueError with a message for the user.

    The last appliance can't be removed: an empty table gets the defaults back, and
    the page needs at least one appliance to choose.
    """
    with closing(_connect()) as con:
        if con.execute("SELECT COUNT(*) FROM device").fetchone()[0] == 1:
            raise ValueError("Keep at least one appliance.")
        if con.execute("DELETE FROM device WHERE name = ?", (name,)).rowcount == 0:
            raise ValueError(f"There is no appliance called {name}.")
        con.commit()


def list_devices():
    """Return {name: (cycle in minutes, power in kW)} in the order they were added."""
    with closing(_connect()) as con:
        rows = con.execute("SELECT name, cycle_min, power_w FROM device ORDER BY id").fetchall()
    return {name: (cycle, power_w / 1000) for name, cycle, power_w in rows}


def save_run(run):
    """Save a run from the decision log, or replace it if a run with the same # is saved already."""
    quiet = run["quiet"] or (None, None)
    with closing(_connect()) as con:
        con.execute("INSERT OR REPLACE INTO run VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (run["#"], run["Appliance"], run["Start"], run["End"], run[COST], run["Why"],
                     run["Status"], run["Manual"], run["slots"], run["power"], run["deadline"].isoformat(),
                     *(q.isoformat() if q else None for q in quiet), run["base_cost"]))
        con.commit()


def list_runs():
    """Return the saved runs as dicts, in the same format as the decision log on the page."""
    with closing(_connect()) as con:
        rows = con.execute("SELECT * FROM run ORDER BY id").fetchall()
    return [{"#": num, "Appliance": appliance, "Start": start, "End": end, COST: cost, "Why": why,
             "Status": status, "Manual": manual, "slots": slots, "power": power,
             "deadline": datetime.fromisoformat(deadline),
             "quiet": (time.fromisoformat(q_from), time.fromisoformat(q_until)) if q_from else None,
             "base_cost": base_cost}
            for (num, appliance, start, end, cost, why, status, manual, slots, power, deadline, q_from, q_until,
                 base_cost) in rows]
