# Banking Transaction Intelligence System — Member 3 (Suspicious Activity Detection Engine)

**Role:** Member 3 — Mission 04 (Suspicious Activity Detection Engine, Rules R01–R07)  
**Upstream Integration:** Member 1 cleaned CSV datasets (`datasets/cleaned/`) & Member 2 MySQL database (`Banking_Transaction_System`, view `vw_transaction_investigation`)  
**Downstream Integration:** Member 4 Power BI Dashboard (see [../MEMBER_4_HANDOVER.md](../MEMBER_4_HANDOVER.md))

---

## 1. Project Overview

This module implements a modular, configurable Python transaction-monitoring engine that evaluates banking transactions against seven suspicious activity rules (**R01–R07**), scores and classifies investigation priority (**Low Risk**, **Medium Risk**, **High Risk**), preserves complete rule-level audit evidence, validates inputs without silent dropping, and exports Power BI–ready CSV reports.

> **Important Note:** Risk scores are **initial investigation priorities** based on team-configured rule weights—they are **not** statistically validated probabilities of fraud.

---

## 2. Technology Stack

- **Python 3.11+** (verified on Python `3.13.7`)
- **Pandas** (`>=2.2.0`) & **NumPy** (`>=1.26.0`) — vectorized grouping, rolling windows, statistical baselines
- **SQLAlchemy** (`>=2.0.0`) — read-only database integration layer
- **PyMySQL** (`>=1.1.0`) or **mysql-connector-python** (`>=8.0.33`) — auto-detected MySQL DBAPI driver
- **python-dotenv** (`>=1.0.0`) — environment-variable credential loading
- **unittest / pytest** (`>=8.0.0`) — automated unit and integration test suite

*(Scikit-learn is intentionally omitted because deterministic rules + expanding statistical z-score baselines solve R01–R07 transparently without black-box overhead.)*

---

## 3. System Architecture

```text
member_3_detection/
├── config.py                     # Thresholds, risk weights, bands, city coords, env vars
├── database_connection.py        # Read-only SQLAlchemy engine (mysqlconnector / pymysql)
├── data_loader.py                # Queries vw_transaction_investigation (or CSV fallback)
├── data_validator.py             # Schema & record checks; quarantines invalid rows
├── detection_rules.py            # Orchestrator executing R01–R07 & deduplicating hits
├── risk_classification.py        # Combines unique rule scores -> Low / Medium / High Risk
├── suspicious_activity_engine.py # End-to-end pipeline class
├── report_generator.py           # Exports all 5 required + 2 supporting CSV reports
├── main.py                       # CLI entry point (--source auto|mysql|csv)
├── rules/
│   ├── rule_r01.py               # High-Value Transaction (> ₹1,00,000)
│   ├── rule_r02.py               # Multiple Transactions Within 10 Minutes
│   ├── rule_r03.py               # More Than 10 Transactions Per Day
│   ├── rule_r04.py               # Distant Locations Within Short Time (Haversine)
│   ├── rule_r05.py               # Repeated Failed Transactions Followed by Success
│   ├── rule_r06.py               # Transactions From Inactive or Blocked Accounts
│   └── rule_r07.py               # Unusually High Daily Debit (past-only mean + 3×std)
├── output/
│   ├── suspicious_transactions.csv
│   ├── risk_classification_report.csv
│   ├── account_risk_summary.csv
│   ├── detection_rule_summary.csv
│   ├── detection_processing_summary.csv
│   ├── data_validation_report.csv
│   └── r07_insufficient_history_accounts.csv
├── tests/
│   └── test_detection_rules.py
├── requirements.txt
└── README.md
```

```mermaid
flowchart LR
    DB["MySQL: Banking_Transaction_System\n(vw_transaction_investigation, read-only)"] --> Loader["data_loader.py"]
    CSV["Fallback: datasets/cleaned/*.csv\n(Member 1 untouched)"] --> Loader
    Loader --> Val["data_validator.py"]
    Val --> Rules["detection_rules.py\n(R01–R07)"]
    Rules --> Risk["risk_classification.py"]
    Risk --> Rep["report_generator.py\n(output/*.csv)"]
    Rep --> BI["Member 4: Power BI Dashboard"]
```

---

## 4. Database Connection (Read-Only)

Member 3 reuses Member 2's existing `Banking_Transaction_System` schema and `vw_transaction_investigation` view via the least-privilege `bti_detector_ro` user (`SELECT`-only).

1. Copy `.env.example` in the repository root to `.env` (**never commit `.env`**):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Configure:
   ```env
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_NAME=Banking_Transaction_System
   DB_READONLY_USER=bti_detector_ro
   DB_READONLY_PASSWORD=<shared_out_of_band>
   ```
3. Verify read-only connectivity:
   ```powershell
   python -m member_3_detection.main --test-connection
   ```

- Driver auto-selection uses `mysql-connector-python` if installed, otherwise falls back seamlessly to `PyMySQL`.
- If `vw_transaction_investigation` is missing, `data_loader.py` falls back to a read-only 4-table `LEFT JOIN` across `Transactions`, `Accounts`, `Customers`, and `Branches`.
- If MySQL is offline or credentials do not match the local MySQL instance, `--source auto` logs a warning and cleanly falls back to Member 1's untouched cleaned CSVs (`datasets/cleaned/cleaned_*.csv`).

**Note on this build environment:** Local port `127.0.0.1:3306` responded with MySQL error `1045 Access denied for user 'bti_detector_ro'@'localhost'` (Member 2's database instance lives on Member 2's local MySQL server). Therefore, the committed reports in `member_3_detection/output/` were generated from Member 1's untouched `datasets/cleaned/*.csv` files (which Member 2 verified match `Banking_Transaction_System` row-for-row: `119 / 11 / 179 / 1,523`).

---

## 5. Installation

From the repository root:

```powershell
python -m pip install -r member_3_detection/requirements.txt
```

---

## 6. Configuration

All thresholds and weights are centralized in [`config.py`](config.py) (and several support environment-variable overrides):

| Setting | Default | Description |
| --- | --- | --- |
| `R01_HIGH_VALUE_THRESHOLD` | `100000.0` | ₹1,00,000 high-value threshold |
| `R02_WINDOW_MINUTES` | `10` | Rolling velocity window in minutes |
| `R02_MIN_TXN_COUNT` | `2` | Minimum transactions in window to flag |
| `R03_MAX_DAILY_TXNS` | `10` | Daily transaction count threshold (`> 10`) |
| `R04_MAX_TIME_MINUTES` | `60` | Maximum gap between consecutive transactions |
| `R04_MIN_DISTANCE_KM` | `100.0` | Minimum Haversine distance (km) |
| `R05_MIN_FAILED_COUNT` | `3` | Minimum failed attempts preceding a success |
| `R05_WINDOW_MINUTES` | `60` | Observation window for failure-to-success burst |
| `R06_FLAGGED_ACCOUNT_STATUSES` | `("Inactive", "Blocked")` | Non-active statuses flagged |
| `R07_STD_MULTIPLIER` | `3.0` | Multiplier `k` in `mean + k × std` |
| `R07_MIN_HISTORY_DAYS` | `3` | Minimum strictly prior debit days required |
| `EXCLUDE_NEGATIVE_REFUNDS_IN_VELOCITY` | `True` | Excludes negative refund credits from R02/R03/R04 |

---

## 7. Execution Instructions

From the repository root:

```powershell
# Auto mode (tries read-only MySQL first, cleanly falls back to cleaned CSVs)
python -m member_3_detection.main

# Strict MySQL read-only mode (exits non-zero if DB unreachable)
python -m member_3_detection.main --source mysql

# Offline CSV mode using Member 1's untouched cleaned datasets
python -m member_3_detection.main --source csv

# Test MySQL read-only connection only
python -m member_3_detection.main --test-connection
```

---

## 8. Detection Rule Explanations

| Rule | Name | Logic | Weight |
| --- | --- | --- | ---: |
| **R01** | High-Value Transaction | Flags positive transactions where `transaction_amount > ₹1,00,000` (all statuses included; status stated in reason). | 2 |
| **R02** | Multiple Transactions Within 10 Minutes | Per-account two-pointer rolling 10-minute window flagging every transaction participating in a burst of `>= 2` transactions. Never mixes accounts. | 2 |
| **R03** | More Than 10 Transactions Per Day | Groups by `(account_id, transaction_date)` and flags all transactions on days with `count > 10`. | 2 |
| **R04** | Distant Locations Within Short Time | Chronologically compares consecutive transactions per account using the **Haversine formula** (explicit `lat/lon` if present, otherwise documented WGS84 centers for all 11 dataset cities). Flags only if `distance > 100 km` and `time <= 60 min`. Skips `NULL`/unmapped cities safely. | 3 |
| **R05** | Repeated Failures Followed by Success | Tracks per-account `Failed` attempts inside a 60-minute window; when `>= 3` failures precede a `Success`, flags both the `Success` and all related `Failed` transactions with cross-referenced IDs, then resets the buffer. | 3 |
| **R06** | Inactive or Blocked Account Transaction | Flags every transaction (regardless of status or sign) belonging to `Inactive` or `Blocked` accounts. Never flags `Active` accounts. | 5 |
| **R07** | Unusually High Debit Activity | Aggregates daily positive debits per account. Evaluates each day strictly against prior debit days (`date < current_date`, zero future leakage). Flags days where `daily_debit > mean + (3 × std)` (`ddof=1`). Accounts with `<= 3` total debit days are logged separately in `r07_insufficient_history_accounts.csv`. | 3 |

---

## 9. Risk Scoring Methodology

- Each unique `(transaction_id, detection_rule)` pair is kept **once** (no rule is ever double-counted for the same transaction).
- Transaction-level `risk_score` = sum of weights of unique triggered rules on that transaction.
- Account-level `account_risk_score` = sum of weights of unique triggered rules across that account's flagged transactions.
- Classification bands:
  - **1–2 points:** `Low Risk`
  - **3–4 points:** `Medium Risk`
  - **5+ points:** `High Risk`

---

## 10. Output Reports & Verified Run Results

Generated from `1,523` cleaned transactions (`0` excluded, `11` documented warnings):

| Output File | Rows | Purpose |
| --- | ---: | --- |
| `output/suspicious_transactions.csv` | 151 | Long-format alert ledger (one row per unique `transaction_id × detection_rule`), preserving every rule's evidence plus customer/branch metadata. |
| `output/risk_classification_report.csv` | 104 | One row per unique flagged transaction with combined `risk_score`, `risk_category`, `triggered_rules`, and merged explanation. |
| `output/account_risk_summary.csv` | 55 | One row per flagged account with `account_risk_score`, `account_risk_category`, per-rule alert counts (`r01_alerts`–`r07_alerts`), and explanation. |
| `output/detection_rule_summary.csv` | 7 | Summary metrics for R01–R07 (alert count, unique txns/accounts, risk-band split, total amount). |
| `output/detection_processing_summary.csv` | 24 | Complete pipeline KPIs (total examined, flagged, rule counts, risk counts, data source, UTC timestamp). |
| `output/data_validation_report.csv` | 11 | Excluded rows (0) + non-fatal warnings (6 negative refunds, 2 missing locations, 3 missing merchants). |
| `output/r07_insufficient_history_accounts.csv` | 33 | Accounts with `<= 3` active debit days, tracked separately from R07 alerts. |

### Verified Counts
- **Transactions Flagged:** `104` (`Low Risk`: `19`, `Medium Risk`: `49`, `High Risk`: `36`)
- **Unique Accounts Flagged:** `55` (`Low Risk`: `4`, `Medium Risk`: `19`, `High Risk`: `32`)
- **Alerts by Rule:** `R01=12`, `R02=48`, `R03=25`, `R04=11`, `R05=4`, `R06=18`, `R07=33` (total `151`)
- **Top Flagged Accounts:** `ACC0010` (`Pune Camp`, score `10`, High Risk: `R01, R02, R05, R07`) and `ACC0005` (`Andheri West`, score `9`, High Risk: `R01, R02, R03, R07`)

---

## 11. Testing Instructions

Run all 13 unit & integration tests with either `unittest` or `pytest`:

```powershell
# Using built-in unittest (no extra install required)
python -m unittest discover -s member_3_detection/tests -v

# Or with pytest (after installing requirements.txt)
pytest member_3_detection/tests -v
```

Test coverage includes:
- Individual tests for **R01–R07** (including boundaries, cross-account isolation, Haversine accuracy, explicit lat/lon support, window pruning, buffer reset, zero future leakage, and insufficient history separation).
- Clean non-suspicious traffic (`0` alerts).
- Missing/invalid field quarantine and duplicate `transaction_id` handling.
- Multi-rule score combination and deduplication of duplicate rule alerts.
- Empty dataset handling.
- Full integration test against Member 1's untouched cleaned CSV datasets.

**Latest Verified Result:** `13 / 13` tests **OK** (`1.064s`).

---

## 12. Known Limitations

1. **City-center coordinates for R04:** The dataset supplies city names rather than transaction-level GPS coordinates. R04 uses documented WGS84 approximate city-center coordinates for all 11 cities; intra-city distant hops are not detected.
2. **Expanding baseline sensitivity in R07:** Because R07 computes an unclipped expanding mean/std from prior debit days, an extreme spike on one day (e.g., `ACC0005` debiting ₹2,01,144 on `2026-12-18`) widens subsequent variance so a smaller burst two days later (`2026-12-20`, ₹1,21,730.55) does not exceed `mean + 3 × std`.
3. **Short observation window (83 days):** `33` active debit accounts had `<= 3` debit days and are separated into `r07_insufficient_history_accounts.csv`.
4. **Negative refund credits excluded from velocity/travel rules:** Six documented negative refund/reversal Credit rows (`TXN001525`–`TXN001530`) are intentionally excluded from R02/R03/R04 to avoid false impossible-travel alerts on simultaneous refund batch timestamps.
5. **Local MySQL credentials:** Running `--source mysql` requires access to Member 2's MySQL instance with the matching `bti_detector_ro` password configured in `.env`.

---

## 13. Execution Screenshots Checklist

Capture these screenshots for final hackathon submission:

1. **Project Structure:** Folder view showing `member_3_detection/`, `rules/`, `output/`, `tests/`, and `MEMBER_4_HANDOVER.md`.
2. **MySQL Read-Only Test:** Terminal output of `python -m member_3_detection.main --test-connection` (with `bti_detector_ro` connected on Member 2's MySQL host, or documenting CSV fallback).
3. **Detection Engine Execution:** Terminal output of `python -m member_3_detection.main --source csv` (or `--source auto`) showing all processing counts, rule summary table, and top 10 flagged accounts.
4. **Automated Test Results:** Terminal output of `python -m unittest discover -s member_3_detection/tests -v` showing `13/13 OK`.
5. **Output CSV Reports:** Preview of `suspicious_transactions.csv`, `risk_classification_report.csv`, `account_risk_summary.csv`, `detection_rule_summary.csv`, and `detection_processing_summary.csv` in Excel/VS Code.
6. **Validation & Insufficient History Reports:** Preview of `data_validation_report.csv` (`0` excluded, `11` documented warnings) and `r07_insufficient_history_accounts.csv` (`33` accounts).
7. **GitHub Commit / Push:** Repository page showing Member 3 deliverables pushed cleanly with `.env` excluded.
