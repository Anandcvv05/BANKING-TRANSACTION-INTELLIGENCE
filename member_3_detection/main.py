"""CLI entry point for Mission 04 – Suspicious Activity Detection Engine.

Examples:
    python -m member_3_detection.main
    python -m member_3_detection.main --source mysql
    python -m member_3_detection.main --source csv
    python -m member_3_detection.main --test-connection
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import config
from .database_connection import get_mysql_setup_instructions, test_readonly_connection
from .suspicious_activity_engine import SuspiciousActivityEngine


def _configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _print_summary(result) -> None:
    print("\n" + "=" * 72)
    print("BANKING TRANSACTION INTELLIGENCE – SUSPICIOUS ACTIVITY DETECTION ENGINE")
    print("=" * 72)
    print(f"Data Source         : {result.dataset.source}")
    print(f"Source Details      : {result.dataset.source_details}")
    if result.dataset.table_counts:
        counts = ", ".join(f"{k}={v}" for k, v in result.dataset.table_counts.items())
        print(f"Table Counts        : {counts}")
    if result.dataset.warnings:
        for w in result.dataset.warnings:
            print(f"[WARNING] {w}")

    print("\n--- PROCESSING SUMMARY ---")
    for _, row in result.processing_summary_df.iterrows():
        print(f"  {row['metric']:<34}: {row['value']}")

    print("\n--- DETECTION RULE SUMMARY ---")
    print(
        result.rule_summary_df[
            [
                "detection_rule",
                "rule_weight",
                "alert_count",
                "unique_transactions_flagged",
                "unique_accounts_flagged",
                "low_risk_txns",
                "medium_risk_txns",
                "high_risk_txns",
            ]
        ].to_string(index=False)
    )

    if not result.classification.account_risk_summary_df.empty:
        print("\n--- TOP 10 FLAGGED ACCOUNTS ---")
        print(
            result.classification.account_risk_summary_df[
                [
                    "account_id",
                    "branch_name",
                    "account_status",
                    "account_risk_score",
                    "account_risk_category",
                    "flagged_txn_count",
                    "rules_triggered",
                ]
            ]
            .head(10)
            .to_string(index=False)
        )

    if result.output_files:
        print("\n--- GENERATED REPORT FILES ---")
        for key, path in result.output_files.items():
            print(f"  {key:<34}: {path}")
    print("=" * 72 + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Member 3 Suspicious Activity Detection Engine (Rules R01–R07)."
    )
    parser.add_argument(
        "--source",
        choices=["auto", "mysql", "csv"],
        default="auto",
        help="Data source: 'auto' (try MySQL read-only, fallback to CSV), 'mysql', or 'csv'.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Optional override directory containing cleaned_*.csv files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=config.OUTPUT_DIR,
        help="Output directory for generated CSV reports.",
    )
    parser.add_argument(
        "--test-connection",
        action="store_true",
        help="Only test read-only MySQL connectivity and exit.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    if args.test_connection:
        res = test_readonly_connection()
        print("Read-only MySQL Connection Test:", res)
        if res["status"] != "CONNECTED":
            print("\n" + get_mysql_setup_instructions())
            return 1
        return 0

    try:
        engine = SuspiciousActivityEngine(output_dir=args.output_dir)
        result = engine.run(source=args.source, data_dir=args.data_dir, export_csv=True)
    except Exception as exc:
        logging.getLogger(__name__).error("Detection engine failed: %s", exc)
        return 1

    _print_summary(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
