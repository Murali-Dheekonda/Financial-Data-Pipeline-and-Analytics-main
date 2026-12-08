import sqlite3
import pandas as pd
import pytest

def test_schema_idempotency():
    conn = sqlite3.connect(":memory:")
    with open("schema.sql", "r") as f:
        conn.executescript(f.read())

    upsert_sql = """
    INSERT INTO daily_prices (trade_date, symbol, open, high, low, close, volume)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(trade_date, symbol) DO UPDATE SET
        close = excluded.close,
        volume = excluded.volume;
    """
    conn.execute(upsert_sql, ("2026-12-01", "CL=F", 70.0, 71.5, 69.5, 70.8, 150000))
    # Re-insert same date/symbol with revised settlement close
    conn.execute(upsert_sql, ("2026-12-01", "CL=F", 70.0, 71.5, 69.5, 71.1, 152000))

    rows = conn.execute("SELECT COUNT(*), close FROM daily_prices WHERE symbol='CL=F'").fetchone()
    assert rows[0] == 1, "Duplicate row inserted instead of upsert"
    assert rows[1] == 71.1, "Revised settlement price did not overwrite stale close"

def test_ohlc_integrity_rule():
    df = pd.DataFrame({
        "open": [70.0, 72.0],
        "high": [71.0, 68.0],  # Row 2 invalid: high < low
        "low": [69.0, 71.0],
        "close": [70.5, 71.5],
    })
    valid_mask = (df["high"] >= df["low"]) & (df["high"] >= df["open"]) & (df["high"] >= df["close"])
    assert list(valid_mask) == [True, False]