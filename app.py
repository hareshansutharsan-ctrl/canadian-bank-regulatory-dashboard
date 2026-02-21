import sqlite3
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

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


def quarter_to_date(qstr: str) -> pd.Timestamp:
    # expects YYYYQ#
    year = int(qstr[:4])
    q = int(qstr[-1])
    month = {1: 1, 2: 4, 3: 7, 4: 10}[q]
    return pd.Timestamp(year=year, month=month, day=1)


def get_metric_format(metric_name: str):
    m = (metric_name or "").upper()

    # Percent-like metrics
    if "RATIO" in m:
        return ("percent", lambda x: f"{x:.2f}%")

    # Big dollar-like metrics
    if "ASSET" in m:
        return ("billions", lambda x: f"${x/1e9:.2f}B")

    if "INCOME" in m or "PROFIT" in m:
        return ("millions", lambda x: f"${x/1e6:.2f}M")

    # Default
    return ("raw", lambda x: f"{x:.4g}")


def add_quarter_date(df: pd.DataFrame, quarter_col: str = "as_of_date") -> pd.DataFrame:
    df = df[df[quarter_col].astype(str).str.match(r"^\d{4}Q[1-4]$")].copy()
    df["date"] = df[quarter_col].astype(str).map(quarter_to_date)
    df["year"] = df[quarter_col].astype(str).str[:4].astype(int)
    df["q"] = df[quarter_col].astype(str).str[-1].astype(int)
    df = df.sort_values(["year", "q"])
    return df


st.title("Canadian Bank Regulatory Dashboard")

# ---------- Load data ----------
metrics_long = load_table("metrics_long")
dashboard_wide = load_table("dashboard_wide")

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

overlay_mode = st.sidebar.checkbox("Overlay multiple metrics", value=False)

overlay_metrics = []
normalize_overlay = False
if overlay_mode:
    overlay_metrics = st.sidebar.multiselect(
        "Overlay metrics",
        options=metric_options,
        default=[metric],
    )
    normalize_overlay = st.sidebar.checkbox("Normalize (index to 100)", value=True)

# Formatter for stats + axis labels
fmt_type, stat_fmt = get_metric_format(metric)

# Date range from available quarters
tmp = metrics_long[metrics_long["as_of_date"].astype(str).str.match(r"^\d{4}Q[1-4]$")].copy()
if tmp.empty:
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

# ---------- Prepare selected df ONCE (so col2 always has it) ----------
df_selected = metrics_long[
    (metrics_long["bank_name"] == bank) & (metrics_long["metric_name"] == metric)
].copy()
df_selected = add_quarter_date(df_selected, "as_of_date")
df_selected = df_selected[
    (df_selected["date"] >= pd.Timestamp(date_range[0])) &
    (df_selected["date"] <= pd.Timestamp(date_range[1]))
]

# ---------- Main layout ----------
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Selected Metric Timeline")

    if df_selected.empty and not (overlay_mode and overlay_metrics):
        st.warning("No data for this selection in the chosen date range.")
    else:
        fig, ax = plt.subplots()

        if overlay_mode and overlay_metrics:
            plotted_any = False

            for m in overlay_metrics:
                d = metrics_long[
                    (metrics_long["bank_name"] == bank) &
                    (metrics_long["metric_name"] == m)
                ].copy()
                d = add_quarter_date(d, "as_of_date")
                d = d[
                    (d["date"] >= pd.Timestamp(date_range[0])) &
                    (d["date"] <= pd.Timestamp(date_range[1]))
                ]
                if d.empty:
                    continue

                y = d["metric_value"].astype(float)

                if normalize_overlay:
                    base = y.iloc[0]
                    if pd.notna(base) and base != 0:
                        y = (y / base) * 100.0

                ax.plot(d["date"], y, label=m)
                plotted_any = True

            if not plotted_any:
                st.warning("No overlay data available for the selected metrics/date range.")
            else:
                ax.legend()
                ax.set_ylabel("Index (Base=100)" if normalize_overlay else "Value")
        else:
            ax.plot(df_selected["date"], df_selected["metric_value"].astype(float))

            ax.set_title(f"{bank} — {metric}")
            ax.set_xlabel("Date")

            # axis formatting
            if fmt_type == "percent":
                ax.set_ylabel("Percent (%)")
            elif fmt_type == "billions":
                ax.set_ylabel("CAD (Billions)")
                ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: y / 1e9))
            elif fmt_type == "millions":
                ax.set_ylabel("CAD (Millions)")
                ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: y / 1e6))
            else:
                ax.set_ylabel("Value")

        # shading
        if show_gfc:
            ax.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-12-31"), alpha=0.2)
        if show_covid:
            ax.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2020-12-31"), alpha=0.2)

        st.pyplot(fig, clear_figure=True)

with col2:
    st.subheader("Quick Stats")
    if not df_selected.empty and "metric_value" in df_selected.columns:
        vals = df_selected["metric_value"].astype(float)
        latest = float(vals.iloc[-1])
        mn = float(vals.min())
        mx = float(vals.max())

        st.metric("Latest", stat_fmt(latest))
        st.metric("Min", stat_fmt(mn))
        st.metric("Max", stat_fmt(mx))
        st.metric("Observations", f"{len(df_selected)}")
    else:
        st.write("—")

st.divider()

# ---------- Stress timeline section ----------
st.subheader("Systemic Stress Timeline")

if crisis_df is None and stress_df is None:
    st.info(
        "No stress tables found. If you want this section, create metrics_crisis_detection and "
        "metrics_stress_index first."
    )
else:
    c1, c2 = st.columns(2)

    if crisis_df is not None:
        with c1:
            st.caption("Stress Score (0–4)")
            c = crisis_df.copy()
            c = add_quarter_date(c, "as_of_date")
            c = c[
                (c["date"] >= pd.Timestamp(date_range[0])) &
                (c["date"] <= pd.Timestamp(date_range[1]))
            ]

            fig, ax = plt.subplots()
            ax.plot(c["date"], c["stress_score"].astype(float))
            if show_gfc:
                ax.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-12-31"), alpha=0.2)
            if show_covid:
                ax.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2020-12-31"), alpha=0.2)
            ax.set_xlabel("Date")
            ax.set_ylabel("Stress Score")
            st.pyplot(fig, clear_figure=True)

    if stress_df is not None:
        with c2:
            metric_col = "stress_index_smooth" if "stress_index_smooth" in stress_df.columns else "stress_index"
            st.caption(f"Stress Index ({metric_col})")

            s = stress_df.copy()
            s = add_quarter_date(s, "as_of_date")
            s = s[
                (s["date"] >= pd.Timestamp(date_range[0])) &
                (s["date"] <= pd.Timestamp(date_range[1]))
            ]

            fig, ax = plt.subplots()
            ax.plot(s["date"], s[metric_col].astype(float))
            if show_gfc:
                ax.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-12-31"), alpha=0.2)
            if show_covid:
                ax.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2020-12-31"), alpha=0.2)
            ax.set_xlabel("Date")
            ax.set_ylabel("Stress Index (0–100)")
            st.pyplot(fig, clear_figure=True)

st.subheader("Derived Metrics (KPI)")

dw = dashboard_wide[dashboard_wide["bank_name"] == bank].copy()
dw = add_quarter_date(dw, "as_of_date")
dw = dw[
    (dw["date"] >= pd.Timestamp(date_range[0])) &
    (dw["date"] <= pd.Timestamp(date_range[1]))
]

if not dw.empty:
    latest = dw.sort_values("date").iloc[-1]

    k1, k2, k3, k4 = st.columns(4)

    with k1:
        if pd.notna(latest.get("roa")):
            st.metric("ROA (Quarter)", f"{latest['roa']*100:.3f}%")
        else:
            st.metric("ROA (Quarter)", "—")

    with k2:
        if pd.notna(latest.get("assets_yoy")):
            st.metric("Assets YoY", f"{latest['assets_yoy']*100:.2f}%")
        else:
            st.metric("Assets YoY", "—")

    with k3:
        if pd.notna(latest.get("income_yoy")):
            st.metric("Net Income YoY", f"{latest['income_yoy']*100:.2f}%")
        else:
            st.metric("Net Income YoY", "—")

    with k4:
        if pd.notna(latest.get("cet1_delta_qoq")):
            st.metric("CET1 Δ QoQ", f"{latest['cet1_delta_qoq']:.2f} pp")
        else:
            st.metric("CET1 Δ QoQ", "—")
else:
    st.info("No derived metrics available for this bank/date range.")

st.divider()

st.subheader("Raw Data Preview")
st.dataframe(df_selected.tail(50), use_container_width=True)