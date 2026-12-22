"""Report generation utilities exporting Power BI–ready CSV deliverables."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

import pandas as pd

from . import config
from .risk_classification import ClassificationResult

logger = logging.getLogger(__name__)


def build_detection_rule_summary(classification: ClassificationResult) -> pd.DataFrame:
    """Summarize alert volume, affected entities, and risk-band breakdown for R01–R07."""
    susp_df = classification.suspicious_transactions_df
    rows = []
    for rule_id in ("R01", "R02", "R03", "R04", "R05", "R06", "R07"):
        meta = config.RULE_METADATA[rule_id]
        if susp_df.empty:
            sub = susp_df
        else:
            sub = susp_df.loc[susp_df["detection_rule"] == rule_id]

        if sub.empty:
            rows.append(
                {
                    "detection_rule": rule_id,
                    "rule_name": meta["name"],
                    "description": meta["description"],
                    "rule_weight": int(meta["weight"]),
                    "alert_count": 0,
                    "unique_transactions_flagged": 0,
                    "unique_accounts_flagged": 0,
                    "total_amount_involved": 0.0,
                    "low_risk_txns": 0,
                    "medium_risk_txns": 0,
                    "high_risk_txns": 0,
                }
            )
            continue

        cat_counts = sub.drop_duplicates("transaction_id")["risk_category"].value_counts().to_dict()
        rows.append(
            {
                "detection_rule": rule_id,
                "rule_name": meta["name"],
                "description": meta["description"],
                "rule_weight": int(meta["weight"]),
                "alert_count": int(len(sub)),
                "unique_transactions_flagged": int(sub["transaction_id"].nunique()),
                "unique_accounts_flagged": int(sub["account_id"].nunique()),
                "total_amount_involved": round(float(sub["transaction_amount"].abs().sum()), 2),
                "low_risk_txns": int(cat_counts.get("Low Risk", 0)),
                "medium_risk_txns": int(cat_counts.get("Medium Risk", 0)),
                "high_risk_txns": int(cat_counts.get("High Risk", 0)),
            }
        )
    return pd.DataFrame(rows)


def build_processing_summary(
    total_examined: int,
    classification: ClassificationResult,
    rule_summary_df: pd.DataFrame,
    validation_summary: dict,
    data_source: str,
    data_source_details: str,
    r07_insufficient_count: int,
    run_timestamp_utc: str | None = None,
) -> pd.DataFrame:
    """Build tidy metric/value summary covering all required processing metrics."""
    risk_cls = classification.risk_classification_df
    susp_df = classification.suspicious_transactions_df

    txn_cat_counts = (
        risk_cls["risk_category"].value_counts().to_dict() if not risk_cls.empty else {}
    )
    acc_cat_counts = (
        classification.account_risk_summary_df["account_risk_category"].value_counts().to_dict()
        if not classification.account_risk_summary_df.empty
        else {}
    )
    rule_alerts = dict(
        zip(rule_summary_df["detection_rule"], rule_summary_df["alert_count"])
    )

    ts = run_timestamp_utc or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    metrics = [
        ("total_transactions_examined", int(total_examined)),
        ("transactions_flagged", int(len(risk_cls))),
        ("total_rule_alerts", int(len(susp_df))),
        ("unique_accounts_flagged", int(classification.account_risk_summary_df["account_id"].nunique()) if not classification.account_risk_summary_df.empty else 0),
        ("r01_alerts", int(rule_alerts.get("R01", 0))),
        ("r02_alerts", int(rule_alerts.get("R02", 0))),
        ("r03_alerts", int(rule_alerts.get("R03", 0))),
        ("r04_alerts", int(rule_alerts.get("R04", 0))),
        ("r05_alerts", int(rule_alerts.get("R05", 0))),
        ("r06_alerts", int(rule_alerts.get("R06", 0))),
        ("r07_alerts", int(rule_alerts.get("R07", 0))),
        ("low_risk_count", int(txn_cat_counts.get("Low Risk", 0))),
        ("medium_risk_count", int(txn_cat_counts.get("Medium Risk", 0))),
        ("high_risk_count", int(txn_cat_counts.get("High Risk", 0))),
        ("accounts_low_risk_count", int(acc_cat_counts.get("Low Risk", 0))),
        ("accounts_medium_risk_count", int(acc_cat_counts.get("Medium Risk", 0))),
        ("accounts_high_risk_count", int(acc_cat_counts.get("High Risk", 0))),
        ("validation_input_rows", int(validation_summary.get("total_input_rows", total_examined))),
        ("validation_excluded_rows", int(validation_summary.get("excluded_rows", 0))),
        ("validation_warning_count", int(validation_summary.get("warning_count", 0))),
        ("r07_insufficient_history_accounts", int(r07_insufficient_count)),
        ("data_source", data_source),
        ("data_source_details", data_source_details),
        ("run_timestamp_utc", ts),
    ]
    return pd.DataFrame(metrics, columns=["metric", "value"])


def export_reports(
    classification: ClassificationResult,
    rule_summary_df: pd.DataFrame,
    processing_summary_df: pd.DataFrame,
    validation_excluded_df: pd.DataFrame,
    validation_warnings_df: pd.DataFrame,
    r07_insufficient_df: pd.DataFrame,
    output_dir: Path | None = None,
) -> Dict[str, Path]:
    """Write all required and supporting CSV reports cleanly to disk."""
    out = Path(output_dir) if output_dir else config.OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    # Combine excluded rows + warnings into one comprehensive validation report
    report_frames = [f for f in (validation_excluded_df, validation_warnings_df) if not f.empty]
    if report_frames:
        validation_report_df = pd.concat(report_frames, ignore_index=True)
    else:
        validation_report_df = pd.DataFrame(
            columns=[
                "source_row_index",
                "transaction_id",
                "account_id",
                "severity",
                "issue_category",
                "details",
            ]
        )

    files: Dict[str, Path] = {
        "suspicious_transactions": out / "suspicious_transactions.csv",
        "risk_classification_report": out / "risk_classification_report.csv",
        "account_risk_summary": out / "account_risk_summary.csv",
        "detection_rule_summary": out / "detection_rule_summary.csv",
        "detection_processing_summary": out / "detection_processing_summary.csv",
        "data_validation_report": out / "data_validation_report.csv",
        "r07_insufficient_history_accounts": out / "r07_insufficient_history_accounts.csv",
    }

    classification.suspicious_transactions_df.to_csv(files["suspicious_transactions"], index=False, encoding="utf-8")
    classification.risk_classification_df.to_csv(files["risk_classification_report"], index=False, encoding="utf-8")
    classification.account_risk_summary_df.to_csv(files["account_risk_summary"], index=False, encoding="utf-8")
    rule_summary_df.to_csv(files["detection_rule_summary"], index=False, encoding="utf-8")
    processing_summary_df.to_csv(files["detection_processing_summary"], index=False, encoding="utf-8")
    validation_report_df.to_csv(files["data_validation_report"], index=False, encoding="utf-8")
    r07_insufficient_df.to_csv(files["r07_insufficient_history_accounts"], index=False, encoding="utf-8")

    for name, path in files.items():
        logger.info("Wrote report '%s' -> %s", name, path)
    return files
