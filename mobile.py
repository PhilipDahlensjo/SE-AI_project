"""EnergyPilot as a phone app, a sketch to try out (not the main demo).

Three screens like the design sketch: Home (price today and the appliances),
Plan (pick the times, see the best start, accept) and Log (accepted runs,
move or cancel). It uses the same scheduler, forecast, database and override
code as app.py.

Run: streamlit run mobile.py
"""
import base64
import math
from datetime import datetime, time, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from app.db import add_device, delete_device, list_devices, list_runs, save_run
from app.explanation import explain
from app.forecast import current_time, load_actual, load_forecast
from app.override import cancel, clash, move, run_window
from app.report import savings, total_savings
from app.scheduler import cheapest_start, touches_quiet

SLOT = timedelta(minutes=15)
UNIT = "KRW"
TIMES = [time(h, m) for h in range(24) for m in (0, 15, 30, 45)]
TYPES = ["Washing machine", "Dryer", "Dishwasher", "Climate", "Other"]
AMBER, DARK, GREY, LIGHT = "#E8A33D", "#1B262C", "#5F6B73", "#C9CFD3"

# simple line icons per appliance type, anything else gets the plug
ICONS = {
    "Washing machine": '<rect x="4" y="3" width="16" height="18" rx="3"/><circle cx="12" cy="13" r="4.5"/><path d="M7.5 6.5h2"/>',
    "Dryer": '<rect x="4" y="3" width="16" height="18" rx="3"/><circle cx="12" cy="13" r="4.5"/><path d="M10 12.5c1-1 3-1 4 0"/>',
    "Dishwasher": '<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M4 8h16M8 12v5M12 12v5M16 12v5"/>',
}
PLUG = '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>'

CSS = f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;500;600;700&family=Noto+Serif:wght@700&display=swap');
html, body, [data-testid='stAppViewContainer'], .stApp {{background: #F4F5F7; font-family: 'Noto Sans', sans-serif;}}
header[data-testid='stHeader'], footer, [data-testid='stToolbar'] {{display: none;}}
.block-container {{max-width: 420px; padding: 28px 18px 110px;}}
/* keep columns side by side on a phone, Streamlit stacks them below 640 px */
[data-testid='stHorizontalBlock'] {{flex-wrap: nowrap !important; gap: 10px;}}
[data-testid='stColumn'] {{min-width: 0 !important; flex: 1 1 0 !important; width: auto !important;}}
h1.ep-title {{font-family: 'Noto Serif', Georgia, serif; font-size: 28px; margin: 0; color: {DARK}; padding: 0;}}
.ep-sub {{color: {GREY}; font-size: 14px; margin-top: 2px;}}
.ep-label {{color: {GREY}; font-size: 13px; font-weight: 500;}}
.ep-pill {{display: inline-block; font-size: 12px; font-weight: 600; color: #8A4B00; background: #FBEBD3;
          padding: 4px 10px; border-radius: 12px;}}
.ep-good {{color: #1F6B3A; background: #E3F2E8;}}
.ep-h2 {{font-size: 16px; font-weight: 600; color: {DARK}; margin: 6px 0 -4px;}}
/* white rounded cards: every container whose key starts with card */
[class*='st-key-card'] {{background: #FFFFFF; border-radius: 18px; padding: 16px; border: none;}}
.st-key-card_best {{border: 1.5px solid {AMBER};}}
.st-key-card_summary {{background: {DARK};}}
/* pill buttons; the primary one is the amber call to action */
.stButton button, .stFormSubmitButton button, [data-testid='stPopover'] button {{border-radius: 22px; min-height: 40px;
          font-weight: 600;}}
.stButton button[kind='primary'] {{background: {AMBER}; border: none; color: {DARK}; min-height: 52px;
          border-radius: 26px; font-size: 16px;}}
/* bottom tab bar fixed to the screen */
.st-key-nav {{position: fixed; bottom: 0; left: 50%; transform: translateX(-50%); width: 100%; max-width: 420px;
          background: #FFFFFF; border-top: 1px solid #E6E9EC; padding: 8px 18px 18px; z-index: 100;}}
.st-key-nav .stButton button {{border: none; background: transparent; color: {GREY}; font-weight: 500;}}
.st-key-nav_{{screen}} .stButton button, .st-key-nav_{{screen}} button {{color: {DARK}; font-weight: 700;}}
/* lists open and close with a click anywhere in the box, no text cursor */
[data-testid='stSelectbox'] :is(input, button) {{cursor: pointer; caret-color: transparent;}}
[data-testid='stSelectbox'] [role='group'] {{position: relative;}}
[data-testid='stSelectbox'] input {{pointer-events: none;}}
[data-testid='stSelectbox'] button[aria-haspopup='listbox'] {{position: absolute; inset: 0; width: 100%; display: flex;
          justify-content: flex-end; align-items: center; padding-right: 0.5rem; background: transparent; border: none;}}
</style>"""


def icon(kind, size=30):
    path = ICONS.get(kind, PLUG)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
           f'stroke="{DARK}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{path}</svg>')
    # st.html removes inline svg, so it goes in as an image
    return f'<img alt="" width="{size}" height="{size}" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'



def go(screen, appliance=None):
    st.session_state.screen = screen
    if appliance:
        st.session_state.appliance = appliance


def when(ts, day):
    """"21:45" today, "Thu 01:30" on the next day."""
    return f"{ts:%H:%M}" if ts.date() == day.date() else f"{ts:%a %H:%M}"


def bars(data, window, height, step):
    """Simple bar chart: run `window` in amber, past bars lighter, a thin line at now.

    `data` has start, price and source ("Real" or "Forecast"); hover shows the bar's numbers.
    """
    kind = data["start"].map(lambda t: "run" if window and window[0] <= t < window[1]
                             else "past" if t + step <= now else "ahead")
    data = data.assign(kind=kind, label=data["start"].dt.strftime("%a %H:%M"))
    chart = alt.Chart(data).mark_bar(cornerRadius=2).encode(
        x=alt.X("start:T", title=None, axis=alt.Axis(format="%H:%M", grid=False, domain=False, ticks=False,
                                                    labelColor=GREY, labelFontSize=10, tickCount=6)),
        y=alt.Y("price:Q", axis=None, scale=alt.Scale(zero=True)),
        color=alt.Color("kind:N", legend=None,
                        scale=alt.Scale(domain=["run", "past", "ahead"], range=[AMBER, "#E3E7EA", LIGHT])),
        tooltip=[alt.Tooltip("label:N", title="Time"), alt.Tooltip("price:Q", title=f"{UNIT}/kWh", format=".0f"),
                 alt.Tooltip("source:N", title="Price")],
    )
    if data["start"].min() <= now <= data["start"].max() + step:
        chart += alt.Chart(pd.DataFrame({"now": [now]})).mark_rule(color=DARK, strokeWidth=1.5).encode(x="now:T")
    return chart.properties(height=height).configure_view(stroke=None)


def rolling_bars(window):
    """Hourly bars from 12 hours back to 24 hours ahead; real prices where they are out."""
    slots = pd.date_range((now - timedelta(hours=12)).floor("h"), (now + timedelta(hours=24)).ceil("h"),
                          freq=SLOT, inclusive="left")
    days = [day - timedelta(days=1), day, day + timedelta(days=1)]
    fc = pd.concat([forecast(d)[0] for d in days]).drop_duplicates("start").set_index("start")["price"]
    real = pd.concat([actual(d) for d in days]).drop_duplicates("start").set_index("start")["price"]
    real = real[real.index < now]
    price = real.reindex(slots).combine_first(fc.reindex(slots))
    source = pd.Series(slots.isin(real.index), index=slots).map({True: "Real", False: "Forecast"})
    data = pd.DataFrame({"start": slots, "price": price.to_numpy(), "source": source.to_numpy()})
    hourly = data.groupby(data["start"].dt.floor("h"), as_index=False).agg(
        price=("price", "mean"), source=("source", lambda s: "Real" if (s == "Real").all() else "Forecast"))
    return bars(hourly, window, 120, timedelta(hours=1))


def pick_time(label, default, key, where=st):
    return where.selectbox(label, TIMES, index=TIMES.index(default), format_func=lambda t: f"{t:%H:%M}", key=key)


st.set_page_config(page_title="EnergyPilot", page_icon="⚡", layout="centered")
st.session_state.setdefault("screen", "home")
screen = st.session_state.screen
st.html(CSS.replace("{screen}", screen))

now = current_time().floor("s")
day = now.normalize()
try:
    forecast = st.cache_data(load_forecast, ttl=300)
    actual = st.cache_data(load_actual, ttl=300)
    prices, method = forecast(day)
    # today and tomorrow, so a run can go past midnight
    tomorrow = day + timedelta(days=1)
    two_days = pd.concat([prices, forecast(tomorrow)[0]], ignore_index=True)
    two_days_actual = pd.concat([actual(day), actual(tomorrow)], ignore_index=True)
except ValueError as error:
    st.error(str(error))
    st.stop()
# the decision log is read from the database on every rerun, so it survives a reload (R6).
# Cancelled runs stay in the database as history but are not shown here.
saved_runs = list_runs()
log = [r for r in saved_runs if r["Status"] != "Cancelled" and r["deadline"] >= day]
appliances = list_devices()

# ---------- Home ----------
if screen == "home":
    st.html(f'<h1 class="ep-title">EnergyPilot</h1><div class="ep-sub">{day:%A, %b} {day.day} · Korea</div>')

    with st.container(key="card_price"):
        price_now = prices.loc[prices["start"] <= now, "price"].iloc[-1]
        expensive = price_now > prices["price"].median()
        tag = '<span class="ep-pill">Expensive now</span>' if expensive else '<span class="ep-pill ep-good">Cheap now</span>'
        st.html(f'<div style="display:flex;justify-content:space-between;align-items:flex-start">'
                f'<div><div class="ep-label">Price now</div><div style="font-size:32px;font-weight:700">{price_now:.0f} '
                f'<span style="font-size:14px;font-weight:400;color:{GREY}">{UNIT}/kWh</span></div></div>{tag}</div>')
        # the cheapest 2 hours in the next 12, so late in the evening it still looks past midnight
        ahead = two_days[two_days["start"] >= now.ceil(SLOT)].reset_index(drop=True)
        cheap = cheapest_start(ahead, 8, now.ceil(SLOT) + timedelta(hours=12))
        window = (cheap[0], cheap[0] + 8 * SLOT) if cheap else None
        st.altair_chart(rolling_bars(window), use_container_width=True)
        if window:
            st.html(f'<div style="font-size:13px"><span style="display:inline-block;width:10px;height:10px;'
                    f'border-radius:3px;background:{AMBER};margin-right:6px"></span>Cheapest 2 hours in the next 12: '
                    f'<b>{when(window[0], day)} – {when(window[1], day)}</b></div>')
        st.caption(f"Forecast: {method}. Wholesale prices, so costs are estimates.")

    st.html('<div class="ep-h2">Appliances</div>')
    names = list(appliances)
    for row in range(0, len(names) + 1, 2):
        cols = st.columns(2)
        for col, name in zip(cols, names[row:row + 2] + ([None] if row + 2 > len(names) else [])):
            with col:
                if name is None:  # last cell: add a new appliance
                    with st.popover("＋ Add or remove", use_container_width=True):
                        st.html('<div class="ep-h2" style="margin:0">Add an appliance</div>')
                        with st.form("add", clear_on_submit=True):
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
                        # a removed appliance can't run, so its planned runs are cancelled
                        st.html('<div class="ep-h2" style="margin:0">Remove an appliance</div>')
                        remove_name = st.selectbox("Appliance to remove", names, key="remove_name")
                        doomed = [r for r in log if r["Appliance"] == remove_name]
                        if doomed:
                            st.caption(f"This also cancels {len(doomed)} planned run{'s' if len(doomed) > 1 else ''} "
                                       f"of {remove_name}.")
                        if st.button(f"Remove {remove_name}", key="remove"):
                            try:
                                delete_device(remove_name)
                                for r in doomed:
                                    save_run(cancel(r, f"Cancelled: {remove_name} was removed."))
                                st.rerun()
                            except ValueError as e:
                                st.error(str(e))
                    continue
                minutes, power = appliances[name]
                planned = [r for r in log if r["Appliance"] == name]
                with st.container(key=f"card_app_{row}_{name.replace(' ', '_')}"):
                    st.html(f'<div style="font-size:15px;font-weight:600">{name}</div>'
                            f'<div class="ep-label" style="font-size:12px">{minutes} min · {power:g} kW</div>'
                            f'<div style="margin-top:10px">{icon(name)}</div>')
                    if planned:
                        st.html(f'<span class="ep-pill">Planned {planned[-1]["Start"]}</span>')
                    else:
                        st.button("Plan", key=f"plan_{name}", on_click=go, args=("plan", name), type="secondary")

# ---------- Plan ----------
elif screen == "plan":
    st.html('<h1 class="ep-title" style="font-size:22px">Plan a run</h1>')
    names = list(appliances)
    if st.session_state.get("appliance") not in names:  # first time, or the appliance was removed
        st.session_state.appliance = names[0]
    appliance = st.segmented_control("Appliance", names, key="appliance", label_visibility="collapsed") or names[0]
    default_minutes, power = appliances[appliance]

    with st.container(key="card_form"):
        run_minutes = st.number_input("Run time (minutes)", 15, 600, default_minutes, step=15, key=f"minutes_{appliance}")
        st.caption(f"Assumed average power: {power:g} kW")
        a, b = st.columns(2)
        # start at the next quarter, done 8 hours later
        next_slot = now.ceil(SLOT)
        earliest_time = pick_time("Start no earlier than", next_slot.time(), "earliest", a)
        deadline_time = pick_time("Done by", (next_slot + timedelta(hours=8)).time(), "deadline", b)
        quiet = None
        if st.toggle("Quiet hours"):
            a, b = st.columns(2)
            quiet = (pick_time("From", time(22, 0), "quiet_from", a), pick_time("Until", time(6, 0), "quiet_until", b))
            if quiet[0] == quiet[1]:
                st.warning("The quiet hours start and end at the same time, so they are not used.")
        # Done by is the next time the clock shows that time, like "laundry done by 07:00"
        deadline = datetime.combine(day, deadline_time)
        if deadline <= next_slot:
            deadline += timedelta(days=1)
        # the start is the last time with that clock time before the deadline, but never in the past
        earliest = datetime.combine(deadline.date(), earliest_time)
        if earliest >= deadline:
            earliest -= timedelta(days=1)
        if earliest < next_slot:
            st.caption(f"{earliest_time:%H:%M} has passed, so it can start from {when(next_slot, day)}.")
            earliest = next_slot
        if deadline.date() > day.date():
            st.caption(f"From {when(earliest, day)}, done by {deadline:%A %H:%M}.")

    allowed = two_days[two_days["start"] >= earliest].reset_index(drop=True)
    slots = math.ceil(run_minutes / 15)
    result = cheapest_start(allowed, slots, deadline, quiet)
    if result is None:
        # say why: the window is too short, or the quiet hours take too much of it
        free = (deadline - earliest) // SLOT
        if quiet:
            free = sum(not touches_quiet(earliest + k * SLOT, 1, quiet) for k in range(free))
        why = (f"Between {when(earliest, day)} and {when(deadline, day)} there "
               f"{'are' if free != 1 else 'is'} {free * 15} free minutes")
        why += f" outside your quiet hours ({quiet[0]:%H:%M}–{quiet[1]:%H:%M})" if quiet else ""
        st.error(f"Nothing fits. {why}, and the {appliance.lower()} needs {run_minutes} in a row. "
                 f"Pick a later Done by time{', turn off quiet hours' if quiet else ''} or a shorter run.")
    else:
        start, cost_1kw = result
        end = start + slots * SLOT
        cost = cost_1kw * power
        baseline = next(s for s in allowed["start"] if not touches_quiet(s, slots, quiet))
        compare = savings(allowed, start, baseline, slots, power)
        text = explain(appliance, allowed, start, baseline, slots, power)
        with st.container(key="card_best"):
            tag = (f'<span class="ep-pill ep-good">{compare["saving_pct"]:.0f} % cheaper</span>'
                   if compare["saving_pct"] >= 1 else '<span class="ep-pill">Already the cheapest</span>')
            st.html(f'<div style="display:flex;justify-content:space-between;align-items:flex-start">'
                    f'<div><div style="font-size:12px;font-weight:600;color:#8A4B00;letter-spacing:.6px">BEST TIME</div>'
                    f'<div style="font-size:30px;font-weight:700">{when(start, day)} <span style="font-size:15px;'
                    f'font-weight:500;color:{GREY}">– {when(end, day)}</span></div></div>'
                    f'<div style="text-align:right"><div style="font-size:20px;font-weight:700">{cost:.0f} {UNIT}</div>'
                    f'{tag}</div></div>')
            # the plan's window, from the start time to the deadline
            shown = allowed[allowed["start"] < deadline].assign(source="Forecast")
            st.altair_chart(bars(shown, (start, end), 90, SLOT), use_container_width=True)
            st.html(f'<div style="font-size:13px;line-height:1.5;color:#3D4950">{text} '
                    f'Done before the deadline, {deadline:%a %H:%M}.</div>')
            # check with the real KPX prices, only shown when they exist for both runs
            needed = pd.date_range(start, periods=slots, freq=SLOT).union(pd.date_range(baseline, periods=slots, freq=SLOT))
            if needed.isin(two_days_actual["start"]).all():
                real = savings(two_days_actual, start, baseline, slots, power)
                st.caption(f"With the real prices: this run {real['cost']:.0f} {UNIT}, "
                           f"starting at {when(baseline, day)} {real['base_cost']:.0f} {UNIT}.")
        # the next free number, cancelled runs included, so a saved run is never replaced
        run = {"#": max((r["#"] for r in saved_runs), default=0) + 1, "Appliance": appliance, "Start": f"{start:%H:%M}", "End": f"{end:%H:%M}",
               f"Cost ({UNIT})": round(cost), "Why": text, "Status": "Planned", "Manual": "No",
               "slots": slots, "power": power, "deadline": deadline, "quiet": quiet,
               "base_cost": round(compare["base_cost"])}  # for the savings summary (R8)
        other = clash(run, log)
        if other:
            st.warning(f"{appliance} is already planned {other['Start']}–{other['End']}.")
        if st.button("Accept plan", type="primary", use_container_width=True, disabled=bool(other)):
            save_run(run)
            go("log")
            st.rerun()

# ---------- Log ----------
else:
    st.html('<h1 class="ep-title">Decision log</h1><div class="ep-sub">Every plan you accepted, and why</div>')
    # savings summary over the planned runs (issue #31, R8); cancelled runs are already removed
    total = total_savings([{"cost": r[f"Cost ({UNIT})"], "base_cost": r["base_cost"]} for r in log])
    with st.container(key="card_summary"):
        st.html(f'<div style="display:flex;justify-content:space-between;color:#FFFFFF">'
                f'<div><div style="font-size:13px;color:{LIGHT}">Saved (forecast)</div>'
                f'<div style="font-size:28px;font-weight:700">{total["base_cost"] - total["cost"]} {UNIT}</div></div>'
                f'<div style="text-align:right"><div style="font-size:13px;color:{LIGHT}">Saving</div>'
                f'<div style="font-size:28px;font-weight:700;color:{AMBER}">{total["saving_pct"]:.0f} %</div></div></div>'
                f'<div style="font-size:12px;color:{LIGHT};margin-top:8px">{len(log)} planned · {total["cost"]} {UNIT} '
                f'instead of {total["base_cost"]} {UNIT} if each started at its earliest time</div>')
    if not log:
        st.html(f'<div style="text-align:center;color:{GREY};font-size:13px;padding:24px 0">'
                'Runs you accept show up here.</div>')
    for i, r in reversed(list(enumerate(log))):
        with st.container(key=f"card_run_{r['#']}"):
            st.html(f'<div style="display:flex;gap:12px;align-items:center">'
                    f'<div style="width:44px;height:44px;border-radius:14px;background:#FBEBD3;display:flex;'
                    f'align-items:center;justify-content:center">{icon(r["Appliance"], 24)}</div>'
                    f'<div style="flex:1"><div style="display:flex;justify-content:space-between">'
                    f'<b>{r["Appliance"]}</b><span class="ep-pill">{r["Status"]}</span></div>'
                    f'<div class="ep-label">{when(run_window(r)[0], day)} – {when(run_window(r)[1], day)} · {r[f"Cost ({UNIT})"]} {UNIT}</div></div></div>'
                    f'<div style="font-size:13px;color:#3D4950;background:#F6F7F8;border-radius:12px;'
                    f'padding:10px 12px;margin-top:10px">{r["Why"]}</div>')
            hh, mm = map(int, r["Start"].split(":"))
            t_col, m_col, c_col = st.columns([2, 1, 1], vertical_alignment="bottom")
            new_time = pick_time("Move to", time(hh, mm), f"move_{r['#']}", t_col)
            # the new start is the last time with this clock time that still ends by the deadline
            new_start = datetime.combine(r["deadline"].date(), new_time)
            if new_start + r["slots"] * SLOT > r["deadline"]:
                new_start -= timedelta(days=1)
            moved, error = move(r, new_start, two_days, log)
            if error is None and new_start < now:
                moved, error = None, "That time has already passed."
            if m_col.button("Move", key=f"do_move_{r['#']}", disabled=error is not None or moved["Start"] == r["Start"]):
                save_run(moved)
                st.rerun()
            if c_col.button("Cancel", key=f"cancel_{r['#']}"):
                save_run(cancel(r))  # kept in the database as history, no longer shown
                st.rerun()
            if error:
                st.caption(error)
            elif moved["Start"] != r["Start"]:
                old, new = r[f"Cost ({UNIT})"], moved[f"Cost ({UNIT})"]
                change = "the same as now" if new == old else f"{abs(new - old)} {UNIT} {'more' if new > old else 'less'} than now"
                st.caption(f"Moving to {when(new_start, day)}: {new} {UNIT}, {change}.")

# ---------- tab bar ----------
with st.container(key="nav"):
    for col, (name, label) in zip(st.columns(3), [("home", "⌂  Home"), ("plan", "◷  Plan"), ("log", "☰  Log")]):
        with col.container(key=f"nav_{name}"):
            st.button(label, key=f"tab_{name}", on_click=go, args=(name,), use_container_width=True)
