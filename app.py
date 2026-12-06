import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
from db import init_db, get_5day_strike_data
from fetcher import fetch_free_bhavcopy_5days

st.set_page_config(page_title="NSE Nifty 50 Strike Tracker", layout="wide")
init_db()

st.title("Nifty 50 Option Strike — 5-Day Cross-Expiry Tracker")

with st.sidebar:
    st.header("Configuration")
    mode = st.radio("Data Mode", ["Live NSE Bhavcopy (Free)", "Demo Data"])
    strike = st.number_input("Strike Price", min_value=15000, max_value=35000, value=25700, step=50)
    option_type = st.selectbox("Option Type", ["CE", "PE"])

    if mode == "Live NSE Bhavcopy (Free)":
        if st.button("Fetch Latest 5-Day EOD Data"):
            with st.spinner("Downloading official NSE UDiFF Bhavcopy files..."):
                try:
                    fetch_free_bhavcopy_5days(int(strike), option_type)
                    st.success("Database updated with latest 5 trading days!")
                except Exception as e:
                    st.error(f"Fetch failed: {e}")

def generate_demo_data(strike: int, option_type: str) -> pd.DataFrame:
    dates = pd.bdate_range(end="2026-12-04", periods=5).strftime("%Y-%m-%d")
    expiries = [
        ("2026-12-08", "Weekly", 145.0),
        ("2026-12-15", "Weekly", 260.0),
        ("2026-12-22", "Weekly", 355.0),
        ("2026-12-29", "Monthly", 440.0),
    ]
    np.random.seed(42)
    rows = []
    for exp, exp_type, base in expiries:
        price = base
        for d in dates:
            pct = np.random.uniform(-12, 10) if exp_type == "Weekly" else np.random.uniform(-6, 7)
            close = round(max(1.0, price * (1 + pct / 100)), 2)
            o = round(price * np.random.uniform(0.97, 1.03), 2)
            h = round(max(o, close) * np.random.uniform(1.01, 1.06), 2)
            l = round(min(o, close) * np.random.uniform(0.94, 0.99), 2)
            rows.append([d, exp, exp_type, strike, option_type, f"NIFTY{exp}{strike}{option_type}", o, h, l, close])
            price = close
    df = pd.DataFrame(rows, columns=["trade_date", "expiry_date", "expiry_type", "strike", "option_type",
                                     "tradingsymbol", "open", "high", "low", "close"])
    df["pct_change"] = df.groupby("expiry_date")["close"].pct_change() * 100
    first_close = df.groupby("expiry_date")["close"].transform("first")
    df["cum_5d_pct"] = ((df["close"] - first_close) / first_close) * 100
    return df

df = generate_demo_data(int(strike), option_type) if mode == "Demo Data" else get_5day_strike_data(int(strike), option_type)

if df.empty:
    st.info("No data in database yet for this strike. Click 'Fetch Latest 5-Day EOD Data' in the sidebar.")
    st.stop()

df["expiry_label"] = df["expiry_date"] + " (" + df["expiry_type"] + ")"

latest_day = df["trade_date"].max()
latest_df = df[df["trade_date"] == latest_day]

cols = st.columns(len(latest_df))
for idx, (_, row) in enumerate(latest_df.iterrows()):
    cols[idx].metric(
        label=row["expiry_label"],
        value=f"₹{row['close']:.2f}",
        delta=f"{row['cum_5d_pct']:+.2f}% (5D)"
    )

tab1, tab2, tab3 = st.tabs(["5-Day Close Comparison", "Normalized % Movement", "OHLC & % Matrix"])

with tab1:
    fig_close = px.line(
        df, x="trade_date", y="close", color="expiry_label", markers=True,
        title=f"NIFTY {strike} {option_type} — EOD Close Across Expiries",
        labels={"trade_date": "Trading Date", "close": "EOD Close (₹)", "expiry_label": "Expiry"}
    )
    st.plotly_chart(fig_close, use_container_width=True)

with tab2:
    fig_pct = px.line(
        df, x="trade_date", y="cum_5d_pct", color="expiry_label", markers=True,
        title=f"NIFTY {strike} {option_type} — Cumulative 5-Day % Change",
        labels={"trade_date": "Trading Date", "cum_5d_pct": "5-Day % Change", "expiry_label": "Expiry"}
    )
    fig_pct.add_hline(y=0, line_dash="dash", line_color="gray")
    st.plotly_chart(fig_pct, use_container_width=True)

with tab3:
    pivot_close = df.pivot(index="expiry_label", columns="trade_date", values="close")
    pivot_pct = df.pivot(index="expiry_label", columns="trade_date", values="pct_change")

    st.subheader("EOD Close Price (₹)")
    st.dataframe(pivot_close.style.format("₹{:.2f}"), use_container_width=True)

    st.subheader("Daily % Change")
    st.dataframe(
        pivot_pct.style.format("{:+.2f}%", na_rep="—").background_gradient(cmap="RdYlGn", vmin=-25, vmax=25),
        use_container_width=True
    )

    with st.expander("View Full Raw OHLC Table"):
        st.dataframe(
            df[["trade_date", "expiry_label", "open", "high", "low", "close", "pct_change", "cum_5d_pct"]],
            use_container_width=True
        )
