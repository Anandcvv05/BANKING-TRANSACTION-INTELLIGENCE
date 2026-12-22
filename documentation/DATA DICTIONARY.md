# Data Dictionary – Banking Transaction Intelligence

## 1. Source & Cleaned Dataset Schemas

All cleaned CSV outputs in `data/processed/` use UTF-8 encoding (no BOM), LF line endings, ISO `YYYY-MM-DD` dates, `HH:MM:SS` times, and 2-decimal numeric values for direct MySQL `LOAD DATA` compatibility.

### 1.1 `cleaned_customers.csv` (from `customers.csv`)

| Column | Expected MySQL Type | Key / Constraint | Format / Domain |
|---|---|---|---|
| `customer_id` | `VARCHAR(32)` | `PRIMARY KEY` | Trimmed uppercase unique ID |
| `customer_name` | `VARCHAR(150)` | `NOT NULL` | Standardized title case |
| `email` | `VARCHAR(150)` | `NOT NULL` | Lowercase valid email syntax |
| `phone_number` | `VARCHAR(20)` | Nullable | Normalized digits / `+<cc><digits>` |
| `city` | `VARCHAR(100)` | `NOT NULL` | Standardized title case |
| `state` | `VARCHAR(100)` | `NOT NULL` | Standardized title case |
| `registration_date` | `DATE` | `NOT NULL` | `YYYY-MM-DD` |

### 1.2 `cleaned_branches.csv` (from `branches.csv`)

| Column | Expected MySQL Type | Key / Constraint | Format / Domain |
|---|---|---|---|
| `branch_id` | `VARCHAR(32)` | `PRIMARY KEY` | Trimmed uppercase unique ID |
| `branch_name` | `VARCHAR(150)` | `NOT NULL` | Standardized title case |
| `city` | `VARCHAR(100)` | `NOT NULL` | Standardized title case |
| `state` | `VARCHAR(100)` | `NOT NULL` | Standardized title case |
| `branch_manager` | `VARCHAR(150)` | `NOT NULL` | Standardized title case |

### 1.3 `cleaned_accounts.csv` (from `accounts.csv`)

| Column | Expected MySQL Type | Key / Constraint | Format / Domain |
|---|---|---|---|
| `account_id` | `VARCHAR(32)` | `PRIMARY KEY` | Trimmed uppercase unique ID |
| `customer_id` | `VARCHAR(32)` | `FOREIGN KEY -> Customers(customer_id)` | Trimmed uppercase ID |
| `account_type` | `ENUM('Savings','Current')` | `NOT NULL` | `Savings`, `Current` |
| `branch_name` | `VARCHAR(150)` | `NOT NULL` | Matched against `Branches.branch_name` |
| `account_open_date` | `DATE` | `NOT NULL` | `YYYY-MM-DD` |
| `account_status` | `ENUM('Active','Inactive','Blocked')` | `NOT NULL` | `Active`, `Inactive`, `Blocked` |
| `available_balance` | `DECIMAL(15,2)` | `NOT NULL` | Numeric (`%.2f`) |

*(If the raw `accounts.csv` also includes `branch_id`, it is preserved and validated against `branches.csv`.)*

### 1.4 `cleaned_transactions.csv` (from `transactions.csv`)

| Column | Expected MySQL Type | Key / Constraint | Format / Domain |
|---|---|---|---|
| `transaction_id` | `VARCHAR(32)` | `PRIMARY KEY` | Trimmed uppercase unique ID |
| `account_id` | `VARCHAR(32)` | `FOREIGN KEY -> Accounts(account_id)` | Trimmed uppercase ID |
| `transaction_date` | `DATE` | `NOT NULL` | `YYYY-MM-DD` |
| `transaction_time` | `TIME` | `NOT NULL` | `HH:MM:SS` |
| `transaction_type` | `ENUM('Credit','Debit')` | `NOT NULL` | `Credit`, `Debit` |
| `transaction_amount` | `DECIMAL(15,2)` | `NOT NULL` | Numeric (`%.2f`) |
| `transaction_mode` | `ENUM('UPI','ATM','NEFT','IMPS','Card')` | `NOT NULL` | `UPI`, `ATM`, `NEFT`, `IMPS`, `Card` |
| `merchant_name` | `VARCHAR(200)` | Nullable | Trimmed text |
| `transaction_location` | `VARCHAR(150)` | Nullable | Standardized title case |
| `transaction_status` | `ENUM('Success','Failed','Pending')` | `NOT NULL` | `Success`, `Failed`, `Pending` |

## 2. Report Output Schemas (`data/reports/`)

### 2.1 `data_quality_report.csv`

| Column | Description |
|---|---|
| `dataset_name` | Source dataset (`customers`, `branches`, `accounts`, `transactions`) |
| `record_id` | Primary key value or `ROW_<n>` / `MISSING_ID` |
| `column_name` | Field where the issue or alert occurred |
| `issue_type` | Standardized issue code (e.g., `EXACT_DUPLICATE`, `CONFLICTING_DUPLICATE_ID`, `MISSING_ACCOUNT_REFERENCE`, `POTENTIAL_REVERSAL_AMOUNT`, `HIGH_VALUE_TRANSACTION`) |
| `issue_description` | Human-readable explanation of the finding |
| `severity` | `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, or `INFO` |
| `recommended_action` | Next step for remediation or investigation |
| `record_classification` | Final row status (`VALID`, `INVALID`, or `INCOMPLETE`) |

### 2.2 `data_quality_summary.csv`

| Column | Description |
|---|---|
| `dataset_name` | Dataset name |
| `total_records` | Total rows ingested from raw CSV |
| `valid_records` | Rows classified `VALID` (eligible for cleaned output) |
| `invalid_records` | Rows classified `INVALID` |
| `incomplete_records` | Rows classified `INCOMPLETE` |
| `duplicate_records` | Rows excluded due to exact or conflicting duplicate primary keys |
| `missing_values` | Total missing/blank/sentinel cell occurrences across columns |
| `referential_integrity_issues` | Count of missing or unmatched foreign/branch references |

### 2.3 `processing_summary.csv`

| Column | Description |
|---|---|
| `processing_stage` | Pipeline stage (`EXTRACT`, `EXPLORE`, `VALIDATE`, `CLEAN`, `CLASSIFY`, `GENERATE_REPORTS`, `EXPORT_CLEANED`, `FINAL_SUMMARY`) |
| `dataset_name` | Target dataset or report name |
| `input_records` | Records entering the stage |
| `output_records` | Records exiting the stage |
| `records_rejected` | `input_records - output_records` |
| `processing_status` | `SUCCESS` or failure code |
| `execution_timestamp` | UTC timestamp (`YYYY-MM-DD HH:MM:SS UTC`) |
