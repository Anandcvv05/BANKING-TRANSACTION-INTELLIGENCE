# Banking Transaction Intelligence System — Member 2 (MySQL & SQL Investigation)

**Role:** Member 2 — Mission 02 (MySQL Database Design) & Mission 03 (SQL Transaction Investigation)  
**Database:** `Banking_Transaction_System` on MySQL Community Server `8.0.46`  
**Upstream Source:** Member 1 cleaned datasets from [`Anandcvv05/BANKING-TRANSACTION-INTELLIGENCE`](https://github.com/Anandcvv05/BANKING-TRANSACTION-INTELLIGENCE.git)  
**Downstream Integration:** Member 3 Suspicious Activity Detection Engine ([MEMBER_3_HANDOVER.md](MEMBER_3_HANDOVER.md)) & Member 4 Power BI Dashboard (`sql_results/*.csv`)

---

## 1. Project Folder Structure

```text
Banking Transaction Intelligence/
├── datasets/
│   └── cleaned/
│       ├── cleaned_customers.csv       (119 rows, 7 cols — untouched copy)
│       ├── cleaned_branches.csv        (11 rows, 5 cols — untouched copy)
│       ├── cleaned_accounts.csv        (179 rows, 7 cols — untouched copy)
│       └── cleaned_transactions.csv    (1,523 rows, 10 cols — untouched copy)
├── member_2_sql/
│   ├── config.py                       # Loads .env settings & paths
│   ├── db_connection.py                # mysql-connector & SQLAlchemy helpers
│   ├── create_database.sql             # Creates Banking_Transaction_System
│   ├── create_tables.sql               # 4 core tables, audit/reject tables, view
│   ├── create_readonly_user.sql        # Template SQL for Member 3 SELECT-only user
│   ├── setup_readonly_user.py          # Provisions bti_detector_ro from .env
│   ├── load_data.py                    # Idempotent transactional CSV loader
│   ├── investigation_queries.sql       # All 15 investigation queries (Q01–Q15)
│   ├── execute_queries.py              # Runs Q01–Q15 & exports CSVs + summary
│   └── verify_database.py              # 12-check verification suite
├── sql_results/
│   ├── account_transaction_summary.csv # Required summary (Q01)
│   ├── top_10_accounts.csv             # Required summary (Q02)
│   ├── customer_debit_credit.csv       # Required combined summary (Q03/Q04)
│   ├── branch_analysis.csv             # Required summary (Q06)
│   ├── failed_transactions.csv         # Required summary (Q07)
│   ├── monthly_transaction_trends.csv  # Required summary (Q11)
│   └── q01_*.csv ... q15_*.csv         # Individual exports for every query Q01–Q15
├── reports/
│   ├── database_loading_summary.csv
│   ├── idempotency_test_summary.csv
│   ├── investigation_kpis.csv
│   ├── investigation_summary.md
│   ├── database_verification_report.json
│   └── database_verification_report.md
├── .env.example                        # Placeholder environment variables
├── .gitignore                          # Excludes .env, caches, logs, _member1_source/
├── requirements.txt
├── MEMBER_3_HANDOVER.md
└── README.md
```

---

## 2. Quick Start / Execution Instructions

### Prerequisites
- Python 3.11+
- MySQL Server 8.0+ running on `127.0.0.1:3306`

### Step 1: Install Python Dependencies
```powershell
python -m pip install -r requirements.txt
```

### Step 2: Configure Environment Variables (Security)
Copy `.env.example` to `.env` and fill in your credentials locally. **Never commit `.env` to Git.**
```powershell
Copy-Item .env.example .env
```

### Step 3: Test Connection
```powershell
python member_2_sql/db_connection.py
```

### Step 4: Create Database, Tables, View & Load Data
```powershell
python member_2_sql/load_data.py
```
Re-running `python member_2_sql/load_data.py --skip-ddl` is **100% idempotent** (existing records are skipped as `SKIPPED_ALREADY_LOADED`, inserting `0` duplicates). Any record failing validation/PK/FK/CHECK is quarantined in `load_rejected_records` and exported to `reports/rejected_records_detail.csv`.

### Step 5: Provision Member 3 Read-Only User
```powershell
python member_2_sql/setup_readonly_user.py
```

### Step 6: Execute All 15 SQL Investigation Queries
```powershell
python member_2_sql/execute_queries.py
```

### Step 7: Run Full Database Verification Suite
```powershell
python member_2_sql/verify_database.py
```

---

## 3. Verified Load & Investigation Highlights

### Data Loading Summary (`reports/database_loading_summary.csv`)
| Dataset | Source Rows | Inserted | Rejected | Duplicates | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| `customers` | 119 | 119 | 0 | 0 | `SUCCESS` |
| `branches` | 11 | 11 | 0 | 0 | `SUCCESS` |
| `accounts` | 179 | 179 | 0 | 0 | `SUCCESS` |
| `transactions` | 1,523 | 1,523 | 0 | 0 | `SUCCESS` |

Restart idempotency test (`LOAD_20261222_051241_6a2214`): `0` inserted, `0` rejected, all 4 datasets marked `SKIPPED_ALREADY_LOADED`.

### Key Portfolio KPIs (`reports/investigation_kpis.csv`)
- **Total Customers:** 119 | **Branches:** 11 | **Accounts:** 179 (14 with 0 transactions)
- **Total Transactions:** 1,523 (`Success`: 1,321 | `Failed`: 131 | `Pending`: 71)
- **Total Debit Amount:** ₹20,599,664.44
- **Total Credit Amount (Net):** ₹11,905,294.76 *(includes ₹-13,321.14 across 6 documented refund/reversal credits)*
- **Top Active Account:** `ACC0005` (Reyansh Tiwari, Andheri West — 34 transactions, including 25 debits on `2026-12-20`)
- **Top Branch by Count:** `BR007` Kochi Central (194 transactions); **by Gross Volume:** `BR009` Kolkata Park Street (₹5,003,704.95)
- **Highest Repeated Failures (Q14):** `ACC0010` (8 failed txns totaling ₹238,007.50) & `ACC0070` (5 failed txns totaling ₹126,945.65); 28 accounts have 2+ failures
- **High Daily Debit Anomalies (Q08):** 7 account-days flagged — led by `ACC0001` (`₹1,487,055.79` on `2026-12-18`, 67.5× average) and `ACC0010` (`4 × ₹48,500 = ₹194,000` on `2026-12-21`)
- **Month-over-Month (Q11):** `2026-10` (573 txns, ₹9.76M) → `2026-11` (511 txns, ₹9.13M, `-10.82%` count) → `2026-12` (439 txns through Dec 22, ₹13.64M, **`+49.42%` gross volume**)

### Verification Status (`reports/database_verification_report.md`)
**12 / 12 checks PASS** — schema objects, PKs, FKs (0 orphans), 6 CHECK constraints, duplicate PK rejection (`errno 1062`), CHECK rejection (`errno 3819`), exact CSV-to-DB row reconciliation, all 15 SQL queries, `vw_transaction_investigation` (1,523/1,523 rows, 0 NULL `account_status`), and Member 3 read-only user (`bti_detector_ro` can `SELECT`, `DELETE` denied).

---

## 4. Security Practices

- Zero hardcoded database passwords in any committed code or SQL file.
- Local `.env` is ignored by `.gitignore`; only `.env.example` with placeholders is tracked.
- Member 3 connects using least-privilege `bti_detector_ro` (`SELECT`-only).
- Never push `.env` or real database credentials to GitHub.

---

## 5. Hackathon Submission Screenshots Checklist

Capture these screenshots for final submission:

1. **GitHub & Cleaned Datasets:** Folder view of `datasets/cleaned/` showing all 4 untouched CSV files from Member 1.
2. **MySQL Workbench Schema / Tables:** `Banking_Transaction_System` expanded showing `accounts`, `branches`, `customers`, `transactions`, `load_audit_log`, `load_rejected_records`, and view `vw_transaction_investigation`.
3. **EER Diagram:** Reverse-engineered ER diagram from MySQL Workbench showing `Customers -> Accounts <- Branches` and `Accounts -> Transactions`.
4. **Data Loading Output:** Terminal output of `python member_2_sql/load_data.py` showing `SUCCESS` for all 4 datasets + second-run `SKIPPED_ALREADY_LOADED` idempotency check.
5. **Loading Summary Report:** `reports/database_loading_summary.csv` opened in Excel/VS Code.
6. **Table Row Counts in MySQL:** `SELECT 'Customers', COUNT(*) ...` confirming `119 / 11 / 179 / 1523`.
7. **SQL Investigation Queries Execution:** Terminal output of `python member_2_sql/execute_queries.py` showing Q01–Q15 exported cleanly.
8. **Key Query Results in MySQL Workbench:** Screenshots of Q02 (Top 10 accounts), Q06 (Branch analysis), Q08 (High daily debit anomalies), Q11 (MoM trends), Q14 (Repeated failures), and Q15 (MoM increasing accounts).
9. **Database Verification Report:** Terminal output of `python member_2_sql/verify_database.py` showing **12/12 `[PASS]`** (including duplicate PK & CHECK rejection and Member 3 read-only access).
10. **Member 3 Integration View:** `SELECT * FROM vw_transaction_investigation LIMIT 10;` executed as `bti_detector_ro` plus a screenshot of `SHOW GRANTS FOR 'bti_detector_ro'@'localhost';`.
11. **Exported CSVs & Reports:** Explorer view of `sql_results/` and `reports/` showing all exported CSVs ready for Member 4 Power BI.
