"""Manual override of planned runs (issue #29, R7).

The user can cancel a run in the decision log or move it to another start time.
A move is checked against the same hard rules as the plan: done by the deadline,
outside the quiet hours, and no overlap with another run of the same appliance.
Changed runs get Manual = "Yes", so later replanning (R9) can leave them alone.

A run is a dict from the decision log. Besides the columns shown on the page it
keeps "slots", "power" (kW), "deadline" and "quiet" from its intent.
"""
from datetime import datetime, time, timedelta

import pandas as pd

from app.report import run_cost
from app.scheduler import touches_quiet

SLOT = timedelta(minutes=15)
UNIT = "KRW"


def run_window(run):
    deadline = run["deadline"]
    end = datetime.combine(deadline, time.fromisoformat(run["End"]))
    if end > deadline:
        end -= timedelta(days=1)
    return end - run["slots"] * SLOT, end


def clash(run, runs):
    """Return the first other run of the same appliance that overlaps `run`, or None.

    Cancelled runs don't count.
    """
    start, end = run_window(run)
    for other in runs:
        if other["#"] == run["#"] or other["Status"] == "Cancelled" or other["Appliance"] != run["Appliance"]:
            continue
        other_start, other_end = run_window(other)
        if other_start < end and start < other_end:
            return other
    return None


def cancel(run, why="Changed by user: cancelled."):
    """Return the run as cancelled by the user."""
    return {**run, "Status": "Cancelled", "Manual": "Yes", "Why": why}


def move(run, new_start, prices, runs):
    """Return (moved run, None), or (None, reason) if the new start breaks a hard rule."""
    new_start = pd.Timestamp(new_start)
    end = new_start + run["slots"] * SLOT
    if end > run["deadline"]:
        return None, f"The run would end at {end:%H:%M}, after the deadline {run['deadline']:%H:%M}."
    if touches_quiet(new_start, run["slots"], run["quiet"]):
        return None, "The run would be in the quiet hours."
    moved = {**run, "Start": f"{new_start:%H:%M}", "End": f"{end:%H:%M}"}
    other = clash(moved, runs)
    if other:
        return None, f"{run['Appliance']} is already planned {other['Start']}–{other['End']}."
    cost = run_cost(prices, new_start, run["slots"], run["power"])
    moved.update({f"Cost ({UNIT})": round(cost), "Status": "Moved", "Manual": "Yes",
                  "Why": f"Changed by user: moved from {run['Start']} to {new_start:%H:%M}."})
    return moved, None
