"""Scheduler for the demo (issues #8 and #25, R5).

Finds the cheapest start time for an appliance run that is done by the deadline
and stays out of the quiet hours.
"""
from datetime import timedelta

import pandas as pd

SLOT = timedelta(minutes=15)
SLOT_HOURS = 0.25


def touches_quiet(start, duration_slots, quiet):
    """True if any slot of the run is inside `quiet`, a (from, to) pair of times, or None."""
    if quiet is None:
        return False
    quiet_from, quiet_to = quiet
    for k in range(duration_slots):
        t = (start + k * SLOT).time()
        if quiet_from <= quiet_to:
            inside = quiet_from <= t < quiet_to
        else:  # goes past midnight, like 22:00-06:00
            inside = t >= quiet_from or t < quiet_to
        if inside:
            return True
    return False


def cheapest_start(prices, duration_slots, deadline, quiet=None):
    """Return (start, cost) for the cheapest run that ends by `deadline`, or None.

    `prices` is the shared price table (columns start, price, 15-minute slots,
    sorted by time). The cost is for 1 kW, so the caller multiplies by the
    appliance's power. No slot of the run may be inside the `quiet` hours.
    """
    deadline = pd.Timestamp(deadline)
    best = None
    for i in range(len(prices) - duration_slots + 1):
        start = prices["start"].iloc[i]
        # prices are sorted, so once one start is too late all the rest are too
        if start + duration_slots * SLOT > deadline:
            break
        # skip only this one, a later start can be fine again
        if touches_quiet(start, duration_slots, quiet):
            continue
        cost = float(prices["price"].iloc[i:i + duration_slots].sum() * SLOT_HOURS)
        # strict < so the earlier start wins if two cost the same
        if best is None or cost < best[1]:
            best = (start, cost)
    return best
