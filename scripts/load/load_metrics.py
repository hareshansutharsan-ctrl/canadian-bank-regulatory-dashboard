import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

def main():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise ValueError("DATABASE_URL not set in .env")

    engine = create_engine(db_url)

    df = pd.read_csv("data/processed/boc_metrics_long.csv")

    # Insert into your existing table
    df.to_sql("bank_capital_metrics", engine, if_exists="append", index=False)

    # quick check
    with engine.begin() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM bank_capital_metrics")).scalar_one()

    print(f"✅ Loaded {len(df):,} rows. Table now has {total:,} rows.")

if __name__ == "__main__":
    main()
