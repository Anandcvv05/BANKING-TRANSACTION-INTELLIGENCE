"""Rule R06 – Transactions From Inactive or Blocked Accounts."""

from __future__ import annotations

from typing import Iterable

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


def detect_inactive_or_blocked_account_transactions(
    df: pd.DataFrame,
    flagged_statuses: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Flag all transactions belonging to Inactive or Blocked accounts (never Active)."""
    if df.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    targets = {
        s.strip().lower()
        for s in (
            config.R06_FLAGGED_ACCOUNT_STATUSES
            if flagged_statuses is None
            else flagged_statuses
        )
    }
    status_norm = df["account_status"].astype(str).str.strip().str.lower()
    flagged = df.loc[status_norm.isin(targets)].sort_values(
        ["transaction_timestamp", "transaction_id"]
    )
    if flagged.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    rule_name = str(config.RULE_METADATA["R06"]["name"])
    rows = []
    for _, row in flagged.iterrows():
        acc_status = str(row["account_status"]).strip()
        txn_status = str(row["transaction_status"]).strip()
        amt = float(row["transaction_amount"])
        rows.append(
            {
                "transaction_id": str(row["transaction_id"]),
                "account_id": str(row["account_id"]),
                "detection_rule": "R06",
                "rule_name": rule_name,
                "reason_for_flagging": (
                    f"Transaction of ₹{amt:,.2f} (txn status: {txn_status}) performed on "
                    f"{acc_status} account {row['account_id']}."
                ),
                "rule_metric_value": acc_status,
                "related_transaction_ids": "",
            }
        )
    return pd.DataFrame(rows, columns=ALERT_COLUMNS)
