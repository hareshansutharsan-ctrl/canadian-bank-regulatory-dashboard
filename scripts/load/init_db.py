import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text


# Explicitly load .env from project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


def main():
    db_url = os.getenv("DATABASE_URL")

    if not db_url:
        raise ValueError("DATABASE_URL not set. Put it in your .env file.")

    # Ensure database folder exists
    db_folder = PROJECT_ROOT / "database"
    db_folder.mkdir(parents=True, exist_ok=True)

    engine = create_engine(db_url)

    schema_path = db_folder / "schema.sql"

    if not schema_path.exists():
        raise FileNotFoundError("schema.sql not found in database/")

    schema_sql = schema_path.read_text(encoding="utf-8")

    # Split and execute statements
    statements = [s.strip() for s in schema_sql.split(";") if s.strip()]

    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))

    print("✅ Database initialized and schema applied.")


if __name__ == "__main__":
    main()

