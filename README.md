# Commodities Market Data ETL Pipeline & Risk Analytics

End-to-end Python ETL pipeline and Streamlit dashboard for WTI Crude, Brent Crude, Natural Gas, and Gold.


# Commodities Market Data ETL Pipeline & Risk Analytics

An end-to-end Python data engineering pipeline and interactive quantitative risk platform built for global energy and precious metals futures. Commodity trading desks rely on clean, reconciled end-of-day settlement curves across correlated benchmarks to monitor cross-market dislocations and manage tail risk. This system automates daily market ingestion, schema validation, anomaly quarantine, and portfolio risk analytics across four core futures contracts: **WTI Crude Oil (`CL=F`)**, **Brent Crude Oil (`BZ=F`)**, **Henry Hub Natural Gas (`NG=F`)**, and **COMEX Gold (`GC=F`)**.

---

## System Architecture & Data Flow

The pipeline follows a modular three-stage architecture designed for reliability, auditability, and zero-duplicate incremental updates. During extraction, the ingestion engine queries the SQLite warehouse (`schema.sql`) for the latest stored settlement date per ticker and fetches OHLCV market data via `yfinance` using a rolling five-day lookback window. This overlap ensures that late exchange settlement revisions and holiday calendar shifts are captured automatically without manual intervention.

Before reaching storage, incoming records pass through a Pandas validation and data-quality gate. Any row violating basic OHLC integrity rules or exhibiting a single-day price move exceeding ±15%—common during Natural Gas weather shocks—is written to a dedicated `data_quality_log` audit table for operational review. Rather than silently dropping extreme observations and understating true market risk, valid tail events are preserved and loaded into `daily_prices` via idempotent `ON CONFLICT(trade_date, symbol) DO UPDATE` upserts, while batch execution metrics are recorded in `etl_runs`.

---

## Quantitative Risk & Analytics

The presentation layer (`app.py`) is built with Streamlit and Plotly, querying the SQLite warehouse through cached analytical functions (`@st.cache_data`) to deliver sub-second interactive filtering. Because energy and metals contracts trade across incompatible nominal units—dollars per barrel, MMBtu, and troy ounce—the dashboard normalizes all series to a Base-100 index at the start of any selected date range for direct relative return comparison.

Beyond normalized performance, the platform tracks the transatlantic **Brent–WTI crude spread (`BZ=F - CL=F`)** alongside rolling 30-day z-scores to surface structural divergence regimes. Portfolio risk is quantified through annualized volatility ($\sigma_{\text{daily}} \times \sqrt{252}$), peak-to-trough maximum drawdown, and empirical 95% historical Value-at-Risk (VaR). Finally, an unsupervised `IsolationForest` model (`contamination=0.02`) evaluates joint daily returns and volume surges to flag anomalous trading sessions across the selected horizon.

---

## Quickstart & Local Execution

To run the pipeline and analytics dashboard locally, clone the repository, create a Python virtual environment, and install the pinned dependencies from `requirements.txt`.

```bash
git clone [https://github.com/Murali-Dheekonda/Financial-Data-Pipeline-and-Analytics-main.git](https://github.com/Murali-Dheekonda/Financial-Data-Pipeline-and-Analytics-main.git)
cd Financial-Data-Pipeline-and-Analytics-main

python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

How to run:
python run_etl.py --start-date 2024-01-01
pytest -v
streamlit run app.py
