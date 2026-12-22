"""Rule R07 – Unusually High Debit Activity Compared With Historical Behaviour."""

from __future__ import annotations

from typing import List, Tuple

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

INSUFFICIENT_HISTORY_COLUMNS = [
    "account_id",
    "total_debit_days",
    "required_min_history_days",
    "total_debit_amount",
    "note",
]


def detect_unusual_debit_activity_with_metadata(
    df: pd.DataFrame,
    std_multiplier: float | None = None,
    min_history_days: int | None = None,
    include_failed_pending: bool | None = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Flag daily debit spikes exceeding `historical_mean + (k * historical_std)`.

    Guarantees ZERO future data leakage: each calendar day's baseline is computed
    strictly from prior debit days (`date < current_date`) for the same account.
    Accounts that never accumulate `min_history_days` prior debit days are returned
    separately in `insufficient_history_df`.
    """
    if df.empty:
        return (
            pd.DataFrame(columns=ALERT_COLUMNS),
            pd.DataFrame(columns=INSUFFICIENT_HISTORY_COLUMNS),
        )

    k = config.R07_STD_MULTIPLIER if std_multiplier is None else float(std_multiplier)
    min_hist = config.R07_MIN_HISTORY_DAYS if min_history_days is None else int(min_history_days)
    incl_non_success = (
        config.R07_INCLUDE_FAILED_PENDING
        if include_failed_pending is None
        else bool(include_failed_pending)
    )

    debits = df.loc[
        (df["transaction_type"].astype(str).str.strip().str.lower() == "debit")
        & (df["transaction_amount"] > 0)
    ].copy()
    if not incl_non_success:
        debits = debits.loc[debits["transaction_status"] == "Success"]

    if debits.empty:
        return (
            pd.DataFrame(columns=ALERT_COLUMNS),
            pd.DataFrame(columns=INSUFFICIENT_HISTORY_COLUMNS),
        )

    debits["_date_key"] = pd.to_datetime(debits["transaction_date"], errors="coerce").dt.strftime("%Y-%m-%d")

    daily = (
        debits.groupby(["account_id", "_date_key"], as_index=False)["transaction_amount"]
        .sum()
        .rename(columns={"transaction_amount": "daily_debit_total"})
        .sort_values(["account_id", "_date_key"])
    )

    rule_name = str(config.RULE_METADATA["R07"]["name"])
    alert_rows: List[dict] = []
    insufficient_rows: List[dict] = []

    for account_id, acc_daily in daily.groupby("account_id", sort=True):
        acc_daily = acc_daily.sort_values("_date_key").reset_index(drop=True)
        total_days = len(acc_daily)

        # Track accounts that never reach enough prior history to evaluate even their latest day
        if total_days <= min_hist:
            insufficient_rows.append(
                {
                    "account_id": str(account_id),
                    "total_debit_days": int(total_days),
                    "required_min_history_days": int(min_hist),
                    "total_debit_amount": round(float(acc_daily["daily_debit_total"].sum()), 2),
                    "note": (
                        f"Only {total_days} active debit day(s); requires > {min_hist} days "
                        f"to establish a strictly prior {min_hist}-day baseline."
                    ),
                }
            )
            continue

        for i in range(min_hist, total_days):
            hist = acc_daily.loc[: i - 1, "daily_debit_total"]
            curr_date = str(acc_daily.loc[i, "_date_key"])
            curr_total = float(acc_daily.loc[i, "daily_debit_total"])

            hist_mean = float(hist.mean())
            hist_std = float(hist.std(ddof=1)) if len(hist) > 1 else 0.0
            threshold = hist_mean + (k * hist_std)

            is_spike = False
            z_score_str = "N/A"
            if hist_std > 0:
                if curr_total > threshold:
                    is_spike = True
                    z_score = (curr_total - hist_mean) / hist_std
                    z_score_str = f"{z_score:.2f}"
            elif hist_mean > 0 and curr_total > hist_mean * config.R07_ZERO_STD_RATIO_THRESHOLD:
                is_spike = True
                threshold = hist_mean * config.R07_ZERO_STD_RATIO_THRESHOLD
                z_score_str = "INF (std=0)"

            if not is_spike:
                continue

            # Emit an alert for every debit transaction on this anomalous account-day
            day_txns = debits.loc[
                (debits["account_id"] == account_id) & (debits["_date_key"] == curr_date)
            ].sort_values(["transaction_timestamp", "transaction_id"])
            sibling_ids = day_txns["transaction_id"].astype(str).tolist()
            for _, trow in day_txns.iterrows():
                t_id = str(trow["transaction_id"])
                related = ";".join(x for x in sibling_ids if x != t_id)
                alert_rows.append(
                    {
                        "transaction_id": t_id,
                        "account_id": str(account_id),
                        "detection_rule": "R07",
                        "rule_name": rule_name,
                        "reason_for_flagging": (
                            f"Account {account_id} daily debit of ₹{curr_total:,.2f} on {curr_date} "
                            f"exceeds prior {i}-day baseline threshold ₹{threshold:,.2f} "
                            f"(mean=₹{hist_mean:,.2f}, std=₹{hist_std:,.2f}, k={k:g}, z={z_score_str}; "
                            f"txn amount=₹{float(trow['transaction_amount']):,.2f})."
                        ),
                        "rule_metric_value": f"{curr_total:.2f}",
                        "related_transaction_ids": related,
                    }
                )

    return (
        pd.DataFrame(alert_rows, columns=ALERT_COLUMNS),
        pd.DataFrame(insufficient_rows, columns=INSUFFICIENT_HISTORY_COLUMNS),
    )


def detect_unusual_debit_activity(
    df: pd.DataFrame,
    std_multiplier: float | None = None,
    min_history_days: int | None = None,
    include_failed_pending: bool | None = None,
) -> pd.DataFrame:
    """Convenience wrapper returning only the R07 alert DataFrame."""
    alerts_df, _ = detect_unusual_debit_activity_with_metadata(
        df,
        std_multiplier=std_multiplier,
        min_history_days=min_history_days,
        include_failed_pending=include_failed_pending,
    )
    return alerts_df
