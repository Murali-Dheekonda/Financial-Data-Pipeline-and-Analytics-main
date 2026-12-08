# Commodities Market Data ETL Pipeline & Risk Analytics

End-to-end Python ETL pipeline and Streamlit dashboard for WTI Crude, Brent Crude, Natural Gas, and Gold.


Commodities Market Data ETL Pipeline & Risk Analytics

Production-grade incremental ETL pipeline, SQLite time-series warehouse, and quantitative risk dashboard for global energy & metals futures.

• Architecture 
• Engineering Trade-Offs 
• Quantitative Risk 
• Quickstart

Executive Overview

Commodity trading desks rely on clean, reconciled end-of-day settlement curves across correlated energy and macro benchmarks. This platform automates daily ingestion, schema validation, anomaly quarantine, and risk analytics across four core futures contracts:
Ticker            Commodity               Exchange / Benchmark                 Fundamental Price Drivers
CL=F              WTI Crude Oil           NYMEX Light Sweet                    Crude Cushing inventory levels, US shale                                                                                   output, refinery utilization
BZ=F              Brent Crude Oil         ICE North Sea Benchmark              OPEC+ production quotas, seaborne supply, 
                                                                               geopolitical risk
NG=F              Henry Hub Natural Gas   NYMEX Natural Gas                    Heating/cooling degree days, LNG export                                                                                   flows, EIA storage
GC=F               Gold Futures           COMEX Precious Metals                US real yields, DXY strength, central bank                                                                                reserve demand
System Architecture

flowchart LR
    A[("yfinance Market Feed\n(OHLCV Futures)")] -->|Incremental Extract\nMax Date - 5d Lookback| B["Validation & Quality Gate\n(Pandas Schema Checks)"]
    B -->|Flag >15% Moves &\nOHLC Violations| C[("data_quality_log\n(Audit Quarantine)")]
    B -->|Idempotent Upsert\nON CONFLICT DO UPDATE| D[("SQLite Warehouse\n(daily_prices)")]
    B -->|Batch Telemetry| E[("etl_runs\n(Execution Metadata)")]
    D -->|@st.cache_data\nAnalytical Queries| F["Streamlit & Plotly UI\n(VaR, Spreads, Isolation Forest)"]




    How to Run this:

    cd C:\Users\Mural\Projects\commodities-pipeline  :- Jumps straight to your project folder.

    .\.venv\Scripts\Activate.ps1  :- Activates your isolated virtual environment (you will see (.venv) appear in green at the start of the prompt).

    streamlit run app.py   :-Starts the local web server and automatically opens your dashboard in the browser at http://localhost:8501.
