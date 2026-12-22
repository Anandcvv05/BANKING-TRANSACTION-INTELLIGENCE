"""Individual suspicious activity detection rules (R01–R07)."""

from .rule_r01 import detect_high_value_transactions
from .rule_r02 import detect_rapid_transactions
from .rule_r03 import detect_high_daily_volume
from .rule_r04 import detect_distant_location_transactions
from .rule_r05 import detect_repeated_failures_then_success
from .rule_r06 import detect_inactive_or_blocked_account_transactions
from .rule_r07 import detect_unusual_debit_activity, detect_unusual_debit_activity_with_metadata

ALERT_COLUMNS = [
    "transaction_id",
    "account_id",
    "detection_rule",
    "rule_name",
    "reason_for_flagging",
    "rule_metric_value",
    "related_transaction_ids",
]

__all__ = [
    "ALERT_COLUMNS",
    "detect_high_value_transactions",
    "detect_rapid_transactions",
    "detect_high_daily_volume",
    "detect_distant_location_transactions",
    "detect_repeated_failures_then_success",
    "detect_inactive_or_blocked_account_transactions",
    "detect_unusual_debit_activity",
    "detect_unusual_debit_activity_with_metadata",
]
