"""Risk scoring and Low / Medium / High classification engine.

Note: Risk scores represent initial investigation priorities defined by team rule
weights — they are NOT statistically validated fraud probabilities.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import pandas as pd

from . import config

SUSPICIOUS_REPORT_COLUMNS = [
    "transaction_id",
    "account_id",
    "transaction_date",
    "transaction_time",
    "transaction_timestamp",
    "transaction_type",
    "transaction_amount",
    "transaction_mode",
    "merchant_name",
    "transaction_location",
    "transaction_status",
    "account_status",
    "customer_id",
    "customer_name",
    "branch_id",
    "branch_name",
    "detection_rule",
    "rule_name",
    "rule_score",
    "risk_score",
    "risk_category",
    "reason_for_flagging",
    "rule_metric_value",
    "related_transaction_ids",
]

RISK_CLASSIFICATION_COLUMNS = [
    "transaction_id",
    "account_id",
    "transaction_date",
    "transaction_time",
    "transaction_timestamp",
    "transaction_type",
    "transaction_amount",
    "transaction_mode",
    "merchant_name",
    "transaction_location",
    "transaction_status",
    "account_status",
    "customer_id",
    "customer_name",
    "branch_id",
    "branch_name",
    "triggered_rules",
    "rule_count",
    "risk_score",
    "risk_category",
    "reason_for_flagging",
]

ACCOUNT_SUMMARY_COLUMNS = [
    "account_id",
    "customer_id",
    "customer_name",
    "branch_id",
    "branch_name",
    "account_status",
    "account_risk_score",
    "account_risk_category",
    "max_txn_risk_score",
    "flagged_txn_count",
    "total_alert_count",
    "rules_triggered",
    "r01_alerts",
    "r02_alerts",
    "r03_alerts",
    "r04_alerts",
    "r05_alerts",
    "r06_alerts",
    "r07_alerts",
    "total_flagged_amount",
    "first_flagged_date",
    "latest_flagged_date",
    "risk_explanation",
]


@dataclass
class ClassificationResult:
    """Outputs of transaction-level and account-level risk classification."""

    suspicious_transactions_df: pd.DataFrame
    risk_classification_df: pd.DataFrame
    account_risk_summary_df: pd.DataFrame


def _ensure_enrichment_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure optional customer/branch/merchant columns exist cleanly."""
    work = df.copy()
    for col in (
        "merchant_name",
        "account_status",
        "customer_id",
        "customer_name",
        "branch_id",
        "branch_name",
    ):
        if col not in work.columns:
            work[col] = ""
    return work


def classify_suspicious_activity(
    valid_df: pd.DataFrame,
    alerts_df: pd.DataFrame,
    rule_weights: dict[str, int] | None = None,
) -> ClassificationResult:
    """Combine rule alerts, deduplicate per transaction-rule, score, and classify."""
    weights = config.RULE_WEIGHTS if rule_weights is None else rule_weights

    if alerts_df.empty or valid_df.empty:
        return ClassificationResult(
            suspicious_transactions_df=pd.DataFrame(columns=SUSPICIOUS_REPORT_COLUMNS),
            risk_classification_df=pd.DataFrame(columns=RISK_CLASSIFICATION_COLUMNS),
            account_risk_summary_df=pd.DataFrame(columns=ACCOUNT_SUMMARY_COLUMNS),
        )

    # Deduplicate (transaction_id, detection_rule) so no rule counts twice per txn
    dedup_alerts = alerts_df.drop_duplicates(
        subset=["transaction_id", "detection_rule"], keep="first"
    ).copy()
    dedup_alerts["rule_score"] = (
        dedup_alerts["detection_rule"].map(weights).fillna(0).astype(int)
    )

    # Compute combined transaction-level risk score & category across unique triggered rules
    txn_scores = (
        dedup_alerts.groupby("transaction_id", as_index=False)["rule_score"]
        .sum()
        .rename(columns={"rule_score": "risk_score"})
    )
    txn_scores["risk_category"] = txn_scores["risk_score"].apply(config.classify_risk_score)

    base_txns = _ensure_enrichment_columns(valid_df)
    txn_cols = [
        "transaction_id",
        "account_id",
        "transaction_date",
        "transaction_time",
        "transaction_timestamp",
        "transaction_type",
        "transaction_amount",
        "transaction_mode",
        "merchant_name",
        "transaction_location",
        "transaction_status",
        "account_status",
        "customer_id",
        "customer_name",
        "branch_id",
        "branch_name",
    ]
    base_unique = base_txns[txn_cols].drop_duplicates(subset=["transaction_id"], keep="first")

    # 1. Detailed alert-level report (preserves every rule's evidence per transaction)
    susp_df = dedup_alerts.merge(
        base_unique, on=["transaction_id", "account_id"], how="left"
    ).merge(txn_scores, on="transaction_id", how="left")

    # Ensure ISO string formatting for Power BI friendliness
    susp_df["transaction_timestamp"] = pd.to_datetime(
        susp_df["transaction_timestamp"], errors="coerce"
    ).dt.strftime("%Y-%m-%d %H:%M:%S")
    susp_df["transaction_amount"] = susp_df["transaction_amount"].round(2)

    susp_df = susp_df[SUSPICIOUS_REPORT_COLUMNS].sort_values(
        ["risk_score", "transaction_timestamp", "transaction_id", "detection_rule"],
        ascending=[False, True, True, True],
    ).reset_index(drop=True)

    # 2. Transaction-level risk classification report (one row per unique flagged transaction)
    agg_rows: List[dict] = []
    for txn_id, g in susp_df.groupby("transaction_id", sort=False):
        g_sorted = g.sort_values("detection_rule")
        first = g_sorted.iloc[0]
        rules = g_sorted["detection_rule"].tolist()
        reasons = [
            f"[{r['detection_rule']}] {r['reason_for_flagging']}"
            for _, r in g_sorted.iterrows()
        ]
        agg_rows.append(
            {
                "transaction_id": txn_id,
                "account_id": first["account_id"],
                "transaction_date": first["transaction_date"],
                "transaction_time": first["transaction_time"],
                "transaction_timestamp": first["transaction_timestamp"],
                "transaction_type": first["transaction_type"],
                "transaction_amount": float(first["transaction_amount"]),
                "transaction_mode": first["transaction_mode"],
                "merchant_name": first["merchant_name"],
                "transaction_location": first["transaction_location"],
                "transaction_status": first["transaction_status"],
                "account_status": first["account_status"],
                "customer_id": first["customer_id"],
                "customer_name": first["customer_name"],
                "branch_id": first["branch_id"],
                "branch_name": first["branch_name"],
                "triggered_rules": ", ".join(rules),
                "rule_count": len(rules),
                "risk_score": int(first["risk_score"]),
                "risk_category": first["risk_category"],
                "reason_for_flagging": " | ".join(reasons),
            }
        )

    risk_cls_df = pd.DataFrame(agg_rows, columns=RISK_CLASSIFICATION_COLUMNS).sort_values(
        ["risk_score", "transaction_timestamp", "transaction_id"],
        ascending=[False, True, True],
    ).reset_index(drop=True)

    # 3. Account-level risk summary (unique rule score combined at account level)
    acc_rows: List[dict] = []
    for acc_id, g_acc in susp_df.groupby("account_id", sort=True):
        unique_rules = sorted(g_acc["detection_rule"].unique().tolist())
        account_score = sum(int(weights.get(r, 0)) for r in unique_rules)
        account_cat = config.classify_risk_score(account_score)

        rule_counts = g_acc["detection_rule"].value_counts().to_dict()
        acc_txns = risk_cls_df.loc[risk_cls_df["account_id"] == acc_id]
        first = g_acc.iloc[0]

        explanation_parts = [
            f"{r} ({config.RULE_METADATA[r]['name']}, +{weights.get(r, 0)} pts, {int(rule_counts.get(r, 0))} alert(s))"
            for r in unique_rules
        ]

        acc_rows.append(
            {
                "account_id": acc_id,
                "customer_id": first["customer_id"],
                "customer_name": first["customer_name"],
                "branch_id": first["branch_id"],
                "branch_name": first["branch_name"],
                "account_status": first["account_status"],
                "account_risk_score": int(account_score),
                "account_risk_category": account_cat,
                "max_txn_risk_score": int(acc_txns["risk_score"].max()),
                "flagged_txn_count": int(len(acc_txns)),
                "total_alert_count": int(len(g_acc)),
                "rules_triggered": ", ".join(unique_rules),
                "r01_alerts": int(rule_counts.get("R01", 0)),
                "r02_alerts": int(rule_counts.get("R02", 0)),
                "r03_alerts": int(rule_counts.get("R03", 0)),
                "r04_alerts": int(rule_counts.get("R04", 0)),
                "r05_alerts": int(rule_counts.get("R05", 0)),
                "r06_alerts": int(rule_counts.get("R06", 0)),
                "r07_alerts": int(rule_counts.get("R07", 0)),
                "total_flagged_amount": round(float(acc_txns["transaction_amount"].abs().sum()), 2),
                "first_flagged_date": str(acc_txns["transaction_date"].min()),
                "latest_flagged_date": str(acc_txns["transaction_date"].max()),
                "risk_explanation": (
                    f"{account_cat} ({account_score} pts from unique rules): "
                    + "; ".join(explanation_parts)
                ),
            }
        )

    account_summary_df = pd.DataFrame(acc_rows, columns=ACCOUNT_SUMMARY_COLUMNS).sort_values(
        ["account_risk_score", "flagged_txn_count", "total_flagged_amount", "account_id"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)

    return ClassificationResult(
        suspicious_transactions_df=susp_df,
        risk_classification_df=risk_cls_df,
        account_risk_summary_df=account_summary_df,
    )
