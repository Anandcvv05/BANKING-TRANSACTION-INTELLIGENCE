"""Unit & integration tests for Member 3 Suspicious Activity Detection Engine.

Synthetic records exist strictly inside unit test methods and are never mixed
with actual banking output reports. Compatible with both `unittest` and `pytest`.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from member_3_detection import config
from member_3_detection.data_validator import validate_transactions
from member_3_detection.risk_classification import classify_suspicious_activity
from member_3_detection.rules import (
    detect_distant_location_transactions,
    detect_high_daily_volume,
    detect_high_value_transactions,
    detect_inactive_or_blocked_account_transactions,
    detect_rapid_transactions,
    detect_repeated_failures_then_success,
    detect_unusual_debit_activity_with_metadata,
)
from member_3_detection.rules.rule_r04 import haversine_km
from member_3_detection.suspicious_activity_engine import SuspiciousActivityEngine


def _make_df(rows: list[dict]) -> pd.DataFrame:
    """Build a synthetic validated-ready DataFrame for unit tests only."""
    defaults = {
        "transaction_id": "TXN_SYN_001",
        "account_id": "ACC_SYN_001",
        "transaction_date": "2026-12-01",
        "transaction_time": "10:00:00",
        "transaction_type": "Debit",
        "transaction_amount": 1000.0,
        "transaction_mode": "UPI",
        "merchant_name": "Test Merchant",
        "transaction_location": "Mumbai",
        "transaction_status": "Success",
        "account_status": "Active",
        "customer_id": "CUST_SYN_001",
        "customer_name": "Synthetic User",
        "branch_id": "BR_SYN_01",
        "branch_name": "Mumbai Main",
    }
    records = [{**defaults, **r} for r in rows]
    df = pd.DataFrame(records)
    df["transaction_timestamp"] = pd.to_datetime(
        df["transaction_date"].astype(str) + " " + df["transaction_time"].astype(str)
    )
    return df


class TestIndividualDetectionRules(unittest.TestCase):
    """Unit tests covering every rule R01–R07 and edge cases."""

    def test_r01_high_value_transaction(self) -> None:
        df = _make_df(
            [
                {"transaction_id": "T1", "transaction_amount": 150000.0},
                {"transaction_id": "T2", "transaction_amount": 100000.0},  # exact boundary: not flagged
                {"transaction_id": "T3", "transaction_amount": 2500.0},
                {"transaction_id": "T4", "transaction_type": "Credit", "transaction_amount": -150000.0},
            ]
        )
        alerts = detect_high_value_transactions(df, threshold=100000.0)
        self.assertEqual(alerts["transaction_id"].tolist(), ["T1"])
        self.assertEqual(alerts.iloc[0]["detection_rule"], "R01")
        self.assertIn("150,000.00", alerts.iloc[0]["reason_for_flagging"])

    def test_r02_rapid_transactions_same_account_only(self) -> None:
        df = _make_df(
            [
                {"transaction_id": "A1", "account_id": "ACC1", "transaction_time": "10:00:00"},
                {"transaction_id": "A2", "account_id": "ACC1", "transaction_time": "10:05:00"},
                {"transaction_id": "A3", "account_id": "ACC1", "transaction_time": "10:09:00"},
                # Different account at 10:01 must NOT trigger or mix with ACC1
                {"transaction_id": "B1", "account_id": "ACC2", "transaction_time": "10:01:00"},
                # Same account much later (30 min gap) must NOT be flagged
                {"transaction_id": "A4", "account_id": "ACC1", "transaction_time": "11:00:00"},
            ]
        )
        alerts = detect_rapid_transactions(df, window_minutes=10, min_txn_count=2)
        self.assertEqual(set(alerts["transaction_id"]), {"A1", "A2", "A3"})
        self.assertNotIn("B1", set(alerts["transaction_id"]))
        self.assertNotIn("A4", set(alerts["transaction_id"]))

    def test_r03_more_than_10_transactions_per_day(self) -> None:
        rows_11 = [
            {"transaction_id": f"D{i:02d}", "account_id": "ACC1", "transaction_time": f"{8 + i:02d}:00:00"}
            for i in range(11)
        ]
        rows_10 = [
            {"transaction_id": f"E{i:02d}", "account_id": "ACC2", "transaction_time": f"{8 + i:02d}:00:00"}
            for i in range(10)
        ]
        df = _make_df(rows_11 + rows_10)
        alerts = detect_high_daily_volume(df, max_daily_txns=10)
        self.assertEqual(len(alerts), 11)
        self.assertEqual(set(alerts["account_id"]), {"ACC1"})
        self.assertTrue((alerts["rule_metric_value"] == "11").all())

    def test_r04_distant_locations_haversine(self) -> None:
        # Verify Haversine Mumbai -> New Delhi (~1148 km)
        dist = haversine_km(19.0760, 72.8777, 28.6139, 77.2090)
        self.assertGreater(dist, 1100.0)
        self.assertLess(dist, 1200.0)

        df = _make_df(
            [
                # Mumbai -> New Delhi in 20 min (FLAG)
                {"transaction_id": "L1", "account_id": "ACC1", "transaction_time": "10:00:00", "transaction_location": "Mumbai"},
                {"transaction_id": "L2", "account_id": "ACC1", "transaction_time": "10:20:00", "transaction_location": "New Delhi"},
                # New Delhi -> Bengaluru 3 hours later (NOT flagged)
                {"transaction_id": "L3", "account_id": "ACC1", "transaction_time": "13:20:00", "transaction_location": "Bengaluru"},
                # Unknown/unmapped city pair (NOT flagged - never guess distance)
                {"transaction_id": "U1", "account_id": "ACC2", "transaction_time": "10:00:00", "transaction_location": "MysteryCityA"},
                {"transaction_id": "U2", "account_id": "ACC2", "transaction_time": "10:05:00", "transaction_location": "MysteryCityB"},
                # Same city within 5 min (NOT flagged)
                {"transaction_id": "S1", "account_id": "ACC3", "transaction_time": "10:00:00", "transaction_location": "Pune"},
                {"transaction_id": "S2", "account_id": "ACC3", "transaction_time": "10:05:00", "transaction_location": "Pune"},
                # NULL location gap must NOT crash or falsely chain across NULL
                {"transaction_id": "N1", "account_id": "ACC4", "transaction_time": "10:00:00", "transaction_location": "Mumbai"},
                {"transaction_id": "N2", "account_id": "ACC4", "transaction_time": "10:05:00", "transaction_location": None},
                {"transaction_id": "N3", "account_id": "ACC4", "transaction_time": "10:10:00", "transaction_location": "Kolkata"},
            ]
        )
        alerts = detect_distant_location_transactions(df, max_time_minutes=60, min_distance_km=100.0)
        self.assertEqual(alerts["transaction_id"].tolist(), ["L2"])
        self.assertEqual(alerts.iloc[0]["related_transaction_ids"], "L1")

    def test_r04_uses_explicit_lat_lon_when_present(self) -> None:
        df = _make_df(
            [
                {"transaction_id": "C1", "account_id": "ACC1", "transaction_time": "10:00:00", "transaction_location": "Point A", "latitude": 19.0760, "longitude": 72.8777},
                {"transaction_id": "C2", "account_id": "ACC1", "transaction_time": "10:15:00", "transaction_location": "Point B", "latitude": 12.9716, "longitude": 77.5946},
            ]
        )
        alerts = detect_distant_location_transactions(df, max_time_minutes=60, min_distance_km=100.0)
        self.assertEqual(alerts["transaction_id"].tolist(), ["C2"])
        self.assertIn("explicit lat/lon", alerts.iloc[0]["reason_for_flagging"])

    def test_r05_repeated_failures_followed_by_success(self) -> None:
        df = _make_df(
            [
                # Classic burst: 3 Failed + 1 Success within 12 minutes -> ALL 4 flagged
                {"transaction_id": "F1", "account_id": "ACC1", "transaction_time": "16:00:00", "transaction_status": "Failed"},
                {"transaction_id": "F2", "account_id": "ACC1", "transaction_time": "16:03:00", "transaction_status": "Failed"},
                {"transaction_id": "F3", "account_id": "ACC1", "transaction_time": "16:06:00", "transaction_status": "Failed"},
                {"transaction_id": "S1", "account_id": "ACC1", "transaction_time": "16:09:00", "transaction_status": "Success"},
                # Subsequent Success after buffer reset -> NOT flagged
                {"transaction_id": "S2", "account_id": "ACC1", "transaction_time": "16:12:00", "transaction_status": "Success"},
                # Failures spread far outside window -> NOT flagged
                {"transaction_id": "O1", "account_id": "ACC2", "transaction_time": "08:00:00", "transaction_status": "Failed"},
                {"transaction_id": "O2", "account_id": "ACC2", "transaction_time": "10:00:00", "transaction_status": "Failed"},
                {"transaction_id": "O3", "account_id": "ACC2", "transaction_time": "12:00:00", "transaction_status": "Failed"},
                {"transaction_id": "OS", "account_id": "ACC2", "transaction_time": "12:05:00", "transaction_status": "Success"},
            ]
        )
        alerts = detect_repeated_failures_then_success(df, min_failed_count=3, window_minutes=60)
        self.assertEqual(set(alerts["transaction_id"]), {"F1", "F2", "F3", "S1"})
        s1_row = alerts.loc[alerts["transaction_id"] == "S1"].iloc[0]
        self.assertEqual(s1_row["related_transaction_ids"], "F1;F2;F3")

    def test_r06_inactive_and_blocked_accounts(self) -> None:
        df = _make_df(
            [
                {"transaction_id": "X1", "account_id": "ACC1", "account_status": "Inactive"},
                {"transaction_id": "X2", "account_id": "ACC2", "account_status": "Blocked"},
                {"transaction_id": "X3", "account_id": "ACC3", "account_status": "Active"},
            ]
        )
        alerts = detect_inactive_or_blocked_account_transactions(df)
        self.assertEqual(set(alerts["transaction_id"]), {"X1", "X2"})
        self.assertNotIn("X3", set(alerts["transaction_id"]))

    def test_r07_unusual_debit_no_future_leakage_and_insufficient_history(self) -> None:
        df = _make_df(
            [
                # ACC1: 4 normal days then 1 massive spike (mean=1000, std=100 -> thr=1300)
                {"transaction_id": "H1", "account_id": "ACC1", "transaction_date": "2026-10-01", "transaction_amount": 900.0},
                {"transaction_id": "H2", "account_id": "ACC1", "transaction_date": "2026-10-02", "transaction_amount": 1000.0},
                {"transaction_id": "H3", "account_id": "ACC1", "transaction_date": "2026-10-03", "transaction_amount": 1100.0},
                {"transaction_id": "H4", "account_id": "ACC1", "transaction_date": "2026-10-04", "transaction_amount": 1000.0},
                {"transaction_id": "H5", "account_id": "ACC1", "transaction_date": "2026-10-05", "transaction_amount": 50000.0},
                # ACC2: Only 2 debit days -> insufficient history (< min_history_days=3)
                {"transaction_id": "I1", "account_id": "ACC2", "transaction_date": "2026-10-01", "transaction_amount": 500.0},
                {"transaction_id": "I2", "account_id": "ACC2", "transaction_date": "2026-10-02", "transaction_amount": 99999.0},
            ]
        )
        alerts, insuff = detect_unusual_debit_activity_with_metadata(
            df, std_multiplier=3.0, min_history_days=3
        )
        self.assertEqual(alerts["transaction_id"].tolist(), ["H5"])
        self.assertEqual(insuff["account_id"].tolist(), ["ACC2"])

        # Ensure adding a huge FUTURE debit does not alter H5 detection (no future leakage)
        df_future = pd.concat(
            [
                df,
                _make_df(
                    [{"transaction_id": "H6", "account_id": "ACC1", "transaction_date": "2026-12-30", "transaction_amount": 10000000.0}]
                ),
            ],
            ignore_index=True,
        )
        alerts_future, _ = detect_unusual_debit_activity_with_metadata(
            df_future, std_multiplier=3.0, min_history_days=3
        )
        self.assertIn("H5", set(alerts_future["transaction_id"]))


class TestValidationRiskAndEdgeCases(unittest.TestCase):
    """Tests for data validation, multi-rule scoring, empty inputs, and clean traffic."""

    def test_clean_non_suspicious_transactions_zero_alerts(self) -> None:
        df = _make_df(
            [
                {"transaction_id": "C1", "transaction_date": "2026-10-01", "transaction_amount": 1000.0},
                {"transaction_id": "C2", "transaction_date": "2026-10-05", "transaction_amount": 1200.0},
                {"transaction_id": "C3", "transaction_date": "2026-10-10", "transaction_amount": 1100.0},
            ]
        )
        engine = SuspiciousActivityEngine()
        res = engine.run_on_dataframe(df, export_csv=False)
        self.assertEqual(len(res.classification.risk_classification_df), 0)
        self.assertEqual(len(res.classification.suspicious_transactions_df), 0)

    def test_missing_values_and_duplicate_transactions_quarantined(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "transaction_id": "DUP1",
                    "account_id": "ACC1",
                    "transaction_date": "2026-12-01",
                    "transaction_time": "10:00:00",
                    "transaction_type": "Debit",
                    "transaction_amount": 500.0,
                    "transaction_mode": "UPI",
                    "transaction_location": "Mumbai",
                    "transaction_status": "Success",
                    "account_status": "Active",
                },
                {
                    "transaction_id": "DUP1",  # duplicate
                    "account_id": "ACC1",
                    "transaction_date": "2026-12-01",
                    "transaction_time": "10:00:00",
                    "transaction_type": "Debit",
                    "transaction_amount": 500.0,
                    "transaction_mode": "UPI",
                    "transaction_location": "Mumbai",
                    "transaction_status": "Success",
                    "account_status": "Active",
                },
                {
                    "transaction_id": None,  # missing id
                    "account_id": "ACC1",
                    "transaction_date": "bad-date",  # invalid date
                    "transaction_time": "10:00:00",
                    "transaction_type": "Transfer",  # invalid type
                    "transaction_amount": "abc",  # invalid amount
                    "transaction_mode": "Crypto",  # invalid mode
                    "transaction_location": "Mumbai",
                    "transaction_status": None,  # missing status
                    "account_status": None,  # missing account status
                },
            ]
        )
        val = validate_transactions(raw)
        self.assertEqual(len(val.valid_df), 1)
        self.assertEqual(val.summary["excluded_rows"], 2)
        cats = set(val.excluded_df["issue_category"])
        self.assertIn("DUPLICATE_TRANSACTION_ID", cats)
        self.assertIn("MISSING_TRANSACTION_ID", cats)
        self.assertIn("INVALID_TRANSACTION_DATE", cats)
        self.assertIn("INVALID_TRANSACTION_AMOUNT", cats)
        self.assertIn("MISSING_TRANSACTION_STATUS", cats)
        self.assertIn("MISSING_ACCOUNT_STATUS", cats)
        self.assertIn("INVALID_TRANSACTION_TYPE", cats)
        self.assertIn("INVALID_TRANSACTION_MODE", cats)

    def test_multiple_rules_combined_and_no_double_counting(self) -> None:
        df = _make_df(
            [
                {"transaction_id": "M1", "account_id": "ACC1", "transaction_amount": 200000.0, "account_status": "Blocked"},
            ]
        )
        # Deliberately pass duplicate R01 entry to verify deduplication
        alerts = pd.DataFrame(
            [
                {"transaction_id": "M1", "account_id": "ACC1", "detection_rule": "R01", "rule_name": "High-Value Transaction", "reason_for_flagging": "r1a", "rule_metric_value": "200000", "related_transaction_ids": ""},
                {"transaction_id": "M1", "account_id": "ACC1", "detection_rule": "R01", "rule_name": "High-Value Transaction", "reason_for_flagging": "r1b", "rule_metric_value": "200000", "related_transaction_ids": ""},
                {"transaction_id": "M1", "account_id": "ACC1", "detection_rule": "R06", "rule_name": "Inactive or Blocked Account Transaction", "reason_for_flagging": "r6", "rule_metric_value": "Blocked", "related_transaction_ids": ""},
            ]
        )
        cls = classify_suspicious_activity(df, alerts)
        self.assertEqual(len(cls.suspicious_transactions_df), 2)
        self.assertEqual(int(cls.risk_classification_df.iloc[0]["risk_score"]), 7)  # R01(2) + R06(5)
        self.assertEqual(cls.risk_classification_df.iloc[0]["risk_category"], "High Risk")
        self.assertEqual(cls.risk_classification_df.iloc[0]["triggered_rules"], "R01, R06")

    def test_empty_dataset_handled_gracefully(self) -> None:
        empty = pd.DataFrame(columns=config.REQUIRED_TRANSACTION_COLUMNS + ["account_status"])
        with tempfile.TemporaryDirectory() as tmp:
            engine = SuspiciousActivityEngine(output_dir=Path(tmp))
            res = engine.run_on_dataframe(empty, export_csv=True)
            self.assertEqual(len(res.validation.valid_df), 0)
            self.assertEqual(len(res.classification.risk_classification_df), 0)
            self.assertEqual(len(res.rule_summary_df), 7)
            for p in res.output_files.values():
                self.assertTrue(p.exists())


class TestActualDatasetIntegration(unittest.TestCase):
    """Integration test running against Member 1's untouched cleaned CSV datasets."""

    def test_full_pipeline_on_actual_cleaned_datasets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            engine = SuspiciousActivityEngine(output_dir=Path(tmp))
            res = engine.run(source="csv", export_csv=True)

            self.assertEqual(res.validation.summary["total_input_rows"], 1523)
            self.assertEqual(res.validation.summary["excluded_rows"], 0)
            self.assertEqual(res.dataset.table_counts["Customers"], 119)
            self.assertEqual(res.dataset.table_counts["Branches"], 11)
            self.assertEqual(res.dataset.table_counts["Accounts"], 179)
            self.assertEqual(res.dataset.table_counts["Transactions"], 1523)

            # Verify every rule R01-R07 triggers on actual project data
            rule_counts = dict(
                zip(res.rule_summary_df["detection_rule"], res.rule_summary_df["alert_count"])
            )
            for rule_id in ("R01", "R02", "R03", "R04", "R05", "R06", "R07"):
                self.assertGreater(rule_counts[rule_id], 0, f"Expected alerts for {rule_id}")

            # Verify exact known planted scenarios
            self.assertEqual(rule_counts["R01"], 12)  # TXN001451-TXN001462
            self.assertEqual(rule_counts["R03"], 25)  # ACC0005 on 2026-12-20
            self.assertEqual(rule_counts["R06"], 18)  # 15 Inactive + 3 Blocked

            # Check risk category reconciliation
            proc = dict(
                zip(res.processing_summary_df["metric"], res.processing_summary_df["value"])
            )
            self.assertEqual(
                int(proc["low_risk_count"]) + int(proc["medium_risk_count"]) + int(proc["high_risk_count"]),
                int(proc["transactions_flagged"]),
            )
            # Check all 5 required output files exist
            for required_key in (
                "suspicious_transactions",
                "risk_classification_report",
                "account_risk_summary",
                "detection_rule_summary",
                "detection_processing_summary",
            ):
                self.assertTrue(res.output_files[required_key].exists())


if __name__ == "__main__":
    unittest.main()
