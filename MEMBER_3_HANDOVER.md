# Member 3 Handover – Database Integration Guide

**From:** Member 2 (Mission 02 – MySQL Database Design & Mission 03 – SQL Investigation)  
**To:** Member 3 (Mission 04 – Suspicious Activity Detection Engine, Rules R01–R07)  
**Database Engine:** MySQL Community Server `8.0.46` (InnoDB, `utf8mb4_unicode_ci`)  
**Verified Status:** `12/12` checks **PASS** (see [database_verification_report.md](reports/database_verification_report.md))

---

## 1. Database Name

- **Database Name:** `Banking_Transaction_System`  
  *(Note: On Windows MySQL 8.0 with `lower_case_table_names=1`, `information_schema` stores identifiers in lowercase: `banking_transaction_system`.)*
- **Host / Port:** `127.0.0.1:3306` (also granted on `localhost`)

---

## 2. Tables & Relationships

| Table Name | Role | Primary Key | Foreign Keys | Row Count |
| --- | --- | --- | --- | ---: |
| `Customers` | Customer master data | `customer_id` | — | 119 |
| `Branches` | Branch master data | `branch_id` (`branch_name` `UNIQUE`) | — | 11 |
| `Accounts` | Customer bank accounts | `account_id` | `customer_id` → `Customers(customer_id)`, `branch_name` → `Branches(branch_name)` | 179 |
| `Transactions` | Financial transaction ledger | `transaction_id` | `account_id` → `Accounts(account_id)` | 1,523 |
| `load_rejected_records` | Quarantine table for rejected rows | `rejection_id` (`AUTO_INCREMENT`) | — | 0 |
| `load_audit_log` | ETL execution audit history | `log_id` (`AUTO_INCREMENT`) | — | 8 (2 runs × 4 datasets) |

```mermaid
erDiagram
    Customers ||--o{ Accounts : "owns (customer_id)"
    Branches  ||--o{ Accounts : "hosts (branch_name)"
    Accounts  ||--o{ Transactions : "generates (account_id)"
```

> **Schema Design Note:** Member 1's `cleaned_accounts.csv` links to branches via `branch_name` rather than `branch_id`. `Branches.branch_name` enforces a `UNIQUE` index so `Accounts.branch_name` carries a strict InnoDB foreign key without altering Member 1's original cleaned CSVs.

---

## 3. Column Names & Data Types

### `Customers`
| Column | MySQL Type | Nullable | Constraints / Keys |
| --- | --- | --- | --- |
| `customer_id` | `VARCHAR(32)` | NO | `PRIMARY KEY` |
| `customer_name` | `VARCHAR(150)` | NO | |
| `email` | `VARCHAR(150)` | NO | `UNIQUE` |
| `phone_number` | `VARCHAR(20)` | YES | `UNIQUE` |
| `city` | `VARCHAR(100)` | NO | Indexed with `state` |
| `state` | `VARCHAR(100)` | NO | |
| `registration_date` | `DATE` | NO | `YYYY-MM-DD` |
| `created_at` | `TIMESTAMP` | NO | Default `CURRENT_TIMESTAMP` |

### `Branches`
| Column | MySQL Type | Nullable | Constraints / Keys |
| --- | --- | --- | --- |
| `branch_id` | `VARCHAR(32)` | NO | `PRIMARY KEY` |
| `branch_name` | `VARCHAR(150)` | NO | `UNIQUE` |
| `city` | `VARCHAR(100)` | NO | Indexed with `state` |
| `state` | `VARCHAR(100)` | NO | |
| `branch_manager` | `VARCHAR(150)` | NO | |
| `created_at` | `TIMESTAMP` | NO | Default `CURRENT_TIMESTAMP` |

### `Accounts`
| Column | MySQL Type | Nullable | Constraints / Keys |
| --- | --- | --- | --- |
| `account_id` | `VARCHAR(32)` | NO | `PRIMARY KEY` |
| `customer_id` | `VARCHAR(32)` | NO | `FK -> Customers(customer_id)` |
| `account_type` | `VARCHAR(20)` | NO | `CHECK (account_type IN ('Savings','Current'))` |
| `branch_name` | `VARCHAR(150)` | NO | `FK -> Branches(branch_name)` |
| `account_open_date` | `DATE` | NO | `YYYY-MM-DD` |
| `account_status` | `VARCHAR(20)` | NO | `CHECK (account_status IN ('Active','Inactive','Blocked'))` |
| `available_balance` | `DECIMAL(15,2)` | NO | Negative balances permitted for documented overdrafts |
| `created_at` | `TIMESTAMP` | NO | Default `CURRENT_TIMESTAMP` |

### `Transactions`
| Column | MySQL Type | Nullable | Constraints / Keys |
| --- | --- | --- | --- |
| `transaction_id` | `VARCHAR(32)` | NO | `PRIMARY KEY` |
| `account_id` | `VARCHAR(32)` | NO | `FK -> Accounts(account_id)` |
| `transaction_date` | `DATE` | NO | `YYYY-MM-DD` |
| `transaction_time` | `TIME` | NO | `HH:MM:SS` |
| `transaction_type` | `VARCHAR(20)` | NO | `CHECK (transaction_type IN ('Credit','Debit'))` |
| `transaction_amount` | `DECIMAL(15,2)` | NO | `CHECK (transaction_amount <> 0)` |
| `transaction_mode` | `VARCHAR(20)` | NO | `CHECK (transaction_mode IN ('UPI','ATM','NEFT','IMPS','Card'))` |
| `merchant_name` | `VARCHAR(200)` | YES | 3 `NULL` rows preserved (`TXN001562`, `TXN001564`, `TXN001566`) |
| `transaction_location` | `VARCHAR(150)` | YES | 2 `NULL` rows preserved (`TXN001563`, `TXN001565`) |
| `transaction_status` | `VARCHAR(20)` | NO | `CHECK (transaction_status IN ('Success','Failed','Pending'))` |
| `created_at` | `TIMESTAMP` | NO | Default `CURRENT_TIMESTAMP` |

All 12 required handover columns (`transaction_id`, `account_id`, `transaction_date`, `transaction_time`, `transaction_type`, `transaction_amount`, `transaction_mode`, `transaction_location`, `transaction_status`, `account_status`, `customer_id`, `branch_name`) match their exact database names with zero renaming needed.

---

## 4. Integration View Definition

View name: **`vw_transaction_investigation`** (defined in [member_2_sql/create_tables.sql](member_2_sql/create_tables.sql)):

```sql
CREATE OR REPLACE VIEW `vw_transaction_investigation` AS
SELECT
    t.`transaction_id`,
    t.`account_id`,
    t.`transaction_date`,
    t.`transaction_time`,
    TIMESTAMP(t.`transaction_date`, t.`transaction_time`) AS `transaction_timestamp`,
    t.`transaction_type`,
    t.`transaction_amount`,
    t.`transaction_mode`,
    t.`merchant_name`,
    t.`transaction_location`,
    t.`transaction_status`,
    a.`account_type`,
    a.`account_status`,
    a.`account_open_date`,
    a.`available_balance`,
    c.`customer_id`,
    c.`customer_name`,
    c.`city`  AS `customer_city`,
    c.`state` AS `customer_state`,
    b.`branch_id`,
    b.`branch_name`,
    b.`city`  AS `branch_city`,
    b.`state` AS `branch_state`
FROM `Transactions` t
LEFT JOIN `Accounts`  a ON t.`account_id`  = a.`account_id`
LEFT JOIN `Customers` c ON a.`customer_id` = c.`customer_id`
LEFT JOIN `Branches`  b ON a.`branch_name` = b.`branch_name`;
```

**Python Driver Tip:** `mysql-connector-python` returns `TIME` columns as `datetime.timedelta`. Use the provided `transaction_timestamp` column (`DATETIME`) for window/velocity comparisons (R02/R03/R04), or convert `transaction_time` explicitly via `str(val)`.

---

## 5. Database Connection Instructions (Read-Only)

Never use `root` credentials in Member 3's engine. Share the `bti_detector_ro` password securely out-of-band (never via Git or chat) and put it in Member 3's local `.env`:

```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=Banking_Transaction_System
DB_READONLY_USER=bti_detector_ro
DB_READONLY_PASSWORD=<shared_out_of_band>
```

### Python Example (Pandas + SQLAlchemy)
```python
import os
from urllib.parse import quote_plus
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()
user = quote_plus(os.getenv("DB_READONLY_USER", "bti_detector_ro"))
pw = quote_plus(os.environ["DB_READONLY_PASSWORD"])
host = os.getenv("DB_HOST", "127.0.0.1")
port = os.getenv("DB_PORT", "3306")
db = os.getenv("DB_NAME", "Banking_Transaction_System")

engine = create_engine(f"mysql+mysqlconnector://{user}:{pw}@{host}:{port}/{db}?charset=utf8mb4")
df = pd.read_sql("SELECT * FROM vw_transaction_investigation ORDER BY transaction_timestamp", engine)
```

Or reuse `get_mysql_connection(include_database=True, readonly=True)` / `get_sqlalchemy_engine(readonly=True)` directly from [member_2_sql/db_connection.py](member_2_sql/db_connection.py).

---

## 6. Read-Only User Setup Instructions

The read-only user **`bti_detector_ro`** is already provisioned and verified on both `localhost` and `127.0.0.1` using [member_2_sql/setup_readonly_user.py](member_2_sql/setup_readonly_user.py) (SQL template: [member_2_sql/create_readonly_user.sql](member_2_sql/create_readonly_user.sql)).

Verified grants:
```sql
GRANT USAGE ON *.* TO `bti_detector_ro`@`localhost`;
GRANT SELECT ON `banking_transaction_system`.`accounts` TO `bti_detector_ro`@`localhost`;
GRANT SELECT ON `banking_transaction_system`.`branches` TO `bti_detector_ro`@`localhost`;
GRANT SELECT ON `banking_transaction_system`.`customers` TO `bti_detector_ro`@`localhost`;
GRANT SELECT ON `banking_transaction_system`.`transactions` TO `bti_detector_ro`@`localhost`;
GRANT SELECT ON `banking_transaction_system`.`vw_transaction_investigation` TO `bti_detector_ro`@`localhost`;
```

Write/delete access was verified **denied** (`DELETE` blocked with MySQL privilege error).

---

## 7. Example SQL Query

```sql
SELECT
    transaction_id,
    account_id,
    transaction_date,
    TIME_FORMAT(transaction_time, '%H:%i:%s') AS transaction_time,
    transaction_timestamp,
    transaction_type,
    transaction_amount,
    transaction_mode,
    merchant_name,
    transaction_location,
    transaction_status,
    account_status,
    customer_id,
    customer_city,
    branch_name
FROM `vw_transaction_investigation`
ORDER BY transaction_timestamp ASC, transaction_id ASC;
```

Sample verified rows returned via `bti_detector_ro`:
- `TXN000001 | ACC0141 | 2026-11-30 | Debit | 2552.15 | IMPS | Mumbai | Success | Active | CUST0022 | Bengaluru Mg Road`
- `TXN000002 | ACC0019 | 2026-11-19 | Credit | 13048.17 | NEFT | Bengaluru | Success | Active | CUST0019 | Chennai Anna Nagar`
- `TXN000003 | ACC0003 | 2026-10-21 | Credit | 11107.84 | Card | Lucknow | Success | Active | CUST0003 | New Delhi Connaught Place`

---

## 8. Record Counts & Data Validation Status

| Check | Verified Result |
| --- | --- |
| `Customers` | 119 / 119 loaded (0 rejected) |
| `Branches` | 11 / 11 loaded (0 rejected) |
| `Accounts` | 179 / 179 loaded (0 rejected) |
| `Transactions` | 1,523 / 1,523 loaded (0 rejected) |
| `vw_transaction_investigation` | 1,523 rows (0 NULL `account_status`) |
| Date coverage | `2026-10-01` to `2026-12-22` (83 active days) |
| Orphan foreign keys | 0 across all 3 FK relationships |
| Duplicate PK & CHECK tests | Both verified blocked (MySQL errno `1062` & `3819`) |
| Idempotent reload test | Run 2 (`LOAD_20261222_051241_6a2214`): 0 inserted, 0 rejected, `SKIPPED_ALREADY_LOADED` |
| Read-only user test | `SELECT` returned 1,523 rows; `DELETE` denied |

---

## 9. Known Data-Quality Limitations (Relevant to R01–R07)

1. **Refund/reversal negative amounts (6 rows):** `TXN001525`–`TXN001530` are valid `Credit` refunds/reversals/cashbacks carrying negative `transaction_amount` (`-1328.40` to `-4157.73`, sum `-13321.14`). Filter `transaction_amount > 0` when evaluating spend/velocity rules that shouldn't count refunds as positive flow.
2. **Optional `NULL` fields (5 rows):** `TXN001562`–`TXN001566` (all `ACC0004`, `2026-12-21` 14:00–14:04, ₹650 UPI debits) have `merchant_name = NULL` (3 rows) or `transaction_location = NULL` (2 rows). Handle `NULL` safely in location/merchant rules.
3. **Transactions on non-Active accounts (18 rows):** Retained intentionally for Rule R06 (`Inactive`: 15 transactions; `Blocked`: 3 transactions).
4. **Negative account balances (3 rows):** `ACC0006` (`-6036.00`, Current), `ACC0018` (`-5323.00`, Current), `ACC0025` (`-350.00`, Savings) are preserved as valid cleaned records from Member 1.
5. **Partial December window:** `2026-12` covers `2026-12-01` through `2026-12-22` (not a full 31-day month), so month-over-month comparisons should account for calendar days elapsed.
6. **14 zero-transaction accounts:** Valid accounts exist in `Accounts` with no rows in `Transactions`; use `LEFT JOIN` if evaluating portfolio-wide dormancy.
7. **Failed & Pending transactions retained:** `Failed` (131) and `Pending` (71) rows are included alongside `Success` (1,321) so rules covering repeated failures (R07) can read them directly.
8. **Upstream exclusions already performed by Member 1:** Member 1 quarantined 91 invalid/incomplete/duplicate/orphan raw rows prior to producing `cleaned_*.csv` (see `_member1_source/data/reports/data_quality_summary.csv`).
