"""Centralized configuration for Member 3 Suspicious Activity Detection Engine.

All detection thresholds, observation windows, risk-scoring weights, risk bands,
city coordinates (for Haversine distance verification), and file/DB settings live here.
Database credentials are loaded strictly from environment variables / local `.env`.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Tuple

from dotenv import load_dotenv

# -----------------------------------------------------------------------------
# Directory & File Paths
# -----------------------------------------------------------------------------
MODULE_DIR = Path(__file__).resolve().parent
BASE_DIR = MODULE_DIR.parent
OUTPUT_DIR = MODULE_DIR / "output"

# Load local .env if present (never commit .env to Git!)
ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)

# Cleaned dataset fallback locations (read-only; never modified by Member 3)
CLEANED_DATA_DIR_PRIMARY = BASE_DIR / "datasets" / "cleaned"
CLEANED_DATA_DIR_ALT = BASE_DIR / "data" / "processed"

CLEANED_FILES = {
    "transactions": "cleaned_transactions.csv",
    "accounts": "cleaned_accounts.csv",
    "customers": "cleaned_customers.csv",
    "branches": "cleaned_branches.csv",
}

# -----------------------------------------------------------------------------
# MySQL Read-Only Database Settings (Member 2 Schema: Banking_Transaction_System)
# -----------------------------------------------------------------------------
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "Banking_Transaction_System")
DB_READONLY_USER = os.getenv("DB_READONLY_USER", "bti_detector_ro")
DB_READONLY_PASSWORD = os.getenv("DB_READONLY_PASSWORD", "")
DB_DRIVER = os.getenv("DB_DRIVER", "auto")  # 'auto', 'mysqlconnector', or 'pymysql'
DB_VIEW_NAME = "vw_transaction_investigation"

# -----------------------------------------------------------------------------
# Required Schema Columns
# -----------------------------------------------------------------------------
REQUIRED_TRANSACTION_COLUMNS = [
    "transaction_id",
    "account_id",
    "transaction_date",
    "transaction_time",
    "transaction_type",
    "transaction_amount",
    "transaction_mode",
    "transaction_location",
    "transaction_status",
]

ALERT_COLUMNS = [
    "transaction_id",
    "account_id",
    "detection_rule",
    "rule_name",
    "reason_for_flagging",
    "rule_metric_value",
    "related_transaction_ids",
]

ALLOWED_TRANSACTION_TYPES = {"Credit", "Debit"}
ALLOWED_TRANSACTION_MODES = {"UPI", "ATM", "NEFT", "IMPS", "Card"}
ALLOWED_TRANSACTION_STATUSES = {"Success", "Failed", "Pending"}
ALLOWED_ACCOUNT_STATUSES = {"Active", "Inactive", "Blocked"}

# -----------------------------------------------------------------------------
# Detection Rule Thresholds (Configurable)
# -----------------------------------------------------------------------------
# Exclude negative refund/reversal credits (TXN001525-TXN001530) from velocity /
# travel rules as recommended in Member 2 handover documentation.
EXCLUDE_NEGATIVE_REFUNDS_IN_VELOCITY = True

# R01 – High-Value Transaction Detection
R01_HIGH_VALUE_THRESHOLD = float(os.getenv("R01_HIGH_VALUE_THRESHOLD", "100000.0"))
R01_INCLUDE_FAILED_PENDING = True

# R02 – Multiple Transactions Within 10 Minutes
R02_WINDOW_MINUTES = int(os.getenv("R02_WINDOW_MINUTES", "10"))
R02_MIN_TXN_COUNT = int(os.getenv("R02_MIN_TXN_COUNT", "2"))

# R03 – More Than 10 Transactions Per Day
R03_MAX_DAILY_TXNS = int(os.getenv("R03_MAX_DAILY_TXNS", "10"))

# R04 – Distant Locations Within a Short Time (Haversine formula)
R04_MAX_TIME_MINUTES = int(os.getenv("R04_MAX_TIME_MINUTES", "60"))
R04_MIN_DISTANCE_KM = float(os.getenv("R04_MIN_DISTANCE_KM", "100.0"))

# R05 – Repeated Failed Transactions Followed by Successful Transaction
R05_MIN_FAILED_COUNT = int(os.getenv("R05_MIN_FAILED_COUNT", "3"))
R05_WINDOW_MINUTES = int(os.getenv("R05_WINDOW_MINUTES", "60"))

# R06 – Transactions From Inactive or Blocked Accounts
R06_FLAGGED_ACCOUNT_STATUSES = ("Inactive", "Blocked")

# R07 – Unusually High Debit Activity Compared With Historical Behaviour
R07_STD_MULTIPLIER = float(os.getenv("R07_STD_MULTIPLIER", "3.0"))
R07_MIN_HISTORY_DAYS = int(os.getenv("R07_MIN_HISTORY_DAYS", "3"))
R07_INCLUDE_FAILED_PENDING = True
R07_ZERO_STD_RATIO_THRESHOLD = 2.0  # Used only when historical std == 0

# -----------------------------------------------------------------------------
# Risk Scoring Weights & Category Thresholds
# Note: Initial investigation priorities, NOT validated fraud probabilities.
# -----------------------------------------------------------------------------
RULE_METADATA: Dict[str, Dict[str, object]] = {
    "R01": {
        "name": "High-Value Transaction",
        "weight": 2,
        "description": f"Transaction amount exceeds ₹{R01_HIGH_VALUE_THRESHOLD:,.2f}",
    },
    "R02": {
        "name": "Multiple Transactions Within 10 Minutes",
        "weight": 2,
        "description": (
            f"Same account performs >= {R02_MIN_TXN_COUNT} transactions "
            f"within a rolling {R02_WINDOW_MINUTES}-minute window"
        ),
    },
    "R03": {
        "name": "High Daily Transaction Volume",
        "weight": 2,
        "description": f"Account performs more than {R03_MAX_DAILY_TXNS} transactions in one calendar day",
    },
    "R04": {
        "name": "Distant Locations Within Short Time",
        "weight": 3,
        "description": (
            f"Consecutive transactions > {R04_MIN_DISTANCE_KM:.0f} km apart (Haversine) "
            f"within {R04_MAX_TIME_MINUTES} minutes"
        ),
    },
    "R05": {
        "name": "Repeated Failures Followed by Success",
        "weight": 3,
        "description": (
            f"At least {R05_MIN_FAILED_COUNT} failed transactions followed by a successful "
            f"transaction within {R05_WINDOW_MINUTES} minutes"
        ),
    },
    "R06": {
        "name": "Inactive or Blocked Account Transaction",
        "weight": 5,
        "description": "Transaction attempted or completed on an Inactive or Blocked account",
    },
    "R07": {
        "name": "Unusually High Debit Activity",
        "weight": 3,
        "description": (
            f"Daily debit total exceeds historical mean + ({R07_STD_MULTIPLIER:g} × std) "
            f"using strictly prior history (min {R07_MIN_HISTORY_DAYS} debit days)"
        ),
    },
}

RULE_WEIGHTS: Dict[str, int] = {
    rule_id: int(meta["weight"]) for rule_id, meta in RULE_METADATA.items()
}

RISK_BANDS = {
    "low_min": 1,
    "low_max": 2,
    "medium_min": 3,
    "medium_max": 4,
    "high_min": 5,
}


def classify_risk_score(score: int) -> str:
    """Map an integer risk score to Low / Medium / High / No Risk."""
    if score <= 0:
        return "No Risk"
    if score <= RISK_BANDS["low_max"]:
        return "Low Risk"
    if score <= RISK_BANDS["medium_max"]:
        return "Medium Risk"
    return "High Risk"


# -----------------------------------------------------------------------------
# Documented Indian City Coordinates (Latitude, Longitude in decimal degrees)
# Source: Standard WGS84 approximate city-center coordinates for all 11 cities
# present in the Banking Transaction Intelligence dataset.
# -----------------------------------------------------------------------------
CITY_COORDINATES: Dict[str, Tuple[float, float]] = {
    "mumbai": (19.0760, 72.8777),
    "hyderabad": (17.3850, 78.4867),
    "bengaluru": (12.9716, 77.5946),
    "pune": (18.5204, 73.8567),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "new delhi": (28.6139, 77.2090),
    "jaipur": (26.9124, 75.7873),
    "kochi": (9.9312, 76.2673),
    "lucknow": (26.8467, 80.9462),
    "ahmedabad": (23.0225, 72.5714),
}

CITY_ALIASES: Dict[str, str] = {
    "bangalore": "bengaluru",
    "delhi": "new delhi",
    "bombay": "mumbai",
    "calcutta": "kolkata",
    "madras": "chennai",
    "cochin": "kochi",
}


def resolve_city_coordinates(location: object) -> Tuple[float, float] | None:
    """Resolve a city/location string to (lat, lon) or None if unmapped/missing."""
    if location is None:
        return None
    text = str(location).strip().lower()
    if not text or text in {"nan", "none", "null", "unknown", "unknown / missing"}:
        return None
    canonical = CITY_ALIASES.get(text, text)
    return CITY_COORDINATES.get(canonical)


def get_cleaned_data_dir() -> Path:
    """Return the first existing cleaned dataset directory."""
    if CLEANED_DATA_DIR_PRIMARY.exists():
        return CLEANED_DATA_DIR_PRIMARY
    if CLEANED_DATA_DIR_ALT.exists():
        return CLEANED_DATA_DIR_ALT
    return CLEANED_DATA_DIR_PRIMARY
