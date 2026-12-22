"""Rule R03 – More Than 10 Transactions Per Day."""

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


def detect_high_daily_volume(
    df: pd.DataFrame,
    max_daily_txns: int | None = None,
    exclude_negative_refunds: bool | None = None,
) -> pd.DataFrame:
    """Flag all transactions on account-days exceeding the daily transaction count limit."""
    if df.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    limit = config.R03_MAX_DAILY_TXNS if max_daily_txns is None else int(max_daily_txns)
    excl_neg = (
        config.EXCLUDE_NEGATIVE_REFUNDS_IN_VELOCITY
        if exclude_negative_refunds is None
        else bool(exclude_negative_refunds)
    )

    work = df.copy()
    if excl_neg:
        work = work.loc[work["transaction_amount"] > 0]
    if work.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    work["_date_key"] = pd.to_datetime(work["transaction_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    daily_counts = (
        work.groupby(["account_id", "_date_key"])["transaction_id"]
        .transform("count")
    )
    work["_daily_count"] = daily_counts

    flagged = work.loc[work["_daily_count"] > limit].sort_values(
        ["account_id", "_date_key", "transaction_timestamp", "transaction_id"]
    )
    if flagged.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    rule_name = str(config.RULE_METADATA["R03"]["name"])
    rows = []
    for _, row in flagged.iterrows():
        count_val = int(row["_daily_count"])
        rows.append(
            {
                "transaction_id": str(row["transaction_id"]),
                "account_id": str(row["account_id"]),
                "detection_rule": "R03",
                "rule_name": rule_name,
                "reason_for_flagging": (
                    f"Account {row['account_id']} performed {count_val} transactions on "
                    f"{row['_date_key']}, exceeding the daily limit of {limit}."
                ),
                "rule_metric_value": str(count_val),
                "related_transaction_ids": "",
            }
        )
    return pd.DataFrame(rows, columns=ALERT_COLUMNS)
