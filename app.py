"""EnergyPilot demo page (issue #9, R1 and R2).

Pick an appliance, a run time, the earliest start and a deadline, press Plan, and see the cheapest
start time in the price chart with a short explanation. Press Accept to save the
run in the decision log (issue #26, R5 and R6). Runs in the log can be cancelled
or moved by the user (issue #29, R7). Appliances are saved in SQLite, and the user
can add new ones (issue #44, R1).

Run: streamlit run app.py
"""
import math
from datetime import datetime, time, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from app.db import add_device, list_devices
from app.explanation import explain
from app.forecast import DEMO_DAY, load_actual, load_forecast
from app.override import cancel, clash, move
from app.report import savings
from app.scheduler import cheapest_start, touches_quiet

SLOT = timedelta(minutes=15)
UNIT = "KRW"
TYPES = ["Washing machine", "Dryer", "Dishwasher", "Climate", "Other"]


def accept(run):
    """Save the run in the log and take away the proposal."""
    st.session_state.log.append(run)
    st.session_state.planned = None


st.set_page_config(page_title="EnergyPilot", page_icon="⚡", layout="wide")
st.title("EnergyPilot")
prices, method = load_forecast()
day_prices = prices  # the whole day, for moving a run outside the current form's times
st.info(f"Replay of {DEMO_DAY:%b %d, %Y}. Price forecast: {method}, made from KPX prices before that day.")
st.caption("KPX prices are wholesale prices, so the saving is an estimate, not a real bill.")

# form on the left, result on the right (issue #39)
form_col, result_col = st.columns([1, 2], gap="large")
with form_col:
    st.subheader("Your intent")
    # default run time (minutes) and assumed average power (kW) per appliance
    appliances = list_devices()
    appliance = st.selectbox("Appliance", list(appliances))
    default_minutes, power = appliances[appliance]
    run_minutes = st.number_input("Run time (minutes)", 15, 600, default_minutes, step=15)
    st.caption(f"Assumed average power: {power} kW")
    earliest_time = st.time_input("Start no earlier than", time(17, 0), step=SLOT)
    deadline_time = st.time_input("Done by", time(23, 45), step=SLOT)
    earliest = datetime.combine(DEMO_DAY, earliest_time)
    deadline = datetime.combine(DEMO_DAY, deadline_time)
    prices = prices[prices["start"] >= earliest].reset_index(drop=True)
    quiet = None
    if st.checkbox("Use quiet hours"):
        quiet = (st.time_input("Quiet from", time(22, 0), step=SLOT),
                 st.time_input("Quiet until", time(6, 0), step=SLOT))
        if quiet[0] == quiet[1]:
            st.warning("The quiet hours start and end at the same time, so they are not used.")

    # Streamlit reruns the whole page on every click, so the log has to live in session_state
    st.session_state.setdefault("log", [])
    inputs = (appliance, run_minutes, earliest, deadline, quiet)
    if st.button("Plan", type="primary", use_container_width=True):
        st.session_state.planned = inputs

    # below the Plan button, so the widgets above keep their place on the page (R1)
    with st.expander("Add appliance"):
        with st.form("add_appliance", clear_on_submit=True):
            new_name = st.text_input("Name")
            new_type = st.selectbox("Type", TYPES)
            new_power = st.number_input("Power (W)", 1, 10000, 1000, step=100)
            new_cycle = st.number_input("Cycle (minutes)", 15, 600, 60, step=15)
            if st.form_submit_button("Add"):
                try:
                    add_device(new_name, new_type, new_power, new_cycle)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

window = None
with result_col:
    st.subheader("Proposal")
    # only show the proposal while the form is unchanged, so an old plan can't be accepted
    if st.session_state.get("planned") != inputs:
        st.caption("Pick an appliance and the times, then press Plan.")
    else:
        slots = math.ceil(run_minutes / 15)
        result = cheapest_start(prices, slots, deadline, quiet)
        if result is None:
            st.error("Nothing fits before the deadline. Pick a later deadline, a shorter run time or fewer quiet hours.")
        else:
            start, cost_1kw = result
            end = start + slots * SLOT
            cost = cost_1kw * power
            window = (start, end)
            # compare with the first start the user would have been allowed to pick
            baseline = next(s for s in prices["start"] if not touches_quiet(s, slots, quiet))
            forecast = savings(prices, start, baseline, slots, power)
            start_m, cost_m, saving_m = st.columns(3)
            start_m.metric(f"Start (done {end:%H:%M})", f"{start:%H:%M}")
            cost_m.metric("Forecast cost", f"{cost:.0f} {UNIT}")
            saving_m.metric(f"Saving vs. {baseline:%H:%M}", f"{forecast['saving_pct']:.0f} %")
            st.success(f"Starts {start:%H:%M}, costs {cost:.0f} {UNIT}")
            text = explain(appliance, prices, start, baseline, slots, power)
            st.write(f"{text} Done before the deadline, {deadline:%a %H:%M}.")
            real = savings(load_actual(), start, baseline, slots, power)
            st.caption(f"Check with the real prices that day: this run would have cost {real['cost']:.0f} {UNIT}, "
                       f"and starting at {baseline:%H:%M} {real['base_cost']:.0f} {UNIT}.")
            # slots, power, deadline and quiet are kept so the run can be moved later (R7)
            run = {"#": len(st.session_state.log) + 1, "Appliance": appliance, "Start": f"{start:%H:%M}",
                   "End": f"{end:%H:%M}", f"Cost ({UNIT})": round(cost), "Why": text, "Status": "Planned",
                   "Manual": "No", "slots": slots, "power": power, "deadline": deadline, "quiet": quiet}
            other = clash(run, st.session_state.log)
            if other:
                st.warning(f"{appliance} is already planned {other['Start']}–{other['End']}. Pick other times.")
            else:
                st.button("Accept", on_click=accept, args=(run,))

# forecast line, and after Plan also the chosen run (amber) and the real prices (dashed)
lines = prices.assign(series="Forecast price")
if window:
    actual = load_actual()
    lines = pd.concat([lines, actual[actual["start"] >= earliest].assign(series="Real price")])
series = ["Forecast price", "Real price"] if window else ["Forecast price"]
chart = alt.Chart(lines).mark_line(interpolate="step-after", strokeWidth=2.5).encode(
    x=alt.X("start:T", title="Time", axis=alt.Axis(format="%a %H:%M")),  # 24-hour, like "Done by"
    y=alt.Y("price:Q", title=f"Price ({UNIT}/kWh)"),
    color=alt.Color("series:N", title=None, legend=alt.Legend(orient="top"),
                    scale=alt.Scale(domain=series, range=["#1B262C", "#9AA8B0"][:len(series)])),
    strokeDash=alt.StrokeDash("series:N", legend=None,
                              scale=alt.Scale(domain=series, range=[[1, 0], [6, 4]][:len(series)])),
)
if window:
    shade = alt.Chart(pd.DataFrame({"start": [window[0]], "end": [window[1]]})).mark_rect(
        opacity=0.35, color="#E8A33D").encode(x="start:T", x2="end:T")
    chart = shade + chart
st.subheader("Prices")
st.altair_chart(chart, use_container_width=True)

st.subheader("Decision log")
log = st.session_state.log
active = [i for i, r in enumerate(log) if r["Status"] != "Cancelled"]
if active:
    # manual override (R7): the user picks a run and cancels or moves it
    pick_col, time_col, move_col, cancel_col = st.columns([3, 2, 1, 1], vertical_alignment="bottom")
    i = pick_col.selectbox("Change a run", active,
                           format_func=lambda i: f"#{log[i]['#']} {log[i]['Appliance']} {log[i]['Start']}–{log[i]['End']}")
    # one key per run, so the time starts at that run's start when another run is picked
    hh, mm = map(int, log[i]["Start"].split(":"))
    new_time = time_col.time_input("Move to", time(hh, mm), step=SLOT, key=f"move_to_{log[i]['#']}")
    # check the move before the button is pressed, so the user sees the price change first
    moved, error = move(log[i], datetime.combine(DEMO_DAY, new_time), day_prices, log)
    same_time = error is None and moved["Start"] == log[i]["Start"]
    if move_col.button("Move", disabled=error is not None or same_time):
        log[i] = moved
        st.rerun()  # so the proposal above is checked against the changed log
    if cancel_col.button("Cancel run"):
        log[i] = cancel(log[i])
        st.rerun()
    if error:
        st.error(error)
    elif not same_time:
        old, new = log[i][f"Cost ({UNIT})"], moved[f"Cost ({UNIT})"]
        change = f"{abs(new - old)} {UNIT} ({abs(new - old) / old:.0%})" if old else f"{abs(new - old)} {UNIT}"
        text = f"Moving to {moved['Start']}: forecast cost {new} {UNIT}"
        if new > old:
            st.warning(f"{text}, {change} more than now ({old} {UNIT}).")
        elif new < old:
            st.success(f"{text}, {change} less than now ({old} {UNIT}).")
        else:
            st.info(f"{text}, the same as now.")
if log:
    st.table(pd.DataFrame(log)[["#", "Appliance", "Start", "End", f"Cost ({UNIT})", "Why", "Status", "Manual"]])
else:
    st.caption("No accepted runs yet.")
