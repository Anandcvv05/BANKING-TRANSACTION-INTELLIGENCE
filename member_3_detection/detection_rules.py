"""Orchestrator executing all seven suspicious activity detection rules (R01–R07)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict

import pandas as pd

from . import config
from .rules import (
    detect_distant_location_transactions,
    detect_high_daily_volume,
    detect_high_value_transactions,
    detect_inactive_or_blocked_account_transactions,
    detect_rapid_transactions,
    detect_repeated_failures_then_success,
    detect_unusual_debit_activity_with_metadata,
)

logger = logging.getLogger(__name__)


@dataclass
class RuleExecutionResult:
    """Aggregated outputs from executing rules R01–R07."""

    alerts_df: pd.DataFrame
    alerts_by_rule: Dict[str, pd.DataFrame] = field(default_factory=dict)
    r07_insufficient_history_df: pd.DataFrame = field(default_factory=pd.DataFrame)


def run_all_detection_rules(valid_df: pd.DataFrame) -> RuleExecutionResult:
    """Run rules R01–R07 on validated transaction data and combine all alerts.

    Guarantees that each rule is deduplicated on `(transaction_id, detection_rule)`
    so no single rule can inflate a transaction's risk score multiple times.
    """
    r01 = detect_high_value_transactions(valid_df)
    r02 = detect_rapid_transactions(valid_df)
    r03 = detect_high_daily_volume(valid_df)
    r04 = detect_distant_location_transactions(valid_df)
    r05 = detect_repeated_failures_then_success(valid_df)
    r06 = detect_inactive_or_blocked_account_transactions(valid_df)
    r07, insufficient_hist_df = detect_unusual_debit_activity_with_metadata(valid_df)

    by_rule = {
        "R01": r01,
        "R02": r02,
        "R03": r03,
        "R04": r04,
        "R05": r05,
        "R06": r06,
        "R07": r07,
    }

    non_empty = [df for df in by_rule.values() if not df.empty]
    if non_empty:
        combined = pd.concat(non_empty, ignore_index=True)
        # Never count the same rule repeatedly for the same transaction
        combined = combined.drop_duplicates(
            subset=["transaction_id", "detection_rule"], keep="first"
        ).reset_index(drop=True)
    else:
        combined = pd.DataFrame(columns=config.ALERT_COLUMNS)

    for rule_id, rdf in by_rule.items():
        logger.info("Rule %s generated %d alert(s) (%d unique txns)", rule_id, len(rdf), rdf["transaction_id"].nunique() if not rdf.empty else 0)

    return RuleExecutionResult(
        alerts_df=combined,
        alerts_by_rule=by_rule,
        r07_insufficient_history_df=insufficient_hist_df,
    )
