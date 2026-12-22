# Member 4 Handover – Power BI Dashboard Integration Guide

**From:** Member 3 (Mission 04 – Suspicious Activity Detection Engine, Rules R01–R07)  
**To:** Member 4 (Mission 05 – Power BI Banking Monitoring Dashboard)  
**Data Lineage:** Member 1 cleaned CSVs (`1,523` txns) / Member 2 MySQL `Banking_Transaction_System` → Member 3 Detection Engine → `member_3_detection/output/*.csv`  
**Latest Run Timestamp:** `2026-12-22 05:58:41 UTC` (Source: `datasets/cleaned`, `0` rows excluded)

---

## 1. Output File Names & Record Counts

All files are UTF-8 encoded CSVs located in **`member_3_detection/output/`**:

| File Name | Granularity | Row Count | Primary Dashboard Use |
| --- | --- | ---: | --- |
| `suspicious_transactions.csv` | 1 row per `(transaction_id, detection_rule)` alert | **151** | Rule distribution, rule-level filtering, drill-through evidence table |
| `risk_classification_report.csv` | 1 row per unique flagged `transaction_id` | **104** | KPI cards (flagged txns, Low/Med/High counts), daily trends, branch & mode charts |
| `account_risk_summary.csv` | 1 row per unique flagged `account_id` | **55** | Top risky accounts table, account risk distribution, per-rule heatmaps |
| `detection_rule_summary.csv` | 1 row per detection rule (`R01`–`R07`) | **7** | Rule summary table, rule weights, rule-to-risk stacked bar chart |
| `detection_processing_summary.csv` | Key-value summary (`metric`, `value`) | **24** | Executive run KPIs, reconciliation checks, data lineage card |
| `data_validation_report.csv` | 1 row per excluded/warning record | **11** | Data quality panel (`0` excluded, `11` documented warnings) |
| `r07_insufficient_history_accounts.csv` | 1 row per account with `<= 3` debit days | **33** | Coverage note for R07 baseline transparency |

*(Pair these with Member 2's exports in `sql_results/*.csv` for portfolio-wide context such as total transactions, total branches, and month-over-month volume.)*

---

## 2. Column Descriptions

### A. `suspicious_transactions.csv` (151 rows — alert-level detail)
| Column | Type | Description |
| --- | --- | --- |
| `transaction_id` | Text | Unique transaction identifier (links to `risk_classification_report`) |
| `account_id` | Text | Account identifier (links to `account_risk_summary`) |
| `transaction_date` | Date | Calendar date (`YYYY-MM-DD`) |
| `transaction_time` | Text/Time | Transaction time (`HH:MM:SS`) |
| `transaction_timestamp` | DateTime | Combined timestamp (`YYYY-MM-DD HH:MM:SS`) |
| `transaction_type` | Text | `Debit` or `Credit` |
| `transaction_amount` | Decimal | Transaction amount in INR (₹) |
| `transaction_mode` | Text | `UPI`, `IMPS`, `Card`, `NEFT`, `ATM` |
| `merchant_name` | Text | Merchant name (may be blank on 3 rapid-UPI rows) |
| `transaction_location` | Text | Transaction city (may be blank on 2 rapid-UPI rows) |
| `transaction_status` | Text | `Success`, `Failed`, `Pending` |
| `account_status` | Text | `Active`, `Inactive`, `Blocked` |
| `customer_id` / `customer_name` | Text | Customer identifier and name |
| `branch_id` / `branch_name` | Text | Home branch ID and name |
| `detection_rule` | Text | Rule code (`R01`–`R07`) |
| `rule_name` | Text | Human-readable rule name |
| `rule_score` | Whole Number | Points contributed by this rule |
| `risk_score` | Whole Number | Combined transaction score across all unique rules triggered |
| `risk_category` | Text | `Low Risk`, `Medium Risk`, or `High Risk` |
| `reason_for_flagging` | Text | Audit-ready explanation with metrics & thresholds |
| `rule_metric_value` | Text | Key numeric/status metric for the rule (amount, count, km, status) |
| `related_transaction_ids` | Text | Semicolon-delimited related transaction IDs (R02/R04/R05/R07) |

### B. `risk_classification_report.csv` (104 rows — unique flagged transactions)
Contains the same transaction, customer, branch, amount, mode, location, and status columns as above, plus:
- `triggered_rules` (Text): Comma-separated unique rules (e.g., `R02, R05, R07`)
- `rule_count` (Whole Number): Number of distinct rules triggered
- `risk_score` (Whole Number): Combined score (deduplicated per rule)
- `risk_category` (Text): `Low Risk` / `Medium Risk` / `High Risk`
- `reason_for_flagging` (Text): Pipe-delimited combined explanations

### C. `account_risk_summary.csv` (55 rows — account-level summary)
- `account_id`, `customer_id`, `customer_name`, `branch_id`, `branch_name`, `account_status`
- `account_risk_score` (Whole Number): Sum of weights of unique rules triggered on the account
- `account_risk_category` (Text): `Low Risk` / `Medium Risk` / `High Risk`
- `max_txn_risk_score` (Whole Number): Highest single-transaction risk score on the account
- `flagged_txn_count` (Whole Number): Unique flagged transactions
- `total_alert_count` (Whole Number): Total `(txn, rule)` alert rows
- `rules_triggered` (Text): Unique rule list on the account
- `r01_alerts` .. `r07_alerts` (Whole Number): Alert count per rule
- `total_flagged_amount` (Decimal): Sum of absolute amounts of unique flagged transactions
- `first_flagged_date` / `latest_flagged_date` (Date): First and last flagged transaction date
- `risk_explanation` (Text): Plain-English breakdown of the account's score

### D. `detection_rule_summary.csv` (7 rows)
`detection_rule`, `rule_name`, `description`, `rule_weight`, `alert_count`, `unique_transactions_flagged`, `unique_accounts_flagged`, `total_amount_involved`, `low_risk_txns`, `medium_risk_txns`, `high_risk_txns`.

### E. `detection_processing_summary.csv` (24 rows)
`metric`, `value` — tidy key-value table containing every pipeline KPI and lineage metadata.

---

## 3. Detection Rule Definitions & Risk Classification Logic

| Rule ID | Rule Name | Trigger Condition | Points |
| --- | --- | --- | ---: |
| **R01** | High-Value Transaction | `transaction_amount > ₹1,00,000` | 2 |
| **R02** | Multiple Transactions Within 10 Minutes | `>= 2` transactions by same account in rolling 10-min window | 2 |
| **R03** | High Daily Transaction Volume | `> 10` transactions by same account in one calendar day | 2 |
| **R04** | Distant Locations Within Short Time | Consecutive txns `> 100 km` apart (Haversine) within `60 min` | 3 |
| **R05** | Repeated Failures Followed by Success | `>= 3` Failed txns followed by `1` Success within `60 min` | 3 |
| **R06** | Inactive or Blocked Account Transaction | Transaction on `Inactive` or `Blocked` account | 5 |
| **R07** | Unusually High Debit Activity | Daily debit `> prior_mean + (3 × prior_std)` (min 3 prior debit days) | 3 |

**Risk Categories (initial investigation priorities — not validated fraud probabilities):**
- **Low Risk:** `1–2` points
- **Medium Risk:** `3–4` points
- **High Risk:** `5+` points

Each rule is counted **at most once per transaction** (and once per account for `account_risk_score`).

---

## 4. Verified Baseline Counts (for Power BI Validation)

Check these totals immediately after importing into Power BI:

- **Total Transactions Examined:** `1,523` (`0` excluded, `11` warnings)
- **Unique Flagged Transactions:** `104` (date range: `2026-10-03` to `2026-12-22`)
  - `Low Risk`: **19** | `Medium Risk`: **49** | `High Risk`: **36**
- **Total Rule Alerts:** `151` (`R01=12`, `R02=48`, `R03=25`, `R04=11`, `R05=4`, `R06=18`, `R07=33`)
- **Unique Flagged Accounts:** `55`
  - `Low Risk`: **4** | `Medium Risk`: **19** | `High Risk`: **32**
- **Flagged Transactions by Mode:** `UPI=45`, `IMPS=17`, `Card=17`, `NEFT=14`, `ATM=11`
- **Flagged Transactions by Branch (Top 5):**
  1. `BR002` Andheri West: **36** (7 High Risk, 7 accounts)
  2. `BR005` Chennai Anna Nagar: **12** (3 High Risk, 6 accounts)
  3. `BR008` New Delhi Connaught Place: **10** (4 High Risk, 7 accounts)
  4. `BR007` Kochi Central: **9** (1 High Risk, 7 accounts)
  5. `BR011` Jaipur Malviya Nagar: **8** (2 High Risk, 5 accounts)

---

## 5. Instructions for Importing CSV Files into Power BI

1. Open **Power BI Desktop** → **Get Data** → **Text/CSV**.
2. Import all 5 core files from `member_3_detection/output/`:
   - `suspicious_transactions.csv`
   - `risk_classification_report.csv`
   - `account_risk_summary.csv`
   - `detection_rule_summary.csv`
   - `detection_processing_summary.csv`
   *(Optional: also import `data_validation_report.csv` and `r07_insufficient_history_accounts.csv` for a Data Quality page.)*
3. In **Power Query Editor**, verify:
   - Encoding = `65001: Unicode (UTF-8)` (preserves `₹` symbols).
   - `transaction_date`, `first_flagged_date`, `latest_flagged_date` → **Date**.
   - `transaction_timestamp` → **Date/Time**.
   - `transaction_amount`, `total_flagged_amount`, `total_amount_involved` → **Fixed decimal number** (or Decimal number).
   - `risk_score`, `account_risk_score`, `rule_score`, `rule_count`, `flagged_txn_count`, `alert_count` → **Whole Number**.
4. Configure **Model Relationships** (star-friendly):
   - `risk_classification_report[transaction_id]` **1 → \*** `suspicious_transactions[transaction_id]`
   - `account_risk_summary[account_id]` **1 → \*** `risk_classification_report[account_id]`
   - `detection_rule_summary[detection_rule]` **1 → \*** `suspicious_transactions[detection_rule]`
   - *(Optional)* Create a `Calendar` Date table linked to `risk_classification_report[transaction_date]`.

### Recommended Visuals & Slicers
- **KPI Cards:** Total Flagged Transactions (`104`), High-Risk Transactions (`36`), Medium-Risk (`49`), Low-Risk (`19`), Unique Flagged Accounts (`55`), Total Rule Alerts (`151`).
- **Bar Chart:** Detection Rule Distribution (`detection_rule_summary[detection_rule]` vs `alert_count`, stacked by risk level).
- **Line / Area Chart:** Daily Suspicious Activity Trend (`risk_classification_report[transaction_date]` vs count of `transaction_id`).
- **Clustered Bar Chart:** Branch-wise Suspicious Activity (`branch_name` vs flagged txn count, legend `risk_category`).
- **Table:** Top Risky Accounts (`account_risk_summary` sorted by `account_risk_score` desc).
- **Drill-Through Table:** Evidence Ledger (`suspicious_transactions` showing `transaction_id`, `detection_rule`, `reason_for_flagging`, `related_transaction_ids`).
- **Slicers:** `risk_category`, `transaction_mode`, `branch_name`, `detection_rule`, and `transaction_date`.

### Useful Sample DAX Measures
```dax
Total Suspicious Txns = DISTINCTCOUNT(risk_classification_report[transaction_id])
High Risk Txns = CALCULATE([Total Suspicious Txns], risk_classification_report[risk_category] = "High Risk")
Medium Risk Txns = CALCULATE([Total Suspicious Txns], risk_classification_report[risk_category] = "Medium Risk")
Low Risk Txns = CALCULATE([Total Suspicious Txns], risk_classification_report[risk_category] = "Low Risk")
Total Rule Alerts = COUNTROWS(suspicious_transactions)
```

> **Double-Counting Tip:** Always count **unique transactions** from `risk_classification_report` (104 rows), **not** `suspicious_transactions` (151 rows), unless intentionally displaying rule-level alert counts.

---

## 6. Refresh Instructions

Whenever updated banking data arrives or thresholds change in `member_3_detection/config.py`:

1. Re-run the detection engine from the repository root:
   ```powershell
   # Uses MySQL read-only if configured in .env, otherwise cleaned CSVs
   python -m member_3_detection.main --source auto
   ```
2. Verify updated counts in `member_3_detection/output/detection_processing_summary.csv`.
3. In **Power BI Desktop**, click **Home → Refresh**.
4. *(Optional)* If you move the folder to another machine, update the CSV folder path via **Transform Data → Data Source Settings → Change Source** (recommended: store the folder path in a single Power Query Parameter `OutputFolderPath`).
