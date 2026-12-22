"""Comprehensive pytest suite for the Banking Transaction Intelligence ETL pipeline.

Note: All test fixtures use ephemeral pytest `tmp_path` directories and NEVER write
synthetic data into `data/raw/`, `data/processed/`, or `data/reports/`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYTHON_DIR = PROJECT_ROOT / "python"
if str(PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(PYTHON_DIR))

from config import (
    CLASS_INCOMPLETE,
    CLASS_INVALID,
    CLASS_VALID,
    CLEANED_FILES,
    DQ_REPORT_COLUMNS,
    DQ_SUMMARY_COLUMNS,
    PROCESSING_SUMMARY_COLUMNS,
    REPORT_FILES,
)
from data_cleaning import clean_transactions
from data_validation import validate_accounts, validate_customers, validate_transactions
from etl_pipeline import main as etl_main
from etl_pipeline import run_pipeline
from utils import (
    compute_file_sha256,
    parse_date_flexible,
    parse_numeric,
    parse_time_flexible,
    read_csv_with_fallback,
)


def _write_csv(path: Path, rows: list[dict], encoding: str = "utf-8") -> Path:
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False, encoding=encoding)
    return path


def _build_minimal_valid_raw_dir(base: Path) -> Path:
    raw = base / "raw"
    raw.mkdir(parents=True, exist_ok=True)

    _write_csv(
        raw / "customers.csv",
        [
            {
                "customer_id": "CUST001",
                "customer_name": "arjun sharma",
                "email": "ARJUN.SHARMA@EXAMPLE.COM",
                "phone_number": "+91 98765-43210",
                "city": "mumbai",
                "state": "maharashtra",
                "registration_date": "15/01/2024",
            },
            {
                "customer_id": "CUST002",
                "customer_name": "priya nair",
                "email": "priya.nair@example.com",
                "phone_number": "9123456789",
                "city": "kochi",
                "state": "kerala",
                "registration_date": "2024-03-20",
            },
        ],
    )

    _write_csv(
        raw / "branches.csv",
        [
            {
                "branch_id": "BR001",
                "branch_name": "mumbai main",
                "city": "mumbai",
                "state": "maharashtra",
                "branch_manager": "rakesh verma",
            },
            {
                "branch_id": "BR002",
                "branch_name": "kochi central",
                "city": "kochi",
                "state": "kerala",
                "branch_manager": "meera menon",
            },
        ],
    )

    _write_csv(
        raw / "accounts.csv",
        [
            {
                "account_id": "ACC001",
                "customer_id": "CUST001",
                "account_type": "savings",
                "branch_name": "Mumbai Main",
                "account_open_date": "20/01/2024",
                "account_status": "active",
                "available_balance": "₹50,000.50",
            },
            {
                "account_id": "ACC002",
                "customer_id": "CUST002",
                "account_type": "Current",
                "branch_name": "Kochi Central",
                "account_open_date": "2024-04-01",
                "account_status": "Blocked",
                "available_balance": "12000.00",
            },
        ],
    )

    _write_csv(
        raw / "transactions.csv",
        [
            {
                "transaction_id": "TXN001",
                "account_id": "ACC001",
                "transaction_date": "22/12/2026",
                "transaction_time": "09:15 AM",
                "transaction_type": "debit",
                "transaction_amount": "1,500.00",
                "transaction_mode": "upi",
                "merchant_name": "Metro Mart",
                "transaction_location": "mumbai",
                "transaction_status": "successful",
            },
            {
                "transaction_id": "TXN002",
                "account_id": "ACC002",
                "transaction_date": "2026-12-22",
                "transaction_time": "14:30:45",
                "transaction_type": "Credit",
                "transaction_amount": "250000",
                "transaction_mode": "NEFT",
                "merchant_name": "Alpha Corp",
                "transaction_location": "kochi",
                "transaction_status": "Failed",
            },
        ],
    )
    return raw


# 1. CSV file loading
def test_csv_file_loading_and_encoding_fallback(tmp_path: Path) -> None:
    csv_path = tmp_path / "customers.csv"
    df_in = pd.DataFrame(
        [
            {
                "Cust ID": "CUST001",
                "Full Name": "José D'Silva",
                "Email ID": "jose@example.com",
                "Phone": "9876543210",
                "City": "Goa",
                "State": "Goa",
                "Reg Date": "2025-01-10",
            }
        ]
    )
    df_in.to_csv(csv_path, index=False, encoding="cp1252")

    loaded = read_csv_with_fallback(csv_path, "customers")
    assert len(loaded) == 1
    assert "customer_id" in loaded.columns
    assert "customer_name" in loaded.columns
    assert "email" in loaded.columns
    assert "registration_date" in loaded.columns
    assert loaded.loc[0, "customer_name"] == "José D'Silva"


# 2. Missing file handling
def test_missing_file_handling_raises_and_cli_exits_nonzero(tmp_path: Path) -> None:
    raw_dir = tmp_path / "empty_raw"
    raw_dir.mkdir()
    processed_dir = tmp_path / "processed"
    reports_dir = tmp_path / "reports"
    log_file = tmp_path / "etl.log"

    with pytest.raises(FileNotFoundError, match="customers.csv"):
        run_pipeline(raw_dir, processed_dir, reports_dir, log_file)

    exit_code = etl_main(
        [
            "--raw-dir",
            str(raw_dir),
            "--processed-dir",
            str(processed_dir),
            "--reports-dir",
            str(reports_dir),
            "--log-file",
            str(log_file),
        ]
    )
    assert exit_code == 1


# 3. Duplicate transaction identification
def test_duplicate_transaction_differentiation() -> None:
    txns = pd.DataFrame(
        [
            # Exact duplicate pair: first kept (VALID), second dropped (INVALID)
            {
                "transaction_id": "TXN100",
                "account_id": "ACC001",
                "transaction_date": "2026-12-20",
                "transaction_time": "10:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "500.00",
                "transaction_mode": "UPI",
                "merchant_name": "Cafe A",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
            {
                "transaction_id": "TXN100",
                "account_id": "ACC001",
                "transaction_date": "2026-12-20",
                "transaction_time": "10:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "500.00",
                "transaction_mode": "UPI",
                "merchant_name": "Cafe A",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
            # Conflicting duplicate ID: both flagged & excluded (INVALID)
            {
                "transaction_id": "TXN200",
                "account_id": "ACC001",
                "transaction_date": "2026-12-20",
                "transaction_time": "11:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "1000.00",
                "transaction_mode": "Card",
                "merchant_name": "Store B",
                "transaction_location": "Delhi",
                "transaction_status": "Success",
            },
            {
                "transaction_id": "TXN200",
                "account_id": "ACC001",
                "transaction_date": "2026-12-20",
                "transaction_time": "11:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "9000.00",
                "transaction_mode": "Card",
                "merchant_name": "Store B",
                "transaction_location": "Delhi",
                "transaction_status": "Success",
            },
            # Potentially legitimate repeated txns (different IDs, same details): both VALID + flagged
            {
                "transaction_id": "TXN301",
                "account_id": "ACC001",
                "transaction_date": "2026-12-20",
                "transaction_time": "12:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "250.00",
                "transaction_mode": "UPI",
                "merchant_name": "Metro Rail",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
            {
                "transaction_id": "TXN302",
                "account_id": "ACC001",
                "transaction_date": "2026-12-20",
                "transaction_time": "12:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "250.00",
                "transaction_mode": "UPI",
                "merchant_name": "Metro Rail",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
        ]
    )

    result = validate_transactions(txns, valid_account_ids={"ACC001"})
    assert result.classifications == [
        CLASS_VALID,
        CLASS_INVALID,
        CLASS_INVALID,
        CLASS_INVALID,
        CLASS_VALID,
        CLASS_VALID,
    ]
    issue_types = {iss["issue_type"] for iss in result.issues}
    assert "EXACT_DUPLICATE" in issue_types
    assert "CONFLICTING_DUPLICATE_ID" in issue_types
    assert "POTENTIAL_LEGITIMATE_DUPLICATE" in issue_types


# 4. Missing customer references
def test_missing_customer_and_branch_references() -> None:
    accounts = pd.DataFrame(
        [
            {
                "account_id": "ACC001",
                "customer_id": "CUST999",
                "account_type": "Savings",
                "branch_name": "Mumbai Main",
                "account_open_date": "2024-01-01",
                "account_status": "Active",
                "available_balance": "1000",
            },
            {
                "account_id": "ACC002",
                "customer_id": "CUST001",
                "account_type": "Savings",
                "branch_name": "Ghost Branch",
                "account_open_date": "2024-01-01",
                "account_status": "Active",
                "available_balance": "1000",
            },
        ]
    )
    res = validate_accounts(
        accounts,
        valid_customer_ids={"CUST001"},
        valid_branch_names={"mumbai main"},
    )
    assert res.classifications == [CLASS_INVALID, CLASS_INVALID]
    assert res.referential_integrity_issues == 2
    issue_types = [iss["issue_type"] for iss in res.issues]
    assert "MISSING_CUSTOMER_REFERENCE" in issue_types
    assert "MISSING_BRANCH_REFERENCE" in issue_types


# 5. Missing account references
def test_missing_account_references_and_inactive_alert() -> None:
    txns = pd.DataFrame(
        [
            {
                "transaction_id": "TXN1",
                "account_id": "ACC_MISSING",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:00:00",
                "transaction_type": "Debit",
                "transaction_amount": "500",
                "transaction_mode": "UPI",
                "merchant_name": "Shop",
                "transaction_location": "Pune",
                "transaction_status": "Success",
            },
            {
                "transaction_id": "TXN2",
                "account_id": "",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:05:00",
                "transaction_type": "Debit",
                "transaction_amount": "500",
                "transaction_mode": "UPI",
                "merchant_name": "Shop",
                "transaction_location": "Pune",
                "transaction_status": "Success",
            },
            {
                "transaction_id": "TXN3",
                "account_id": "ACC_BLOCKED",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:10:00",
                "transaction_type": "Debit",
                "transaction_amount": "500",
                "transaction_mode": "Card",
                "merchant_name": "ATM Point",
                "transaction_location": "Delhi",
                "transaction_status": "Success",
            },
        ]
    )
    res = validate_transactions(
        txns,
        valid_account_ids={"ACC_BLOCKED"},
        account_status_map={"ACC_BLOCKED": "Blocked"},
    )
    assert res.classifications == [CLASS_INVALID, CLASS_INCOMPLETE, CLASS_VALID]
    issue_types = {iss["issue_type"] for iss in res.issues}
    assert "MISSING_ACCOUNT_REFERENCE" in issue_types
    assert "INACTIVE_OR_BLOCKED_ACCOUNT_TXN" in issue_types


# 6. Negative transaction amounts
def test_negative_zero_and_high_value_transaction_amounts() -> None:
    txns = pd.DataFrame(
        [
            # Negative with refund keyword -> VALID (potential reversal)
            {
                "transaction_id": "TXN_REV",
                "account_id": "ACC001",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:00:00",
                "transaction_type": "Credit",
                "transaction_amount": "-450.00",
                "transaction_mode": "Card",
                "merchant_name": "Amazon Refund",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
            # Negative without reversal context -> INVALID (ambiguous review)
            {
                "transaction_id": "TXN_NEG",
                "account_id": "ACC001",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:05:00",
                "transaction_type": "Debit",
                "transaction_amount": "-450.00",
                "transaction_mode": "UPI",
                "merchant_name": "Local Mart",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
            # Zero amount -> INVALID
            {
                "transaction_id": "TXN_ZERO",
                "account_id": "ACC001",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:10:00",
                "transaction_type": "Debit",
                "transaction_amount": "0",
                "transaction_mode": "UPI",
                "merchant_name": "Test Merchant",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
            # High value -> VALID + flagged alert
            {
                "transaction_id": "TXN_HV",
                "account_id": "ACC001",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:15:00",
                "transaction_type": "Debit",
                "transaction_amount": "500000",
                "transaction_mode": "NEFT",
                "merchant_name": "Builder Co",
                "transaction_location": "Mumbai",
                "transaction_status": "Success",
            },
        ]
    )
    res = validate_transactions(txns, valid_account_ids={"ACC001"})
    assert res.classifications == [CLASS_VALID, CLASS_INVALID, CLASS_INVALID, CLASS_VALID]
    assert res.reversal_candidates == [True, False, False, False]
    issue_types = {iss["issue_type"] for iss in res.issues}
    assert "POTENTIAL_REVERSAL_AMOUNT" in issue_types
    assert "AMBIGUOUS_NEGATIVE_AMOUNT" in issue_types
    assert "ZERO_TRANSACTION_AMOUNT" in issue_types
    assert "HIGH_VALUE_TRANSACTION" in issue_types


# 7. Invalid transaction types / modes / statuses
def test_invalid_transaction_type_mode_status() -> None:
    txns = pd.DataFrame(
        [
            {
                "transaction_id": "TXN_BAD",
                "account_id": "ACC001",
                "transaction_date": "2026-12-21",
                "transaction_time": "10:00:00",
                "transaction_type": "TRANSFER",
                "transaction_amount": "100",
                "transaction_mode": "CRYPTO",
                "merchant_name": "X",
                "transaction_location": "Mumbai",
                "transaction_status": "MAYBE",
            }
        ]
    )
    res = validate_transactions(txns, valid_account_ids={"ACC001"})
    assert res.classifications == [CLASS_INVALID]
    issue_types = {iss["issue_type"] for iss in res.issues}
    assert "INVALID_TRANSACTION_TYPE" in issue_types
    assert "INVALID_TRANSACTION_MODE" in issue_types
    assert "INVALID_TRANSACTION_STATUS" in issue_types


# 8. Date, time, and numeric standardization
def test_date_time_and_numeric_standardization() -> None:
    assert parse_date_flexible("2026-12-22") == ("2026-12-22", True)
    assert parse_date_flexible("22/12/2026") == ("2026-12-22", True)
    assert parse_date_flexible("22-Dec-2026") == ("2026-12-22", True)
    assert parse_date_flexible("not-a-date")[1] is False

    assert parse_time_flexible("09:15 AM") == ("09:15:00", True)
    assert parse_time_flexible("02:30:45 pm") == ("14:30:45", True)
    assert parse_time_flexible("18:45") == ("18:45:00", True)
    assert parse_time_flexible("25:99")[1] is False

    assert parse_numeric("₹1,23,456.78") == (123456.78, True)
    assert parse_numeric("(500.50)") == (-500.50, True)
    assert parse_numeric("abc")[1] is False

    raw = pd.DataFrame(
        [
            {
                "transaction_id": " txn01 ",
                "account_id": " acc01 ",
                "transaction_date": "22/12/2026",
                "transaction_time": "2:05 PM",
                "transaction_type": "cr",
                "transaction_amount": "Rs. 2,500.5",
                "transaction_mode": "imps",
                "merchant_name": "  Acme  Store ",
                "transaction_location": "new delhi",
                "transaction_status": "completed",
            }
        ]
    )
    cleaned = clean_transactions(raw)
    assert cleaned.loc[0, "transaction_id"] == "TXN01"
    assert cleaned.loc[0, "account_id"] == "ACC01"
    assert cleaned.loc[0, "transaction_date"] == "2026-12-22"
    assert cleaned.loc[0, "transaction_time"] == "14:05:00"
    assert cleaned.loc[0, "transaction_type"] == "Credit"
    assert cleaned.loc[0, "transaction_amount"] == 2500.50
    assert cleaned.loc[0, "transaction_mode"] == "IMPS"
    assert cleaned.loc[0, "merchant_name"] == "Acme Store"
    assert cleaned.loc[0, "transaction_location"] == "New Delhi"
    assert cleaned.loc[0, "transaction_status"] == "Success"


# 9. Record classification precedence
def test_customer_classification_valid_incomplete_invalid() -> None:
    customers = pd.DataFrame(
        [
            {
                "customer_id": "CUST001",
                "customer_name": "A",
                "email": "a@example.com",
                "phone_number": "9876543210",
                "city": "Mumbai",
                "state": "MH",
                "registration_date": "2025-01-01",
            },
            {
                "customer_id": "CUST002",
                "customer_name": "",
                "email": "b@example.com",
                "phone_number": "9876543211",
                "city": "Pune",
                "state": "MH",
                "registration_date": "2025-01-02",
            },
            {
                "customer_id": "CUST003",
                "customer_name": "",
                "email": "bad-email",
                "phone_number": "12",
                "city": "Pune",
                "state": "MH",
                "registration_date": "invalid",
            },
        ]
    )
    res = validate_customers(customers)
    assert res.classifications == [CLASS_VALID, CLASS_INCOMPLETE, CLASS_INVALID]


# 10 & 11. Cleaned CSV generation & data-quality report generation
def test_end_to_end_outputs_and_report_schemas(tmp_path: Path) -> None:
    raw_dir = _build_minimal_valid_raw_dir(tmp_path)
    processed_dir = tmp_path / "processed"
    reports_dir = tmp_path / "reports"
    log_file = tmp_path / "logs" / "etl_pipeline.log"

    hashes_before = {p.name: compute_file_sha256(p) for p in raw_dir.glob("*.csv")}

    result = run_pipeline(raw_dir, processed_dir, reports_dir, log_file)
    assert result["status"] == "SUCCESS"
    assert log_file.exists()

    # Check raw immutability
    hashes_after = {p.name: compute_file_sha256(p) for p in raw_dir.glob("*.csv")}
    assert hashes_before == hashes_after

    # Check all 4 cleaned CSV files exist with unique PKs
    for name, fname in CLEANED_FILES.items():
        path = processed_dir / fname
        assert path.exists(), f"Missing {fname}"
        df = pd.read_csv(path)
        assert len(df) == 2

    cleaned_txns = pd.read_csv(processed_dir / "cleaned_transactions.csv")
    assert cleaned_txns["transaction_id"].is_unique
    assert cleaned_txns.loc[0, "transaction_date"] == "2026-12-22"
    assert cleaned_txns.loc[0, "transaction_time"] == "09:15:00"
    assert cleaned_txns.loc[0, "transaction_type"] == "Debit"
    assert cleaned_txns.loc[0, "transaction_mode"] == "UPI"
    assert cleaned_txns.loc[0, "transaction_status"] == "Success"

    # Check all 3 report CSV files exist with exact required schemas
    dq_report = pd.read_csv(reports_dir / REPORT_FILES["data_quality_report"])
    dq_summary = pd.read_csv(reports_dir / REPORT_FILES["data_quality_summary"])
    proc_summary = pd.read_csv(reports_dir / REPORT_FILES["processing_summary"])

    assert list(dq_report.columns) == DQ_REPORT_COLUMNS
    assert list(dq_summary.columns) == DQ_SUMMARY_COLUMNS
    assert list(proc_summary.columns) == PROCESSING_SUMMARY_COLUMNS
    assert len(dq_summary) == 4
    # Blocked account & high-value txns should appear as alerts in DQ report
    assert "INACTIVE_OR_BLOCKED_ACCOUNT_TXN" in set(dq_report["issue_type"])
    assert "HIGH_VALUE_TRANSACTION" in set(dq_report["issue_type"])


# 12. Pipeline rerun behaviour (idempotency)
def test_pipeline_rerun_is_idempotent(tmp_path: Path) -> None:
    raw_dir = _build_minimal_valid_raw_dir(tmp_path)
    processed_dir = tmp_path / "processed"
    reports_dir = tmp_path / "reports"
    log_file = tmp_path / "logs" / "etl_pipeline.log"

    run_pipeline(raw_dir, processed_dir, reports_dir, log_file)
    first_txns = pd.read_csv(processed_dir / "cleaned_transactions.csv")
    first_report = pd.read_csv(reports_dir / "data_quality_report.csv")
    first_summary = pd.read_csv(reports_dir / "data_quality_summary.csv")

    run_pipeline(raw_dir, processed_dir, reports_dir, log_file)
    second_txns = pd.read_csv(processed_dir / "cleaned_transactions.csv")
    second_report = pd.read_csv(reports_dir / "data_quality_report.csv")
    second_summary = pd.read_csv(reports_dir / "data_quality_summary.csv")

    pd.testing.assert_frame_equal(first_txns, second_txns)
    pd.testing.assert_frame_equal(first_report, second_report)
    pd.testing.assert_frame_equal(first_summary, second_summary)
