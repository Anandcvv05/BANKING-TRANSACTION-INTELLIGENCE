"""Central configuration for the Banking Transaction Intelligence ETL pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Set, Tuple

# Base repository paths
BASE_DIR: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = BASE_DIR / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
REPORTS_DATA_DIR: Path = DATA_DIR / "reports"
LOGS_DIR: Path = BASE_DIR / "logs"
LOG_FILE: Path = LOGS_DIR / "etl_pipeline.log"

# Dataset filenames
RAW_FILES: Dict[str, str] = {
    "customers": "customers.csv",
    "accounts": "accounts.csv",
    "branches": "branches.csv",
    "transactions": "transactions.csv",
}

CLEANED_FILES: Dict[str, str] = {
    "customers": "cleaned_customers.csv",
    "accounts": "cleaned_accounts.csv",
    "branches": "cleaned_branches.csv",
    "transactions": "cleaned_transactions.csv",
}

REPORT_FILES: Dict[str, str] = {
    "data_quality_report": "data_quality_report.csv",
    "data_quality_summary": "data_quality_summary.csv",
    "processing_summary": "processing_summary.csv",
}

# Primary keys per dataset
PRIMARY_KEYS: Dict[str, str] = {
    "customers": "customer_id",
    "accounts": "account_id",
    "branches": "branch_id",
    "transactions": "transaction_id",
}

# Canonical column definitions aligned with Day 02 Hackathon Data Pack
CANONICAL_COLUMNS: Dict[str, List[str]] = {
    "customers": [
        "customer_id",
        "customer_name",
        "email",
        "phone_number",
        "city",
        "state",
        "registration_date",
    ],
    "accounts": [
        "account_id",
        "customer_id",
        "account_type",
        "branch_name",
        "account_open_date",
        "account_status",
        "available_balance",
    ],
    "branches": [
        "branch_id",
        "branch_name",
        "city",
        "state",
        "branch_manager",
    ],
    "transactions": [
        "transaction_id",
        "account_id",
        "transaction_date",
        "transaction_time",
        "transaction_type",
        "transaction_amount",
        "transaction_mode",
        "merchant_name",
        "transaction_location",
        "transaction_status",
    ],
}

# Required (mandatory non-null) columns per dataset
REQUIRED_COLUMNS: Dict[str, List[str]] = {
    "customers": [
        "customer_id",
        "customer_name",
        "email",
        "city",
        "state",
        "registration_date",
    ],
    "accounts": [
        "account_id",
        "customer_id",
        "account_type",
        "branch_name",
        "account_open_date",
        "account_status",
        "available_balance",
    ],
    "branches": [
        "branch_id",
        "branch_name",
        "city",
        "state",
        "branch_manager",
    ],
    "transactions": [
        "transaction_id",
        "account_id",
        "transaction_date",
        "transaction_time",
        "transaction_type",
        "transaction_amount",
        "transaction_mode",
        "transaction_status",
    ],
}

# Common alternate column names normalized during ingestion
COLUMN_ALIASES: Dict[str, Dict[str, str]] = {
    "customers": {
        "cust_id": "customer_id",
        "name": "customer_name",
        "full_name": "customer_name",
        "customer_email": "email",
        "email_id": "email",
        "phone": "phone_number",
        "mobile": "phone_number",
        "contact_number": "phone_number",
        "reg_date": "registration_date",
        "registered_date": "registration_date",
    },
    "accounts": {
        "acct_id": "account_id",
        "acc_id": "account_id",
        "cust_id": "customer_id",
        "type": "account_type",
        "branch": "branch_name",
        "opening_date": "account_open_date",
        "open_date": "account_open_date",
        "status": "account_status",
        "balance": "available_balance",
    },
    "branches": {
        "br_id": "branch_id",
        "branch": "branch_name",
        "name": "branch_name",
        "branch_city": "city",
        "branch_state": "state",
        "manager": "branch_manager",
        "manager_name": "branch_manager",
    },
    "transactions": {
        "txn_id": "transaction_id",
        "trans_id": "transaction_id",
        "acct_id": "account_id",
        "acc_id": "account_id",
        "txn_date": "transaction_date",
        "date": "transaction_date",
        "txn_time": "transaction_time",
        "time": "transaction_time",
        "txn_type": "transaction_type",
        "type": "transaction_type",
        "amount": "transaction_amount",
        "txn_amount": "transaction_amount",
        "mode": "transaction_mode",
        "payment_mode": "transaction_mode",
        "txn_mode": "transaction_mode",
        "merchant": "merchant_name",
        "location": "transaction_location",
        "txn_location": "transaction_location",
        "status": "transaction_status",
        "txn_status": "transaction_status",
    },
}

# Domain value normalization maps
ACCOUNT_TYPE_MAP: Dict[str, str] = {
    "savings": "Savings",
    "saving": "Savings",
    "savings account": "Savings",
    "sb": "Savings",
    "current": "Current",
    "current account": "Current",
    "ca": "Current",
}
VALID_ACCOUNT_TYPES: Set[str] = {"Savings", "Current"}

ACCOUNT_STATUS_MAP: Dict[str, str] = {
    "active": "Active",
    "open": "Active",
    "inactive": "Inactive",
    "dormant": "Inactive",
    "closed": "Inactive",
    "blocked": "Blocked",
    "frozen": "Blocked",
    "suspended": "Blocked",
}
VALID_ACCOUNT_STATUSES: Set[str] = {"Active", "Inactive", "Blocked"}

TRANSACTION_TYPE_MAP: Dict[str, str] = {
    "credit": "Credit",
    "cr": "Credit",
    "deposit": "Credit",
    "debit": "Debit",
    "dr": "Debit",
    "withdrawal": "Debit",
}
VALID_TRANSACTION_TYPES: Set[str] = {"Credit", "Debit"}

TRANSACTION_MODE_MAP: Dict[str, str] = {
    "upi": "UPI",
    "atm": "ATM",
    "neft": "NEFT",
    "imps": "IMPS",
    "card": "Card",
    "debit card": "Card",
    "credit card": "Card",
    "pos": "Card",
}
VALID_TRANSACTION_MODES: Set[str] = {"UPI", "ATM", "NEFT", "IMPS", "Card"}

TRANSACTION_STATUS_MAP: Dict[str, str] = {
    "success": "Success",
    "successful": "Success",
    "completed": "Success",
    "ok": "Success",
    "failed": "Failed",
    "fail": "Failed",
    "failure": "Failed",
    "declined": "Failed",
    "rejected": "Failed",
    "pending": "Pending",
    "in progress": "Pending",
    "processing": "Pending",
}
VALID_TRANSACTION_STATUSES: Set[str] = {"Success", "Failed", "Pending"}

# Validation & anomaly thresholds
HIGH_VALUE_THRESHOLD: float = 100_000.0
IQR_OUTLIER_MULTIPLIER: float = 3.0
MIN_ROWS_FOR_IQR: int = 20

REVERSAL_KEYWORDS: Tuple[str, ...] = (
    "refund",
    "reversal",
    "reversed",
    "chargeback",
    "cashback",
    "return",
    "rev-",
)

MISSING_SENTINELS: Set[str] = {
    "",
    "null",
    "none",
    "nan",
    "n/a",
    "na",
    "nil",
    "-",
    "--",
    "?",
    "unknown",
}

# CSV encoding fallback order
CSV_ENCODINGS: Tuple[str, ...] = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

# Record classification labels
CLASS_VALID = "VALID"
CLASS_INVALID = "INVALID"
CLASS_INCOMPLETE = "INCOMPLETE"

# Issue severity levels
SEV_CRITICAL = "CRITICAL"
SEV_HIGH = "HIGH"
SEV_MEDIUM = "MEDIUM"
SEV_LOW = "LOW"
SEV_INFO = "INFO"

# Report output columns (strict contract)
DQ_REPORT_COLUMNS: List[str] = [
    "dataset_name",
    "record_id",
    "column_name",
    "issue_type",
    "issue_description",
    "severity",
    "recommended_action",
    "record_classification",
]

DQ_SUMMARY_COLUMNS: List[str] = [
    "dataset_name",
    "total_records",
    "valid_records",
    "invalid_records",
    "incomplete_records",
    "duplicate_records",
    "missing_values",
    "referential_integrity_issues",
]

PROCESSING_SUMMARY_COLUMNS: List[str] = [
    "processing_stage",
    "dataset_name",
    "input_records",
    "output_records",
    "records_rejected",
    "processing_status",
    "execution_timestamp",
]

# Output formats for MySQL compatibility
DATE_OUTPUT_FORMAT = "%Y-%m-%d"
TIME_OUTPUT_FORMAT = "%H:%M:%S"
