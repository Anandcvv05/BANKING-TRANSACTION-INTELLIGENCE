"""Main executable ETL & Data Quality Pipeline for Banking Transaction Intelligence.

Execution order:
    EXTRACT -> EXPLORE -> VALIDATE -> CLEAN -> CLASSIFY
    -> GENERATE REPORTS -> EXPORT CLEANED CSV FILES -> FINAL SUMMARY
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd

# Allow running both as `python python/etl_pipeline.py` and via module imports
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from config import (
    CLASS_INCOMPLETE,
    CLASS_INVALID,
    CLASS_VALID,
    CLEANED_FILES,
    LOG_FILE,
    PRIMARY_KEYS,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    RAW_FILES,
    REPORT_FILES,
    REPORTS_DATA_DIR,
)
from data_cleaning import (
    clean_accounts,
    clean_branches,
    clean_customers,
    clean_transactions,
    filter_eligible_records,
)
from data_exploration import explore_all_datasets
from data_quality_report import (
    build_data_quality_report,
    build_data_quality_summary,
    build_processing_summary,
    export_csv,
)
from data_validation import (
    ValidationResult,
    validate_accounts,
    validate_branches,
    validate_customers,
    validate_transactions,
)
from utils import (
    compute_file_sha256,
    ensure_directories,
    extract_branch_key,
    read_csv_with_fallback,
    setup_logger,
    standardize_id,
    utc_timestamp,
)


def _record_stage(
    stage_records: List[Dict[str, Any]],
    stage: str,
    dataset_name: str,
    input_records: int,
    output_records: int,
    status: str = "SUCCESS",
) -> None:
    """Append an execution telemetry record for processing_summary.csv."""
    stage_records.append(
        {
            "processing_stage": stage,
            "dataset_name": dataset_name,
            "input_records": input_records,
            "output_records": output_records,
            "records_rejected": max(0, input_records - output_records),
            "processing_status": status,
            "execution_timestamp": utc_timestamp(),
        }
    )


def extract_datasets(
    raw_dir: Path,
    stage_records: List[Dict[str, Any]],
    logger,
) -> Tuple[Dict[str, pd.DataFrame], Dict[str, str]]:
    """Stage 1: Verify and extract all four original raw CSV datasets."""
    logger.info("=== STAGE 1: EXTRACT ===")
    missing_files: List[str] = []
    for dataset_name, filename in RAW_FILES.items():
        path = raw_dir / filename
        if not path.exists():
            missing_files.append(str(path))

    if missing_files:
        msg = (
            "Missing required raw dataset file(s):\n  - "
            + "\n  - ".join(missing_files)
            + "\nPlace the original CSV files in data/raw/ before running the pipeline."
        )
        logger.error(msg)
        for dataset_name in RAW_FILES:
            if not (raw_dir / RAW_FILES[dataset_name]).exists():
                _record_stage(stage_records, "EXTRACT", dataset_name, 0, 0, status="FAILED_MISSING_FILE")
        raise FileNotFoundError(msg)

    raw_datasets: Dict[str, pd.DataFrame] = {}
    raw_hashes: Dict[str, str] = {}
    for dataset_name, filename in RAW_FILES.items():
        file_path = raw_dir / filename
        raw_hashes[filename] = compute_file_sha256(file_path)
        df = read_csv_with_fallback(file_path, dataset_name, logger=logger)
        raw_datasets[dataset_name] = df
        _record_stage(stage_records, "EXTRACT", dataset_name, len(df), len(df), status="SUCCESS")
        logger.info("Columns [%s]: %s", dataset_name, list(df.columns))

    return raw_datasets, raw_hashes


def run_pipeline(
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    reports_dir: Path = REPORTS_DATA_DIR,
    log_file: Path = LOG_FILE,
) -> Dict[str, Any]:
    """Execute the full Banking Transaction Intelligence ETL pipeline."""
    ensure_directories([processed_dir, reports_dir, log_file.parent])
    logger = setup_logger(log_file)
    logger.info("============================================================")
    logger.info("Starting Banking Transaction Intelligence ETL Pipeline")
    logger.info("Raw dir: %s | Processed dir: %s | Reports dir: %s", raw_dir, processed_dir, reports_dir)
    logger.info("============================================================")

    stage_records: List[Dict[str, Any]] = []

    try:
        # 1. EXTRACT
        raw_datasets, raw_hashes_before = extract_datasets(raw_dir, stage_records, logger)

        # 2. EXPLORE
        logger.info("=== STAGE 2: EXPLORE ===")
        profiles = explore_all_datasets(raw_datasets, logger=logger)
        for name, df in raw_datasets.items():
            _record_stage(stage_records, "EXPLORE", name, len(df), len(df), status="SUCCESS")

        # 3. VALIDATE
        logger.info("=== STAGE 3: VALIDATE ===")
        customer_result = validate_customers(raw_datasets["customers"])
        branch_result = validate_branches(raw_datasets["branches"])

        # Reference sets built from standardized master datasets
        valid_customer_ids: Set[str] = {
            cid
            for idx, cid in enumerate(raw_datasets["customers"]["customer_id"].map(standardize_id))
            if cid and customer_result.classifications[idx] != CLASS_INVALID
        } if "customer_id" in raw_datasets["customers"].columns else set()

        valid_branch_names: Set[str] = {
            bn
            for idx, bn in enumerate(raw_datasets["branches"]["branch_name"].map(extract_branch_key))
            if bn and branch_result.classifications[idx] != CLASS_INVALID
        } if "branch_name" in raw_datasets["branches"].columns else set()

        valid_branch_ids: Set[str] = {
            bid
            for idx, bid in enumerate(raw_datasets["branches"]["branch_id"].map(standardize_id))
            if bid and branch_result.classifications[idx] != CLASS_INVALID
        } if "branch_id" in raw_datasets["branches"].columns else set()

        account_result = validate_accounts(
            raw_datasets["accounts"],
            valid_customer_ids=valid_customer_ids,
            valid_branch_names=valid_branch_names,
            valid_branch_ids=valid_branch_ids,
        )

        # Build valid account ID set & account status map for transaction checks (incl. R06 alerts)
        cleaned_accounts_preview = clean_accounts(raw_datasets["accounts"])
        valid_account_ids: Set[str] = set()
        account_status_map: Dict[str, str] = {}
        for idx in range(len(cleaned_accounts_preview)):
            aid = cleaned_accounts_preview.iloc[idx].get("account_id")
            if aid and account_result.classifications[idx] != CLASS_INVALID:
                valid_account_ids.add(str(aid))
                st = cleaned_accounts_preview.iloc[idx].get("account_status")
                if st:
                    account_status_map[str(aid)] = str(st)

        txn_result = validate_transactions(
            raw_datasets["transactions"],
            valid_account_ids=valid_account_ids,
            account_status_map=account_status_map,
        )

        validation_results: Dict[str, ValidationResult] = {
            "customers": customer_result,
            "branches": branch_result,
            "accounts": account_result,
            "transactions": txn_result,
        }

        for name, res in validation_results.items():
            total = len(res.classifications)
            _record_stage(stage_records, "VALIDATE", name, total, total, status="SUCCESS")
            logger.info(
                "VALIDATE [%s] issues=%d duplicates=%d missing_cells=%d ref_issues=%d",
                name,
                len(res.issues),
                res.duplicate_records,
                res.missing_values,
                res.referential_integrity_issues,
            )

        # 4. CLEAN
        logger.info("=== STAGE 4: CLEAN ===")
        cleaned_all: Dict[str, pd.DataFrame] = {
            "customers": clean_customers(raw_datasets["customers"]),
            "branches": clean_branches(raw_datasets["branches"]),
            "accounts": cleaned_accounts_preview,
            "transactions": clean_transactions(raw_datasets["transactions"]),
        }
        for name, df in cleaned_all.items():
            _record_stage(stage_records, "CLEAN", name, len(raw_datasets[name]), len(df), status="SUCCESS")
            logger.info("CLEAN [%s] standardized %d records", name, len(df))

        # 5. CLASSIFY
        logger.info("=== STAGE 5: CLASSIFY ===")
        eligible_datasets: Dict[str, pd.DataFrame] = {}
        for name in ("customers", "branches", "accounts", "transactions"):
            res = validation_results[name]
            eligible = filter_eligible_records(cleaned_all[name], res.exclude_from_cleaned, name)
            eligible_datasets[name] = eligible
            valid_n = sum(1 for c in res.classifications if c == CLASS_VALID)
            invalid_n = sum(1 for c in res.classifications if c == CLASS_INVALID)
            incomplete_n = sum(1 for c in res.classifications if c == CLASS_INCOMPLETE)
            _record_stage(
                stage_records,
                "CLASSIFY",
                name,
                len(res.classifications),
                len(eligible),
                status="SUCCESS",
            )
            logger.info(
                "CLASSIFY [%s] total=%d VALID=%d INVALID=%d INCOMPLETE=%d",
                name,
                len(res.classifications),
                valid_n,
                invalid_n,
                incomplete_n,
            )

        # 6. GENERATE REPORTS
        logger.info("=== STAGE 6: GENERATE REPORTS ===")
        all_issues: List[Dict[str, Any]] = []
        for name in ("customers", "branches", "accounts", "transactions"):
            all_issues.extend(validation_results[name].issues)

        dq_report_df = build_data_quality_report(all_issues)
        dq_summary_df = build_data_quality_summary(validation_results)

        export_csv(dq_report_df, reports_dir / REPORT_FILES["data_quality_report"])
        export_csv(dq_summary_df, reports_dir / REPORT_FILES["data_quality_summary"])
        _record_stage(
            stage_records,
            "GENERATE_REPORTS",
            "data_quality_report",
            len(all_issues),
            len(dq_report_df),
            status="SUCCESS",
        )
        _record_stage(
            stage_records,
            "GENERATE_REPORTS",
            "data_quality_summary",
            len(validation_results),
            len(dq_summary_df),
            status="SUCCESS",
        )
        logger.info("Exported data_quality_report.csv (%d rows)", len(dq_report_df))
        logger.info("Exported data_quality_summary.csv (%d rows)", len(dq_summary_df))

        # 7. EXPORT CLEANED CSV FILES
        logger.info("=== STAGE 7: EXPORT CLEANED CSV FILES ===")
        for name in ("customers", "branches", "accounts", "transactions"):
            out_path = processed_dir / CLEANED_FILES[name]
            df_out = eligible_datasets[name]
            export_csv(df_out, out_path)
            _record_stage(
                stage_records,
                "EXPORT_CLEANED",
                name,
                len(raw_datasets[name]),
                len(df_out),
                status="SUCCESS",
            )
            logger.info(
                "Exported %s (%d eligible unique records)",
                out_path.name,
                len(df_out),
            )

        # Verify raw files were never modified
        for filename, before_hash in raw_hashes_before.items():
            after_hash = compute_file_sha256(raw_dir / filename)
            if before_hash != after_hash:
                raise RuntimeError(f"Integrity violation: raw file '{filename}' changed during ETL run!")
        logger.info("Verified raw dataset SHA-256 hashes are unchanged.")

        # 8. FINAL SUMMARY
        logger.info("=== STAGE 8: FINAL SUMMARY ===")
        _record_stage(
            stage_records,
            "FINAL_SUMMARY",
            "all_datasets",
            sum(len(df) for df in raw_datasets.values()),
            sum(len(df) for df in eligible_datasets.values()),
            status="SUCCESS",
        )
        processing_summary_df = build_processing_summary(stage_records)
        export_csv(processing_summary_df, reports_dir / REPORT_FILES["processing_summary"])
        logger.info("Exported processing_summary.csv (%d rows)", len(processing_summary_df))
        logger.info("ETL Pipeline completed SUCCESSFULLY.")

        return {
            "status": "SUCCESS",
            "profiles": profiles,
            "validation_results": validation_results,
            "eligible_datasets": eligible_datasets,
            "dq_report": dq_report_df,
            "dq_summary": dq_summary_df,
            "processing_summary": processing_summary_df,
            "raw_hashes": raw_hashes_before,
        }

    except Exception as exc:
        logger.exception("ETL Pipeline FAILED: %s", exc)
        # Write failure processing summary when processing began beyond missing-file precheck
        if any(r["processing_status"] == "SUCCESS" for r in stage_records):
            try:
                export_csv(
                    build_processing_summary(stage_records),
                    reports_dir / REPORT_FILES["processing_summary"],
                )
            except Exception:
                pass
        raise


def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Banking Transaction Intelligence - Python ETL & Data Quality Pipeline"
    )
    parser.add_argument("--raw-dir", type=Path, default=RAW_DATA_DIR, help="Path to raw CSV folder")
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=PROCESSED_DATA_DIR,
        help="Path to cleaned CSV output folder",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=REPORTS_DATA_DIR,
        help="Path to data-quality reports output folder",
    )
    parser.add_argument("--log-file", type=Path, default=LOG_FILE, help="Path to ETL log file")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    try:
        result = run_pipeline(
            raw_dir=args.raw_dir,
            processed_dir=args.processed_dir,
            reports_dir=args.reports_dir,
            log_file=args.log_file,
        )
        print("\n=== DATA QUALITY SUMMARY ===")
        print(result["dq_summary"].to_string(index=False))
        print("\nETL pipeline completed successfully.")
        return 0
    except FileNotFoundError as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"\n[ERROR] ETL pipeline failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
