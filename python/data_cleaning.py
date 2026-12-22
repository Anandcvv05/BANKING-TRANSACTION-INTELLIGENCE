"""Data cleaning and standardization functions producing MySQL-ready DataFrames."""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from config import (
    ACCOUNT_STATUS_MAP,
    ACCOUNT_TYPE_MAP,
    CANONICAL_COLUMNS,
    PRIMARY_KEYS,
    TRANSACTION_MODE_MAP,
    TRANSACTION_STATUS_MAP,
    TRANSACTION_TYPE_MAP,
)
from utils import (
    clean_text,
    parse_date_flexible,
    parse_numeric,
    parse_time_flexible,
    standardize_email,
    standardize_id,
    standardize_phone,
    standardize_title_case,
)


def _map_domain(value: object, mapping: Dict[str, str]) -> Optional[str]:
    """Map a raw categorical string to its canonical domain label."""
    cleaned = clean_text(value)
    if cleaned is None:
        return None
    return mapping.get(cleaned.lower(), cleaned)


def _select_canonical_columns(df: pd.DataFrame, dataset_name: str) -> pd.DataFrame:
    """Keep canonical schema columns in consistent order (preserving extra columns like branch_id if present)."""
    canonical = CANONICAL_COLUMNS[dataset_name]
    ordered: List[str] = [col for col in canonical if col in df.columns]
    # Add missing canonical columns as None so downstream CSV schema is predictable
    for col in canonical:
        if col not in df.columns:
            df[col] = None
            ordered.append(col)
    if dataset_name == "accounts" and "branch_id" in df.columns and "branch_id" not in ordered:
        ordered.insert(3, "branch_id")
    return df[ordered].copy()


def clean_customers(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize Customer Master records without mutating input."""
    cleaned = df.copy()
    if "customer_id" in cleaned.columns:
        cleaned["customer_id"] = cleaned["customer_id"].map(standardize_id)
    if "customer_name" in cleaned.columns:
        cleaned["customer_name"] = cleaned["customer_name"].map(standardize_title_case)
    if "email" in cleaned.columns:
        cleaned["email"] = cleaned["email"].map(standardize_email)
    if "phone_number" in cleaned.columns:
        cleaned["phone_number"] = cleaned["phone_number"].map(lambda v: standardize_phone(v)[0])
    if "city" in cleaned.columns:
        cleaned["city"] = cleaned["city"].map(standardize_title_case)
    if "state" in cleaned.columns:
        cleaned["state"] = cleaned["state"].map(standardize_title_case)
    if "registration_date" in cleaned.columns:
        cleaned["registration_date"] = cleaned["registration_date"].map(
            lambda v: parse_date_flexible(v)[0]
        )
    return _select_canonical_columns(cleaned, "customers")


def clean_branches(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize Branch Master records without mutating input."""
    cleaned = df.copy()
    if "branch_id" in cleaned.columns:
        cleaned["branch_id"] = cleaned["branch_id"].map(standardize_id)
    if "branch_name" in cleaned.columns:
        cleaned["branch_name"] = cleaned["branch_name"].map(standardize_title_case)
    if "city" in cleaned.columns:
        cleaned["city"] = cleaned["city"].map(standardize_title_case)
    if "state" in cleaned.columns:
        cleaned["state"] = cleaned["state"].map(standardize_title_case)
    if "branch_manager" in cleaned.columns:
        cleaned["branch_manager"] = cleaned["branch_manager"].map(standardize_title_case)
    return _select_canonical_columns(cleaned, "branches")


def clean_accounts(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize Account Master records without mutating input."""
    cleaned = df.copy()
    if "account_id" in cleaned.columns:
        cleaned["account_id"] = cleaned["account_id"].map(standardize_id)
    if "customer_id" in cleaned.columns:
        cleaned["customer_id"] = cleaned["customer_id"].map(standardize_id)
    if "branch_id" in cleaned.columns:
        cleaned["branch_id"] = cleaned["branch_id"].map(standardize_id)
    if "account_type" in cleaned.columns:
        cleaned["account_type"] = cleaned["account_type"].map(
            lambda v: _map_domain(v, ACCOUNT_TYPE_MAP)
        )
    if "branch_name" in cleaned.columns:
        cleaned["branch_name"] = cleaned["branch_name"].map(standardize_title_case)
    if "account_open_date" in cleaned.columns:
        cleaned["account_open_date"] = cleaned["account_open_date"].map(
            lambda v: parse_date_flexible(v)[0]
        )
    if "account_status" in cleaned.columns:
        cleaned["account_status"] = cleaned["account_status"].map(
            lambda v: _map_domain(v, ACCOUNT_STATUS_MAP)
        )
    if "available_balance" in cleaned.columns:
        cleaned["available_balance"] = cleaned["available_balance"].map(
            lambda v: parse_numeric(v)[0]
        )
    return _select_canonical_columns(cleaned, "accounts")


def clean_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize Transaction Logs without mutating input."""
    cleaned = df.copy()
    if "transaction_id" in cleaned.columns:
        cleaned["transaction_id"] = cleaned["transaction_id"].map(standardize_id)
    if "account_id" in cleaned.columns:
        cleaned["account_id"] = cleaned["account_id"].map(standardize_id)
    if "transaction_date" in cleaned.columns:
        cleaned["transaction_date"] = cleaned["transaction_date"].map(
            lambda v: parse_date_flexible(v)[0]
        )
    if "transaction_time" in cleaned.columns:
        cleaned["transaction_time"] = cleaned["transaction_time"].map(
            lambda v: parse_time_flexible(v)[0]
        )
    if "transaction_type" in cleaned.columns:
        cleaned["transaction_type"] = cleaned["transaction_type"].map(
            lambda v: _map_domain(v, TRANSACTION_TYPE_MAP)
        )
    if "transaction_amount" in cleaned.columns:
        cleaned["transaction_amount"] = cleaned["transaction_amount"].map(
            lambda v: parse_numeric(v)[0]
        )
    if "transaction_mode" in cleaned.columns:
        cleaned["transaction_mode"] = cleaned["transaction_mode"].map(
            lambda v: _map_domain(v, TRANSACTION_MODE_MAP)
        )
    if "merchant_name" in cleaned.columns:
        cleaned["merchant_name"] = cleaned["merchant_name"].map(clean_text)
    if "transaction_location" in cleaned.columns:
        cleaned["transaction_location"] = cleaned["transaction_location"].map(
            standardize_title_case
        )
    if "transaction_status" in cleaned.columns:
        cleaned["transaction_status"] = cleaned["transaction_status"].map(
            lambda v: _map_domain(v, TRANSACTION_STATUS_MAP)
        )
    return _select_canonical_columns(cleaned, "transactions")


def filter_eligible_records(
    cleaned_df: pd.DataFrame,
    exclude_flags: List[bool],
    dataset_name: str,
) -> pd.DataFrame:
    """Return only eligible VALID unique records ready for MySQL loading."""
    mask = [not flag for flag in exclude_flags]
    eligible = cleaned_df.loc[mask].copy().reset_index(drop=True)

    # Final defensive check against duplicate primary keys
    pk_col = PRIMARY_KEYS[dataset_name]
    if pk_col in eligible.columns and eligible[pk_col].duplicated().any():
        dup_ids = eligible.loc[eligible[pk_col].duplicated(), pk_col].tolist()
        raise ValueError(
            f"Unexpected duplicate primary keys remain in cleaned '{dataset_name}': {dup_ids[:10]}"
        )
    return eligible
