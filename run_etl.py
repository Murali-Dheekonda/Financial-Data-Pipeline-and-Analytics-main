import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import yfinance as yf

TICKERS = {
    "CL=F": "WTI Crude Oil",
    "BZ=F": "Brent Crude Oil",
    "NG=F": "Henry Hub Natural Gas",
    "GC=F": "Gold Futures",
}

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2024-01-01")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    db_path = base_dir / "commodities.db"
    schema_sql = (base_dir / "schema.sql").read_text(encoding="utf-8")

    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
        now_iso = datetime.now(timezone.utc).isoformat()
        total_rows = 0

        for symbol, name in TICKERS.items():
            df = yf.Ticker(symbol).history(start=args.start_date, interval="1d", auto_adjust=False)
            if df.empty:
                print(f"No rows returned for {symbol}")
                continue

            rows = []
            for idx, r in df.reset_index().iterrows():
                close_val = r.get("Close")
                if close_val is None or close_val != close_val or float(close_val) <= 0:
                    continue
                vol_val = r.get("Volume")
                rows.append((
                    str(r["Date"])[:10],
                    symbol,
                    name,
                    float(r["Open"]) if r.get("Open") == r.get("Open") else None,
                    float(r["High"]) if r.get("High") == r.get("High") else None,
                    float(r["Low"]) if r.get("Low") == r.get("Low") else None,
                    float(close_val),
                    int(vol_val) if vol_val == vol_val else 0,
                    now_iso,
                ))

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
                rows,
            )
            total_rows += len(rows)
            print(f"Loaded {len(rows)} rows for {symbol}")

        conn.commit()
    print(f"Done. Total rows upserted: {total_rows} into {db_path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
