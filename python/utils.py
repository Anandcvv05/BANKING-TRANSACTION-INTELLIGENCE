"""Reusable utility functions for logging, file I/O, parsing, and standardization."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

from config import (
    COLUMN_ALIASES,
    CSV_ENCODINGS,
    DATE_OUTPUT_FORMAT,
    MISSING_SENTINELS,
    TIME_OUTPUT_FORMAT,
)

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
WHITESPACE_REGEX = re.compile(r"\s+")
NON_ALNUM_COL_REGEX = re.compile(r"[^a-z0-9_]+")
PHONE_DIGITS_REGEX = re.compile(r"\D+")

# Explicit date parsing formats ordered carefully (ISO first, then India DMY, then text months, then MDY)
DATE_FORMATS: Tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d.%m.%Y",
    "%d-%m-%y",
    "%d/%m/%y",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y %H:%M",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%m/%d/%Y",
    "%m-%d-%Y",
)

TIME_FORMATS: Tuple[str, ...] = (
    "%H:%M:%S",
    "%H:%M",
    "%H:%M:%S.%f",
    "%I:%M:%S %p",
    "%I:%M %p",
    "%I:%M:%S%p",
    "%I:%M%p",
    "%H.%M.%S",
    "%H.%M",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
)

# Small tokens kept lowercase in title case except at start
TITLE_LOWER_WORDS = {"of", "and", "the", "in", "at", "for", "on"}
TITLE_UPPER_WORDS = {"upi", "atm", "neft", "imps", "pos", "pvt", "ltd", "llp", "sbi", "hdfc", "icici"}


def ensure_directories(paths: Iterable[Path]) -> None:
    """Create directories if they do not already exist."""
    for path in paths:
        Path(path).mkdir(parents=True, exist_ok=True)


def setup_logger(log_file: Path, logger_name: str = "banking_etl") -> logging.Logger:
    """Configure a logger that writes to both console and a log file without duplicate handlers."""
    ensure_directories([log_file.parent])
    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Clear existing handlers for clean reruns (especially when log_file changes in tests)
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


def utc_timestamp() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hash of a file to verify raw data immutability."""
    digest = hashlib.sha256()
    with open(file_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_missing_value(value: Any) -> bool:
    """Return True if a cell value represents a missing/blank/sentinel value."""
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    if pd.isna(value):
        return True
    text = str(value).strip().lower()
    return text in MISSING_SENTINELS


def clean_text(value: Any) -> Optional[str]:
    """Trim leading/trailing whitespace and collapse internal whitespace."""
    if is_missing_value(value):
        return None
    cleaned = WHITESPACE_REGEX.sub(" ", str(value).strip())
    return cleaned if cleaned else None


def standardize_title_case(value: Any) -> Optional[str]:
    """Normalize text to clean title case while preserving common banking acronyms."""
    cleaned = clean_text(value)
    if cleaned is None:
        return None

    # Remove stray trailing punctuation common in city/branch typos
    words = cleaned.split(" ")
    result: List[str] = []
    for idx, word in enumerate(words):
        lower = word.lower()
        stripped = lower.strip(".,")
        if stripped in TITLE_UPPER_WORDS:
            result.append(word.upper())
        elif idx > 0 and stripped in TITLE_LOWER_WORDS:
            result.append(lower)
        elif "-" in word:
            result.append("-".join(part.capitalize() for part in word.split("-")))
        else:
            result.append(word.capitalize())
    return " ".join(result)


def standardize_id(value: Any) -> Optional[str]:
    """Normalize identifier strings (trim whitespace and uppercase)."""
    cleaned = clean_text(value)
    if cleaned is None:
        return None
    return cleaned.upper()


def standardize_email(value: Any) -> Optional[str]:
    """Trim and lowercase an email address."""
    cleaned = clean_text(value)
    if cleaned is None:
        return None
    return cleaned.lower()


def is_valid_email(value: Any) -> bool:
    """Check whether an email address matches standard email syntax."""
    email = standardize_email(value)
    if email is None:
        return False
    return bool(EMAIL_REGEX.match(email))


def standardize_phone(value: Any) -> Tuple[Optional[str], bool]:
    """Normalize a phone number and return (normalized_value, is_valid).

    Supports Indian 10-digit numbers (with optional +91 / 91 / 0 prefix) and
    general international numbers between 7 and 15 digits.
    """
    cleaned = clean_text(value)
    if cleaned is None:
        return None, False

    has_plus = cleaned.startswith("+")
    digits = PHONE_DIGITS_REGEX.sub("", cleaned)

    if not digits:
        return cleaned, False

    if len(digits) == 10 and not has_plus:
        return digits, True
    if len(digits) == 11 and digits.startswith("0"):
        return digits[1:], True
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}", True
    if 7 <= len(digits) <= 15:
        return (f"+{digits}" if has_plus else digits), True

    return cleaned, False


def parse_date_flexible(value: Any) -> Tuple[Optional[str], bool]:
    """Parse varied date formats into canonical YYYY-MM-DD.

    Returns (formatted_date_or_original, is_valid).
    """
    cleaned = clean_text(value)
    if cleaned is None:
        return None, False

    # Handle ISO datetime with trailing Z or timezone offset
    candidate = cleaned.replace("Z", "")
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$", candidate):
        candidate = candidate[:19]

    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(candidate, fmt)
            # Sanity check plausible banking year range
            if 1950 <= dt.year <= 2035:
                return dt.strftime(DATE_OUTPUT_FORMAT), True
        except ValueError:
            continue

    # Last resort: reject obviously malformed strings, try pandas for edge formats
    # only if string looks like a date containing digits
    if re.search(r"\d", candidate):
        try:
            parsed = pd.to_datetime(candidate, errors="raise", dayfirst=True)
            if pd.notna(parsed) and 1950 <= parsed.year <= 2035:
                return parsed.strftime(DATE_OUTPUT_FORMAT), True
        except (ValueError, TypeError):
            pass

    return cleaned, False


def parse_time_flexible(value: Any) -> Tuple[Optional[str], bool]:
    """Parse varied time formats into canonical HH:MM:SS.

    Returns (formatted_time_or_original, is_valid).
    """
    cleaned = clean_text(value)
    if cleaned is None:
        return None, False

    upper = cleaned.upper()
    for fmt in TIME_FORMATS:
        try:
            dt = datetime.strptime(upper, fmt)
            return dt.strftime(TIME_OUTPUT_FORMAT), True
        except ValueError:
            continue

    # Handle 4-digit compact time like "0930" or 6-digit "093045"
    if re.fullmatch(r"\d{4}", cleaned):
        try:
            dt = datetime.strptime(cleaned, "%H%M")
            return dt.strftime(TIME_OUTPUT_FORMAT), True
        except ValueError:
            pass
    if re.fullmatch(r"\d{6}", cleaned):
        try:
            dt = datetime.strptime(cleaned, "%H%M%S")
            return dt.strftime(TIME_OUTPUT_FORMAT), True
        except ValueError:
            pass

    return cleaned, False


def parse_numeric(value: Any) -> Tuple[Optional[float], bool]:
    """Parse numeric banking amounts/balances safely.

    Strips currency symbols (INR, Rs., ₹, $), commas, and spaces.
    Handles accounting parentheses like (500.00) as -500.00.
    Returns (float_value_or_none, is_valid).
    """
    cleaned = clean_text(value)
    if cleaned is None:
        return None, False

    text = cleaned
    is_paren_negative = False
    if text.startswith("(") and text.endswith(")"):
        is_paren_negative = True
        text = text[1:-1].strip()

    # Remove common currency symbols/prefixes and thousands separators
    text = re.sub(r"(?i)^(inr|rs\.?|usd)\s*", "", text)
    text = text.replace("₹", "").replace("$", "").replace(",", "").strip()

    try:
        num = float(text)
        if np.isnan(num) or np.isinf(num):
            return None, False
        if is_paren_negative and num > 0:
            num = -num
        return round(num, 2), True
    except ValueError:
        return None, False


def normalize_column_names(df: pd.DataFrame, dataset_name: str) -> pd.DataFrame:
    """Normalize raw CSV column names to canonical snake_case schema names."""
    renamed: Dict[str, str] = {}
    alias_map = COLUMN_ALIASES.get(dataset_name, {})

    for col in df.columns:
        norm = str(col).strip().lower().replace("\ufeff", "")
        norm = norm.replace("-", "_").replace(" ", "_")
        norm = NON_ALNUM_COL_REGEX.sub("_", norm)
        norm = re.sub(r"_+", "_", norm).strip("_")
        norm = alias_map.get(norm, norm)
        renamed[col] = norm

    return df.rename(columns=renamed)


def read_csv_with_fallback(
    file_path: Path,
    dataset_name: str,
    encodings: Tuple[str, ...] = CSV_ENCODINGS,
    logger: Optional[logging.Logger] = None,
) -> pd.DataFrame:
    """Read a CSV file preserving raw string values, trying fallback encodings."""
    if not file_path.exists():
        raise FileNotFoundError(
            f"Required raw dataset '{dataset_name}' not found at: {file_path}"
        )
    if not file_path.is_file():
        raise ValueError(f"Dataset path is not a file: {file_path}")
    if file_path.stat().st_size == 0:
        raise ValueError(f"Dataset file is empty: {file_path}")

    last_error: Optional[Exception] = None
    for enc in encodings:
        try:
            df = pd.read_csv(
                file_path,
                dtype=str,
                keep_default_na=False,
                encoding=enc,
            )
            df = normalize_column_names(df, dataset_name)
            if logger:
                logger.info(
                    "Loaded dataset '%s' from %s using encoding '%s' (%d rows x %d cols)",
                    dataset_name,
                    file_path.name,
                    enc,
                    len(df),
                    len(df.columns),
                )
            return df
        except UnicodeDecodeError as exc:
            last_error = exc
            if logger:
                logger.warning(
                    "Encoding '%s' failed for %s; trying next fallback.",
                    enc,
                    file_path.name,
                )
        except pd.errors.EmptyDataError as exc:
            raise ValueError(f"Dataset file '{file_path}' contains no parseable data.") from exc
        except pd.errors.ParserError as exc:
            raise ValueError(f"CSV parsing failed for '{file_path}': {exc}") from exc

    raise UnicodeDecodeError(
        "csv",
        b"",
        0,
        1,
        f"Failed to decode '{file_path}' with encodings {encodings}. Last error: {last_error}",
    )


def make_issue(
    dataset_name: str,
    record_id: Any,
    column_name: str,
    issue_type: str,
    issue_description: str,
    severity: str,
    recommended_action: str,
    record_classification: str,
) -> Dict[str, Any]:
    """Create a standardized data-quality issue dictionary."""
    rec_id_str = "MISSING_ID" if is_missing_value(record_id) else str(record_id).strip()
    return {
        "dataset_name": dataset_name,
        "record_id": rec_id_str,
        "column_name": column_name,
        "issue_type": issue_type,
        "issue_description": issue_description,
        "severity": severity,
        "recommended_action": recommended_action,
        "record_classification": record_classification,
    }


def extract_branch_key(branch_name: Any) -> Optional[str]:
    """Normalize branch name for case-insensitive referential matching."""
    cleaned = clean_text(branch_name)
    if cleaned is None:
        return None
    return cleaned.lower()
