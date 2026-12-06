import sqlite3
import pandas as pd

DB_PATH = "nifty_options_eod.db"

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS option_eod (
                trade_date TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                expiry_type TEXT NOT NULL,      -- 'Weekly' or 'Monthly'
                strike INTEGER NOT NULL,
                option_type TEXT NOT NULL,      -- 'CE' or 'PE'
                tradingsymbol TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                PRIMARY KEY (trade_date, expiry_date, strike, option_type)
            )
        """)

def upsert_candles(df: pd.DataFrame):
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany("""
            INSERT OR REPLACE INTO option_eod
            (trade_date, expiry_date, expiry_type, strike, option_type, tradingsymbol, open, high, low, close)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, df.itertuples(index=False, name=None))

def get_5day_strike_data(strike: int, option_type: str) -> pd.DataFrame:
    query = """
        WITH recent_dates AS (
            SELECT DISTINCT trade_date
            FROM option_eod
            WHERE strike = ? AND option_type = ?
            ORDER BY trade_date DESC
            LIMIT 6
        )
        SELECT *
        FROM option_eod
        WHERE strike = ? AND option_type = ?
          AND trade_date IN (SELECT trade_date FROM recent_dates)
        ORDER BY expiry_date ASC, trade_date ASC
    """
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(query, conn, params=(strike, option_type, strike, option_type))

    if df.empty:
        return df

    df["pct_change"] = df.groupby("expiry_date")["close"].pct_change() * 100

    latest_5_dates = sorted(df["trade_date"].unique())[-5:]
    df = df[df["trade_date"].isin(latest_5_dates)].copy()

    first_close = df.groupby("expiry_date")["close"].transform("first")
    df["cum_5d_pct"] = ((df["close"] - first_close) / first_close) * 100
    return df
