# EnergyPilot: AI-Based Forecasting for a Proactive Energy-Saving Home

**ITE351 AI & Applications – Group 12 (AI + SE)**

EnergyPilot uses electricity price forecasts to suggest when to run a washing machine, dryer, or dishwasher. In a seven-day backtest on South Korean wholesale prices, Chronos-2 had a mean absolute error of **12.37 KRW/kWh**, about **27% lower** than the strongest seasonal baseline.

**[Demo video](https://youtu.be/NqiOY3gxA-Q)**

**CSE406 Software Engineering:** [Final report (PDF)](EnergyPilot_reports.pdf) · [Presentation (PDF)](docs/EnergyPilot_presentation.pdf)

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

## Final product

**Home** shows the estimated price now and the cheapest two-hour window in the next 12 hours. In **Plan**, residents choose an appliance, set a deadline and optional quiet hours, and review the proposed start time and estimated cost. **Log** lets residents review, move, or cancel accepted runs.

<img src="docs/images/10-mobile-view.png" alt="EnergyPilot mobile interface" width="320">

## System architecture

EnergyPilot runs locally as a Streamlit app and stores accepted runs in SQLite. It loads daily price forecasts for today and tomorrow in Korea so a run can finish after midnight. If Chronos-2 is unavailable, the app reuses hourly prices from the most recent complete day with the same weekday, or the latest complete day if there is no match. A deterministic scheduler uses those forecasts to choose the lowest-cost start time for each simulated run. [Forecast loader](app/forecast.py) · [Scheduler](app/scheduler.py)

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

When electricity rates vary by hour, a flexible appliance cycle can cost less if it starts later and still finishes on time. The AI part of EnergyPilot asks whether a pretrained model can forecast the next day's prices more accurately than reusing prices from yesterday or last week.

## II. Dataset

The Korea Power Exchange (KPX) publishes hourly System Marginal Prices (SMP) for mainland South Korea in KRW/kWh. The repository covers January 1, 2024 through December 2, 2026. The converter copies each hourly observation into four 15-minute rows with `start` and `price` columns, giving the scheduler 102,432 slots. Forecasting and evaluation use one observation per hour. [Price data](ai/data/kpx/prices_15min.csv) · [Conversion script](ai/convert_kpx.py)

## III. Methodology

### Forecasting model

We used the pretrained `amazon/chronos-2` checkpoint without fine-tuning. At each backtest cutoff, the model used up to 8,192 historical hourly prices (about 341 days) and returned a median prediction for each of the next 24 hours. [Chronos-2 implementation](ai/chronos_2.py)

### Seasonal baselines

We compare Chronos-2 with two seasonal baselines. One repeats the prices from the same hour yesterday to capture daily patterns. The other repeats the prices from the same hour last week to capture differences between weekdays and weekends. [Baseline implementation](ai/baseline.py)

### From forecasts to schedules

The app repeats each hourly forecast across four quarter-hour slots. The scheduler checks starts on that grid, requiring the full cycle to fit between the earliest start and the deadline and outside any configured quiet hours. It adds each slot's cost, calculated as the forecast rate × appliance power × 0.25 hours. A 45-minute wash starting at 15:45 uses the 15:00 rate for one slot and the 16:00 rate for two. [EnergyPilot specification](EnergyPilot_reports.pdf)

## IV. Evaluation & Analysis

### KPX price forecast results

We compared Chronos-2 with both seasonal baselines on November 10–16, 2026. At midnight each day, each method forecast the next 24 hourly wholesale prices using only prices recorded before that cutoff. We compared all 168 forecasts per method with the observed KPX prices. Lower mean absolute error (MAE) means a more accurate price forecast.

| Forecast method | MAE (KRW/kWh) |
|---|---:|
| Same hour yesterday | 18.60 |
| Same hour last week | 16.85 |
| Chronos-2 (median forecast) | **12.37** |

Chronos-2 missed the one-hour drop to 5.98 KRW/kWh at noon on November 15. The same-hour-yesterday baseline reused that rate for noon on November 16, when the observed price was 165.62 KRW/kWh. [KPX hourly SMP table](https://epsis.kpx.or.kr/epsisnew/selectEkmaSmpShdGrid.do?locale=eng&menuId=050202)

![Bar chart of MAE in KRW/kWh for Chronos-2 (12.37), same hour last week (16.85), and same hour yesterday (18.60).](ai/figures/kpx_forecast_mae.png)

![Hourly KPX prices from November 10–16, 2026, with observed prices and a separate comparison for each forecast method.](ai/figures/kpx_hourly_forecasts.png)

## V. Related Work

- Chronos-2 is a pretrained model for forecasting time series. We use its published checkpoint and pandas inference API. [Amazon Chronos-2 model card](https://huggingface.co/amazon/chronos-2)
- Our benchmarks follow the seasonal naïve approach described by Hyndman and Athanasopoulos in *Forecasting: Principles and Practice*. [Forecasting reference](https://otexts.com/fpp3/)

## VI. Conclusion: Discussion

The backtest covers one week and measures hourly price error. To find out which forecast leads to cheaper runs, we would give every method the same appliance settings and scheduling constraints, then price each recommended run at the observed KPX rates and compare it with starting as soon as allowed. Those costs would still be wholesale estimates. Household savings depend on the resident's retail tariff.
