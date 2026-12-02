"""Rolling price chart: 12 hours back to 24 hours ahead (Lucas, PR #46).

Copied from app.py so the phone version (mobile.py) can use it too. One fix: the shaded
run window is in the same layer, so the hover still works when a run is shown.
"""
from datetime import timedelta

import altair as alt
import pandas as pd

SLOT = timedelta(minutes=15)
UNIT = "KRW"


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
    layers = [line, rule, readout, targets]
    if run_window:
        shade = alt.Chart(pd.DataFrame({"start": [run_window[0]], "end": [run_window[1]]})).mark_rect(
            opacity=0.35, color="#E8A33D", clip=True).encode(x="start:T", x2="end:T")
        # one flat layer: `shade + chart` nests the layers, Altair then renames "price_slots"
        # and the hover no longer finds it, so the line stays at "now"
        layers.insert(0, shade)
    return alt.layer(*layers)

