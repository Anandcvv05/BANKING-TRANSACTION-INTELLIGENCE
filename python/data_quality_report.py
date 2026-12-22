"""Data-quality report, summary, and processing-summary generation utilities."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from config import (
    CLASS_INCOMPLETE,
    CLASS_INVALID,
    CLASS_VALID,
    DQ_REPORT_COLUMNS,
    DQ_SUMMARY_COLUMNS,
    PROCESSING_SUMMARY_COLUMNS,
)
from data_validation import ValidationResult
from utils import ensure_directories


def build_data_quality_report(all_issues: List[Dict[str, Any]]) -> pd.DataFrame:
    """Build the detailed issue-level data-quality report DataFrame."""
    if not all_issues:
        return pd.DataFrame(columns=DQ_REPORT_COLUMNS)
    report_df = pd.DataFrame(all_issues)
    for col in DQ_REPORT_COLUMNS:
        if col not in report_df.columns:
            report_df[col] = ""
    return report_df[DQ_REPORT_COLUMNS].copy()


def build_data_quality_summary(
    validation_results: Dict[str, ValidationResult],
) -> pd.DataFrame:
    """Build per-dataset aggregated data-quality summary DataFrame."""
    rows: List[Dict[str, Any]] = []
    for dataset_name in ("customers", "branches", "accounts", "transactions"):
        result = validation_results.get(dataset_name)
        if result is None:
            continue
        total = len(result.classifications)
        valid_count = sum(1 for c in result.classifications if c == CLASS_VALID)
        invalid_count = sum(1 for c in result.classifications if c == CLASS_INVALID)
        incomplete_count = sum(1 for c in result.classifications if c == CLASS_INCOMPLETE)

        rows.append(
            {
                "dataset_name": dataset_name,
                "total_records": total,
                "valid_records": valid_count,
                "invalid_records": invalid_count,
                "incomplete_records": incomplete_count,
                "duplicate_records": result.duplicate_records,
                "missing_values": result.missing_values,
                "referential_integrity_issues": result.referential_integrity_issues,
            }
        )
    return pd.DataFrame(rows, columns=DQ_SUMMARY_COLUMNS)


def build_processing_summary(stage_records: List[Dict[str, Any]]) -> pd.DataFrame:
    """Build the stage-by-stage ETL processing summary DataFrame."""
    if not stage_records:
        return pd.DataFrame(columns=PROCESSING_SUMMARY_COLUMNS)
    summary_df = pd.DataFrame(stage_records)
    for col in PROCESSING_SUMMARY_COLUMNS:
        if col not in summary_df.columns:
            summary_df[col] = ""
    return summary_df[PROCESSING_SUMMARY_COLUMNS].copy()


def export_csv(df: pd.DataFrame, output_path: Path, float_format: str = "%.2f") -> None:
    """Export a DataFrame safely to UTF-8 CSV compatible with MySQL LOAD DATA."""
    ensure_directories([output_path.parent])
    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8",
        float_format=float_format,
        lineterminator="\n",
    )
