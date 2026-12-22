# Handover Brief — Member 1 → Member 2 (MySQL Database & SQL Investigation)

Member 1's Python ETL and Data Quality Validation stage is **complete** and passed **11/11 automated pytest checks (`0 FAIL`)**, with **100% unique primary keys**, **100% foreign-key integrity**, and **SHA-256 verified raw data immutability**.

## 1. Files to Load into `Banking_Transaction_System`

| Source CSV (`data/processed/`) | Target Table | Rows | Primary Key | Notes |
|---|---|---:|---|---|
| `cleaned_customers.csv` | `Customers` | 119 | `customer_id` | ISO `registration_date` (`YYYY-MM-DD`); lowercase validated `email`; normalized `phone_number`; title-cased text fields |
| `cleaned_branches.csv` | `Branches` | 11 | `branch_id` | Standardized `branch_name` (`UNIQUE`), `city`, `state`, and `branch_manager` |
| `cleaned_accounts.csv` | `Accounts` | 179 | `account_id` | FK `customer_id → Customers`, FK `branch_name → Branches`; ISO `account_open_date`; 3 negative balances retained (2 `Current` overdrafts + 1 `Savings` review — do **not** add `CHECK (available_balance >= 0)`) |
| `cleaned_transactions.csv` | `Transactions` | 1,523 | `transaction_id` | FK `account_id → Accounts`; ISO `transaction_date` & `transaction_time` (`HH:MM:SS`); 6 valid negative reversal amounts retained (do **not** add `CHECK (transaction_amount > 0)`); `merchant_name` (3 blanks) & `transaction_location` (2 blanks) must be nullable |

> **Do NOT load raw files from `data/raw/`.** All 91 excluded records (`78 INVALID` + `13 INCOMPLETE`) are logged in `data/reports/data_quality_report.csv` solely as an audit trail.

## 2. Exact Column Contracts

- **`cleaned_customers.csv`:** `customer_id`, `customer_name`, `email`, `phone_number`, `city`, `state`, `registration_date`
- **`cleaned_branches.csv`:** `branch_id`, `branch_name`, `city`, `state`, `branch_manager`
- **`cleaned_accounts.csv`:** `account_id`, `customer_id`, `account_type`, `branch_name`, `account_open_date`, `account_status`, `available_balance`
- **`cleaned_transactions.csv`:** `transaction_id`, `account_id`, `transaction_date`, `transaction_time`, `transaction_type`, `transaction_amount`, `transaction_mode`, `merchant_name`, `transaction_location`, `transaction_status`

## 3. Baseline Numbers for Post-Load Verification (Members 2 & 3)

- **Raw → Cleaned → Excluded:**
  - Customers: `134 raw → 119 valid + 15 excluded` (`12 INVALID`, `3 INCOMPLETE`)
  - Branches: `15 raw → 11 valid + 4 excluded` (`3 INVALID`, `1 INCOMPLETE`)
  - Accounts: `196 raw → 179 valid + 17 excluded` (`15 INVALID`, `2 INCOMPLETE`)
  - Transactions: `1,578 raw → 1,523 valid + 55 excluded` (`48 INVALID`, `7 INCOMPLETE`)
- **Status, Type & Mode Breakdown (`cleaned_transactions.csv`):**
  - Statuses: `Success = 1,321`, `Failed = 131`, `Pending = 71`
  - Types: `Debit = 1,009`, `Credit = 514`
  - Modes: `Card = 333`, `UPI = 333`, `ATM = 301`, `IMPS = 283`, `NEFT = 273`
- **Financial Totals (`cleaned_transactions.csv`):**
  - Total Debit (all statuses): **`20,599,664.44`** *(Success only: `18,311,405.98`)*
  - Total Credit (all statuses): **`11,905,294.76`** *(Success only: `10,645,569.60`)*
  - **Total Transaction Amount (all statuses): `32,504,959.20`**
- **Intentional Investigation / Test Signals:**
  - Accounts with **zero transactions** (`14`, for Query #29): `ACC0148`–`ACC0155`, `ACC0174`–`ACC0179`
  - Transactions on `Inactive`/`Blocked` accounts: **`18`** (for Rule R06)
  - High-value transactions (`> 100,000.00`): **`12`** (for Rule R01)
  - Burst account activity: **25+ transactions on `2026-12-20`** (for Incident 04 / R02 / R03)
- **Date Range (`cleaned_transactions.csv`):** `2026-10-01` to `2026-12-22` (3 months: Oct, Nov, Dec 2026 for daily/monthly trends & MoM comparison)

## 4. Synthetic Data Note

The current CSVs in `data/raw/` are **deterministic synthetic hackathon datasets** (not official bank records), generated and committed to `main` because the initial repository contained only `README.md`. If official CSVs arrive later, replace the files in `data/raw/` and rerun:

```bash
pip install -r requirements.txt
python python/etl_pipeline.py
pytest tests/ -v
```

## 5. Evidence & Reports Ready for Downstream Team Members

- `data/reports/data_quality_report.csv` (373 detailed issue & alert rows)
- `data/reports/data_quality_summary.csv` (4 per-dataset summary rows)
- `data/reports/processing_summary.csv` (27 stage telemetry rows, all `SUCCESS`)
- `logs/etl_pipeline.log`
- `documentation/ETL_DOCUMENTATION.md`
- `documentation/DATA_QUALITY_DOCUMENTATION.md`
- `documentation/DATA_DICTIONARY.md`
- `documentation/EXECUTION_GUIDE.md`
- `screenshots/01_etl_pipeline_execution.png` through `04_project_structure_and_outputs.png`
