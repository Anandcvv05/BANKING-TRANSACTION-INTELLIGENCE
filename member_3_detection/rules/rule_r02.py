"""Rule R02 – Multiple Transactions Within 10 Minutes (Rolling Window)."""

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


def detect_rapid_transactions(
    df: pd.DataFrame,
    window_minutes: int | None = None,
    min_txn_count: int | None = None,
    exclude_negative_refunds: bool | None = None,
) -> pd.DataFrame:
    """Identify transactions in same-account rolling time bursts (default 10 min).

    Uses a per-account two-pointer rolling window so every transaction participating
    in a burst of >= `min_txn_count` transactions within `window_minutes` is flagged,
    and transactions from different accounts are never grouped together.
    """
    if df.empty:
        return pd.DataFrame(columns=ALERT_COLUMNS)

    window_min = config.R02_WINDOW_MINUTES if window_minutes is None else int(window_minutes)
    min_count = config.R02_MIN_TXN_COUNT if min_txn_count is None else int(min_txn_count)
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

    window_seconds = window_minutes_to_sec(window_min)
    rule_name = str(config.RULE_METADATA["R02"]["name"])
    rows = []

    for account_id, group in work.groupby("account_id", sort=True):
        g = group.sort_values(["transaction_timestamp", "transaction_id"], kind="mergesort").reset_index(drop=True)
        n = len(g)
        if n < min_count:
            continue

        # Convert timestamps to epoch seconds (int/float) for fast exact window math
        ts_sec = g["transaction_timestamp"].astype("int64").to_numpy() / 1e9
        txn_ids = g["transaction_id"].astype(str).tolist()

        # For each index i, collect all peers j such that |ts[j] - ts[i]| <= window_seconds
        left = 0
        right = 0
        for i in range(n):
            while left < n and (ts_sec[i] - ts_sec[left]) > window_seconds:
                left += 1
            while right < n and (ts_sec[right] - ts_sec[i]) <= window_seconds:
                right += 1
            # Transactions in [left, right) are all within +/- window_seconds of i;
            # check if any contiguous window of length window_seconds containing i has >= min_count.
            # Using sliding pointer start in [left, i]:
            max_cluster = 0
            best_peers: list[str] = []
            end = left
            for start in range(left, i + 1):
                while end < right and (ts_sec[end] - ts_sec[start]) <= window_seconds:
                    end += 1
                if end > i:
                    cluster_size = end - start
                    if cluster_size > max_cluster:
                        max_cluster = cluster_size
                        best_peers = [txn_ids[k] for k in range(start, end) if k != i]

            if max_cluster >= min_count:
                # Nearest neighbor time gap in minutes
                neighbor_gaps = []
                if i > 0:
                    neighbor_gaps.append((ts_sec[i] - ts_sec[i - 1]) / 60.0)
                if i + 1 < n:
                    neighbor_gaps.append((ts_sec[i + 1] - ts_sec[i]) / 60.0)
                nearest_gap = min(neighbor_gaps) if neighbor_gaps else 0.0

                peer_preview = ", ".join(best_peers[:5])
                if len(best_peers) > 5:
                    peer_preview += f", ... (+{len(best_peers) - 5} more)"

                rows.append(
                    {
                        "transaction_id": txn_ids[i],
                        "account_id": str(account_id),
                        "detection_rule": "R02",
                        "rule_name": rule_name,
                        "reason_for_flagging": (
                            f"Account {account_id} performed {max_cluster} transactions within a "
                            f"rolling {window_min}-minute window (nearest gap: {nearest_gap:.1f} min; "
                            f"related: {peer_preview})."
                        ),
                        "rule_metric_value": str(max_cluster),
                        "related_transaction_ids": ";".join(best_peers),
                    }
                )

    return pd.DataFrame(rows, columns=ALERT_COLUMNS)


def window_minutes_to_sec(minutes: int) -> float:
    """Convert minutes to seconds."""
    return float(minutes) * 60.0
