"""EnergyPilot demo page (issue #9, R1 and R2).

Pick an appliance, a run time, the earliest start and a deadline, press Plan, and see the cheapest
start time in the price chart with a short explanation. Press Accept to save the
run in the decision log (issue #26, R5 and R6). Runs in the log can be cancelled
or moved by the user (issue #29, R7). Appliances and accepted runs are saved in SQLite,
so they are still there after a reload, and the user can add and remove appliances (issue #44, R1, R6).

Run: streamlit run app.py
"""
import math
from datetime import datetime, time, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from app.db import add_device, delete_device, list_devices, list_runs, save_run
from app.explanation import explain
from app.forecast import current_time, load_actual, load_forecast
from app.override import cancel, clash, move
from app.report import savings, total_savings
from app.scheduler import cheapest_start, touches_quiet

SLOT = timedelta(minutes=15)
UNIT = "KRW"
TYPES = ["Washing machine", "Dryer", "Dishwasher", "Climate", "Other"]
# every 15 minutes, for the time lists below
TIMES = [time(h, m) for h in range(24) for m in (0, 15, 30, 45)]


def accept(run):
    """Save the run in the log and take away the proposal."""
    save_run(run)
    st.session_state.planned = None


def pick_time(label, default, key, where=st):
    """A list of times instead of st.time_input, which looks different in each Streamlit version."""
    return where.selectbox(label, TIMES, index=TIMES.index(default), format_func=lambda t: f"{t:%H:%M}", key=key)


def rolling_price_chart(now, day_prices, daily_forecast, daily_actual, run_window):
    start, end = now - timedelta(hours=12), now + timedelta(hours=24)
    slots = pd.date_range(start.floor(SLOT), end.ceil(SLOT), freq=SLOT)
    slot_days = slots.normalize()
    frames = []
    for day in slot_days.unique():
        day_slots = slots[slot_days == day]
        observed = daily_actual(day).set_index("start")["price"].reindex(day_slots)
        observed = observed.where(observed.index <= now)
        prices = observed
        if observed.isna().any():
            forecast = day_prices if day == now.normalize() else daily_forecast(day)[0]
            prices = observed.combine_first(forecast.set_index("start")["price"].reindex(day_slots))
        sources = observed.notna().map({True: "Observed", False: "Forecast"})
        frames.append(pd.DataFrame({"start": day_slots, "price": prices.to_numpy(), "source": sources.to_numpy()}))

    timeline = pd.concat(frames, ignore_index=True)
    timeline["slot"] = timeline.index
    timeline["slot_end"] = timeline["start"] + SLOT
    timeline["is_now"] = timeline["start"].eq(now.floor(SLOT))
    timeline["cursor"] = timeline["start"].mask(timeline["is_now"], now)
    times = timeline["cursor"].dt.strftime("%a %H:%M")
    times = times.mask(timeline["is_now"], "Now · " + times)
    price_labels = timeline["price"].map(lambda price: f"{price:.2f} {UNIT}/kWh")
    timeline["readout"] = times + " · " + price_labels + " · " + timeline["source"]

    base = alt.Chart(timeline)
    line = base.mark_line(interpolate="linear", strokeWidth=2.5, clip=True, color="#1B262C").encode(
        x=alt.X("start:T", title="Time (Korea)", axis=alt.Axis(format="%a %H:%M"),
                scale=alt.Scale(domain=[start.isoformat(), end.isoformat()], nice=False)),
        y=alt.Y("price:Q", title=f"Price ({UNIT}/kWh)"),
    )
    scrubber = alt.selection_point(name="price_scrubber", fields=["slot"], on="@price_slots_marks:pointerover",
                                   clear="pointerout", toggle=False, empty=False)
    targets = base.mark_rect(opacity=0, clip=True, cursor="crosshair").encode(
        x="start:T", x2="slot_end:T",
        tooltip=[
            alt.Tooltip("cursor:T", title="Day and time", format="%a, %b %d, %H:%M"),
            alt.Tooltip("price:Q", title=f"Price ({UNIT}/kWh)", format=".2f"),
        ],
    ).properties(name="price_slots").add_params(scrubber)
    # An empty selection displays the current slot. Otherwise it displays the hovered slot.
    active = base.transform_filter({"or": [
        {"param": scrubber.name, "empty": False},
        {"and": [{"field": "is_now", "equal": True}, {"param": scrubber.name, "empty": True}]},
    ]})
    rule = active.mark_rule(color="#2E6E75", clip=True).encode(x="cursor:T")
    readout = active.mark_text(align="left", baseline="top", fontWeight="bold").encode(
        x=alt.value(8), y=alt.value(8), text="readout:N",
    )
    chart = alt.layer(line, rule, readout, targets)
    if run_window:
        shade = alt.Chart(pd.DataFrame({"start": [run_window[0]], "end": [run_window[1]]})).mark_rect(
            opacity=0.35, color="#E8A33D", clip=True).encode(x="start:T", x2="end:T")
        chart = shade + chart
    return chart


st.set_page_config(page_title="EnergyPilot", page_icon="⚡", layout="wide")
# the lists are picked with a click, so show a hand instead of the text cursor, and let the
# arrow button cover the whole box, so a second click anywhere closes the list again
st.html("""<style>
[data-testid='stSelectbox'] :is(input, button) {cursor: pointer; caret-color: transparent;}
[data-testid='stSelectbox'] [role='group'] {position: relative;}
[data-testid='stSelectbox'] input {pointer-events: none;}
[data-testid='stSelectbox'] button[aria-haspopup='listbox'] {
  position: absolute; inset: 0; width: 100%; display: flex; justify-content: flex-end;
  align-items: center; padding-right: 0.5rem; background: transparent; border: none;
}
</style>""")
st.title("EnergyPilot")
now = current_time().floor("s")
day = now.normalize()
daily_forecast = st.cache_data(load_forecast, ttl=300)
daily_actual = st.cache_data(load_actual, ttl=300)
try:
    prices, method = daily_forecast(day)
except ValueError as error:
    st.error(str(error))
    st.stop()
day_prices = prices  # the whole day, for moving a run outside the current form's times
st.info(f"Price forecast for {day:%A, %b %d, %Y} (Korea) using {method}.")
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
    earliest_time = pick_time("Start no earlier than", time(17, 0), "earliest")
    deadline_time = pick_time("Done by", time(23, 45), "deadline")
    earliest = datetime.combine(day, earliest_time)
    deadline = datetime.combine(day, deadline_time)
    tomorrow = day + timedelta(days=1)
    if deadline_time < earliest_time:
        deadline += timedelta(days=1)
        st.caption(f"Done by {deadline:%A at %H:%M} (next day).")
        prices = pd.concat([day_prices, daily_forecast(tomorrow)[0]], ignore_index=True)
    prices = prices[prices["start"] >= earliest].reset_index(drop=True)
    quiet = None
    if st.checkbox("Use quiet hours"):
        quiet = (pick_time("Quiet from", time(22, 0), "quiet_from"),
                 pick_time("Quiet until", time(6, 0), "quiet_until"))
        if quiet[0] == quiet[1]:
            st.warning("The quiet hours start and end at the same time, so they are not used.")

    # the decision log is read from the database on every rerun, so it survives a reload (R6)
    log = list_runs()
    today_runs = {i: r for i, r in enumerate(log) if day.date() <= r["deadline"].date() <= tomorrow.date()}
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

    # a removed appliance can't run, so its runs in the log are cancelled (they stay in the log as history)
    with st.expander("Remove appliance"):
        remove_name = st.selectbox("Appliance to remove", list(appliances), key="remove_name")
        planned = [i for i, r in enumerate(log) if r["Appliance"] == remove_name and r["Status"] != "Cancelled"]
        if planned:
            st.caption(f"This also cancels {len(planned)} planned run{'s' if len(planned) > 1 else ''} "
                       f"of {remove_name} in the decision log.")
        if st.button("Remove"):
            try:
                delete_device(remove_name)
                for i in planned:
                    save_run(cancel(log[i], f"Cancelled: {remove_name} was removed."))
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
            actual = daily_actual(day)
            if deadline.date() == tomorrow.date():
                actual = pd.concat([actual, daily_actual(tomorrow)], ignore_index=True)
            run_slots = pd.date_range(start, periods=slots, freq=SLOT)
            baseline_slots = pd.date_range(baseline, periods=slots, freq=SLOT)
            if run_slots.union(baseline_slots).isin(actual["start"]).all():
                real = savings(actual, start, baseline, slots, power)
                st.caption(f"Check with the real prices that day: this run would have cost {real['cost']:.0f} {UNIT}, "
                           f"and starting at {baseline:%H:%M} {real['base_cost']:.0f} {UNIT}.")
            else:
                st.caption("Actual KPX prices are unavailable for the full cost comparison.")
            # slots, power, deadline and quiet are kept so the run can be moved later (R7)
            run = {"#": len(log) + 1, "Appliance": appliance, "Start": f"{start:%H:%M}",
                   "End": f"{end:%H:%M}", f"Cost ({UNIT})": round(cost), "Why": text, "Status": "Planned",
                   "Manual": "No", "slots": slots, "power": power, "deadline": deadline, "quiet": quiet,
                   "base_cost": round(forecast["base_cost"])}  # for the savings summary (R8)
            other = clash(run, today_runs.values())
            if other:
                st.warning(f"{appliance} is already planned {other['Start']}–{other['End']}. Pick other times.")
            else:
                st.button("Accept", on_click=accept, args=(run,))

st.subheader("Prices")
st.altair_chart(rolling_price_chart(now, day_prices, daily_forecast, daily_actual, window), use_container_width=True)

st.subheader("Decision log")
active = [i for i, r in today_runs.items() if r["Status"] != "Cancelled"]
if active:
    # manual override (R7): the user picks a run and cancels or moves it
    pick_col, time_col, move_col, cancel_col = st.columns([3, 2, 1, 1], vertical_alignment="bottom")
    i = pick_col.selectbox("Change a run", active,
                           format_func=lambda i: f"#{log[i]['#']} {log[i]['Appliance']} {log[i]['Start']}–{log[i]['End']}")
    # one key per run, so the time starts at that run's start when another run is picked
    hh, mm = map(int, log[i]["Start"].split(":"))
    new_time = pick_time("Move to", time(hh, mm), f"move_to_{log[i]['#']}", time_col)
    # check the move before the button is pressed, so the user sees the price change first
    run_deadline = log[i]["deadline"]
    move_prices = day_prices
    move_day = day
    if run_deadline.date() == tomorrow.date():
        move_prices = pd.concat([day_prices, daily_forecast(tomorrow)[0]], ignore_index=True)
        if new_time <= run_deadline.time():
            move_day = tomorrow
    moved, error = move(log[i], datetime.combine(move_day, new_time), move_prices, today_runs.values())
    same_time = error is None and moved["Start"] == log[i]["Start"]
    if move_col.button("Move", disabled=error is not None or same_time):
        save_run(moved)
        st.rerun()  # so the proposal above is checked against the changed log
    if cancel_col.button("Cancel run"):
        save_run(cancel(log[i]))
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
    entries = pd.DataFrame(log).assign(Date=[r["deadline"].date().isoformat() for r in log])
    st.table(entries[["#", "Date", "Appliance", "Start", "End", f"Cost ({UNIT})", "Why", "Status", "Manual"]])
    # savings summary over the runs that are still planned (issue #31, R8)
    kept = [{"cost": r[f"Cost ({UNIT})"], "base_cost": r["base_cost"]} for r in log if r["Status"] != "Cancelled"]
    if kept:
        total = total_savings(kept)
        total_m, base_m, saving_m = st.columns(3)
        total_m.metric("Total forecast cost", f"{total['cost']} {UNIT}")
        base_m.metric("Without planning", f"{total['base_cost']} {UNIT}")
        saving_m.metric("Total saving", f"{total['saving_pct']:.0f} %")
        st.caption("Without planning = each run started at its earliest allowed time. "
                   "KPX prices are wholesale prices, so this is an estimate, not a real bill.")
else:
    st.caption("No accepted runs yet.")
