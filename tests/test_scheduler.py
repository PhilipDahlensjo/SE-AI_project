import sys
from datetime import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app.scheduler import cheapest_start

# 8 slots from midnight, cheap at 00:30-01:00
PRICES = pd.DataFrame({
    "start": pd.date_range("2026-11-20 00:00", periods=8, freq="15min"),
    "price": [100, 100, 50, 50, 100, 100, 100, 100],
})


def test_picks_the_cheap_window():
    start, cost = cheapest_start(PRICES, 2, "2026-11-20 02:00")
    assert start == pd.Timestamp("2026-11-20 00:30")
    assert cost == 25.0  # (50 + 50) x 0.25 h


def test_deadline_cuts_off_the_cheap_window():
    # the cheap window ends 01:00, too late, so the best is 00:15-00:45 which ends right at the deadline
    start, cost = cheapest_start(PRICES, 2, "2026-11-20 00:45")
    assert start == pd.Timestamp("2026-11-20 00:15")
    assert cost == 37.5  # (100 + 50) x 0.25 h


def test_none_when_nothing_fits():
    assert cheapest_start(PRICES, 2, "2026-11-20 00:15") is None


def test_earliest_wins_on_a_tie():
    flat = PRICES.assign(price=100)
    start, _ = cheapest_start(flat, 2, "2026-11-20 02:00")
    assert start == pd.Timestamp("2026-11-20 00:00")


def test_quiet_hours_push_the_start():
    # 00:30-01:00 is cheapest but quiet, and 00:15 would run into it, so 00:00 is the first one left
    start, cost = cheapest_start(PRICES, 2, "2026-11-20 02:00", quiet=(time(0, 30), time(1, 0)))
    assert start == pd.Timestamp("2026-11-20 00:00")
    assert cost == 50.0


def test_run_can_start_right_when_quiet_hours_end():
    start, _ = cheapest_start(PRICES, 2, "2026-11-20 02:00", quiet=(time(0, 0), time(1, 0)))
    assert start == pd.Timestamp("2026-11-20 01:00")


def test_none_when_quiet_hours_cover_everything():
    assert cheapest_start(PRICES, 2, "2026-11-20 02:00", quiet=(time(0, 0), time(3, 0))) is None


def test_quiet_hours_past_midnight():
    prices = pd.DataFrame({
        "start": pd.date_range("2026-11-20 21:00", periods=48, freq="15min"),
        "price": [100] * 4 + [10] * 32 + [60] * 12,  # cheap all night 22:00-06:00
    })
    # 21:00-22:00 costs 100 and 06:00 costs 60, so it has to wait until the morning
    start, _ = cheapest_start(prices, 4, "2026-11-21 09:00", quiet=(time(22, 0), time(6, 0)))
    assert start == pd.Timestamp("2026-11-21 06:00")
