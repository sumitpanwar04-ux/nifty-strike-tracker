import io
import time
import zipfile
import datetime as dt
import requests
import pandas as pd
from db import upsert_candles

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/all-reports-derivatives",
}

def classify_expiry(expiry_str: str, all_expiries: list[str]) -> str:
    exp_dt = dt.date.fromisoformat(expiry_str)
    same_month = [
        dt.date.fromisoformat(d)
        for d in all_expiries
        if d[:7] == expiry_str[:7]
    ]
    return "Monthly" if exp_dt == max(same_month) else "Weekly"

def download_bhavcopy(trade_date: dt.date) -> pd.DataFrame | None:
    date_str = trade_date.strftime("%Y%m%d")
    url = f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{date_str}_F_0000.csv.zip"

    resp = requests.get(url, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
        return None

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        csv_name = zf.namelist()[0]
        with zf.open(csv_name) as f:
            return pd.read_csv(f, low_memory=False)

def fetch_free_bhavcopy_5days(strike: int, option_type: str = "CE", trading_days_needed: int = 6):
    collected_frames = []
    seen_trade_dates = set()
    check_date = dt.date.today()
    days_checked = 0

    while len(seen_trade_dates) < trading_days_needed and days_checked < 15:
        if check_date.weekday() < 5:
            df = download_bhavcopy(check_date)
            if df is not None and not df.empty:
                actual_date = str(df["TradDt"].iloc[0])[:10]
                if actual_date not in seen_trade_dates:
                    filtered = df[
                        (df["FinInstrmTp"] == "IDO") &
                        (df["TckrSymb"] == "NIFTY") &
                        (df["StrkPric"] == float(strike)) &
                        (df["OptnTp"] == option_type)
                    ].copy()
                    if not filtered.empty:
                        collected_frames.append(filtered)
                        seen_trade_dates.add(actual_date)
            time.sleep(0.5)
        check_date -= dt.timedelta(days=1)
        days_checked += 1

    if not collected_frames:
        raise RuntimeError("No Bhavcopy files found for this strike. Check the strike price or try again after 6:00 PM IST.")

    full_df = pd.concat(collected_frames, ignore_index=True)
    all_expiries = sorted(full_df["XpryDt"].astype(str).str[:10].unique())

    rows = []
    for _, r in full_df.iterrows():
        exp_str = str(r["XpryDt"])[:10]
        rows.append((
            str(r["TradDt"])[:10],
            exp_str,
            classify_expiry(exp_str, all_expiries),
            int(r["StrkPric"]),
            str(r["OptnTp"]),
            f"NIFTY{exp_str.replace('-', '')}{int(r['StrkPric'])}{r['OptnTp']}",
            float(r["OpnPric"]),
            float(r["HghPric"]),
            float(r["LwPric"]),
            float(r["ClsPric"]),
        ))

    cols = [
        "trade_date", "expiry_date", "expiry_type", "strike", "option_type",
        "tradingsymbol", "open", "high", "low", "close"
    ]
    upsert_candles(pd.DataFrame(rows, columns=cols))
