# EnergyPilot: AI-Based Forecasting for a Proactive Energy-Saving Home

**ITE351 AI & Applications – Group 12 (AI + SE)**

## Contents

- [Final product](#final-product)
- [System architecture](#system-architecture)
- [Installation](#installation)
- [Group members](#group-members)
- [I. Introduction](#i-introduction)
- [II. Dataset](#ii-dataset)
- [III. Methodology](#iii-methodology)
- [IV. Evaluation & Analysis](#iv-evaluation--analysis)
- [V. Related Work](#v-related-work)
- [VI. Conclusion: Discussion](#vi-conclusion-discussion)

**Video recording:** https://youtu.be/NqiOY3gxA-Q

## Final product

This screenshot was taken on a mobile device and shows the EnergyPilot home screen. The price card displays the estimated electricity price and highlights the cheapest two-hour window in the next 12 hours. In this example, that window is Thursday from 02:00 to 04:00.

The appliance cards show each device's cycle length, power, and any scheduled start time. Residents can create a schedule in **Plan** and review, move, or cancel accepted runs in **Log**. The demo uses Korean wholesale electricity prices, so the costs are estimates.

<img src="docs/images/10-mobile-view.png" alt="EnergyPilot mobile interface" width="320">

## System architecture

EnergyPilot runs on the resident's own computer. The browser shows one Streamlit page (`app.py`), which calls one small Python module per requirement in `app/`. The forecasting code in `ai/` predicts today's KPX prices with Chronos-2 and returns the same price table that the scheduler uses. The AI only forecasts prices: a deterministic scheduler picks the start time, so every plan can be tested and explained. Real LG appliances are the next step and are simulated in the demo.

![EnergyPilot system architecture: the browser, app.py and the app/ modules, the ai/ forecasting code, Hugging Face and KPX, and LG appliances as the next step](docs/architecture.png)

## Installation

Install Git and Python 3.12, then open a terminal and clone the repository. [Python downloads](https://www.python.org/downloads/)

```sh
git clone https://github.com/PhilipDahlensjo/SE-AI_project.git
cd SE-AI_project
```

On Windows, run these commands in PowerShell from the project folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS or Linux, run these commands from the project folder.

```sh
python3.12 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m streamlit run app.py
```

Open `http://localhost:8501` if the browser does not open automatically. The demo includes the KPX price data. Select an appliance and click **Plan** to see a proposed start time. Press `Ctrl+C` in the terminal to stop the app.

To run the tests, open another terminal in the project folder or stop the app first.

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m pytest
```

```sh
# macOS or Linux
./.venv/bin/python -m pytest
```

## Group members

| Name | University | Email |
|---|---|---|
| Filip Kadmark | Hanyang University | filipkadmark@gmail.com |
| Philip Dahlensjö | Hanyang University | philip.dahlensjo@gmail.com |
| Jasmin Hansson | Hanyang University | jassehansson2014@gmail.com |
| Lucas Roy-Picard | Hanyang University | lucas.roy-picard.1@ens.etsmtl.ca |

## I. Introduction

Electricity prices change during the day, but most households run their washing machine, dryer and dishwasher whenever it suits them, often when power is most expensive. Moving these flexible loads to cheaper hours lowers the bill and eases the load on the grid, but doing it by hand takes effort.

Our idea is part of EnergyPilot, our combined AI + SE project on a proactive agentic home. In the AI part, we use public electricity price data to compare methods for forecasting the next day's prices. The predictions can help decide when appliances should run and show how much a household could save.

## II. Dataset

The price backtest uses South Korean mainland wholesale electricity prices from the Korea Power Exchange (KPX).

| Dataset | Coverage | Fields |
|---|---|---|
| [KPX hourly System Marginal Price (SMP), converted to 15-minute slots](ai/data/kpx/prices_15min.csv) | Mainland South Korea, January 1, 2024 to December 2, 2026, with 102,432 slots | The `start` column gives the beginning of each slot and `price` gives the wholesale SMP in KRW/kWh. |

For the **price forecast**, we use wholesale SMP as the target. The conversion script reads the hourly KPX export from EPSIS and copies each hourly value into the four 15-minute slots within that hour. The backtest forecasts and evaluates at the source's hourly resolution. [KPX conversion script](ai/convert_kpx.py)

**Why the scheduler uses 15-minute slots.** The demo scheduler checks appliance start times in quarter-hour steps and requires each run to finish by its deadline. Quiet hours are part of the specification and are pending in the demo. A 45-minute wash starting at 15:45 uses the 15:00 hourly rate for its first slot and the 16:00 hourly rate for its next two slots. The scheduler multiplies each slot's rate (KRW/kWh) by the energy used in that slot (power in kW × 0.25 hours), then adds the slot costs. [EnergyPilot specification](EnergyPilot_reports.pdf)

The scheduling demo uses KPX wholesale prices to estimate the cost of simulated appliance runs in KRW. Retail savings would depend on the customer's tariff and appliance use.

## III. Methodology

### Forecasting model

We used Amazon Chronos-2, a pretrained transformer for time-series forecasting, through the `amazon/chronos-2` checkpoint and the `chronos-forecasting` package. It can forecast the next 24 hours from price history alone, which lets us test it without training or fine-tuning on KPX data. For each cutoff in this backtest, the model used the most recent 8,192 hourly prices, about 341 days. [Chronos-2 implementation](ai/chronos_2.py)

### Inputs and predictions

- **KPX prices.** We take one observation per hour from the 15-minute CSV. We pass the timestamped SMP history to `Chronos2Pipeline.predict_df` and keep the median prediction for each of the next 24 hours.
- **Scheduler input.** The forecasting code returns `start` and `price`. The `to_15min()` function repeats each hourly forecast across four quarter-hour slots in the scheduler's input format. [Demo integration issue](https://github.com/PhilipDahlensjo/SE-AI_project/issues/24)

### Seasonal baselines

We compare Chronos-2 with two seasonal baselines. One repeats the prices from the same hour yesterday to capture daily patterns. The other repeats the prices from the same hour last week to capture differences between weekdays and weekends. [Baseline implementation](ai/baseline.py)

## IV. Evaluation & Analysis

### KPX price forecast results

We compared Chronos-2 with both seasonal baselines on November 10–16, 2026. At midnight each day, each method forecast the next 24 hourly wholesale prices using only prices recorded before that cutoff. We compared all 168 forecasts per method with the observed KPX prices. Lower mean absolute error (MAE) means a more accurate price forecast.

| Forecast method | MAE (KRW/kWh) |
|---|---:|
| Same hour yesterday | 18.60 |
| Same hour last week | 16.85 |
| Chronos-2 (median forecast) | **12.37** |

Chronos-2 reduced MAE by about 27% compared with the same-hour-last-week baseline, the stronger baseline that week. The hourly plots show where the models struggled. For example, Chronos-2 missed the one-hour drop to 5.98 KRW/kWh at noon on November 15. The same-hour-yesterday baseline carried that drop into its forecast for November 16. [KPX hourly SMP table](https://epsis.kpx.or.kr/epsisnew/selectEkmaSmpShdGrid.do?locale=eng&menuId=050202)

![Bar chart of MAE in KRW/kWh for Chronos-2 (12.37), same hour last week (16.85), and same hour yesterday (18.60).](ai/figures/kpx_forecast_mae.png)

![Hourly KPX prices from November 10–16, 2026, with observed prices and a separate comparison for each forecast method.](ai/figures/kpx_hourly_forecasts.png)

We generated both figures in Python with Matplotlib. We matched the hourly predictions from the seven-day backtest to the observed KPX prices by timestamp, then averaged the absolute errors for the bar chart. In the line chart, the solid line shows observed prices and each dashed segment shows one 24-hour forecast.

## V. Related Work

- Chronos-2 is a pretrained model for forecasting time series. We use its published checkpoint and pandas inference API. [Amazon Chronos-2 model card](https://huggingface.co/amazon/chronos-2)
- Our benchmarks follow the seasonal naïve approach described by Hyndman and Athanasopoulos in *Forecasting: Principles and Practice*. [Forecasting reference](https://otexts.com/fpp3/)
- KPX publishes the wholesale prices through EPSIS. [KPX EPSIS](https://epsis.kpx.or.kr/epsisnew/selectEkmaSmpShdGrid.do?locale=eng&menuId=050202)

## VI. Conclusion: Discussion

Chronos-2 had the lowest hourly price error in this seven-day evaluation. To compare the methods for scheduling, we still need to price their recommended appliance runs using the observed KPX rates.
