"""Rule R05 – Repeated Failed Transactions Followed by Successful Transaction."""

from __future__ import annotations

from collections import deque
from typing import Deque, List, Tuple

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


def detect_repeated_failures_then_success(
    df: pd.DataFrame,
    min_failed_count: int | None = None,
    window_minutes: int | None = None,
) -> pd.DataFrame:
    """Detect >= N failed transactions followed by a successful transaction in a window.

    Flags both the triggering Success transaction and each related Failed transaction
    in the sequence, recording the full set of related transaction IDs. Resets the
    failure buffer after a matched sequence so earlier failures are never double-counted.
    """
    if df.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    min_fails = config.R05_MIN_FAILED_COUNT if min_failed_count is None else int(min_failed_count)
    win_min = config.R05_WINDOW_MINUTES if window_minutes is None else int(window_minutes)
    window_delta = pd.Timedelta(minutes=win_min)
    rule_name = str(config.RULE_METADATA["R05"]["name"])
    rows: List[dict] = []

    for account_id, group in df.groupby("account_id", sort=True):
        g = group.sort_values(["transaction_timestamp", "transaction_id"], kind="mergesort").reset_index(drop=True)
        failed_buf: Deque[Tuple[str, pd.Timestamp]] = deque()

        for _, row in g.iterrows():
            txn_id = str(row["transaction_id"])
            ts = row["transaction_timestamp"]
            status = str(row["transaction_status"]).strip()

            # Prune failures that fell outside the observation window
            while failed_buf and (ts - failed_buf[0][1]) > window_delta:
                failed_buf.popleft()

            if status == "Failed":
                failed_buf.append((txn_id, ts))
            elif status == "Success":
                if len(failed_buf) >= min_fails:
                    fail_list = list(failed_buf)
                    fail_ids = [f_id for f_id, _ in fail_list]
                    span_min = (ts - fail_list[0][1]).total_seconds() / 60.0
                    fail_count = len(fail_ids)

                    # Flag the triggering Success transaction
                    rows.append(
                        {
                            "transaction_id": txn_id,
                            "account_id": str(account_id),
                            "detection_rule": "R05",
                            "rule_name": rule_name,
                            "reason_for_flagging": (
                                f"Successful transaction {txn_id} followed {fail_count} failed "
                                f"attempts ({', '.join(fail_ids)}) within {span_min:.1f} min "
                                f"(window: {win_min} min)."
                            ),
                            "rule_metric_value": str(fail_count),
                            "related_transaction_ids": ";".join(fail_ids),
                        }
                    )

                    # Flag each related Failed transaction in the sequence
                    for f_id in fail_ids:
                        other_ids = [x for x in fail_ids if x != f_id] + [txn_id]
                        rows.append(
                            {
                                "transaction_id": f_id,
                                "account_id": str(account_id),
                                "detection_rule": "R05",
                                "rule_name": rule_name,
                                "reason_for_flagging": (
                                    f"Failed transaction {f_id} is part of a {fail_count}-failure "
                                    f"sequence ({', '.join(fail_ids)}) followed by successful "
                                    f"transaction {txn_id} within {span_min:.1f} min."
                                ),
                                "rule_metric_value": str(fail_count),
                                "related_transaction_ids": ";".join(other_ids),
                            }
                        )

                # Any Success clears the streak
                failed_buf.clear()
            # Pending transactions do not count as failures and do not break the streak

    return pd.DataFrame(rows, columns=ALERT_COLUMNS)
