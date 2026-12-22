"""Rule R01 – High-Value Transaction Detection."""

from __future__ import annotations

import pandas as pd

from .. import config

ALERT_COLUMNS = [
    "transaction_id",
    "account_id",
    "detection_rule",
    "rule_name",
    "reason_for_flagging",
    "rule_metric_value",
    "related_transaction_ids",
]


def detect_high_value_transactions(
    df: pd.DataFrame,
    threshold: float | None = None,
    include_failed_pending: bool | None = None,
) -> pd.DataFrame:
    """Flag transactions whose amount exceeds the configurable high-value threshold."""
    if df.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    limit = config.R01_HIGH_VALUE_THRESHOLD if threshold is None else float(threshold)
    include_non_success = (
        config.R01_INCLUDE_FAILED_PENDING
        if include_failed_pending is None
        else bool(include_failed_pending)
    )

    work = df.copy()
    mask = work["transaction_amount"] > limit
    if not include_non_success:
        mask &= work["transaction_status"] == "Success"

    flagged = work.loc[mask].sort_values(["transaction_timestamp", "transaction_id"])
    if flagged.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    rule_name = str(config.RULE_METADATA["R01"]["name"])
    rows = []
    for _, row in flagged.iterrows():
        amt = float(row["transaction_amount"])
        status = row["transaction_status"]
        txn_type = row["transaction_type"]
        rows.append(
            {
                "transaction_id": str(row["transaction_id"]),
                "account_id": str(row["account_id"]),
                "detection_rule": "R01",
                "rule_name": rule_name,
                "reason_for_flagging": (
                    f"{txn_type} transaction of ₹{amt:,.2f} (status: {status}) exceeds "
                    f"high-value threshold of ₹{limit:,.2f}."
                ),
                "rule_metric_value": f"{amt:.2f}",
                "related_transaction_ids": "",
            }
        )
    return pd.DataFrame(rows, columns=ALERT_COLUMNS)
