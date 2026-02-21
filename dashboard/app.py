import sqlite3
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

DB_PATH = "data/macro.db"

st.set_page_config(page_title="Canadian Bank Regulatory Dashboard", layout="wide")

@st.cache_data
def load_table(table_name: str) -> pd.DataFrame:
    con = sqlite3.connect(DB_PATH)
    try:
        df = pd.read_sql(f"SELECT * FROM {table_name}", con)
    finally:
        con.close()
    return df

def quarter_to_date(qstr: str):
    # expects YYYYQ#
    year = int(qstr[:4])
    q = int(qstr[-1])
    month = {1: 1, 2: 4, 3: 7, 4: 10}[q]
    return pd.Timestamp(year=year, month=month, day=1)

def add_quarter_date(df: pd.DataFrame, quarter_col: str = "as_of_date") -> pd.DataFrame:
    df = df[df[quarter_col].astype(str).str.match(r"^\d{4}Q[1-4]$")].copy()
    df["date"] = df[quarter_col].astype(str).map(quarter_to_date)
    df["year"] = df[quarter_col].str[:4].astype(int)
    df["q"] = df[quarter_col].str[-1].astype(int)
    df = df.sort_values(["year", "q"])
    return df

st.title("Canadian Bank Regulatory Dashboard")

# ---------- Load data ----------
metrics_long = load_table("metrics_long")

# Optional tables (if you created them)
crisis_df = None
stress_df = None
try:
    crisis_df = load_table("metrics_crisis_detection")
except Exception:
    pass

try:
    stress_df = load_table("metrics_stress_index")
except Exception:
    pass

# ---------- Sidebar controls ----------
st.sidebar.header("Filters")

bank_options = sorted(metrics_long["bank_name"].dropna().unique().tolist())
bank = st.sidebar.selectbox("Bank / Sector", bank_options, index=0)

metric_options = sorted(metrics_long["metric_name"].dropna().unique().tolist())
metric = st.sidebar.selectbox("Metric", metric_options, index=0)

# Date range from available quarters
tmp = metrics_long[metrics_long["as_of_date"].astype(str).str.match(r"^\d{4}Q[1-4]$")].copy()
if len(tmp) == 0:
    st.error("No quarterly dates found in metrics_long.as_of_date (expected format like 2020Q1).")
    st.stop()

tmp["date"] = tmp["as_of_date"].astype(str).map(quarter_to_date)
min_date, max_date = tmp["date"].min(), tmp["date"].max()

date_range = st.sidebar.slider(
    "Date range",
    min_value=min_date.to_pydatetime(),
    max_value=max_date.to_pydatetime(),
    value=(min_date.to_pydatetime(), max_date.to_pydatetime()),
)

show_gfc = st.sidebar.checkbox("Shade 2008–2009 (GFC)", value=True)
show_covid = st.sidebar.checkbox("Shade 2020 (COVID)", value=True)

# ---------- Main layout ----------
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Selected Metric Timeline")

    df = metrics_long[(metrics_long["bank_name"] == bank) & (metrics_long["metric_name"] == metric)].copy()
    df = add_quarter_date(df, "as_of_date")
    df = df[(df["date"] >= pd.Timestamp(date_range[0])) & (df["date"] <= pd.Timestamp(date_range[1]))]

    if df.empty:
        st.warning("No data for this selection in the chosen date range.")
    else:
        fig = plt.figure()
        plt.plot(df["date"], df["metric_value"])

        if show_gfc:
            plt.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-12-31"), alpha=0.2)
        if show_covid:
            plt.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2020-12-31"), alpha=0.2)

        plt.title(f"{bank} — {metric}")
        plt.xlabel("Date")
        plt.ylabel("Value")
        st.pyplot(fig, clear_figure=True)

with col2:
    st.subheader("Quick Stats")
    if "metric_value" in df.columns and not df.empty:
        st.metric("Latest", f"{df.iloc[-1]['metric_value']:.4g}")
        st.metric("Min", f"{df['metric_value'].min():.4g}")
        st.metric("Max", f"{df['metric_value'].max():.4g}")
        st.metric("Observations", f"{len(df)}")
    else:
        st.write("—")

st.divider()

# ---------- Stress timeline section ----------
st.subheader("Systemic Stress Timeline")

if crisis_df is None and stress_df is None:
    st.info("No stress tables found. If you want this section, create metrics_crisis_detection and metrics_stress_index first.")
else:
    c1, c2 = st.columns(2)

    if crisis_df is not None:
        with c1:
            st.caption("Stress Score (0–4)")
            c = crisis_df.copy()
            c = add_quarter_date(c, "as_of_date")
            c = c[(c["date"] >= pd.Timestamp(date_range[0])) & (c["date"] <= pd.Timestamp(date_range[1]))]

            fig = plt.figure()
            plt.plot(c["date"], c["stress_score"])
            if show_gfc:
                plt.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-12-31"), alpha=0.2)
            if show_covid:
                plt.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2020-12-31"), alpha=0.2)
            plt.xlabel("Date")
            plt.ylabel("Stress Score")
            st.pyplot(fig, clear_figure=True)

    if stress_df is not None:
        with c2:
            # stress_df should include stress_index_smooth if you added it
            metric_col = "stress_index_smooth" if "stress_index_smooth" in stress_df.columns else "stress_index"
            st.caption(f"Stress Index ({metric_col})")

            s = stress_df.copy()
            s = add_quarter_date(s, "as_of_date")
            s = s[(s["date"] >= pd.Timestamp(date_range[0])) & (s["date"] <= pd.Timestamp(date_range[1]))]

            fig = plt.figure()
            plt.plot(s["date"], s[metric_col])
            if show_gfc:
                plt.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-12-31"), alpha=0.2)
            if show_covid:
                plt.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2020-12-31"), alpha=0.2)
            plt.xlabel("Date")
            plt.ylabel("Stress Index (0–100)")
            st.pyplot(fig, clear_figure=True)

st.divider()

st.subheader("Raw Data Preview")
st.dataframe(df.tail(50), use_container_width=True)
