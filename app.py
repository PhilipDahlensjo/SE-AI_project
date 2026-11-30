"""EnergyPilot demo page (issue #9, R1 and R2).

Pick an appliance, a run time, the earliest start and a deadline, press Plan, and see the cheapest
start time in the price chart with a short explanation. Press Accept to save the
run in the decision log (issue #26, R5 and R6).

Run: streamlit run app.py
"""
import math
from datetime import datetime, time, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from app.explanation import explain
from app.forecast import DEMO_DAY, load_actual, load_forecast
from app.report import savings
from app.scheduler import cheapest_start, touches_quiet

SLOT = timedelta(minutes=15)
UNIT = "KRW"

# Default run time (minutes) and assumed average power (kW) per appliance.
APPLIANCES = {
    "Washing machine": (120, 0.8),
    "Dryer": (90, 2.0),
    "Dishwasher": (150, 1.0),
}


def accept(run):
    """Save the run in the log and take away the proposal."""
    st.session_state.log.append(run)
    st.session_state.planned = None


st.set_page_config(page_title="EnergyPilot", page_icon="⚡")
st.title("EnergyPilot")
prices, method = load_forecast()
st.info(f"Replay of {DEMO_DAY:%b %d, %Y}. Price forecast: {method}, made from KPX prices before that day.")
st.caption("KPX prices are wholesale prices, so the saving is an estimate, not a real bill.")

appliance = st.selectbox("Appliance", list(APPLIANCES))
default_minutes, power = APPLIANCES[appliance]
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
if st.button("Plan", type="primary"):
    st.session_state.planned = inputs

window = None
# only show the proposal while the form is unchanged, so an old plan can't be accepted
if st.session_state.get("planned") == inputs:
    slots = math.ceil(run_minutes / 15)
    result = cheapest_start(prices, slots, deadline, quiet)
    if result is None:
        st.error("Nothing fits before the deadline. Pick a later deadline, a shorter run time or fewer quiet hours.")
    else:
        start, cost_1kw = result
        end = start + slots * SLOT
        cost = cost_1kw * power
        window = (start, end)
        st.success(f"Starts {start:%H:%M}, costs {cost:.0f} {UNIT}")
        # compare with the first start the user would have been allowed to pick
        baseline = next(s for s in prices["start"] if not touches_quiet(s, slots, quiet))
        text = explain(appliance, prices, start, baseline, slots, power)
        st.write(f"{text} Done before the deadline, {deadline:%a %H:%M}.")
        real = savings(load_actual(), start, baseline, slots, power)
        st.caption(f"Check with the real prices that day: this run would have cost {real['cost']:.0f} {UNIT}, "
                   f"and starting at {baseline:%H:%M} {real['base_cost']:.0f} {UNIT}.")
        run = {"Appliance": appliance, "Start": f"{start:%H:%M}", "End": f"{end:%H:%M}",
               f"Cost ({UNIT})": round(cost), "Why": text, "Status": "Planned"}
        # all runs are on the same day, so I can compare the HH:MM texts directly
        clash = next((r for r in st.session_state.log if r["Appliance"] == appliance
                      and r["Start"] < run["End"] and run["Start"] < r["End"]), None)
        if clash:
            st.warning(f"{appliance} is already planned {clash['Start']}–{clash['End']}. Pick other times.")
        else:
            st.button("Accept", on_click=accept, args=(run,))

chart = alt.Chart(prices).mark_line(interpolate="step-after").encode(
    x=alt.X("start:T", title="Time", axis=alt.Axis(format="%a %H:%M")),  # 24-hour, like "Done by"
    y=alt.Y("price:Q", title=f"Forecast price ({UNIT}/kWh)"),
)
if window:
    shade = alt.Chart(pd.DataFrame({"start": [window[0]], "end": [window[1]]})).mark_rect(
        opacity=0.25, color="green").encode(x="start:T", x2="end:T")
    chart = shade + chart
st.altair_chart(chart)

st.subheader("Decision log")
if st.session_state.log:
    st.table(pd.DataFrame(st.session_state.log))
else:
    st.caption("No accepted runs yet.")
