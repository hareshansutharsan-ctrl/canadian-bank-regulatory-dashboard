from pathlib import Path
import json
import pandas as pd

RAW_DIR = Path("data/raw/boc")
OUT_DIR = Path("data/processed")
OUT_DIR.mkdir(parents=True, exist_ok=True)

def newest(path_glob: str) -> Path:
    files = sorted(RAW_DIR.glob(path_glob))
    if not files:
        raise FileNotFoundError(f"No files match: {path_glob}")
    return files[-1]

def label_map_from_json(json_path: Path) -> dict[str, str]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    series = data.get("series", {}) or {}
    return {code: meta.get("label", code) for code, meta in series.items()}

def read_boc_csv_robust(csv_path: Path) -> pd.DataFrame:
    """
    Robust reader for Bank of Canada CSV downloads:
    - skips leading metadata/comment lines
    - autodetects delimiter
    - uses python engine for flexibility
    """
    text = csv_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    # Find first "real" header line containing at least 2 separators (comma/semicolon/tab)
    start_idx = None
    for i, line in enumerate(lines[:300]):
        s = line.strip()
        if not s:
            continue
        # look for a plausible header row: contains separators and a word like date/Date/time
        if ("," in s or ";" in s or "\t" in s) and any(k in s.lower() for k in ["date", "time"]):
            start_idx = i
            break

    if start_idx is None:
        raise ValueError(f"Could not locate a header row in {csv_path.name}")

    cleaned = "\n".join(lines[start_idx:])

    # Let pandas sniff delimiter using sep=None with python engine
    from io import StringIO
    df = pd.read_csv(StringIO(cleaned), sep=None, engine="python")

    # Normalize potential date column name
    cols_lower = {c.lower(): c for c in df.columns}
    if "date" in cols_lower:
        df = df.rename(columns={cols_lower["date"]: "date"})
    elif "datetime" in cols_lower:
        df = df.rename(columns={cols_lower["datetime"]: "date"})
    elif "time" in cols_lower:
        df = df.rename(columns={cols_lower["time"]: "date"})

    if "date" not in df.columns:
        raise ValueError(f"No date-like column found. Columns: {list(df.columns)}")

    return df

def transform_one_group(prefix: str) -> pd.DataFrame:
    csv_path = newest(f"{prefix}_*.csv")
    json_path = newest(f"{prefix}_*.json")

    df = read_boc_csv_robust(csv_path)

    value_cols = [c for c in df.columns if c != "date"]

    long_df = df.melt(
        id_vars=["date"],
        value_vars=value_cols,
        var_name="series_code",
        value_name="metric_value",
    )

    long_df["metric_value"] = pd.to_numeric(long_df["metric_value"], errors="coerce")
    long_df = long_df.dropna(subset=["metric_value"])

    labels = label_map_from_json(json_path)
    long_df["metric_name"] = long_df["series_code"].map(labels).fillna(long_df["series_code"])

    long_df = long_df.rename(columns={"date": "as_of_date"})
    long_df["bank_name"] = "Canada (banking sector)"
    long_df["source"] = f"Bank of Canada Valet: {prefix}"

    return long_df[["as_of_date", "bank_name", "metric_name", "metric_value", "source"]]

def main():
    groups = ["FVI_BANKS_CA", "FVI_BANKS_AQ"]

    all_df = pd.concat([transform_one_group(g) for g in groups], ignore_index=True)

    out_path = OUT_DIR / "boc_metrics_long.csv"
    all_df.to_csv(out_path, index=False)

    print(f"✅ Wrote: {out_path} ({len(all_df):,} rows)")
    print(all_df.head(8).to_string(index=False))

if __name__ == "__main__":
    main()
