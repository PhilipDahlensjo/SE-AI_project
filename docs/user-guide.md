# EnergyPilot user guide

This guide shows how to use the EnergyPilot demo page. To install and start it, see
[Installation](../README.md#installation) in the README. Then open the address that
`streamlit run app.py` prints (usually http://localhost:8501).

![The demo page](images/01-overview.png)

## About the demo

- The page plans for **today in Korea**. The line at the top says which day it is and how the
  price forecast was made (Chronos-2, or a simple fallback such as "same hour last week" if the
  model can't be loaded).
- Prices are South Korean wholesale prices (SMP, KRW/kWh). The real cost on a household bill is
  higher, so look at the difference between start times, not the exact amounts.
- Appliances are not really started. The page shows what *would* happen.

## 1. Say what you need

![The form](images/02-intent.png)

| Field | What it means |
|---|---|
| Appliance | Which appliance to run. The list comes from the database (see section 2). |
| Run time (minutes) | How long one cycle takes. It starts at the appliance's cycle time and can be changed. The power used for the cost is shown below it. |
| Start no earlier than | The first time the appliance is allowed to start. |
| Done by | The run must be finished by this time. A time earlier than the start means the next day (for example 22:00 → 07:00). |
| Use quiet hours | If ticked, no part of the run may fall between **Quiet from** and **Quiet until** (22:00–06:00 by default). |

Press **Plan**.

## 2. Add an appliance

Open **Add appliance** under the form, fill in name, type, power (W) and cycle time (minutes),
and press **Add**. The appliance is saved in the database (`energypilot.db`), so it is still
there after a reload, and it shows up in the Appliance list.

![Add appliance](images/03-add-appliance.png)

## 3. Read the proposal

![The proposal](images/04-proposal.png)

- **Start** is the cheapest allowed start time, with the end time in brackets.
- **Forecast cost** is the cost of the run with the forecast prices.
- **Saving** compares with starting as early as allowed ("Start no earlier than").
- The text below explains the choice with the same numbers.
- If real KPX prices exist for the day, the page also says what the run would really have cost.
  Otherwise it says "Actual KPX prices are unavailable for the full cost comparison."

If no start time fits (for example the deadline is too early, or quiet hours block every slot),
the page says so instead. Change the times and press **Plan** again.

## 4. Look at the prices

![The price chart](images/05-chart.png)

The chart shows prices from 12 hours back to 24 hours ahead. The vertical line is **now**, the
shaded band is the proposed run. Move the mouse over the line to see the price at a time and
whether it is observed or forecast.

## 5. Accept the run

Press **Accept**. The run is added to the **Decision log** with date, start, end, cost and the
explanation.

![The decision log](images/06-decision-log.png)

## 6. Move a run

Pick the run under **Change a run**, choose a new time under **Move to**. The page shows what the
new time would cost compared with now before you change anything:

![Move preview](images/07-move-preview.png)

Press **Move**. The run gets the new time, and **Manual** becomes "Yes". A move is refused if it
would miss the deadline, fall in quiet hours or overlap another run of the same appliance.

![After the move](images/08-moved.png)

## 7. Cancel a run

Pick the run and press **Cancel run**. Its status becomes "Cancelled". Runs you moved or
cancelled are marked Manual = "Yes", because your own changes always win over the planner.

![After cancelling](images/09-cancelled.png)

## Good to know

- The decision log is kept only while the page is open. A reload empties it. Added appliances
  are kept.
- To start over with only the three demo appliances, stop the app and delete `energypilot.db`.
- If the page shows an error at start-up, check the internet connection. The first start
  downloads the Chronos-2 model.
