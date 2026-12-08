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
