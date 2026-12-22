"""Data validation and quarantine module for Member 3 detection input.

Checks every required column and record-level rule without silently discarding
rows. Excluded records are preserved in a dedicated validation report DataFrame
with explicit exclusion reasons; valid warnings (e.g., negative refund credits,
NULL optional merchant/location) are retained and documented.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List

import pandas as pd

from . import config

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of validating an integrated transactions DataFrame."""

    valid_df: pd.DataFrame
    excluded_df: pd.DataFrame
    warnings_df: pd.DataFrame
    summary: dict = field(default_factory=dict)


def _is_blank_series(series: pd.Series) -> pd.Series:
    """Return True where values are NaN, None, or whitespace/sentinel empty strings."""
    as_str = series.astype(str).str.strip().str.lower()
    return series.isna() | as_str.isin({"", "nan", "none", "null"})


def validate_transactions(df: pd.DataFrame) -> ValidationResult:
    """Validate integrated transactions data and separate invalid rows cleanly.

    Checks performed:
    - Required columns exist (raises ValueError with exact missing column names).
    - Missing transaction_id.
    - Duplicate transaction_id (first occurrence retained, duplicates quarantined).
    - Missing account_id.
    - Invalid / unparseable transaction_date or transaction_timestamp.
    - Invalid / non-numeric / zero transaction_amount.
    - Missing or invalid transaction_status.
    - Missing or invalid account_status.
    - Invalid transaction_type.
    - Invalid transaction_mode.

    Optional/documented quirks retained with WARNING rows:
    - Negative Credit amounts (documented refunds/reversals).
    - Missing merchant_name or transaction_location.
    - Unmapped city names for R04 Haversine verification.
    """
    if df is None:
        raise ValueError("Input DataFrame cannot be None.")

    # Verify required schema columns upfront
    required_cols = config.REQUIRED_TRANSACTION_COLUMNS + ["account_status"]
    missing_cols = [c for c in required_cols if c not in df.columns]
    if missing_cols:
        raise ValueError(
            f"Missing required column(s) for detection engine: {missing_cols}. "
            "Check Member 2's `vw_transaction_investigation` view or CSV merge."
        )

    if df.empty:
        empty_valid = df.copy()
        if "transaction_timestamp" not in empty_valid.columns:
            empty_valid["transaction_timestamp"] = pd.Series(dtype="datetime64[ns]")
        empty_report = pd.DataFrame(
            columns=["source_row_index", "transaction_id", "account_id", "severity", "issue_category", "details"]
        )
        return ValidationResult(
            valid_df=empty_valid,
            excluded_df=empty_report.copy(),
            warnings_df=empty_report.copy(),
            summary={
                "total_input_rows": 0,
                "valid_rows": 0,
                "excluded_rows": 0,
                "warning_count": 0,
                "duplicate_transaction_ids": 0,
                "negative_refund_rows": 0,
                "missing_location_rows": 0,
                "unmapped_location_rows": 0,
            },
        )

    work = df.copy().reset_index(drop=True)
    work["_source_row_index"] = work.index

    # Normalize key string columns (preserving NaN as NaN)
    for col in (
        "transaction_id",
        "account_id",
        "transaction_type",
        "transaction_mode",
        "transaction_status",
        "account_status",
        "transaction_location",
    ):
        if col in work.columns:
            mask = work[col].notna()
            work.loc[mask, col] = work.loc[mask, col].astype(str).str.strip()

    # Normalize transaction_time to string
    if "transaction_time" in work.columns:
        mask_time = work["transaction_time"].notna()
        work.loc[mask_time, "transaction_time"] = (
            work.loc[mask_time, "transaction_time"].astype(str).str.strip()
        )
        # Handle pandas Timedelta stringification like "0 days 14:00:00"
        work["transaction_time"] = work["transaction_time"].apply(
            lambda v: str(v).split(" ")[-1] if pd.notna(v) and "days" in str(v) else v
        )

    # Parse dates, timestamps, and numeric amounts
    parsed_date = pd.to_datetime(work["transaction_date"], errors="coerce")
    work["transaction_date"] = parsed_date.dt.strftime("%Y-%m-%d")

    ts_raw = (
        work["transaction_date"].fillna("")
        + " "
        + work["transaction_time"].fillna("00:00:00").astype(str)
    )
    work["transaction_timestamp"] = pd.to_datetime(ts_raw, errors="coerce")

    work["transaction_amount"] = pd.to_numeric(work["transaction_amount"], errors="coerce")

    # Record-level exclusion checks (collect all reasons per row)
    issues: List[dict] = []
    excluded_mask = pd.Series(False, index=work.index)

    def _flag_excluded(mask: pd.Series, category: str, message_fn) -> None:
        nonlocal excluded_mask
        idx_list = work.index[mask].tolist()
        if not idx_list:
            return
        excluded_mask |= mask
        for idx in idx_list:
            row = work.loc[idx]
            issues.append(
                {
                    "source_row_index": int(row["_source_row_index"]),
                    "transaction_id": None if pd.isna(row["transaction_id"]) else str(row["transaction_id"]),
                    "account_id": None if pd.isna(row["account_id"]) else str(row["account_id"]),
                    "severity": "EXCLUDED",
                    "issue_category": category,
                    "details": message_fn(row),
                }
            )

    _flag_excluded(
        _is_blank_series(work["transaction_id"]),
        "MISSING_TRANSACTION_ID",
        lambda r: "transaction_id is missing or blank.",
    )

    non_blank_tid = ~_is_blank_series(work["transaction_id"])
    dup_mask = non_blank_tid & work["transaction_id"].duplicated(keep="first")
    dup_count = int(dup_mask.sum())
    _flag_excluded(
        dup_mask,
        "DUPLICATE_TRANSACTION_ID",
        lambda r: f"Duplicate transaction_id '{r['transaction_id']}' (first occurrence retained).",
    )

    _flag_excluded(
        _is_blank_series(work["account_id"]),
        "MISSING_ACCOUNT_ID",
        lambda r: "account_id is missing or blank.",
    )

    _flag_excluded(
        parsed_date.isna() | work["transaction_timestamp"].isna(),
        "INVALID_TRANSACTION_DATE",
        lambda r: f"Invalid transaction_date/time ({r.get('transaction_date')} {r.get('transaction_time')}).",
    )

    _flag_excluded(
        work["transaction_amount"].isna() | (work["transaction_amount"] == 0),
        "INVALID_TRANSACTION_AMOUNT",
        lambda r: f"transaction_amount is missing, non-numeric, or zero ({r['transaction_amount']}).",
    )

    _flag_excluded(
        _is_blank_series(work["transaction_status"]),
        "MISSING_TRANSACTION_STATUS",
        lambda r: "transaction_status is missing or blank.",
    )

    bad_txn_status = (
        ~_is_blank_series(work["transaction_status"])
        & ~work["transaction_status"].isin(config.ALLOWED_TRANSACTION_STATUSES)
    )
    _flag_excluded(
        bad_txn_status,
        "INVALID_TRANSACTION_STATUS",
        lambda r: f"Unexpected transaction_status '{r['transaction_status']}'.",
    )

    _flag_excluded(
        _is_blank_series(work["account_status"]),
        "MISSING_ACCOUNT_STATUS",
        lambda r: "account_status is missing (possible orphan account_id).",
    )

    bad_acc_status = (
        ~_is_blank_series(work["account_status"])
        & ~work["account_status"].isin(config.ALLOWED_ACCOUNT_STATUSES)
    )
    _flag_excluded(
        bad_acc_status,
        "INVALID_ACCOUNT_STATUS",
        lambda r: f"Unexpected account_status '{r['account_status']}'.",
    )

    bad_txn_type = (
        _is_blank_series(work["transaction_type"])
        | ~work["transaction_type"].isin(config.ALLOWED_TRANSACTION_TYPES)
    )
    _flag_excluded(
        bad_txn_type,
        "INVALID_TRANSACTION_TYPE",
        lambda r: f"Missing or invalid transaction_type '{r['transaction_type']}'.",
    )

    bad_txn_mode = (
        _is_blank_series(work["transaction_mode"])
        | ~work["transaction_mode"].isin(config.ALLOWED_TRANSACTION_MODES)
    )
    _flag_excluded(
        bad_txn_mode,
        "INVALID_TRANSACTION_MODE",
        lambda r: f"Missing or invalid transaction_mode '{r['transaction_mode']}'.",
    )

    valid_df = work.loc[~excluded_mask].drop(columns=["_source_row_index"]).copy()
    valid_df = valid_df.sort_values(
        ["transaction_timestamp", "transaction_id"], kind="mergesort"
    ).reset_index(drop=True)

    # Non-fatal data-quality warnings on retained records
    warnings_list: List[dict] = []

    neg_credit_mask = valid_df["transaction_amount"] < 0
    neg_count = int(neg_credit_mask.sum())
    for _, row in valid_df.loc[neg_credit_mask].iterrows():
        warnings_list.append(
            {
                "source_row_index": -1,
                "transaction_id": str(row["transaction_id"]),
                "account_id": str(row["account_id"]),
                "severity": "WARNING",
                "issue_category": "NEGATIVE_REFUND_AMOUNT",
                "details": (
                    f"Negative {row['transaction_type']} amount {row['transaction_amount']:.2f} "
                    f"(merchant={row.get('merchant_name', '')}) retained as refund/reversal."
                ),
            }
        )

    missing_loc_mask = _is_blank_series(valid_df["transaction_location"])
    missing_loc_count = int(missing_loc_mask.sum())
    for _, row in valid_df.loc[missing_loc_mask].iterrows():
        warnings_list.append(
            {
                "source_row_index": -1,
                "transaction_id": str(row["transaction_id"]),
                "account_id": str(row["account_id"]),
                "severity": "WARNING",
                "issue_category": "MISSING_TRANSACTION_LOCATION",
                "details": "transaction_location is NULL/blank; skipped during R04 Haversine distance checks.",
            }
        )

    unmapped_loc_count = 0
    has_coords_cols = {"latitude", "longitude"}.issubset(valid_df.columns)
    if not has_coords_cols:
        for _, row in valid_df.loc[~missing_loc_mask].iterrows():
            if config.resolve_city_coordinates(row["transaction_location"]) is None:
                unmapped_loc_count += 1
                warnings_list.append(
                    {
                        "source_row_index": -1,
                        "transaction_id": str(row["transaction_id"]),
                        "account_id": str(row["account_id"]),
                        "severity": "WARNING",
                        "issue_category": "UNMAPPED_LOCATION",
                        "details": (
                            f"Location '{row['transaction_location']}' has no coordinate mapping; "
                            "geographic verification unavailable for R04."
                        ),
                    }
                )

    if "merchant_name" in valid_df.columns:
        missing_merch_mask = _is_blank_series(valid_df["merchant_name"])
        for _, row in valid_df.loc[missing_merch_mask].iterrows():
            warnings_list.append(
                {
                    "source_row_index": -1,
                    "transaction_id": str(row["transaction_id"]),
                    "account_id": str(row["account_id"]),
                    "severity": "WARNING",
                    "issue_category": "MISSING_MERCHANT_NAME",
                    "details": "Optional merchant_name is NULL/blank; transaction retained.",
                }
            )

    report_cols = [
        "source_row_index",
        "transaction_id",
        "account_id",
        "severity",
        "issue_category",
        "details",
    ]
    excluded_df = pd.DataFrame(issues, columns=report_cols)
    warnings_df = pd.DataFrame(warnings_list, columns=report_cols)

    summary = {
        "total_input_rows": int(len(work)),
        "valid_rows": int(len(valid_df)),
        "excluded_rows": int(excluded_mask.sum()),
        "validation_issue_entries": int(len(excluded_df)),
        "warning_count": int(len(warnings_df)),
        "duplicate_transaction_ids": dup_count,
        "negative_refund_rows": neg_count,
        "missing_location_rows": missing_loc_count,
        "unmapped_location_rows": unmapped_loc_count,
    }
    logger.info("Validation summary: %s", summary)
    return ValidationResult(
        valid_df=valid_df,
        excluded_df=excluded_df,
        warnings_df=warnings_df,
        summary=summary,
    )
