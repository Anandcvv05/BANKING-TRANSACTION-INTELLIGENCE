"""Data loader supporting Member 2's MySQL database (read-only) and CSV fallback.

Primary source: `vw_transaction_investigation` in `Banking_Transaction_System`
(or an equivalent read-only JOIN across Transactions, Accounts, Customers, Branches).
Fallback source: Member 1's untouched cleaned CSV datasets in `datasets/cleaned/`
(or `data/processed/`). Never modifies source tables or CSV files.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from . import config
from .database_connection import get_mysql_setup_instructions, get_readonly_engine

logger = logging.getLogger(__name__)

# Explicit TIME_FORMAT avoids timedelta quirks from mysql-connector-python
VIEW_QUERY = f"""
SELECT
    transaction_id,
    account_id,
    transaction_date,
    TIME_FORMAT(transaction_time, '%H:%i:%s') AS transaction_time,
    transaction_timestamp,
    transaction_type,
    transaction_amount,
    transaction_mode,
    merchant_name,
    transaction_location,
    transaction_status,
    account_type,
    account_status,
    account_open_date,
    available_balance,
    customer_id,
    customer_name,
    customer_city,
    customer_state,
    branch_id,
    branch_name,
    branch_city,
    branch_state
FROM `{config.DB_VIEW_NAME}`
ORDER BY transaction_timestamp ASC, transaction_id ASC
"""

JOIN_FALLBACK_QUERY = """
SELECT
    t.transaction_id,
    t.account_id,
    t.transaction_date,
    TIME_FORMAT(t.transaction_time, '%H:%i:%s') AS transaction_time,
    TIMESTAMP(t.transaction_date, t.transaction_time) AS transaction_timestamp,
    t.transaction_type,
    t.transaction_amount,
    t.transaction_mode,
    t.merchant_name,
    t.transaction_location,
    t.transaction_status,
    a.account_type,
    a.account_status,
    a.account_open_date,
    a.available_balance,
    c.customer_id,
    c.customer_name,
    c.city AS customer_city,
    c.state AS customer_state,
    b.branch_id,
    b.branch_name,
    b.city AS branch_city,
    b.state AS branch_state
FROM `Transactions` t
LEFT JOIN `Accounts`  a ON t.account_id  = a.account_id
LEFT JOIN `Customers` c ON a.customer_id = c.customer_id
LEFT JOIN `Branches`  b ON a.branch_name = b.branch_name
ORDER BY transaction_timestamp ASC, t.transaction_id ASC
"""


@dataclass
class LoadedDataset:
    """Container for loaded integrated transaction data and lineage metadata."""

    transactions_df: pd.DataFrame
    source: str  # 'mysql_view', 'mysql_join', or 'csv'
    source_details: str
    table_counts: Dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _load_from_mysql(engine: Engine | None = None) -> LoadedDataset:
    """Load integrated data from Member 2's MySQL database using SELECT-only queries."""
    owns_engine = False
    if engine is None:
        engine = get_readonly_engine()
        owns_engine = True

    table_counts: Dict[str, int] = {}
    try:
        with engine.connect() as conn:
            for tbl in ("Customers", "Branches", "Accounts", "Transactions"):
                cnt = conn.execute(text(f"SELECT COUNT(*) FROM `{tbl}`")).scalar()
                table_counts[tbl] = int(cnt or 0)

            try:
                df = pd.read_sql(text(VIEW_QUERY), conn)
                source_mode = "mysql_view"
                source_details = f"MySQL `{config.DB_NAME}.{config.DB_VIEW_NAME}` (read-only user `{config.DB_READONLY_USER}`)"
            except SQLAlchemyError as view_exc:
                logger.warning(
                    "Integration view `%s` unavailable (%s); falling back to read-only JOIN.",
                    config.DB_VIEW_NAME,
                    view_exc,
                )
                df = pd.read_sql(text(JOIN_FALLBACK_QUERY), conn)
                source_mode = "mysql_join"
                source_details = f"MySQL `{config.DB_NAME}` 4-table LEFT JOIN (read-only user `{config.DB_READONLY_USER}`)"

        # Verify record count reconciliation with Transactions table
        txn_count = table_counts.get("Transactions", len(df))
        warnings = []
        if len(df) != txn_count:
            msg = (
                f"Record count mismatch: query returned {len(df)} rows "
                f"vs Transactions table count {txn_count}."
            )
            logger.warning(msg)
            warnings.append(msg)

        # Ensure transaction_time is clean HH:MM:SS string
        if "transaction_time" in df.columns:
            df["transaction_time"] = df["transaction_time"].astype(str)

        logger.info("Loaded %d records from %s (table counts: %s)", len(df), source_mode, table_counts)
        return LoadedDataset(
            transactions_df=df,
            source=source_mode,
            source_details=source_details,
            table_counts=table_counts,
            warnings=warnings,
        )
    finally:
        if owns_engine:
            engine.dispose()


def _load_from_csv(data_dir: Path | None = None) -> LoadedDataset:
    """Load and join Member 1's untouched cleaned CSV datasets."""
    csv_dir = Path(data_dir) if data_dir else config.get_cleaned_data_dir()
    missing_files = [
        name for name in config.CLEANED_FILES.values() if not (csv_dir / name).exists()
    ]
    if missing_files:
        raise FileNotFoundError(
            f"Missing cleaned CSV dataset(s) in {csv_dir}: {missing_files}"
        )

    txns = pd.read_csv(csv_dir / config.CLEANED_FILES["transactions"])
    accs = pd.read_csv(csv_dir / config.CLEANED_FILES["accounts"])
    custs = pd.read_csv(csv_dir / config.CLEANED_FILES["customers"])
    branches = pd.read_csv(csv_dir / config.CLEANED_FILES["branches"])

    table_counts = {
        "Customers": len(custs),
        "Branches": len(branches),
        "Accounts": len(accs),
        "Transactions": len(txns),
    }

    # Mirror Member 2's vw_transaction_investigation schema identically
    custs_renamed = custs[["customer_id", "customer_name", "city", "state"]].rename(
        columns={"city": "customer_city", "state": "customer_state"}
    )
    branches_renamed = branches[
        ["branch_id", "branch_name", "city", "state"]
    ].rename(columns={"city": "branch_city", "state": "branch_state"})

    df = txns.merge(
        accs[
            [
                "account_id",
                "customer_id",
                "account_type",
                "branch_name",
                "account_open_date",
                "account_status",
                "available_balance",
            ]
        ],
        on="account_id",
        how="left",
    )
    df = df.merge(custs_renamed, on="customer_id", how="left")
    df = df.merge(branches_renamed, on="branch_name", how="left")

    # Build transaction_timestamp for sorting/window operations
    df["transaction_timestamp"] = pd.to_datetime(
        df["transaction_date"].astype(str).str.strip()
        + " "
        + df["transaction_time"].astype(str).str.strip(),
        errors="coerce",
    )
    df = df.sort_values(
        ["transaction_timestamp", "transaction_id"], kind="mergesort"
    ).reset_index(drop=True)

    try:
        display_dir = csv_dir.resolve().relative_to(config.BASE_DIR.resolve()).as_posix()
    except ValueError:
        display_dir = str(csv_dir)

    logger.info("Loaded %d records from cleaned CSVs in %s (counts: %s)", len(df), display_dir, table_counts)
    return LoadedDataset(
        transactions_df=df,
        source="csv",
        source_details=f"Cleaned CSV datasets in `{display_dir}` (read-only fallback)",
        table_counts=table_counts,
        warnings=[],
    )


def load_banking_data(
    source: str = "auto",
    data_dir: Path | None = None,
    engine: Engine | None = None,
) -> LoadedDataset:
    """Load integrated banking data according to `source` ('auto', 'mysql', 'csv')."""
    mode = (source or "auto").strip().lower()
    if mode not in {"auto", "mysql", "csv"}:
        raise ValueError(f"Unsupported data source '{source}'. Use 'auto', 'mysql', or 'csv'.")

    if mode == "csv":
        return _load_from_csv(data_dir=data_dir)

    if mode == "mysql":
        try:
            return _load_from_mysql(engine=engine)
        except (ValueError, ImportError, SQLAlchemyError, OSError) as exc:
            logger.error("MySQL load failed: %s\n%s", exc, get_mysql_setup_instructions())
            raise

    # 'auto': prefer Member 2's MySQL read-only DB, cleanly fall back to cleaned CSVs
    try:
        return _load_from_mysql(engine=engine)
    except (ValueError, ImportError, SQLAlchemyError, OSError) as exc:
        warning_msg = (
            f"MySQL unavailable ({exc.__class__.__name__}: {exc}). "
            "Falling back to Member 1's untouched cleaned CSV datasets."
        )
        logger.warning(warning_msg)
        dataset = _load_from_csv(data_dir=data_dir)
        dataset.warnings.append(warning_msg)
        return dataset
