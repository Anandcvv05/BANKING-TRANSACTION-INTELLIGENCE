"""Configuration for Member 2 MySQL database scripts.

Loads credentials strictly from environment variables / local `.env` file.
Never hardcode database passwords in source code.
"""

from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
MEMBER_2_DIR = BASE_DIR / "member_2_sql"
DATASETS_CLEANED_DIR = BASE_DIR / "datasets" / "cleaned"
SQL_RESULTS_DIR = BASE_DIR / "sql_results"
REPORTS_DIR = BASE_DIR / "reports"

ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "Banking_Transaction_System")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

DB_READONLY_USER = os.getenv("DB_READONLY_USER", "bti_detector_ro")
DB_READONLY_PASSWORD = os.getenv("DB_READONLY_PASSWORD", "")

# Strict foreign-key dependency order for data loading
DATASET_LOAD_ORDER = [
    ("customers", "cleaned_customers.csv", "Customers", "customer_id"),
    ("branches", "cleaned_branches.csv", "Branches", "branch_id"),
    ("accounts", "cleaned_accounts.csv", "Accounts", "account_id"),
    ("transactions", "cleaned_transactions.csv", "Transactions", "transaction_id"),
]

# SQL script paths
CREATE_DATABASE_SQL = MEMBER_2_DIR / "create_database.sql"
CREATE_TABLES_SQL = MEMBER_2_DIR / "create_tables.sql"
CREATE_READONLY_USER_SQL = MEMBER_2_DIR / "create_readonly_user.sql"
INVESTIGATION_QUERIES_SQL = MEMBER_2_DIR / "investigation_queries.sql"


def get_db_config(include_database: bool = True, readonly: bool = False) -> dict:
    """Return connection parameters dictionary for mysql-connector-python."""
    user = DB_READONLY_USER if readonly else DB_USER
    password = DB_READONLY_PASSWORD if readonly else DB_PASSWORD
    cfg = {
        "host": DB_HOST,
        "port": DB_PORT,
        "user": user,
        "password": password,
        "charset": "utf8mb4",
        "collation": "utf8mb4_unicode_ci",
        "autocommit": False,
    }
    if include_database:
        cfg["database"] = DB_NAME
    return cfg


def ensure_output_dirs() -> None:
    """Ensure output directories exist."""
    SQL_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
