import pandas as pd

# ---------- Helpers ----------

def _quarter_from_fiscal(year_col: pd.Series, fiscal_quarter_col: pd.Series) -> pd.Series:
    q = fiscal_quarter_col.astype(str).str.extract(r"(Q\d)")[0]
    return year_col.astype(str) + q

def _quarter_from_calendar_month(month_col: pd.Series) -> pd.Series:
    dt = pd.to_datetime(month_col, errors="coerce")
    q = ((dt.dt.month - 1) // 3 + 1).astype("Int64")
    return dt.dt.year.astype(str) + "Q" + q.astype(str)

def _quarter_end_only(df: pd.DataFrame, month_col: str) -> pd.DataFrame:
    dt = pd.to_datetime(df[month_col], errors="coerce")
    return df[dt.dt.month.isin([3, 6, 9, 12])].copy()

# ---------- BA: CET1 ratio ----------

def transform_ba_cet1():
    df = pd.read_csv("data/raw/osfi/banks_quarterly_ba.csv")

    # Filter by BOTH label and datapoint address (most reliable)
    df = df[
        (df["Data Point Address Label"] == "Common Equity Tier 1 (CET1) capital ratio (%)")
        & (df["Data Point Address/Adresse de point de donnée"].astype(str) == "1000")
    ].copy()

    df["quarter"] = _quarter_from_fiscal(
        df["Fiscal Year/Année fiscale"],
        df["Fiscal Quarter"]
    )

    out = df[["quarter", "Measure Value/Valeur de mesure"]].copy()
    out.rename(columns={"Measure Value/Valeur de mesure": "metric_value"}, inplace=True)

    # Convert + sanity check (CET1 should be in % range)
    out["metric_value"] = pd.to_numeric(out["metric_value"], errors="coerce")
    out = out[(out["metric_value"].notna()) & (out["metric_value"] >= 0) & (out["metric_value"] <= 100)]

    out["sector_name"] = "Canada (All Banks)"
    out["metric_name"] = "CET1_RATIO"
    out["source"] = "OSFI BA"

    return out


# ---------- M4: Total assets (monthly -> quarter-end) ----------

def transform_m4_total_assets():
    df = pd.read_csv("data/raw/osfi/banks_monthly_m4.csv")

    target_label = "Consolidated monthly balance sheet: assets, total assets, total"

    # Filter to the exact series we want
    df = df[df["Data Point Address Label"] == target_label].copy()

    # Keep only All Banks aggregate rows (this is key)
    if "Industry Group" in df.columns:
        df = df[df["Industry Group"].astype(str).str.strip() == "All Banks"].copy()

    if "Id" in df.columns:
        df["Id"] = df["Id"].astype(str).str.strip()
        df = df[df["Id"] == "1000000"].copy()  # Total All Banks aggregate id

    # keep only quarter-end months
    df = _quarter_end_only(df, "Calendar Month/Mois civil")

    df["quarter"] = _quarter_from_calendar_month(df["Calendar Month/Mois civil"])

    out = df[["quarter", "Measure Value/Valeur de mesure"]].copy()
    out.rename(columns={"Measure Value/Valeur de mesure": "metric_value"}, inplace=True)

    # numeric + sanity: total assets should be huge (billions)
    out["metric_value"] = pd.to_numeric(out["metric_value"], errors="coerce")
    out = out[out["metric_value"].notna()]
    out = out[out["metric_value"] > 1_000_000]  # drop junk like 2.00

    out["sector_name"] = "Canada (All Banks)"
    out["metric_name"] = "TOTAL_ASSETS"
    out["source"] = "OSFI M4"

    return out

# ---------- P3: Net income (YTD -> quarterly) ----------

def transform_p3_net_income_quarterly():
    df = pd.read_csv("data/raw/osfi/banks_quarterly_p3.csv")
    addr_col = "Data Point Address/Adresse de point de donnée"

    # Address 1288 only
    df = df[df[addr_col].astype(str) == "1288"].copy()
    df = df.dropna(subset=["Fiscal Year/Année fiscale", "Fiscal Quarter"]).copy()

    df["quarter"] = _quarter_from_fiscal(df["Fiscal Year/Année fiscale"], df["Fiscal Quarter"])

    df["year"] = df["Fiscal Year/Année fiscale"].astype(int)
    df["q_num"] = df["Fiscal Quarter"].astype(str).str.extract(r"Q(\d)")[0].astype(int)
    df = df.sort_values(["year", "q_num"])

    df["ytd"] = pd.to_numeric(df["Measure Value/Valeur de mesure"], errors="coerce")
    df = df.dropna(subset=["ytd"]).copy()

    df["metric_value"] = df["ytd"] - df.groupby("year")["ytd"].shift(1).fillna(0.0)

    # One value per quarter
    out = df[["quarter", "metric_value"]].drop_duplicates(subset=["quarter"], keep="first").copy()
    out["sector_name"] = "Canada (All Banks)"
    out["metric_name"] = "NET_INCOME_QTR"
    out["source"] = "OSFI P3 (addr=1288)"
    return out

# ---------- Build outputs ----------

def build_osfi_metrics_long():
    parts = [transform_ba_cet1(), transform_m4_total_assets(), transform_p3_net_income_quarterly()]
    out = pd.concat(parts, ignore_index=True)
    out["metric_value"] = pd.to_numeric(out["metric_value"], errors="coerce")
    out = out.dropna(subset=["quarter", "metric_name", "metric_value"])
    out = out.sort_values(["metric_name", "quarter"])
    out = out.drop_duplicates(subset=["sector_name", "quarter", "metric_name"], keep="first")

    return out


def build_osfi_quarterly_wide(metrics_long: pd.DataFrame):
    wide = (
        metrics_long
        .pivot_table(index=["quarter", "sector_name"], columns="metric_name", values="metric_value", aggfunc="first")
        .reset_index()
    )
    wide.columns.name = None
    return wide

if __name__ == "__main__":
    metrics_long = build_osfi_metrics_long()
    metrics_long.to_csv("data/processed/osfi_metrics_long.csv", index=False)
    print("✅ Wrote: data/processed/osfi_metrics_long.csv", len(metrics_long), "rows")
    print(metrics_long.head(12).to_string(index=False))

    wide = build_osfi_quarterly_wide(metrics_long)
    wide.to_csv("data/processed/osfi_quarterly_master.csv", index=False)
    print("✅ Wrote: data/processed/osfi_quarterly_master.csv", len(wide), "rows")
    print(wide.head(12).to_string(index=False))
