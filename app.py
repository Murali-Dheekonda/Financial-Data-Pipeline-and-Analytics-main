from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sklearn.ensemble import IsolationForest
import streamlit as st
import yfinance as yf

DB_PATH = Path(__file__).resolve().parent / "commodities.db"

st.set_page_config(
    page_title="Commodities Data & Risk Platform",
    layout="wide",
    initial_sidebar_state="expanded",
)


def ensure_tables() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS commodity_prices (
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                commodity_name TEXT NOT NULL,
                open_price REAL,
                high_price REAL,
                low_price REAL,
                close_price REAL NOT NULL,
                volume INTEGER,
                ingested_at TEXT NOT NULL,
                PRIMARY KEY (trade_date, symbol)
            );

            CREATE TABLE IF NOT EXISTS data_quality_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_date TEXT,
                symbol TEXT NOT NULL,
                issue_type TEXT NOT NULL,
                details TEXT NOT NULL,
                logged_at TEXT NOT NULL
            );
            """
        )
        conn.commit()


def run_incremental_sync() -> tuple[int, int]:
    ensure_tables()
    tickers = {
        "CL=F": "WTI Crude Oil",
        "BZ=F": "Brent Crude Oil",
        "NG=F": "Henry Hub Natural Gas",
        "GC=F": "Gold Futures",
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    upserted_count = 0
    quality_events = []

    with sqlite3.connect(DB_PATH) as conn:
        for symbol, name in tickers.items():
            last_dt = conn.execute(
                "SELECT MAX(trade_date) FROM commodity_prices WHERE symbol = ?",
                (symbol,),
            ).fetchone()[0]

            start_str = "2024-01-01"
            if last_dt:
                start_ts = pd.to_datetime(last_dt) - pd.Timedelta(days=5)
                start_str = start_ts.strftime("%Y-%m-%d")

            raw = yf.Ticker(symbol).history(start=start_str, interval="1d", auto_adjust=False)
            if raw.empty:
                continue

            df = raw.reset_index().copy()
            df["trade_date"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")
            df = df.sort_values("trade_date")

            valid_rows = []
            prev_close = None
            for _, r in df.iterrows():
                t_date = r["trade_date"]
                c_val = r.get("Close")
                h_val = r.get("High")
                l_val = r.get("Low")
                o_val = r.get("Open")
                v_val = r.get("Volume")

                if pd.isna(c_val) or float(c_val) <= 0:
                    quality_events.append((t_date, symbol, "INVALID_CLOSE", f"Invalid close: {c_val}", now_iso))
                    continue

                if pd.notna(h_val) and pd.notna(l_val) and float(h_val) < float(l_val):
                    quality_events.append((t_date, symbol, "HIGH_BELOW_LOW", f"High {h_val} < Low {l_val}", now_iso))
                    continue

                close_f = float(c_val)
                if prev_close is not None and abs((close_f - prev_close) / prev_close) > 0.15:
                    pct = ((close_f - prev_close) / prev_close) * 100
                    quality_events.append((t_date, symbol, "LARGE_DAILY_MOVE", f"Daily move {pct:+.2f}%", now_iso))
                prev_close = close_f

                valid_rows.append(
                    (
                        t_date,
                        symbol,
                        name,
                        float(o_val) if pd.notna(o_val) else None,
                        float(h_val) if pd.notna(h_val) else None,
                        float(l_val) if pd.notna(l_val) else None,
                        close_f,
                        int(v_val) if pd.notna(v_val) and float(v_val) >= 0 else 0,
                        now_iso,
                    )
                )

            conn.executemany(
                """
                INSERT INTO commodity_prices (
                    trade_date, symbol, commodity_name, open_price, high_price,
                    low_price, close_price, volume, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(trade_date, symbol) DO UPDATE SET
                    open_price = excluded.open_price,
                    high_price = excluded.high_price,
                    low_price = excluded.low_price,
                    close_price = excluded.close_price,
                    volume = excluded.volume,
                    ingested_at = excluded.ingested_at
                """,
                valid_rows,
            )
            upserted_count += len(valid_rows)

        if quality_events:
            conn.executemany(
                """
                INSERT INTO data_quality_log (trade_date, symbol, issue_type, details, logged_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                quality_events,
            )
        conn.commit()

    return upserted_count, len(quality_events)


@st.cache_data(ttl=300)
def load_prices() -> pd.DataFrame:
    ensure_tables()
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query("SELECT * FROM commodity_prices ORDER BY trade_date ASC", conn)


@st.cache_data(ttl=300)
def load_quality_logs() -> pd.DataFrame:
    ensure_tables()
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query("SELECT * FROM data_quality_log ORDER BY id DESC", conn)


def compute_risk_table(df: pd.DataFrame, rf_rate: float = 0.04) -> pd.DataFrame:
    summary = []
    for sym, grp in df.groupby("symbol"):
        grp = grp.sort_values("trade_date").copy()
        rets = grp["close_price"].pct_change().dropna()
        if len(rets) < 5:
            continue
        tot_ret = (grp["close_price"].iloc[-1] / grp["close_price"].iloc[0]) - 1
        ann_ret = (1 + tot_ret) ** (252 / len(rets)) - 1
        ann_vol = rets.std() * np.sqrt(252)
        sharpe = (ann_ret - rf_rate) / ann_vol if ann_vol > 0 else 0.0
        cum = (1 + rets).cumprod()
        max_dd = ((cum - cum.cummax()) / cum.cummax()).min()
        var_95 = np.percentile(rets, 5)
        win_days = (rets > 0).mean()
        summary.append(
            {
                "Symbol": sym,
                "Commodity": grp["commodity_name"].iloc[-1],
                "Latest Close": round(float(grp["close_price"].iloc[-1]), 2),
                "Cumulative Return": tot_ret,
                "Annualized Return": ann_ret,
                "Annualized Volatility": ann_vol,
                "Sharpe Ratio": round(float(sharpe), 2),
                "Max Drawdown": max_dd,
                "VaR (95%)": var_95,
                "Winning Days": win_days,
            }
        )
    return pd.DataFrame(summary)


# ---------------- SIDEBAR MENU ----------------
st.sidebar.title("Navigation")
menu = st.sidebar.radio(
    "Select Module",
    [
        "1. Market Overview",
        "2. WTI - Brent Spread",
        "3. Risk & Volatility Analytics",
        "4. Anomaly Detection (ML)",
        "5. ETL & Data Quality Log",
    ],
)

st.sidebar.divider()
if st.sidebar.button("Sync Latest Market Data", use_container_width=True):
    with st.spinner("Running incremental ETL sync..."):
        rows_saved, flags = run_incremental_sync()
        st.cache_data.clear()
    st.sidebar.success(f"Synced {rows_saved} rows ({flags} quality flags).")

prices_df = load_prices()
quality_df = load_quality_logs()

if prices_df.empty:
    st.warning("Database is empty. Click 'Sync Latest Market Data' in the sidebar or run python run_etl.py.")
    st.stop()

prices_df["trade_date"] = pd.to_datetime(prices_df["trade_date"])

all_symbols = sorted(prices_df["symbol"].unique())
selected_symbols = st.sidebar.multiselect("Commodities Universe", all_symbols, default=all_symbols)

min_dt = prices_df["trade_date"].min().date()
max_dt = prices_df["trade_date"].max().date()
date_window = st.sidebar.date_input("Date Range", value=(min_dt, max_dt), min_value=min_dt, max_value=max_dt)

if isinstance(date_window, tuple) and len(date_window) == 2:
    start_ts, end_ts = pd.to_datetime(date_window[0]), pd.to_datetime(date_window[1])
else:
    start_ts, end_ts = pd.to_datetime(min_dt), pd.to_datetime(max_dt)

filtered = prices_df[
    (prices_df["symbol"].isin(selected_symbols))
    & (prices_df["trade_date"] >= start_ts)
    & (prices_df["trade_date"] <= end_ts)
].copy()

# ---------------- MAIN HEADER & KPI STRIP ----------------
st.title("Commodities Market Data & Risk Analytics")
st.caption("End-to-end Python ETL pipeline, SQLite warehouse, spread modeling, and anomaly monitoring.")

k1, k2, k3, k4 = st.columns(4, border=True)
k1.metric("Stored Observations", f"{len(filtered):,}")
k2.metric("Active Commodities", f"{filtered['symbol'].nunique()}")
k3.metric("Quality Events Logged", f"{len(quality_df):,}")
k4.metric("Latest Settlement Date", filtered["trade_date"].max().strftime("%Y-%m-%d") if not filtered.empty else "N/A")

st.divider()

# ---------------- VIEW 1: MARKET OVERVIEW ----------------
if menu == "1. Market Overview":
    st.subheader("Normalized Performance & Price Explorer")
    chart_mode = st.radio(
        "Scale Mode",
        ["Indexed Performance (Base = 100)", "Raw Settlement Price (USD)"],
        horizontal=True,
    )

    if filtered.empty:
        st.info("Select at least one commodity in the sidebar.")
    else:
        fig = go.Figure()
        for sym, grp in filtered.groupby("symbol"):
            grp = grp.sort_values("trade_date").copy()
            label = f"{sym} - {grp['commodity_name'].iloc[0]}"
            if chart_mode == "Indexed Performance (Base = 100)":
                base_val = grp["close_price"].iloc[0]
                y_vals = (grp["close_price"] / base_val) * 100
                y_title = "Indexed Level (Start = 100)"
            else:
                y_vals = grp["close_price"]
                y_title = "Settlement Price (USD)"
            fig.add_trace(go.Scatter(x=grp["trade_date"], y=y_vals, mode="lines", name=label))

        fig.update_layout(height=440, hovermode="x unified", xaxis_title="Trade Date", yaxis_title=y_title)
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Recent Settlement Records")
        st.dataframe(
            filtered.sort_values("trade_date", ascending=False).head(250),
            use_container_width=True,
            hide_index=True,
        )

# ---------------- VIEW 2: WTI - BRENT SPREAD ----------------
elif menu == "2. WTI - Brent Spread":
    st.subheader("Brent vs. WTI Crude Spread Analysis (BZ=F - CL=F)")
    roll_win = st.slider("Rolling Average Window (Trading Days)", min_value=5, max_value=60, value=20)

    piv = prices_df.pivot(index="trade_date", columns="symbol", values="close_price")
    if "BZ=F" in piv.columns and "CL=F" in piv.columns:
        spread_df = piv[["BZ=F", "CL=F"]].dropna().copy()
        spread_df = spread_df.loc[(spread_df.index >= start_ts) & (spread_df.index <= end_ts)]
        spread_df["spread_usd"] = spread_df["BZ=F"] - spread_df["CL=F"]
        spread_df["rolling_ma"] = spread_df["spread_usd"].rolling(roll_win, min_periods=1).mean()

        c1, c2, c3 = st.columns(3, border=True)
        c1.metric("Latest Spread", f"/bbl")
        c2.metric("Window Mean Spread", f"/bbl")
        c3.metric("Spread Std Dev", f"/bbl")

        fig_sp = go.Figure()
        fig_sp.add_trace(go.Scatter(x=spread_df.index, y=spread_df["spread_usd"], mode="lines", name="Daily Spread (USD)"))
        fig_sp.add_trace(go.Scatter(x=spread_df.index, y=spread_df["rolling_ma"], mode="lines", name=f"{roll_win}D Moving Avg"))
        fig_sp.update_layout(height=430, hovermode="x unified", xaxis_title="Trade Date", yaxis_title="Spread (USD/bbl)")
        st.plotly_chart(fig_sp, use_container_width=True)

        st.dataframe(spread_df.reset_index().sort_values("trade_date", ascending=False), use_container_width=True, hide_index=True)
    else:
        st.info("Both BZ=F and CL=F must be loaded in the database to compute the spread.")

# ---------------- VIEW 3: RISK & VOLATILITY ANALYTICS ----------------
elif menu == "3. Risk & Volatility Analytics":
    st.subheader("Cross-Commodity Risk & Return Comparison")
    rf = st.number_input("Risk-Free Rate Assumption (Annual)", min_value=0.0, max_value=0.15, value=0.04, step=0.005)
    risk_df = compute_risk_table(filtered, rf_rate=rf)

    if risk_df.empty:
        st.info("Not enough observations in the selected date window.")
    else:
        col_left, col_right = st.columns(2)
        with col_left:
            fig_scatter = px.scatter(
                risk_df,
                x="Annualized Volatility",
                y="Annualized Return",
                color="Commodity",
                text="Symbol",
                size="Winning Days",
                title="Annualized Return vs. Volatility",
            )
            fig_scatter.update_traces(textposition="top center")
            st.plotly_chart(fig_scatter, use_container_width=True)

        with col_right:
            piv_ret = filtered.pivot(index="trade_date", columns="symbol", values="close_price").pct_change().dropna()
            corr = piv_ret.corr()
            fig_corr = px.imshow(corr, text_auto=".2f", aspect="auto", title="Daily Return Correlation Matrix")
            st.plotly_chart(fig_corr, use_container_width=True)

        disp = risk_df.copy()
        for col in ["Cumulative Return", "Annualized Return", "Annualized Volatility", "Max Drawdown", "VaR (95%)", "Winning Days"]:
            disp[col] = disp[col].map("{:.2%}".format)
        st.dataframe(disp, use_container_width=True, hide_index=True)

# ---------------- VIEW 4: ANOMALY DETECTION (ML) ----------------
elif menu == "4. Anomaly Detection (ML)":
    st.subheader("Isolation Forest Return & Volatility Regime Scanner")
    target_sym = st.selectbox("Select Commodity", selected_symbols or all_symbols)
    contam = st.slider("Contamination Sensitivity", min_value=0.01, max_value=0.10, value=0.03, step=0.01)

    sub = filtered[filtered["symbol"] == target_sym].sort_values("trade_date").copy()
    sub["daily_return"] = sub["close_price"].pct_change().fillna(0.0)
    sub["vol_20d"] = sub["daily_return"].rolling(20, min_periods=5).std().fillna(0.0)

    if len(sub) >= 20:
        iso = IsolationForest(contamination=contam, random_state=42)
        sub["anomaly"] = iso.fit_predict(sub[["daily_return", "vol_20d"]]) == -1
    else:
        sub["anomaly"] = False

    flagged = sub[sub["anomaly"]]
    c1, c2 = st.columns(2, border=True)
    c1.metric("Flagged Trading Days", f"{len(flagged)}")
    c2.metric("Max Single-Day Move", f"{sub['daily_return'].abs().max():.2%}")

    fig_ml = go.Figure()
    fig_ml.add_trace(go.Scatter(x=sub["trade_date"], y=sub["close_price"], mode="lines", name="Close Price"))
    if not flagged.empty:
        fig_ml.add_trace(
            go.Scatter(
                x=flagged["trade_date"],
                y=flagged["close_price"],
                mode="markers",
                marker=dict(size=9, symbol="diamond", color="#dc2626"),
                name="Flagged Regime Anomaly",
            )
        )
    fig_ml.update_layout(height=420, hovermode="x unified", xaxis_title="Trade Date", yaxis_title="Price (USD)")
    st.plotly_chart(fig_ml, use_container_width=True)
    st.dataframe(
        flagged[["trade_date", "symbol", "close_price", "daily_return", "vol_20d"]].sort_values("trade_date", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

# ---------------- VIEW 5: ETL & DATA QUALITY LOG ----------------
elif menu == "5. ETL & Data Quality Log":
    st.subheader("Pipeline Audit & Validation Events")
    st.write("Logs schema violations, inverted OHLC bounds, and >15% single-day price jumps without halting ingestion.")

    if quality_df.empty:
        st.info("No data quality events recorded yet. Click 'Sync Latest Market Data' in the sidebar to run validation checks.")
    else:
        st.dataframe(quality_df, use_container_width=True, hide_index=True)

    with sqlite3.connect(DB_PATH) as conn:
        watermark_df = pd.read_sql_query(
            """
            SELECT symbol, commodity_name, MIN(trade_date) AS first_date, MAX(trade_date) AS latest_date, COUNT(*) AS row_count
            FROM commodity_prices
            GROUP BY symbol, commodity_name
            ORDER BY symbol
            """,
            conn,
        )
    st.subheader("Database Table Watermarks")
    st.dataframe(watermark_df, use_container_width=True, hide_index=True)
