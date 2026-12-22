"""Exploratory data-quality profiling for all banking datasets."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

import pandas as pd

from config import CANONICAL_COLUMNS, PRIMARY_KEYS
from utils import (
    clean_text,
    extract_branch_key,
    is_missing_value,
    is_valid_email,
    parse_date_flexible,
    parse_numeric,
    parse_time_flexible,
    standardize_id,
)


def _infer_series_type(series: pd.Series) -> str:
    """Best-effort logical type inference for raw string CSV columns."""
    non_missing = [v for v in series.tolist() if not is_missing_value(v)]
    if not non_missing:
        return "empty"

    sample = non_missing[:200]
    if all(parse_numeric(v)[1] for v in sample):
        return "numeric"
    if all(parse_time_flexible(v)[1] for v in sample):
        return "time"
    if all(parse_date_flexible(v)[1] for v in sample):
        return "date"
    return "string"


def explore_dataset(
    df: pd.DataFrame,
    dataset_name: str,
    primary_key: Optional[str] = None,
    reference_sets: Optional[Dict[str, Set[str]]] = None,
) -> Dict[str, Any]:
    """Generate exploratory profiling metrics for a single raw DataFrame."""
    pk = primary_key or PRIMARY_KEYS.get(dataset_name, "")
    total_records = len(df)
    total_columns = len(df.columns)
    columns = list(df.columns)
    expected_cols = CANONICAL_COLUMNS.get(dataset_name, [])
    missing_schema_cols = [c for c in expected_cols if c not in columns]

    # Raw & logical data types
    raw_dtypes = {col: str(dtype) for col, dtype in df.dtypes.items()}
    inferred_types = {col: _infer_series_type(df[col]) for col in columns}

    # Missing value counts (includes blank and sentinel strings)
    missing_by_col: Dict[str, int] = {}
    unique_by_col: Dict[str, int] = {}
    for col in columns:
        missing_count = sum(1 for v in df[col].tolist() if is_missing_value(v))
        missing_by_col[col] = missing_count
        non_missing_vals = {
            clean_text(v) for v in df[col].tolist() if not is_missing_value(v)
        }
        unique_by_col[col] = len(non_missing_vals)

    total_missing_values = sum(missing_by_col.values())

    # Exact duplicate rows (after whitespace trimming)
    trimmed_df = df.apply(lambda col: col.map(lambda v: (clean_text(v) or "")))
    exact_duplicate_rows = int(trimmed_df.duplicated(keep="first").sum())

    # Duplicate primary IDs
    duplicate_primary_ids = 0
    if pk in df.columns:
        normalized_ids = df[pk].map(standardize_id)
        non_null_ids = normalized_ids.dropna()
        duplicate_primary_ids = int(non_null_ids.duplicated(keep="first").sum())

    # Format anomaly scan
    format_anomalies: Dict[str, int] = {}
    if "email" in df.columns:
        bad_emails = sum(
            1 for v in df["email"].tolist() if not is_missing_value(v) and not is_valid_email(v)
        )
        if bad_emails:
            format_anomalies["invalid_email_format"] = bad_emails

    for date_col in ("registration_date", "account_open_date", "transaction_date"):
        if date_col in df.columns:
            bad_dates = sum(
                1
                for v in df[date_col].tolist()
                if not is_missing_value(v) and not parse_date_flexible(v)[1]
            )
            if bad_dates:
                format_anomalies[f"invalid_{date_col}_format"] = bad_dates

    if "transaction_time" in df.columns:
        bad_times = sum(
            1
            for v in df["transaction_time"].tolist()
            if not is_missing_value(v) and not parse_time_flexible(v)[1]
        )
        if bad_times:
            format_anomalies["invalid_transaction_time_format"] = bad_times

    for num_col in ("available_balance", "transaction_amount"):
        if num_col in df.columns:
            bad_nums = sum(
                1
                for v in df[num_col].tolist()
                if not is_missing_value(v) and not parse_numeric(v)[1]
            )
            if bad_nums:
                format_anomalies[f"invalid_{num_col}_numeric"] = bad_nums

    # Referential integrity scan
    ref_issues: Dict[str, int] = {}
    refs = reference_sets or {}
    if dataset_name == "accounts":
        if "customer_id" in df.columns and "customer_ids" in refs:
            missing_cust_refs = sum(
                1
                for v in df["customer_id"].tolist()
                if not is_missing_value(v) and standardize_id(v) not in refs["customer_ids"]
            )
            ref_issues["missing_customer_references"] = missing_cust_refs
        if "branch_name" in df.columns and "branch_names" in refs:
            missing_branch_refs = sum(
                1
                for v in df["branch_name"].tolist()
                if not is_missing_value(v) and extract_branch_key(v) not in refs["branch_names"]
            )
            ref_issues["missing_branch_name_references"] = missing_branch_refs
        if "branch_id" in df.columns and "branch_ids" in refs:
            missing_br_id_refs = sum(
                1
                for v in df["branch_id"].tolist()
                if not is_missing_value(v) and standardize_id(v) not in refs["branch_ids"]
            )
            ref_issues["missing_branch_id_references"] = missing_br_id_refs

    if dataset_name == "transactions":
        if "account_id" in df.columns and "account_ids" in refs:
            missing_acct_refs = sum(
                1
                for v in df["account_id"].tolist()
                if not is_missing_value(v) and standardize_id(v) not in refs["account_ids"]
            )
            ref_issues["missing_account_references"] = missing_acct_refs

    return {
        "dataset_name": dataset_name,
        "total_records": total_records,
        "total_columns": total_columns,
        "columns": columns,
        "missing_schema_columns": missing_schema_cols,
        "raw_dtypes": raw_dtypes,
        "inferred_types": inferred_types,
        "exact_duplicate_rows": exact_duplicate_rows,
        "duplicate_primary_ids": duplicate_primary_ids,
        "missing_values_by_column": missing_by_col,
        "total_missing_values": total_missing_values,
        "unique_values_by_column": unique_by_col,
        "format_anomalies": format_anomalies,
        "referential_integrity_issues": ref_issues,
    }


def explore_all_datasets(
    raw_datasets: Dict[str, pd.DataFrame],
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Dict[str, Any]]:
    """Run exploratory profiling across all four banking datasets."""
    customer_ids: Set[str] = set()
    if "customers" in raw_datasets and "customer_id" in raw_datasets["customers"].columns:
        customer_ids = {
            cid for cid in raw_datasets["customers"]["customer_id"].map(standardize_id) if cid
        }

    account_ids: Set[str] = set()
    if "accounts" in raw_datasets and "account_id" in raw_datasets["accounts"].columns:
        account_ids = {
            aid for aid in raw_datasets["accounts"]["account_id"].map(standardize_id) if aid
        }

    branch_names: Set[str] = set()
    branch_ids: Set[str] = set()
    if "branches" in raw_datasets:
        if "branch_name" in raw_datasets["branches"].columns:
            branch_names = {
                bn for bn in raw_datasets["branches"]["branch_name"].map(extract_branch_key) if bn
            }
        if "branch_id" in raw_datasets["branches"].columns:
            branch_ids = {
                bid for bid in raw_datasets["branches"]["branch_id"].map(standardize_id) if bid
            }

    profiles: Dict[str, Dict[str, Any]] = {}
    for name in ("customers", "branches", "accounts", "transactions"):
        if name not in raw_datasets:
            continue
        refs: Dict[str, Set[str]] = {}
        if name == "accounts":
            refs = {
                "customer_ids": customer_ids,
                "branch_names": branch_names,
                "branch_ids": branch_ids,
            }
        elif name == "transactions":
            refs = {"account_ids": account_ids}

        profile = explore_dataset(raw_datasets[name], name, reference_sets=refs)
        profiles[name] = profile

        if logger:
            logger.info(
                "PROFILE [%s] rows=%d cols=%d exact_dups=%d dup_ids=%d missing_cells=%d "
                "format_anomalies=%s ref_issues=%s",
                name,
                profile["total_records"],
                profile["total_columns"],
                profile["exact_duplicate_rows"],
                profile["duplicate_primary_ids"],
                profile["total_missing_values"],
                profile["format_anomalies"],
                profile["referential_integrity_issues"],
            )
            logger.info(
                "PROFILE [%s] inferred_types=%s",
                name,
                profile["inferred_types"],
            )
            if profile["missing_schema_columns"]:
                logger.warning(
                    "PROFILE [%s] missing expected schema columns: %s",
                    name,
                    profile["missing_schema_columns"],
                )

    return profiles
