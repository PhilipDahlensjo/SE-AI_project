<header class="hero">
  <div>
    <p class="course">ITE351 AI &amp; Applications · Group 12</p>
    <h1>EnergyPilot</h1>
    <p class="intro">EnergyPilot forecasts electricity prices and suggests when to run a washing machine, dryer, or dishwasher before a deadline.</p>
    <p class="result"><strong>27% lower forecast error</strong><br>
      Chronos-2 achieved 12.37 KRW/kWh MAE across a seven-day KPX backtest, compared with 16.85 for the same-hour-last-week baseline.</p>
    <p class="actions">
      <a href="https://youtu.be/NqiOY3gxA-Q">Watch demo</a>
      <a href="https://github.com/PhilipDahlensjo/SE-AI_project">View on GitHub</a>
    </p>
  </div>
  <img src="docs/images/10-mobile-view.png" alt="EnergyPilot on a phone, showing the electricity price and the cheapest two-hour window" width="240">
</header>

<nav class="section-nav" aria-label="Blog sections">
  <a href="#final-product">Demo</a> ·
  <a href="#forecasting-model">Methodology</a> ·
  <a href="#kpx-price-forecast-results">Results</a> ·
  <a href="#installation">Setup</a>
</nav>

## Final product

**Home** shows the estimated price now and the cheapest two-hour window in the next 12 hours. In **Plan**, residents choose an appliance, set a deadline and optional quiet hours, and review the proposed start time and estimated cost. **Log** lets residents review, move, or cancel accepted runs.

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

Electricity prices vary throughout the day, but households usually run their appliances when it suits them. Shifting laundry or dishwashing to cheaper hours can lower costs and, when the run moves outside the grid's busiest periods, ease peak demand. Doing this by hand means checking prices, remembering when to start, and sometimes being home at the right time. EnergyPilot applies the course's proactive home concept by forecasting prices and proposing a schedule ahead of time.

For a household that pays the electricity bill and owns connected appliances, a resident should be able to say when the laundry needs to be done without programming a schedule. EnergyPilot proposes a cheaper start that meets the deadline when one is available, explains its choice, and lets the resident change or cancel the plan. Usage data needs careful handling because it can reveal when people are home. To help the scheduler compare feasible starts, the AI project tests whether a pretrained model can forecast the next day's prices more accurately than reusing prices from yesterday or last week.

## II. Dataset

The Korea Power Exchange (KPX) publishes hourly System Marginal Prices (SMP) for mainland South Korea in KRW/kWh. The repository covers January 1, 2024 through December 2, 2026, with 25,608 hourly observations. The converter copies each observed rate into four 15-minute rows with `start` and `price` columns, giving the scheduler 102,432 slots. The backtest recovers the original hourly series by selecting rows whose timestamp falls on the hour. [Price data](ai/data/kpx/prices_15min.csv) · [Conversion script](ai/convert_kpx.py)

## III. Methodology

### Forecasting model

We used the pretrained `amazon/chronos-2` checkpoint without fine-tuning. The model receives a single, regularly spaced series of timestamped prices. We call `Chronos2Pipeline.predict_df` on CPU and request the 0.5 quantile, giving one median price estimate for each of the next 24 hours. [Chronos-2 implementation](ai/chronos_2.py)

In the demo, the forecast loader takes up to 8,192 hourly prices (about 341 days) before the requested day. If `g` hourly observations are missing between the end of that history and the start of the requested day, the model predicts `g + 24` hours and the app uses the final 24. The seasonal fallback handles gaps that would push the forecast past the 1,024-hour limit. [Forecast loader](app/forecast.py)

### Seasonal baselines

The seasonal naïve baselines predict the price at hour `t` using the observed price at `t − 24 h` or `t − 168 h`. The daily lag repeats yesterday's price shape, while the weekly lag preserves the day of the week. [Baseline implementation](ai/baseline.py)

### From forecasts to schedules

The app repeats each hourly forecast across four quarter-hour slots and rounds the cycle duration up to a whole number of slots. The scheduler evaluates every grid-aligned start at or after the earliest start whose full cycle fits before or at the deadline and avoids quiet hours. It chooses the smallest sum of forecast slot prices, breaking ties in favor of the earlier start.

With the appliance's average power held constant, the run cost in KRW is `0.25 h × power (kW) × sum of slot prices (KRW/kWh)`. A 45-minute wash starting at 15:45 uses the 15:00 rate for one slot and the 16:00 rate for two. [Scheduler](app/scheduler.py) · [Cost calculation](app/report.py)

## IV. Evaluation & Analysis

### KPX price forecast results

We ran a rolling-origin backtest on November 10–16, 2026. At each midnight in Korea, every method used only prices before the cutoff to forecast the next 24 hourly prices. We matched predictions to observations by timestamp and computed mean absolute error (MAE) as the sum of absolute hourly errors divided by 168 (7 days × 24 hours). [Backtest implementation](ai/baseline.py)

| Forecast method | MAE (KRW/kWh) |
|---|---:|
| Same hour yesterday | 18.60 |
| Same hour last week | 16.85 |
| Chronos-2 (median forecast) | **12.37** |

Chronos-2 underestimated the sustained price peak on Monday, November 16. Observed prices stayed near 165–167 KRW/kWh for eight consecutive hours, from 09:00 through 16:00. Underestimating a peak that lasts several hours can make multiple appliance start times look cheaper than they actually are. [KPX hourly SMP table](https://epsis.kpx.or.kr/epsisnew/selectEkmaSmpShdGrid.do?locale=eng&menuId=050202)

![Hourly KPX prices from November 10–16, 2026, with observed prices and a separate comparison for each forecast method.](ai/figures/kpx_hourly_forecasts.png)

![Bar chart of MAE in KRW/kWh for Chronos-2 (12.37), same hour last week (16.85), and same hour yesterday (18.60).](ai/figures/kpx_forecast_mae.png)

## V. Related Work

- Chronos-2 is a pretrained model for forecasting time series. We use its published checkpoint and pandas inference API. [Amazon Chronos-2 model card](https://huggingface.co/amazon/chronos-2)
- Our benchmarks follow the seasonal naïve approach described by Hyndman and Athanasopoulos in *Forecasting: Principles and Practice*. [Forecasting reference](https://otexts.com/fpp3/)

## VI. Conclusion: Discussion

The backtest measures price accuracy over one week. To evaluate scheduling, we would give each forecast method the same appliance settings and constraints, then reprice its chosen start using the observed KPX rates. Comparing that cost with the earliest feasible run would measure savings from shifting the cycle. Comparing it with the cheapest feasible run in hindsight would measure the extra cost of scheduling with a forecast. Household savings would depend on the resident's retail tariff.
