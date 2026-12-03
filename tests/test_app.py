import json
import sys
from datetime import time
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).parents[1]))  # so "app" can be imported when running pytest
from app import db, forecast


@pytest.fixture(scope="module")
def kpx_prices(tmp_path_factory):
    path = tmp_path_factory.mktemp("kpx") / forecast.PRICES.name
    # only prices up to Nov 16, so the tests don't change when newer prices are added
    prices = pd.read_csv(forecast.PRICES)
    prices[prices["start"] < "2026-11-17"].to_csv(path, index=False)
    return path


@pytest.fixture(autouse=True)
def use_baseline(monkeypatch, kpx_prices, tmp_path):
    monkeypatch.setattr(forecast, "current_time", lambda: pd.Timestamp("2026-11-16 10:07"))
    monkeypatch.setattr(forecast, "PRICES", kpx_prices)

    def model_unavailable(*args, **kwargs):
        raise OSError("Cannot load the model")

    monkeypatch.setattr(forecast, "chronos_2", model_unavailable)
    # a new database with only the three demo appliances, not the real file
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "test.db")


def run_app():
    at = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=30)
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


def test_new_day_can_plan_without_actual_prices(monkeypatch):
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")

    monkeypatch.setattr(forecast, "current_time", lambda: pd.Timestamp("2026-12-02 10:07"))
    at.run()
    assert "Wednesday, Dec 02, 2026" in at.info[0].value
    assert "Move" not in [b.label for b in at.button]
    click(at, "Plan")
    assert any("Actual KPX prices are unavailable" in c.value for c in at.caption)
    click(at, "Accept")
    assert at.table[0].value["Date"].tolist() == ["2026-11-16", "2026-12-02"]


def test_chart_spans_the_rolling_window_and_resets_the_scrubber():
    at = run_app()
    assert not at.exception
    proto = at.get("vega_lite_chart")[0].proto
    spec = json.loads(proto.spec)
    assert spec["layer"][0]["mark"]["interpolate"] == "linear"
    assert spec["layer"][0]["encoding"]["x"]["scale"]["domain"] == [
        "2026-11-15T22:07:00", "2026-11-17T10:07:00",
    ]
    assert spec["params"][0]["select"]["on"] == "@price_slots_marks:pointerover"
    assert spec["params"][0]["select"]["clear"] == "pointerout"
    tooltip = spec["layer"][-1]["encoding"]["tooltip"]
    assert [field["field"] for field in tooltip] == ["cursor", "price"]
    assert spec["layer"][1]["transform"][0]["filter"]["or"][1]["and"][0] == {"field": "is_now", "equal": True}
    dataset = next(dataset for dataset in proto.datasets if dataset.name == spec["data"]["name"])
    timeline = pa.ipc.open_stream(dataset.data.data).read_all().to_pandas()
    default = timeline.loc[timeline["is_now"]].iloc[0]
    assert default["start"] == pd.Timestamp("2026-11-16 10:00")
    assert default["cursor"] == pd.Timestamp("2026-11-16 10:07")
    assert default["source"] == "Observed"
    assert timeline.loc[timeline["start"] > default["cursor"], "source"].eq("Forecast").all()


def test_shows_error_when_nothing_fits():
    at = run_app()
    at.selectbox(key="deadline").set_value(time(18, 0)).run()  # 2 hours don't fit in 17:00-18:00
    at.button[0].click().run()
    assert not at.exception
    assert len(at.error) == 1
    assert len(at.success) == 0


def test_earlier_done_by_time_uses_the_next_day():
    at = run_app()
    at.selectbox(key="earliest").set_value(time(23, 45))
    at.selectbox(key="deadline").set_value(time(2, 0)).run()
    click(at, "Plan")
    click(at, "Accept")
    assert at.table[0].value["Date"].tolist() == ["2026-11-17"]
    assert "Cancel run" in [button.label for button in at.button]
    click(at, "Plan")
    assert any("already planned" in warning.value for warning in at.warning)


def test_quiet_hours_are_respected_on_the_page():
    at = run_app()
    at.checkbox[0].check().run()  # 22:00-06:00
    at.button[0].click().run()
    assert not at.exception
    # 21:00 would run into the quiet hours, 20:00 is done right at 22:00
    assert at.success[0].value.startswith("Starts 20:00")


def test_comparison_starts_outside_the_quiet_hours():
    at = run_app()
    at.selectbox(key="earliest").set_value(time(3, 0))
    at.selectbox(key="deadline").set_value(time(12, 0))
    at.checkbox[0].check().run()  # 22:00-06:00, so 06:00 is the first allowed start
    at.button[0].click().run()
    assert not at.exception
    assert any("tarting at 06:00" in m.value for m in at.markdown)


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def test_nothing_is_logged_before_accept():
    at = run_app()
    click(at, "Plan")
    assert db.list_runs() == []
    assert len(at.table) == 0


def test_accepted_runs_end_up_in_the_log():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    assert len(at.success) == 0  # the proposal is gone, so it can't be accepted twice
    at.selectbox[0].set_value("Dishwasher").run()
    click(at, "Plan")
    click(at, "Accept")
    log = at.table[0].value
    assert log["Appliance"].tolist() == ["Washing machine", "Dishwasher"]
    assert log["Start"].tolist()[0] == "21:00"
    assert log["Cost (KRW)"].tolist()[0] == 200
    assert log["Why"].tolist()[0].startswith("Washing machine runs 21:00–23:00, 28 % cheaper")
    assert log["Why"].tolist()[1].startswith("Dishwasher runs")


def test_old_proposal_disappears_when_the_form_changes():
    at = run_app()
    click(at, "Plan")
    at.selectbox(key="deadline").set_value(time(22, 0)).run()
    assert len(at.success) == 0
    assert "Accept" not in [b.label for b in at.button]


def test_same_appliance_cannot_overlap():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")  # 21:00-23:00
    at.checkbox[0].check().run()  # quiet from 22:00, so now it wants 20:00-22:00
    click(at, "Plan")
    assert "already planned 21:00–23:00" in at.warning[0].value
    assert "Accept" not in [b.label for b in at.button]


def test_same_appliance_can_run_right_after():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")  # 21:00-23:00
    at.selectbox(key="deadline").set_value(time(21, 0)).run()  # now it has to be done by 21:00
    click(at, "Plan")
    click(at, "Accept")  # 19:00-21:00
    assert at.table[0].value["Start"].tolist() == ["21:00", "19:00"]


def test_different_appliances_can_overlap():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    at.selectbox[0].set_value("Dryer").run()
    click(at, "Plan")
    click(at, "Accept")
    assert at.table[0].value["Start"].tolist() == ["21:00", "21:00"]


def move_to(at, hh_mm):
    at.selectbox(key="move_to_1").set_value(time(*hh_mm)).run()
    click(at, "Move")


def test_user_can_cancel_a_run():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    click(at, "Cancel run")
    log = at.table[0].value
    assert log["Status"].tolist() == ["Cancelled"]
    assert log["Manual"].tolist() == ["Yes"]
    assert log["Why"].tolist() == ["Changed by user: cancelled."]
    assert "Move" not in [b.label for b in at.button]  # nothing left to change


def test_user_can_move_a_run():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")  # 21:00-23:00
    move_to(at, (19, 0))
    log = at.table[0].value
    assert (log["Start"].tolist(), log["End"].tolist()) == (["19:00"], ["21:00"])
    assert log["Status"].tolist() == ["Moved"]
    assert log["Manual"].tolist() == ["Yes"]
    assert log["Why"].tolist() == ["Changed by user: moved from 21:00 to 19:00."]
    assert log["Cost (KRW)"].tolist()[0] > 200  # 21:00 was the cheapest start


def test_move_past_the_deadline_is_refused_on_the_page():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    at.selectbox(key="move_to_1").set_value(time(22, 0)).run()  # would end 00:00, deadline 23:45
    assert "after the deadline" in at.error[0].value  # shown before pressing Move
    assert next(b for b in at.button if b.label == "Move").disabled
    assert at.table[0].value["Start"].tolist() == ["21:00"]


def test_price_change_is_shown_before_moving():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")  # 21:00-23:00, 200 KRW
    at.selectbox(key="move_to_1").set_value(time(19, 0)).run()
    warning = at.warning[0].value
    assert warning.startswith("Moving to 19:00: forecast cost ")
    assert "more than now (200 KRW)" in warning
    assert at.table[0].value["Start"].tolist() == ["21:00"]  # nothing moved yet


def test_cancelled_run_does_not_block_a_new_plan():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    click(at, "Cancel run")
    click(at, "Plan")
    assert len(at.warning) == 0
    click(at, "Accept")
    assert at.table[0].value["Status"].tolist() == ["Cancelled", "Planned"]


def test_user_can_add_an_appliance():
    at = run_app()
    at.text_input[0].set_value("Heater")
    at.selectbox[3].set_value("Climate")  # [1] and [2] are the times above
    at.number_input[1].set_value(1500)  # power (W); [0] is the run time above
    click(at, "Add")
    assert "Heater" in at.selectbox[0].options
    at.selectbox[0].set_value("Heater").run()
    assert at.number_input[0].value == 60  # the run time comes from the new appliance's cycle
    assert "Assumed average power: 1.5 kW" in [c.value for c in at.caption]


def test_invalid_appliance_shows_an_error():
    at = run_app()
    at.text_input[0].set_value("Dryer")  # already exists
    click(at, "Add")
    assert "already an appliance called Dryer" in at.error[0].value
    assert at.selectbox[0].options == ["Washing machine", "Dryer", "Dishwasher"]


def remove(at, name):
    at.selectbox(key="remove_name").set_value(name).run()
    click(at, "Remove")


def test_user_can_remove_an_appliance():
    at = run_app()
    remove(at, "Dryer")
    assert at.selectbox[0].options == ["Washing machine", "Dishwasher"]
    assert at.selectbox(key="remove_name").options == ["Washing machine", "Dishwasher"]


def test_runs_of_a_removed_appliance_are_cancelled():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")  # Washing machine
    at.selectbox[0].set_value("Dryer").run()
    click(at, "Plan")
    click(at, "Accept")
    at.selectbox(key="remove_name").set_value("Dryer").run()
    assert any("cancels 1 planned run of Dryer" in c.value for c in at.caption)  # shown before pressing Remove
    click(at, "Remove")
    log = at.table[0].value  # both runs stay in the log, only the Dryer run is cancelled
    assert log["Appliance"].tolist() == ["Washing machine", "Dryer"]
    assert log["Status"].tolist() == ["Planned", "Cancelled"]
    assert log["Why"].tolist()[1] == "Cancelled: Dryer was removed."
    assert log["Manual"].tolist() == ["No", "Yes"]


def test_decision_log_survives_a_reload():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    move_to(at, (19, 0))
    at = run_app()  # a new session, like reloading the page
    log = at.table[0].value
    assert (log["Appliance"].tolist(), log["Start"].tolist()) == (["Washing machine"], ["19:00"])
    assert log["Status"].tolist() == ["Moved"]


def summary(at):
    return {m.label: m.value for m in at.metric if m.label in ("Total forecast cost", "Without planning", "Total saving")}


def test_savings_summary_adds_up_the_runs():
    at = run_app()
    assert summary(at) == {}  # nothing accepted yet
    click(at, "Plan")
    click(at, "Accept")  # washing machine 21:00, 200 KRW
    at.selectbox[0].set_value("Dishwasher").run()
    click(at, "Plan")
    click(at, "Accept")
    costs = at.table[0].value["Cost (KRW)"].tolist()
    bases = [r["base_cost"] for r in db.list_runs()]
    assert summary(at)["Total forecast cost"] == f"{sum(costs)} KRW"
    assert summary(at)["Without planning"] == f"{sum(bases)} KRW"
    assert summary(at)["Total saving"] == f"{100 * (sum(bases) - sum(costs)) / sum(bases):.0f} %"
    assert any("estimate" in c.value for c in at.caption)


def test_cancelled_run_leaves_the_savings_summary():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")
    click(at, "Cancel run")
    assert summary(at) == {}


def test_moved_run_counts_its_new_cost():
    at = run_app()
    click(at, "Plan")
    click(at, "Accept")  # 21:00, 200 KRW
    move_to(at, (19, 0))
    cost = at.table[0].value["Cost (KRW)"].tolist()[0]
    assert summary(at)["Total forecast cost"] == f"{cost} KRW"
