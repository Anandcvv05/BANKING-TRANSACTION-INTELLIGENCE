"""End-to-end Suspicious Activity Detection Engine."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

import pandas as pd
from sqlalchemy.engine import Engine

from . import config
from .data_loader import LoadedDataset, load_banking_data
from .data_validator import ValidationResult, validate_transactions
from .detection_rules import RuleExecutionResult, run_all_detection_rules
from .report_generator import (
    build_detection_rule_summary,
    build_processing_summary,
    export_reports,
)
from .risk_classification import ClassificationResult, classify_suspicious_activity

logger = logging.getLogger(__name__)


@dataclass
class EngineRunResult:
    """Complete result bundle returned by a detection engine run."""

    dataset: LoadedDataset
    validation: ValidationResult
    rules: RuleExecutionResult
    classification: ClassificationResult
    rule_summary_df: pd.DataFrame
    processing_summary_df: pd.DataFrame
    output_files: Dict[str, Path]


class SuspiciousActivityEngine:
    """Coordinating engine for loading, validating, detecting, scoring, and reporting."""

    def __init__(self, output_dir: Path | None = None):
        self.output_dir = Path(output_dir) if output_dir else config.OUTPUT_DIR

    def run_on_dataframe(
        self,
        df: pd.DataFrame,
        source: str = "dataframe",
        source_details: str = "In-memory DataFrame",
        export_csv: bool = False,
        warnings: list[str] | None = None,
    ) -> EngineRunResult:
        """Execute validation, rules R01–R07, risk classification, and optional export."""
        dataset = LoadedDataset(
            transactions_df=df,
            source=source,
            source_details=source_details,
            table_counts={"Transactions": len(df)},
            warnings=list(warnings or []),
        )
        validation = validate_transactions(df)
        rules = run_all_detection_rules(validation.valid_df)
        classification = classify_suspicious_activity(validation.valid_df, rules.alerts_df)
        rule_summary_df = build_detection_rule_summary(classification)
        processing_summary_df = build_processing_summary(
            total_examined=len(validation.valid_df),
            classification=classification,
            rule_summary_df=rule_summary_df,
            validation_summary=validation.summary,
            data_source=dataset.source,
            data_source_details=dataset.source_details,
            r07_insufficient_count=len(rules.r07_insufficient_history_df),
        )

        output_files: Dict[str, Path] = {}
        if export_csv:
            output_files = export_reports(
                classification=classification,
                rule_summary_df=rule_summary_df,
                processing_summary_df=processing_summary_df,
                validation_excluded_df=validation.excluded_df,
                validation_warnings_df=validation.warnings_df,
                r07_insufficient_df=rules.r07_insufficient_history_df,
                output_dir=self.output_dir,
            )

        return EngineRunResult(
            dataset=dataset,
            validation=validation,
            rules=rules,
            classification=classification,
            rule_summary_df=rule_summary_df,
            processing_summary_df=processing_summary_df,
            output_files=output_files,
        )

    def run(
        self,
        source: str = "auto",
        data_dir: Path | None = None,
        engine: Engine | None = None,
        export_csv: bool = True,
    ) -> EngineRunResult:
        """Load data from MySQL (or CSV fallback) and run the full detection pipeline."""
        dataset = load_banking_data(source=source, data_dir=data_dir, engine=engine)
        result = self.run_on_dataframe(
            df=dataset.transactions_df,
            source=dataset.source,
            source_details=dataset.source_details,
            export_csv=export_csv,
            warnings=dataset.warnings,
        )
        result.dataset.table_counts = dataset.table_counts
        return result
