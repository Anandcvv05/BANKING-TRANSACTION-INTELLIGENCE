"""Data validation rules, duplicate differentiation, referential integrity, and record classification."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd

from config import (
    ACCOUNT_STATUS_MAP,
    ACCOUNT_TYPE_MAP,
    CLASS_INCOMPLETE,
    CLASS_INVALID,
    CLASS_VALID,
    HIGH_VALUE_THRESHOLD,
    IQR_OUTLIER_MULTIPLIER,
    MIN_ROWS_FOR_IQR,
    PRIMARY_KEYS,
    REVERSAL_KEYWORDS,
    SEV_CRITICAL,
    SEV_HIGH,
    SEV_INFO,
    SEV_LOW,
    SEV_MEDIUM,
    TRANSACTION_MODE_MAP,
    TRANSACTION_STATUS_MAP,
    TRANSACTION_TYPE_MAP,
    VALID_ACCOUNT_STATUSES,
    VALID_ACCOUNT_TYPES,
    VALID_TRANSACTION_MODES,
    VALID_TRANSACTION_STATUSES,
    VALID_TRANSACTION_TYPES,
)
from utils import (
    clean_text,
    extract_branch_key,
    is_missing_value,
    is_valid_email,
    make_issue,
    parse_date_flexible,
    parse_numeric,
    parse_time_flexible,
    standardize_email,
    standardize_id,
    standardize_phone,
)


@dataclass
class ValidationResult:
    """Container for per-dataset validation results."""

    dataset_name: str
    classifications: List[str]
    issues: List[Dict[str, Any]]
    row_reasons: List[str]
    exclude_from_cleaned: List[bool]
    duplicate_records: int = 0
    missing_values: int = 0
    referential_integrity_issues: int = 0
    reversal_candidates: List[bool] = field(default_factory=list)
    duplicate_types: List[str] = field(default_factory=list)


def _normalize_row_signature(row: pd.Series, cols: List[str]) -> Tuple[str, ...]:
    """Build a normalized tuple representing row contents for duplicate comparison."""
    return tuple((clean_text(row.get(col)) or "").lower() for col in cols)


def _classify_row(has_invalid: bool, has_incomplete: bool) -> str:
    """Apply consistent precedence: INVALID > INCOMPLETE > VALID."""
    if has_invalid:
        return CLASS_INVALID
    if has_incomplete:
        return CLASS_INCOMPLETE
    return CLASS_VALID


def _is_reversal_candidate(row: pd.Series) -> bool:
    """Detect whether a negative transaction amount has refund/reversal context."""
    text_fields = [
        row.get("merchant_name"),
        row.get("transaction_type"),
        row.get("transaction_status"),
        row.get("transaction_description"),
        row.get("description"),
        row.get("remarks"),
    ]
    combined = " ".join(clean_text(val).lower() for val in text_fields if clean_text(val))
    return any(keyword in combined for keyword in REVERSAL_KEYWORDS)


def _compute_high_value_threshold(df: pd.DataFrame) -> Tuple[float, Optional[float]]:
    """Return (configured_threshold, optional_iqr_upper_fence) for transaction amounts."""
    amounts: List[float] = []
    if "transaction_amount" in df.columns:
        for val in df["transaction_amount"].tolist():
            num, ok = parse_numeric(val)
            if ok and num is not None and num > 0:
                amounts.append(abs(num))

    if len(amounts) >= MIN_ROWS_FOR_IQR:
        q1, q3 = np.percentile(amounts, [25, 75])
        iqr = q3 - q1
        if iqr > 0:
            fence = float(round(q3 + IQR_OUTLIER_MULTIPLIER * iqr, 2))
            return HIGH_VALUE_THRESHOLD, fence
    return HIGH_VALUE_THRESHOLD, None


def _analyze_primary_key_duplicates(
    df: pd.DataFrame,
    pk_col: str,
) -> Tuple[Dict[int, str], Dict[int, List[str]]]:
    """Differentiate exact duplicate rows from conflicting duplicate primary IDs.

    Returns:
      dup_status_by_idx: {
          row_idx: "UNIQUE" | "EXACT_DUPLICATE_KEEP" | "EXACT_DUPLICATE_DROP" | "CONFLICTING_DUPLICATE_ID"
      }
      conflict_cols_by_idx: {row_idx: [columns that differ among matching IDs]}
    """
    dup_status: Dict[int, str] = {idx: "UNIQUE" for idx in range(len(df))}
    conflict_cols: Dict[int, List[str]] = {}
    if pk_col not in df.columns:
        return dup_status, conflict_cols

    compare_cols = [c for c in df.columns if c != pk_col]
    groups: Dict[str, List[int]] = {}
    for pos in range(len(df)):
        norm_id = standardize_id(df.iloc[pos].get(pk_col))
        if norm_id is not None:
            groups.setdefault(norm_id, []).append(pos)

    for norm_id, positions in groups.items():
        if len(positions) <= 1:
            continue

        signatures = {pos: _normalize_row_signature(df.iloc[pos], compare_cols) for pos in positions}
        unique_sigs = set(signatures.values())

        if len(unique_sigs) == 1:
            # Exact duplicates: keep first eligible occurrence, exclude copies
            dup_status[positions[0]] = "EXACT_DUPLICATE_KEEP"
            for dup_pos in positions[1:]:
                dup_status[dup_pos] = "EXACT_DUPLICATE_DROP"
        else:
            # Conflicting duplicate IDs: identify differing columns and flag ALL occurrences
            differing: List[str] = []
            for col in compare_cols:
                vals = {(clean_text(df.iloc[pos].get(col)) or "").lower() for pos in positions}
                if len(vals) > 1:
                    differing.append(col)
            for pos in positions:
                dup_status[pos] = "CONFLICTING_DUPLICATE_ID"
                conflict_cols[pos] = differing

    return dup_status, conflict_cols


def validate_customers(df: pd.DataFrame) -> ValidationResult:
    """Validate Customer Master records without modifying raw input."""
    dataset_name = "customers"
    pk_col = PRIMARY_KEYS[dataset_name]
    dup_status, conflict_cols = _analyze_primary_key_duplicates(df, pk_col)

    classifications: List[str] = []
    issues: List[Dict[str, Any]] = []
    row_reasons: List[str] = []
    exclude_flags: List[bool] = []
    duplicate_records = 0
    missing_values = 0
    duplicate_types: List[str] = []

    for pos in range(len(df)):
        row = df.iloc[pos]
        raw_id = row.get(pk_col)
        rec_id = standardize_id(raw_id) or f"ROW_{pos + 1}"
        has_invalid = False
        has_incomplete = False
        row_issues: List[Dict[str, Any]] = []
        reasons: List[str] = []

        # Missing value count for summary
        for col in df.columns:
            if is_missing_value(row.get(col)):
                missing_values += 1

        # Primary key validation
        if is_missing_value(raw_id):
            has_invalid = True
            reasons.append("Missing customer_id")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "MISSING_PRIMARY_KEY",
                    "Customer record is missing primary key 'customer_id'.",
                    SEV_CRITICAL,
                    "Recover valid customer_id from source system or reject record.",
                    CLASS_INVALID,
                )
            )

        d_type = dup_status[pos]
        duplicate_types.append(d_type)
        if d_type == "EXACT_DUPLICATE_DROP":
            duplicate_records += 1
            has_invalid = True
            reasons.append("Exact duplicate customer record")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE",
                    f"Exact duplicate record for customer_id '{rec_id}' (first copy retained).",
                    SEV_MEDIUM,
                    "Exclude duplicate copy from cleaned_customers.csv.",
                    CLASS_INVALID,
                )
            )
        elif d_type == "EXACT_DUPLICATE_KEEP":
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE_SOURCE",
                    f"Customer_id '{rec_id}' had exact duplicate rows; first occurrence retained.",
                    SEV_INFO,
                    "No action required on retained record; investigate upstream ingestion.",
                    CLASS_VALID,
                )
            )
        elif d_type == "CONFLICTING_DUPLICATE_ID":
            duplicate_records += 1
            has_invalid = True
            diff_str = ", ".join(conflict_cols.get(pos, []))
            reasons.append(f"Conflicting duplicate customer_id (diff: {diff_str})")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "CONFLICTING_DUPLICATE_ID",
                    f"Duplicate customer_id '{rec_id}' has conflicting values in: {diff_str}.",
                    SEV_HIGH,
                    "Hold for manual master-data reconciliation before MySQL load.",
                    CLASS_INVALID,
                )
            )

        # Required text fields
        for col in ("customer_name", "city", "state"):
            if col not in df.columns or is_missing_value(row.get(col)):
                has_incomplete = True
                reasons.append(f"Missing {col}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        col,
                        "MISSING_VALUE",
                        f"Customer field '{col}' is missing or blank.",
                        SEV_MEDIUM,
                        f"Enrich missing '{col}' from KYC/source system.",
                        CLASS_INCOMPLETE,
                    )
                )

        # Email validation
        raw_email = row.get("email") if "email" in df.columns else None
        if is_missing_value(raw_email):
            has_incomplete = True
            reasons.append("Missing email")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "email",
                    "MISSING_VALUE",
                    "Customer email address is missing.",
                    SEV_MEDIUM,
                    "Obtain verified customer email address.",
                    CLASS_INCOMPLETE,
                )
            )
        elif not is_valid_email(raw_email):
            has_invalid = True
            reasons.append(f"Invalid email format: {standardize_email(raw_email)}")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "email",
                    "INVALID_EMAIL_FORMAT",
                    f"Invalid email format '{raw_email}'.",
                    SEV_HIGH,
                    "Correct malformed email address in Customer Master.",
                    CLASS_INVALID,
                )
            )

        # Phone validation (soft warning if missing, invalid if malformed)
        if "phone_number" in df.columns:
            raw_phone = row.get("phone_number")
            if is_missing_value(raw_phone):
                has_incomplete = True
                reasons.append("Missing phone_number")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "phone_number",
                        "MISSING_VALUE",
                        "Customer phone number is missing.",
                        SEV_LOW,
                        "Request customer contact number update.",
                        CLASS_INCOMPLETE,
                    )
                )
            else:
                _, phone_ok = standardize_phone(raw_phone)
                if not phone_ok:
                    has_invalid = True
                    reasons.append(f"Invalid phone_number: {raw_phone}")
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "phone_number",
                            "INVALID_PHONE_FORMAT",
                            f"Invalid phone number format '{raw_phone}'.",
                            SEV_MEDIUM,
                            "Verify and correct phone number format.",
                            CLASS_INVALID,
                        )
                    )

        # Registration date validation
        raw_date = row.get("registration_date") if "registration_date" in df.columns else None
        if is_missing_value(raw_date):
            has_incomplete = True
            reasons.append("Missing registration_date")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "registration_date",
                    "MISSING_VALUE",
                    "Customer registration_date is missing.",
                    SEV_MEDIUM,
                    "Populate registration_date from onboarding records.",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            _, date_ok = parse_date_flexible(raw_date)
            if not date_ok:
                has_invalid = True
                reasons.append(f"Invalid registration_date: {raw_date}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "registration_date",
                        "INVALID_DATE_FORMAT",
                        f"Unparseable registration_date '{raw_date}'.",
                        SEV_HIGH,
                        "Standardize registration_date to YYYY-MM-DD from source.",
                        CLASS_INVALID,
                    )
                )

        row_class = _classify_row(has_invalid, has_incomplete)
        for iss in row_issues:
            if iss["issue_type"] != "EXACT_DUPLICATE_SOURCE":
                iss["record_classification"] = row_class
        issues.extend(row_issues)
        classifications.append(row_class)
        row_reasons.append("; ".join(reasons))
        exclude_flags.append(row_class != CLASS_VALID)

    return ValidationResult(
        dataset_name=dataset_name,
        classifications=classifications,
        issues=issues,
        row_reasons=row_reasons,
        exclude_from_cleaned=exclude_flags,
        duplicate_records=duplicate_records,
        missing_values=missing_values,
        referential_integrity_issues=0,
        duplicate_types=duplicate_types,
    )


def validate_branches(df: pd.DataFrame) -> ValidationResult:
    """Validate Branch Master records without modifying raw input."""
    dataset_name = "branches"
    pk_col = PRIMARY_KEYS[dataset_name]
    dup_status, conflict_cols = _analyze_primary_key_duplicates(df, pk_col)

    classifications: List[str] = []
    issues: List[Dict[str, Any]] = []
    row_reasons: List[str] = []
    exclude_flags: List[bool] = []
    duplicate_records = 0
    missing_values = 0
    duplicate_types: List[str] = []

    for pos in range(len(df)):
        row = df.iloc[pos]
        raw_id = row.get(pk_col)
        rec_id = standardize_id(raw_id) or f"ROW_{pos + 1}"
        has_invalid = False
        has_incomplete = False
        row_issues: List[Dict[str, Any]] = []
        reasons: List[str] = []

        for col in df.columns:
            if is_missing_value(row.get(col)):
                missing_values += 1

        if is_missing_value(raw_id):
            has_invalid = True
            reasons.append("Missing branch_id")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "MISSING_PRIMARY_KEY",
                    "Branch record is missing primary key 'branch_id'.",
                    SEV_CRITICAL,
                    "Assign/recover valid branch_id from core banking directory.",
                    CLASS_INVALID,
                )
            )

        d_type = dup_status[pos]
        duplicate_types.append(d_type)
        if d_type == "EXACT_DUPLICATE_DROP":
            duplicate_records += 1
            has_invalid = True
            reasons.append("Exact duplicate branch record")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE",
                    f"Exact duplicate record for branch_id '{rec_id}' (first copy retained).",
                    SEV_MEDIUM,
                    "Exclude duplicate copy from cleaned_branches.csv.",
                    CLASS_INVALID,
                )
            )
        elif d_type == "EXACT_DUPLICATE_KEEP":
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE_SOURCE",
                    f"Branch_id '{rec_id}' had exact duplicate rows; first occurrence retained.",
                    SEV_INFO,
                    "No action required on retained record; review branch feed.",
                    CLASS_VALID,
                )
            )
        elif d_type == "CONFLICTING_DUPLICATE_ID":
            duplicate_records += 1
            has_invalid = True
            diff_str = ", ".join(conflict_cols.get(pos, []))
            reasons.append(f"Conflicting duplicate branch_id (diff: {diff_str})")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "CONFLICTING_DUPLICATE_ID",
                    f"Duplicate branch_id '{rec_id}' has conflicting values in: {diff_str}.",
                    SEV_HIGH,
                    "Reconcile conflicting branch details before loading.",
                    CLASS_INVALID,
                )
            )

        for col in ("branch_name", "city", "state", "branch_manager"):
            if col not in df.columns or is_missing_value(row.get(col)):
                has_incomplete = True
                reasons.append(f"Missing {col}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        col,
                        "MISSING_VALUE",
                        f"Branch field '{col}' is missing or blank.",
                        SEV_MEDIUM,
                        f"Populate missing '{col}' from Branch Master directory.",
                        CLASS_INCOMPLETE,
                    )
                )

        row_class = _classify_row(has_invalid, has_incomplete)
        for iss in row_issues:
            if iss["issue_type"] != "EXACT_DUPLICATE_SOURCE":
                iss["record_classification"] = row_class
        issues.extend(row_issues)
        classifications.append(row_class)
        row_reasons.append("; ".join(reasons))
        exclude_flags.append(row_class != CLASS_VALID)

    return ValidationResult(
        dataset_name=dataset_name,
        classifications=classifications,
        issues=issues,
        row_reasons=row_reasons,
        exclude_from_cleaned=exclude_flags,
        duplicate_records=duplicate_records,
        missing_values=missing_values,
        referential_integrity_issues=0,
        duplicate_types=duplicate_types,
    )


def validate_accounts(
    df: pd.DataFrame,
    valid_customer_ids: Set[str],
    valid_branch_names: Set[str],
    valid_branch_ids: Optional[Set[str]] = None,
) -> ValidationResult:
    """Validate Account Master records including customer and branch references."""
    dataset_name = "accounts"
    pk_col = PRIMARY_KEYS[dataset_name]
    dup_status, conflict_cols = _analyze_primary_key_duplicates(df, pk_col)
    branch_id_set = valid_branch_ids or set()

    classifications: List[str] = []
    issues: List[Dict[str, Any]] = []
    row_reasons: List[str] = []
    exclude_flags: List[bool] = []
    duplicate_records = 0
    missing_values = 0
    ref_issues_count = 0
    duplicate_types: List[str] = []

    for pos in range(len(df)):
        row = df.iloc[pos]
        raw_id = row.get(pk_col)
        rec_id = standardize_id(raw_id) or f"ROW_{pos + 1}"
        has_invalid = False
        has_incomplete = False
        row_issues: List[Dict[str, Any]] = []
        reasons: List[str] = []

        for col in df.columns:
            if is_missing_value(row.get(col)):
                missing_values += 1

        # Primary key
        if is_missing_value(raw_id):
            has_invalid = True
            reasons.append("Missing account_id")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "MISSING_PRIMARY_KEY",
                    "Account record is missing primary key 'account_id'.",
                    SEV_CRITICAL,
                    "Recover valid account_id or reject record.",
                    CLASS_INVALID,
                )
            )

        d_type = dup_status[pos]
        duplicate_types.append(d_type)
        if d_type == "EXACT_DUPLICATE_DROP":
            duplicate_records += 1
            has_invalid = True
            reasons.append("Exact duplicate account record")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE",
                    f"Exact duplicate record for account_id '{rec_id}' (first copy retained).",
                    SEV_MEDIUM,
                    "Exclude duplicate copy from cleaned_accounts.csv.",
                    CLASS_INVALID,
                )
            )
        elif d_type == "EXACT_DUPLICATE_KEEP":
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE_SOURCE",
                    f"Account_id '{rec_id}' had exact duplicate rows; first occurrence retained.",
                    SEV_INFO,
                    "No action required on retained record; review upstream extract.",
                    CLASS_VALID,
                )
            )
        elif d_type == "CONFLICTING_DUPLICATE_ID":
            duplicate_records += 1
            has_invalid = True
            diff_str = ", ".join(conflict_cols.get(pos, []))
            reasons.append(f"Conflicting duplicate account_id (diff: {diff_str})")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "CONFLICTING_DUPLICATE_ID",
                    f"Duplicate account_id '{rec_id}' has conflicting values in: {diff_str}.",
                    SEV_HIGH,
                    "Hold for manual reconciliation before MySQL load.",
                    CLASS_INVALID,
                )
            )

        # Customer FK validation
        raw_cust_id = row.get("customer_id") if "customer_id" in df.columns else None
        norm_cust_id = standardize_id(raw_cust_id)
        if is_missing_value(raw_cust_id):
            has_incomplete = True
            ref_issues_count += 1
            reasons.append("Missing customer_id reference")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "customer_id",
                    "MISSING_VALUE",
                    "Account record is missing customer_id reference.",
                    SEV_HIGH,
                    "Link account to a valid Customer Master record.",
                    CLASS_INCOMPLETE,
                )
            )
        elif valid_customer_ids and norm_cust_id not in valid_customer_ids:
            has_invalid = True
            ref_issues_count += 1
            reasons.append(f"Missing customer reference: {norm_cust_id}")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "customer_id",
                    "MISSING_CUSTOMER_REFERENCE",
                    f"Account references customer_id '{norm_cust_id}', which does not exist in Customers.",
                    SEV_HIGH,
                    "Verify customer_id in Customers table; quarantine orphan account (do not silently delete).",
                    CLASS_INVALID,
                )
            )

        # Account type validation
        raw_type = row.get("account_type") if "account_type" in df.columns else None
        if is_missing_value(raw_type):
            has_incomplete = True
            reasons.append("Missing account_type")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "account_type",
                    "MISSING_VALUE",
                    "Account type is missing.",
                    SEV_MEDIUM,
                    "Specify valid account_type (Savings or Current).",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            norm_type = ACCOUNT_TYPE_MAP.get(clean_text(raw_type).lower())
            if norm_type not in VALID_ACCOUNT_TYPES:
                has_invalid = True
                reasons.append(f"Invalid account_type: {raw_type}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "account_type",
                        "INVALID_ACCOUNT_TYPE",
                        f"Invalid account_type '{raw_type}'. Allowed values: Savings, Current.",
                        SEV_HIGH,
                        "Map or correct account_type to Savings or Current.",
                        CLASS_INVALID,
                    )
                )

        # Branch reference validation (branch_name primary per PDF; branch_id if present)
        if "branch_name" in df.columns:
            raw_branch = row.get("branch_name")
            if is_missing_value(raw_branch):
                has_incomplete = True
                ref_issues_count += 1
                reasons.append("Missing branch_name")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "branch_name",
                        "MISSING_VALUE",
                        "Account branch_name is missing.",
                        SEV_MEDIUM,
                        "Populate valid branch_name from Branch Master.",
                        CLASS_INCOMPLETE,
                    )
                )
            elif valid_branch_names and extract_branch_key(raw_branch) not in valid_branch_names:
                has_invalid = True
                ref_issues_count += 1
                reasons.append(f"Inconsistent branch_name reference: {raw_branch}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "branch_name",
                        "MISSING_BRANCH_REFERENCE",
                        f"Branch name '{raw_branch}' does not match any record in Branch Master.",
                        SEV_HIGH,
                        "Standardize branch spelling or add missing branch to Branch Master.",
                        CLASS_INVALID,
                    )
                )

        if "branch_id" in df.columns:
            raw_br_id = row.get("branch_id")
            norm_br_id = standardize_id(raw_br_id)
            if not is_missing_value(raw_br_id) and branch_id_set and norm_br_id not in branch_id_set:
                has_invalid = True
                ref_issues_count += 1
                reasons.append(f"Inconsistent branch_id reference: {norm_br_id}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "branch_id",
                        "MISSING_BRANCH_REFERENCE",
                        f"Branch ID '{norm_br_id}' does not match any record in Branch Master.",
                        SEV_HIGH,
                        "Reconcile branch_id against Branch Master.",
                        CLASS_INVALID,
                    )
                )

        # Account open date
        raw_open_date = row.get("account_open_date") if "account_open_date" in df.columns else None
        if is_missing_value(raw_open_date):
            has_incomplete = True
            reasons.append("Missing account_open_date")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "account_open_date",
                    "MISSING_VALUE",
                    "Account opening date is missing.",
                    SEV_MEDIUM,
                    "Populate account_open_date from core banking system.",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            _, date_ok = parse_date_flexible(raw_open_date)
            if not date_ok:
                has_invalid = True
                reasons.append(f"Invalid account_open_date: {raw_open_date}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "account_open_date",
                        "INVALID_DATE_FORMAT",
                        f"Unparseable account_open_date '{raw_open_date}'.",
                        SEV_HIGH,
                        "Standardize account_open_date to YYYY-MM-DD.",
                        CLASS_INVALID,
                    )
                )

        # Account status
        raw_status = row.get("account_status") if "account_status" in df.columns else None
        if is_missing_value(raw_status):
            has_incomplete = True
            reasons.append("Missing account_status")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "account_status",
                    "MISSING_VALUE",
                    "Account status is missing.",
                    SEV_MEDIUM,
                    "Specify valid account_status (Active, Inactive, Blocked).",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            norm_status = ACCOUNT_STATUS_MAP.get(clean_text(raw_status).lower())
            if norm_status not in VALID_ACCOUNT_STATUSES:
                has_invalid = True
                reasons.append(f"Invalid account_status: {raw_status}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "account_status",
                        "INVALID_ACCOUNT_STATUS",
                        f"Invalid account_status '{raw_status}'. Allowed: Active, Inactive, Blocked.",
                        SEV_HIGH,
                        "Correct account_status to a valid domain value.",
                        CLASS_INVALID,
                    )
                )

        # Available balance
        raw_bal = row.get("available_balance") if "available_balance" in df.columns else None
        if is_missing_value(raw_bal):
            has_incomplete = True
            reasons.append("Missing available_balance")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "available_balance",
                    "MISSING_VALUE",
                    "Available account balance is missing.",
                    SEV_MEDIUM,
                    "Retrieve closing balance from core banking ledger.",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            bal_val, bal_ok = parse_numeric(raw_bal)
            if not bal_ok or bal_val is None:
                has_invalid = True
                reasons.append(f"Invalid available_balance: {raw_bal}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "available_balance",
                        "INVALID_NUMERIC_VALUE",
                        f"Non-numeric available_balance '{raw_bal}'.",
                        SEV_HIGH,
                        "Correct malformed balance value in Account Master.",
                        CLASS_INVALID,
                    )
                )
            elif bal_val < 0:
                norm_type = (
                    ACCOUNT_TYPE_MAP.get(clean_text(raw_type).lower())
                    if not is_missing_value(raw_type)
                    else None
                )
                if norm_type == "Current":
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "available_balance",
                            "NEGATIVE_BALANCE_OVERDRAFT_REVIEW",
                            f"Current account has negative balance ({bal_val:.2f}); may reflect authorized overdraft.",
                            SEV_LOW,
                            "Verify overdraft facility limit; retained as valid.",
                            CLASS_VALID,
                        )
                    )
                else:
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "available_balance",
                            "NEGATIVE_BALANCE_REVIEW",
                            f"Non-current account has negative balance ({bal_val:.2f}); requires review.",
                            SEV_MEDIUM,
                            "Verify whether negative balance reflects fees/overdraft or source error.",
                            CLASS_VALID,
                        )
                    )

        row_class = _classify_row(has_invalid, has_incomplete)
        for iss in row_issues:
            if iss["issue_type"] not in (
                "EXACT_DUPLICATE_SOURCE",
                "NEGATIVE_BALANCE_OVERDRAFT_REVIEW",
                "NEGATIVE_BALANCE_REVIEW",
            ):
                iss["record_classification"] = row_class
        issues.extend(row_issues)
        classifications.append(row_class)
        row_reasons.append("; ".join(reasons))
        exclude_flags.append(row_class != CLASS_VALID)

    return ValidationResult(
        dataset_name=dataset_name,
        classifications=classifications,
        issues=issues,
        row_reasons=row_reasons,
        exclude_from_cleaned=exclude_flags,
        duplicate_records=duplicate_records,
        missing_values=missing_values,
        referential_integrity_issues=ref_issues_count,
        duplicate_types=duplicate_types,
    )


def validate_transactions(
    df: pd.DataFrame,
    valid_account_ids: Set[str],
    account_status_map: Optional[Dict[str, str]] = None,
) -> ValidationResult:
    """Validate Transaction Logs including duplicates, FKs, amounts, reversals, and status alerts."""
    dataset_name = "transactions"
    pk_col = PRIMARY_KEYS[dataset_name]
    dup_status, conflict_cols = _analyze_primary_key_duplicates(df, pk_col)
    status_lookup = account_status_map or {}
    high_threshold, iqr_fence = _compute_high_value_threshold(df)

    # Identify potentially legitimate repeated transactions (different transaction_id, identical event signature)
    event_sig_cols = [
        c
        for c in (
            "account_id",
            "transaction_date",
            "transaction_time",
            "transaction_amount",
            "transaction_type",
            "merchant_name",
        )
        if c in df.columns
    ]
    event_sig_counts: Dict[Tuple[str, ...], int] = {}
    row_event_sigs: List[Tuple[str, ...]] = []
    for pos in range(len(df)):
        sig = _normalize_row_signature(df.iloc[pos], event_sig_cols)
        row_event_sigs.append(sig)
        if any(sig):
            event_sig_counts[sig] = event_sig_counts.get(sig, 0) + 1

    classifications: List[str] = []
    issues: List[Dict[str, Any]] = []
    row_reasons: List[str] = []
    exclude_flags: List[bool] = []
    reversal_candidates: List[bool] = []
    duplicate_records = 0
    missing_values = 0
    ref_issues_count = 0
    duplicate_types: List[str] = []

    for pos in range(len(df)):
        row = df.iloc[pos]
        raw_id = row.get(pk_col)
        rec_id = standardize_id(raw_id) or f"ROW_{pos + 1}"
        has_invalid = False
        has_incomplete = False
        is_reversal = False
        row_issues: List[Dict[str, Any]] = []
        reasons: List[str] = []

        for col in df.columns:
            if is_missing_value(row.get(col)):
                missing_values += 1

        # Primary key validation
        if is_missing_value(raw_id):
            has_invalid = True
            reasons.append("Missing transaction_id")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "MISSING_PRIMARY_KEY",
                    "Transaction record is missing primary key 'transaction_id'.",
                    SEV_CRITICAL,
                    "Recover transaction_id from payment switch logs or quarantine.",
                    CLASS_INVALID,
                )
            )

        # Duplicate differentiation (Incident 01)
        d_type = dup_status[pos]
        if d_type == "EXACT_DUPLICATE_DROP":
            duplicate_records += 1
            has_invalid = True
            reasons.append("Exact duplicate transaction record")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE",
                    f"Exact duplicate record for transaction_id '{rec_id}' (first copy retained).",
                    SEV_MEDIUM,
                    "Exclude duplicate copy from cleaned_transactions.csv; keep first occurrence.",
                    CLASS_INVALID,
                )
            )
        elif d_type == "EXACT_DUPLICATE_KEEP":
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "EXACT_DUPLICATE_SOURCE",
                    f"Transaction_id '{rec_id}' appeared multiple times with identical attributes; first occurrence retained.",
                    SEV_INFO,
                    "No action required on retained record; fix upstream retry deduplication.",
                    CLASS_VALID,
                )
            )
        elif d_type == "CONFLICTING_DUPLICATE_ID":
            duplicate_records += 1
            has_invalid = True
            diff_str = ", ".join(conflict_cols.get(pos, []))
            reasons.append(f"Conflicting duplicate transaction_id (diff: {diff_str})")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "CONFLICTING_DUPLICATE_ID",
                    f"Duplicate transaction_id '{rec_id}' has conflicting values in: {diff_str}.",
                    SEV_CRITICAL,
                    "Quarantine all conflicting records for manual reconciliation before MySQL load.",
                    CLASS_INVALID,
                )
            )
        elif (
            len(event_sig_cols) >= 4
            and event_sig_counts.get(row_event_sigs[pos], 0) > 1
            and d_type == "UNIQUE"
        ):
            d_type = "POTENTIAL_LEGITIMATE_DUPLICATE"
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    pk_col,
                    "POTENTIAL_LEGITIMATE_DUPLICATE",
                    f"Distinct transaction_id '{rec_id}' shares identical account, date, time, amount, and merchant with another transaction.",
                    SEV_LOW,
                    "Retain record; flag for rapid-repeat / double-charge investigation.",
                    CLASS_VALID,
                )
            )
        duplicate_types.append(d_type)

        # Account reference validation (Incident 02)
        raw_acct = row.get("account_id") if "account_id" in df.columns else None
        norm_acct = standardize_id(raw_acct)
        if is_missing_value(raw_acct):
            has_incomplete = True
            ref_issues_count += 1
            reasons.append("Missing account_id reference")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "account_id",
                    "MISSING_VALUE",
                    "Transaction record is missing account_id reference.",
                    SEV_HIGH,
                    "Trace originating account_id from settlement logs; do not silently delete.",
                    CLASS_INCOMPLETE,
                )
            )
        elif valid_account_ids and norm_acct not in valid_account_ids:
            has_invalid = True
            ref_issues_count += 1
            reasons.append(f"Missing account reference: {norm_acct}")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "account_id",
                    "MISSING_ACCOUNT_REFERENCE",
                    f"Transaction references account_id '{norm_acct}', which does not exist in Accounts.",
                    SEV_HIGH,
                    "Quarantine for account reconciliation (preserved in raw & DQ report; excluded from FK-constrained load).",
                    CLASS_INVALID,
                )
            )
        elif norm_acct in status_lookup and status_lookup[norm_acct] in ("Inactive", "Blocked"):
            acct_st = status_lookup[norm_acct]
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "account_id",
                    "INACTIVE_OR_BLOCKED_ACCOUNT_TXN",
                    f"Transaction performed on {acct_st} account '{norm_acct}'.",
                    SEV_HIGH,
                    "Retain for Mission 04 Rule R06 suspicious activity investigation.",
                    CLASS_VALID,
                )
            )

        # Date validation
        raw_date = row.get("transaction_date") if "transaction_date" in df.columns else None
        if is_missing_value(raw_date):
            has_incomplete = True
            reasons.append("Missing transaction_date")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "transaction_date",
                    "MISSING_VALUE",
                    "Transaction date is missing.",
                    SEV_MEDIUM,
                    "Backfill transaction_date from core ledger timestamp.",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            _, date_ok = parse_date_flexible(raw_date)
            if not date_ok:
                has_invalid = True
                reasons.append(f"Invalid transaction_date: {raw_date}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_date",
                        "INVALID_DATE_FORMAT",
                        f"Unparseable transaction_date '{raw_date}'.",
                        SEV_HIGH,
                        "Standardize transaction_date to YYYY-MM-DD from source logs.",
                        CLASS_INVALID,
                    )
                )

        # Time validation
        raw_time = row.get("transaction_time") if "transaction_time" in df.columns else None
        if is_missing_value(raw_time):
            has_incomplete = True
            reasons.append("Missing transaction_time")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "transaction_time",
                    "MISSING_VALUE",
                    "Transaction time is missing.",
                    SEV_MEDIUM,
                    "Backfill transaction_time from core ledger timestamp.",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            _, time_ok = parse_time_flexible(raw_time)
            if not time_ok:
                has_invalid = True
                reasons.append(f"Invalid transaction_time: {raw_time}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_time",
                        "INVALID_TIME_FORMAT",
                        f"Unparseable transaction_time '{raw_time}'.",
                        SEV_HIGH,
                        "Standardize transaction_time to HH:MM:SS from source logs.",
                        CLASS_INVALID,
                    )
                )

        # Transaction type validation
        raw_type = row.get("transaction_type") if "transaction_type" in df.columns else None
        if is_missing_value(raw_type):
            has_incomplete = True
            reasons.append("Missing transaction_type")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "transaction_type",
                    "MISSING_VALUE",
                    "Transaction type is missing.",
                    SEV_MEDIUM,
                    "Assign valid transaction_type (Credit or Debit).",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            norm_type = TRANSACTION_TYPE_MAP.get(clean_text(raw_type).lower())
            if norm_type not in VALID_TRANSACTION_TYPES:
                has_invalid = True
                reasons.append(f"Invalid transaction_type: {raw_type}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_type",
                        "INVALID_TRANSACTION_TYPE",
                        f"Invalid transaction_type '{raw_type}'. Allowed values: Credit, Debit.",
                        SEV_HIGH,
                        "Map or correct transaction_type to Credit or Debit.",
                        CLASS_INVALID,
                    )
                )

        # Transaction amount validation (Incident 03: negative/zero/high-value/reversal)
        raw_amt = row.get("transaction_amount") if "transaction_amount" in df.columns else None
        if is_missing_value(raw_amt):
            has_incomplete = True
            reasons.append("Missing transaction_amount")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "transaction_amount",
                    "MISSING_VALUE",
                    "Transaction amount is missing.",
                    SEV_HIGH,
                    "Recover transaction_amount from settlement feed.",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            amt_val, amt_ok = parse_numeric(raw_amt)
            if not amt_ok or amt_val is None:
                has_invalid = True
                reasons.append(f"Invalid transaction_amount: {raw_amt}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_amount",
                        "INVALID_AMOUNT_FORMAT",
                        f"Non-numeric transaction_amount '{raw_amt}'.",
                        SEV_HIGH,
                        "Correct malformed transaction amount from payment gateway.",
                        CLASS_INVALID,
                    )
                )
            elif amt_val == 0:
                has_invalid = True
                reasons.append("Zero transaction_amount")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_amount",
                        "ZERO_TRANSACTION_AMOUNT",
                        "Transaction amount is 0.00; requires verification.",
                        SEV_MEDIUM,
                        "Confirm whether record is a non-monetary test/ping or corrupted amount.",
                        CLASS_INVALID,
                    )
                )
            elif amt_val < 0:
                if _is_reversal_candidate(row):
                    is_reversal = True
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "transaction_amount",
                            "POTENTIAL_REVERSAL_AMOUNT",
                            f"Negative amount ({amt_val:.2f}) accompanied by refund/reversal indicator.",
                            SEV_MEDIUM,
                            "Verify against original transaction; retained for reversal review (do not delete).",
                            CLASS_VALID,
                        )
                    )
                else:
                    has_invalid = True
                    reasons.append(f"Ambiguous negative transaction_amount: {amt_val:.2f}")
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "transaction_amount",
                            "AMBIGUOUS_NEGATIVE_AMOUNT",
                            f"Negative transaction amount ({amt_val:.2f}) without explicit refund/reversal indicator.",
                            SEV_HIGH,
                            "Hold for investigation to distinguish reversal/refund from data-entry error.",
                            CLASS_INVALID,
                        )
                    )
            else:
                if amt_val > high_threshold:
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "transaction_amount",
                            "HIGH_VALUE_TRANSACTION",
                            f"Transaction amount ({amt_val:.2f}) exceeds high-value threshold ({high_threshold:.2f}).",
                            SEV_MEDIUM,
                            "Retain record; flag for Mission 04 Rule R01 high-value alert review.",
                            CLASS_VALID,
                        )
                    )
                elif iqr_fence is not None and amt_val > iqr_fence:
                    row_issues.append(
                        make_issue(
                            dataset_name,
                            rec_id,
                            "transaction_amount",
                            "STATISTICAL_OUTLIER_AMOUNT",
                            f"Transaction amount ({amt_val:.2f}) exceeds IQR outlier fence ({iqr_fence:.2f}).",
                            SEV_LOW,
                            "Retain record; review under account historical anomaly detection.",
                            CLASS_VALID,
                        )
                    )

        # Transaction mode validation
        raw_mode = row.get("transaction_mode") if "transaction_mode" in df.columns else None
        if is_missing_value(raw_mode):
            has_incomplete = True
            reasons.append("Missing transaction_mode")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "transaction_mode",
                    "MISSING_VALUE",
                    "Transaction mode is missing.",
                    SEV_MEDIUM,
                    "Populate transaction_mode (UPI, ATM, NEFT, IMPS, Card).",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            norm_mode = TRANSACTION_MODE_MAP.get(clean_text(raw_mode).lower())
            if norm_mode not in VALID_TRANSACTION_MODES:
                has_invalid = True
                reasons.append(f"Invalid transaction_mode: {raw_mode}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_mode",
                        "INVALID_TRANSACTION_MODE",
                        f"Invalid transaction_mode '{raw_mode}'. Allowed: UPI, ATM, NEFT, IMPS, Card.",
                        SEV_HIGH,
                        "Map or correct transaction_mode to an allowed channel.",
                        CLASS_INVALID,
                    )
                )

        # Transaction status validation
        raw_status = row.get("transaction_status") if "transaction_status" in df.columns else None
        if is_missing_value(raw_status):
            has_incomplete = True
            reasons.append("Missing transaction_status")
            row_issues.append(
                make_issue(
                    dataset_name,
                    rec_id,
                    "transaction_status",
                    "MISSING_VALUE",
                    "Transaction status is missing.",
                    SEV_MEDIUM,
                    "Populate transaction_status (Success, Failed, Pending).",
                    CLASS_INCOMPLETE,
                )
            )
        else:
            norm_status = TRANSACTION_STATUS_MAP.get(clean_text(raw_status).lower())
            if norm_status not in VALID_TRANSACTION_STATUSES:
                has_invalid = True
                reasons.append(f"Invalid transaction_status: {raw_status}")
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_status",
                        "INVALID_TRANSACTION_STATUS",
                        f"Invalid transaction_status '{raw_status}'. Allowed: Success, Failed, Pending.",
                        SEV_HIGH,
                        "Map or correct transaction_status to Success, Failed, or Pending.",
                        CLASS_INVALID,
                    )
                )
            elif norm_status in ("Failed", "Pending"):
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        "transaction_status",
                        "NON_SUCCESS_TRANSACTION",
                        f"Transaction status is '{norm_status}'; retained for investigation analytics.",
                        SEV_INFO,
                        "Retain record for Mission 03/04 failed/pending pattern analysis.",
                        CLASS_VALID,
                    )
                )

        # Optional descriptive fields: log missingness without rejecting core transaction
        for opt_col in ("merchant_name", "transaction_location"):
            if opt_col in df.columns and is_missing_value(row.get(opt_col)):
                row_issues.append(
                    make_issue(
                        dataset_name,
                        rec_id,
                        opt_col,
                        "MISSING_OPTIONAL_VALUE",
                        f"Optional transaction field '{opt_col}' is missing.",
                        SEV_LOW,
                        f"Enrich '{opt_col}' from payment gateway metadata if available.",
                        CLASS_VALID,
                    )
                )

        reversal_candidates.append(is_reversal)
        row_class = _classify_row(has_invalid, has_incomplete)
        # Keep informational/alert-only flags tagged with actual final classification
        for iss in row_issues:
            if iss["issue_type"] in (
                "EXACT_DUPLICATE_SOURCE",
                "POTENTIAL_LEGITIMATE_DUPLICATE",
                "INACTIVE_OR_BLOCKED_ACCOUNT_TXN",
                "POTENTIAL_REVERSAL_AMOUNT",
                "HIGH_VALUE_TRANSACTION",
                "STATISTICAL_OUTLIER_AMOUNT",
                "NON_SUCCESS_TRANSACTION",
                "MISSING_OPTIONAL_VALUE",
            ):
                iss["record_classification"] = row_class
            else:
                iss["record_classification"] = row_class

        issues.extend(row_issues)
        classifications.append(row_class)
        row_reasons.append("; ".join(reasons))
        exclude_flags.append(row_class != CLASS_VALID)

    return ValidationResult(
        dataset_name=dataset_name,
        classifications=classifications,
        issues=issues,
        row_reasons=row_reasons,
        exclude_from_cleaned=exclude_flags,
        duplicate_records=duplicate_records,
        missing_values=missing_values,
        referential_integrity_issues=ref_issues_count,
        reversal_candidates=reversal_candidates,
        duplicate_types=duplicate_types,
    )
