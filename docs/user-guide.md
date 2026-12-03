# EnergyPilot user guide

This guide shows how to use the EnergyPilot demo page. To install and start it, see
[Installation](../README.md#installation) in the README. Then open the address that
`streamlit run app.py` prints (usually http://localhost:8501).

The page is laid out like a phone app. To try it on a phone, connect the phone to the same Wi-Fi
and open the **Network URL** that Streamlit prints. On a computer it works the same way.

There are three screens. You switch between them with the bar at the bottom:
**Home**, **Plan** and **Log**.

## About the demo

- The page plans for **today in Korea**. The forecast line on Home says how the prices were made
  (Chronos-2, or a simple fallback such as "same hour last week" if the model can't be loaded).
- Prices are South Korean wholesale prices (SMP, KRW/kWh). The real cost on a household bill is
  higher, so look at the difference between start times, not the exact amounts.
- Appliances are not really started. The page shows what *would* happen.

## 1. Home

<img src="images/01-home.png" alt="The Home screen" width="320">

- **Price now** is the price for the current 15 minutes. The tag says **Expensive now** or
  **Cheap now** compared with the middle price of the day.
- The bars show the price per hour from 12 hours back to 24 hours ahead. The thin line is **now**.
  Bars to the left of it are lighter. They use real KPX prices where these are out.
- The **amber bars** are the cheapest 2 hours in the next 12 hours. The line under the chart
  gives the times.
- Hold the mouse over a bar (or tap it on a phone) to see the time, the price and whether it is
  real or forecast.
- **Appliances** lists your appliances with run time and power. Press **Plan** to plan a run.
  An appliance with an accepted run shows **Planned** and its start time instead.

## 2. Add or remove an appliance

<img src="images/02-add-remove.png" alt="Add or remove an appliance" width="320">

Press **＋ Add or remove** under the appliances.

- **Add an appliance:** fill in name, type, power (W) and cycle time (minutes), and press **Add**.
  The appliance is saved in the database (`energypilot.db`), so it is still there after a reload.
- **Remove an appliance:** pick it and press **Remove** (the button shows its name). If it has planned runs, the page
  says how many, and removing it cancels them. The last appliance can't be removed.

## 3. Plan a run

<img src="images/03-plan.png" alt="The Plan screen with the best time" width="320">

Pick the appliance at the top, then fill in:

| Field | What it means |
|---|---|
| Run time (minutes) | How long one cycle takes. It starts at the appliance's cycle time and can be changed. The power used for the cost is shown below it. |
| Start no earlier than | The first time the appliance may start. It starts at the next quarter of an hour. A time that has already passed means "from now", and the page says so. |
| Done by | The run must be finished by this time. It starts 8 hours after the start. It means the next time the clock shows this time, so 13:30 → 07:00 means 07:00 tomorrow morning. The page then writes, for example, "From 13:30, done by Friday 07:00." |
| Quiet hours | If turned on, no part of the run may fall between **From** and **Until** (22:00–06:00 by default). |

The page plans as soon as you change something. The **Best time** card shows:

- the cheapest allowed start and end time, with "Fri" in front if it is tomorrow,
- the cost of the run with the forecast prices,
- how much cheaper it is than starting as early as allowed,
- the prices between the start and the deadline, with the run in amber,
- a short text that explains the choice with the same numbers.
- If real KPX prices exist for the run, a line below says what it would really have cost.

If no start time fits, the page explains why instead. For example, the window may be shorter
than the run, or quiet hours may block it. Pick a later **Done by** time, turn off quiet hours
or choose a shorter run.

Press **Accept plan** to save the run. The page then opens the **Log**. If the same appliance
already has a run at that time, the page warns you and **Accept plan** can't be pressed.

## 4. The decision log

<img src="images/04-log.png" alt="The decision log" width="320">

- The dark card at the top adds up all planned runs: how much they save with the forecast
  prices, and the cost compared with starting each run at its earliest time.
- Each run shows its time, cost, status and the explanation from when it was planned.
- The log is saved in the database, so it is still there after a reload.

## 5. Move a run

<img src="images/05-move.png" alt="Moving a run" width="320">

Pick a new time under **Move to**. Before anything changes, the page shows what the new time
would cost compared with now. Press **Move** to change it.

- The run gets status **Moved**, and its text says it was changed by you. Runs you change are
  never replanned, because your own choice always wins.
- A move is refused, with the reason shown, if it would miss the deadline, fall in quiet hours,
  overlap another run of the same appliance or start in the past.

## 6. Cancel a run

Press **Cancel**. The run disappears from the log and from the savings summary. It is kept in
the database with status "Cancelled", so the history is not lost.

## Good to know

- To start over with only the three demo appliances and an empty log, stop the app and delete
  `energypilot.db`.
- If the page shows an error at start-up, check the internet connection. The first start
  downloads the Chronos-2 model.
